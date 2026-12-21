import logging
import os
import threading
import time

from src.core.analise_arquivo import arquivo_da_analise, codigo_da_serie, sincronizar
from src.core.arquivo import Arquivo
from src.core import persistencia
from src.core.persistencia import ErroAoAbrir, Memoria
from src.core.plotting.plotter import construir_figura_serie_temporal
from src.core.projeto import ErroDeProjeto, NaoEncontrado

log = logging.getLogger(__name__)

# Desfazer/Refazer: passos guardados por arquivo, e o intervalo em que
# várias gravações seguidas contam como um passo só (uma ação = um passo).
PASSOS_DESFAZER = 5
JANELA_PASSO = 1.0


class EstadoApp:
    """
    Os arquivos ABERTOS (abas) de um projeto. Cada projeto em uso tem o seu
    EstadoApp (src/gui/sessoes.py); os callbacks recebem 'estado', que
    aponta para o do projeto de quem fez o pedido.

    A aba é só a visualização: o arquivo mora no projeto
    (src/core/projeto.py). Fechar a aba não o exclui.

    Sem projeto (testes): tudo só na memória.

    Cada arquivo aberto vira um objeto Arquivo (src/core/arquivo.py),
    que já guarda seu próprio df, canais, figura e preferências de
    exibição. EstadoApp só guarda a COLEÇÃO de arquivos abertos e o
    que é necessariamente global entre eles:

      - canais_selecionados: quais canais (de qualquer arquivo) estão
        marcados pra entrar no gráfico ATUAL. É global (não por
        arquivo) porque a feature de combinar canais de arquivos
        diferentes num mesmo gráfico depende disso.
      - coluna_x: nome padrão da coluna usada como eixo X.
    """

    def __init__(self, projeto=None):
        self.projeto = projeto
        self.arquivos: dict[str, Arquivo] = {}
        self.aba_ativa = None          # para o F5 voltar à mesma aba
        self._ids = {}                 # nome da aba -> id do arquivo no projeto
        self._memorias = {}            # id -> o que já foi gravado dele
        self._sessao_salva = None
        self._sincronizados = {}       # id do arquivo filho -> (código, nome) da última sincronia
        self._codigos = {}             # id(Serie) -> (Serie, código): não recalcular a cada pedido
        self._historicos = {}          # id do arquivo -> _Historico (Desfazer/Refazer)
        self.arvore_mudou = False      # a árvore de arquivos mudou sem a pessoa pedir (ver sessoes.py)
        self._trava = threading.Lock()
        self.canais_selecionados = set()
        self.coluna_x = "Tempo_decorrido_s"

    def adicionar_arquivo(self, nome_arquivo, df, avisos=None, info=None, original=None):
        """
        Adiciona um novo arquivo ao projeto e abre a aba dele. 'original': o
        conteúdo do TXT/CSV enviado, guardado no projeto como veio.

        'avisos' e 'info' vêm do carregador (src/core/extractor.py via
        helpers.carregar_dados_de_upload) e alimentam o rodapé da GUI:
          - avisos: lista de strings (cabeçalho/coluna ajustados, NaN
            encontrado, etc.) — mostrada na caixinha de alerta.
          - info: dict com 'encoding', 'delimitador', 'n_linhas',
            'n_colunas' — mostrado como texto fixo do rodapé.

        O canal do eixo X (ex: 'Tempo_decorrido_s') NÃO é ocultado aqui —
        no momento em que o arquivo é lido ele ainda não está sendo usado
        como eixo de nada. Ele só passa a ser "o eixo X" quando algum
        gráfico que o usa é efetivamente gerado; essa transição de status
        (ocultar/exibir) é feita em src/callbacks/ (canais.py/grafico.py), junto com o
        ciclo de vida de abrir/fechar o gráfico de Série Temporal.
        """
        # Regras de "o que dá pra analisar" (recusa sem colunas numéricas,
        # índice implícito com 1 coluna, canais não numéricos ocultos) moram
        # no core: Arquivo.criar_de_leitura. Um ValueError aqui sobe pro
        # callback de upload, que mostra o erro do mago e não abre aba.
        self._abrir_novo(Arquivo.criar_de_leitura(nome_arquivo, df, avisos, info), original)

    def adicionar_arquivo_fundido(self, arquivo):
        """
        Abre um arquivo montado pela fusão (src/core/fusao.py). O nome não
        pode repetir o de um arquivo já aberto (é a chave da aba).
        """
        self._abrir_novo(arquivo)

    def _abrir_novo(self, arquivo, original=None):
        if arquivo.nome in self.arquivos:
            raise ValueError(f"Já existe um arquivo aberto chamado '{arquivo.nome}'.")
        if self.projeto is not None:
            self._ids[arquivo.nome] = self.projeto.adicionar(arquivo, original=original).id
        self.arquivos[arquivo.nome] = arquivo

    def nome_livre(self, base):
        """'a.csv' -> 'a (2).csv', '(3)'... se o projeto já tiver um com esse nome."""
        if self.projeto is not None:
            return self.projeto.nome_livre(base)
        inicio, extensao = os.path.splitext(base)
        nome, n = base, 1
        while nome in self.arquivos:
            n += 1
            nome = f'{inicio} ({n}){extensao}'
        return nome

    def nome_em_uso(self, nome) -> bool:
        """Já há um arquivo com esse nome no projeto, aberto ou não?"""
        return self.nome_livre(nome) != nome

    def remover_arquivo(self, nome_arquivo):
        """
        Fecha a aba: o arquivo sai da memória e limpa os canais dele da
        seleção global. No projeto ele continua, com tudo que foi feito.
        """
        if nome_arquivo in self.arquivos:
            self.salvar()
            with self._trava:
                del self.arquivos[nome_arquivo]
                self._memorias.pop(self._ids.pop(nome_arquivo, None), None)
            self.canais_selecionados = {c for c in self.canais_selecionados if c[0] != nome_arquivo}

    def alternar_selecao_canal(self, nome_arquivo, coluna):
        """Marca ou desmarca um canal para plotagem."""
        par = (nome_arquivo, coluna)
        if par in self.canais_selecionados:
            self.canais_selecionados.remove(par)
        else:
            self.canais_selecionados.add(par)

    def obter_colunas(self, nome_arquivo):
        """Retorna as colunas visíveis de um arquivo específico."""
        arquivo = self.arquivos.get(nome_arquivo)
        return arquivo.colunas_visiveis() if arquivo else []

    def algum_arquivo_com_grafico(self):
        """True se pelo menos um arquivo aberto já tem um gráfico gerado."""
        return any(arquivo.grafico_gerado for arquivo in self.arquivos.values())

    # --- O projeto ------------------------------------------------------

    def guardar_analise(self, nome_arquivo, nome_canal) -> str | None:
        """
        Add to file: a análise vira um arquivo do projeto, sem abrir aba.
        Devolve o nome dele (None sem projeto).
        """
        if self.projeto is None:
            return None
        novo = arquivo_da_analise(self.arquivos[nome_arquivo], nome_canal)
        novo.nome = self.nome_livre(novo.nome)
        info = self.projeto.adicionar(novo, pai_id=self._ids[nome_arquivo], canal_vinculo=nome_canal)
        self._sincronizados[info.id] = (novo.vinculo['codigo'], novo.vinculo['rotulo'])
        return info.nome

    def salvar_imagem(self, nome_aba, nome, conteudo: bytes):
        """
        Guarda a imagem do gráfico da aba no projeto, debaixo do arquivo
        dela. Nome repetido ganha número. Devolve o InfoArquivo.
        """
        return self.projeto.adicionar_imagem(self.nome_livre(nome), conteudo, pai_id=self._ids.get(nome_aba))

    def id_da_aba(self, nome_arquivo):
        return self._ids.get(nome_arquivo)

    def aba_do_id(self, id_arquivo):
        return next((nome for nome, i in self._ids.items() if i == id_arquivo), None)

    def abrir_do_projeto(self, id_arquivo) -> str:
        """Abre a aba de um arquivo do projeto (ou acha a já aberta). Devolve o nome dela."""
        aberta = self.aba_do_id(id_arquivo)
        if aberta is not None:
            return aberta
        arquivo = self.projeto.abrir(id_arquivo)
        with self._trava:
            self.arquivos[arquivo.nome] = arquivo
            self._ids[arquivo.nome] = id_arquivo
        if arquivo.reabrir_grafico:
            # Com a figura pronta antes de baixar a marca: salvar no meio
            # disto não registra o gráfico como fechado.
            arquivo.figura = construir_figura_serie_temporal(self, arquivo.nome)
            arquivo.reabrir_grafico = False
        return arquivo.nome

    def excluir_do_projeto(self, id_arquivo) -> tuple:
        """
        Manda para a Lixeira o arquivo e o que está debaixo dele, fechando
        as abas deles. Um arquivo vinculado também sai de "Análises do
        arquivo" da mãe. Devolve (nome, quantos foram junto).
        """
        info = self.projeto.arquivo_info(id_arquivo)
        self.salvar()                          # o que estava aberto fica gravado como estava
        if info.vinculado:
            mae, aberta = self._arquivo(info.pai_id)
            if info.canal_vinculo in mae.canais_derivados:
                mae.excluir_canal_derivado(info.canal_vinculo)
                if not aberta:
                    self.projeto.salvar(info.pai_id, mae)
        ids = self.projeto.excluir_arquivo(id_arquivo)
        for i in ids:
            self._fechar_sem_salvar(self.aba_do_id(i))
        return info.nome, len(ids) - 1

    def restaurar_do_projeto(self, id_arquivo) -> tuple:
        """
        Devolve da Lixeira (com o que foi junto). Um arquivo vinculado cuja
        análise não está mais na mãe volta independente. Devolve
        (InfoArquivo, se foi desvinculado).
        """
        info = self.projeto.restaurar_arquivo(id_arquivo)
        if info.vinculado:
            mae, _ = self._arquivo(info.pai_id)
            if info.canal_vinculo in mae.canais_derivados:
                return info, False
            self.projeto.desvincular(id_arquivo)
        arquivo = self.projeto.abrir(id_arquivo)
        if arquivo.vinculo is None:
            return self.projeto.arquivo_info(id_arquivo), False
        arquivo.desvincular()
        self.projeto.salvar(id_arquivo, arquivo)
        return self.projeto.arquivo_info(id_arquivo), True

    def desvincular_no_projeto(self, id_arquivo) -> str:
        """O arquivo deixa de acompanhar a análise de origem. Devolve o nome."""
        info = self.projeto.arquivo_info(id_arquivo)
        arquivo, aberto = self._arquivo(id_arquivo)
        arquivo.desvincular()
        if not aberto:
            self.projeto.salvar(id_arquivo, arquivo)
        self.projeto.desvincular(id_arquivo)
        self._sincronizados.pop(id_arquivo, None)
        return info.nome

    def _arquivo(self, id_arquivo) -> tuple:
        """(Arquivo, se está aberto numa aba): o da aba, ou lido do disco."""
        aba = self.aba_do_id(id_arquivo)
        if aba is not None:
            return self.arquivos[aba], True
        return self.projeto.abrir(id_arquivo), False

    def _fechar_sem_salvar(self, nome_aba) -> None:
        if nome_aba is None or nome_aba not in self.arquivos:
            return
        del self.arquivos[nome_aba]
        self._memorias.pop(self._ids.pop(nome_aba, None), None)
        self.canais_selecionados = {(n, c) for n, c in self.canais_selecionados if n != nome_aba}
        if self.aba_ativa == nome_aba:
            self.aba_ativa = next(reversed(self.arquivos), None)

    def renomear_no_projeto(self, id_arquivo, novo_nome) -> str:
        """Renomeia o arquivo e, se estiver aberta, a aba. Devolve o nome que ficou."""
        self.projeto.renomear_arquivo(id_arquivo, novo_nome)
        nome = self.projeto.arquivo_info(id_arquivo).nome
        antigo = self.aba_do_id(id_arquivo)
        if antigo is not None and antigo != nome:
            with self._trava:
                self.arquivos[antigo].nome = nome
                self.arquivos = {(nome if n == antigo else n): a for n, a in self.arquivos.items()}
                self._ids = {(nome if n == antigo else n): i for n, i in self._ids.items()}
                self.canais_selecionados = {(nome if n == antigo else n, c) for n, c in self.canais_selecionados}
                if self.aba_ativa == antigo:
                    self.aba_ativa = nome
        return nome

    def restaurar_sessao(self) -> None:
        """Reabre as abas como estavam. Um arquivo que não abre não impede os outros."""
        abertos, ativo = self.projeto.ler_sessao()
        for id_arquivo in abertos:
            try:
                self.abrir_do_projeto(id_arquivo)
            except (ErroDeProjeto, ErroAoAbrir) as erro:
                log.warning('Arquivo %s não foi reaberto: %s', id_arquivo, erro)
        self.aba_ativa = self.aba_do_id(ativo) or next(iter(self.arquivos), None)

    def salvar(self) -> bool:
        """
        Grava no projeto o que mudou em cada arquivo aberto, e quais abas
        estão abertas. Chamado depois de cada ação do usuário. Devolve se
        algum arquivo mudou. Erro de disco sobe para quem chama.
        """
        if self.projeto is None:
            return False
        with self._trava:
            mudou = self._sincronizar_vinculos()
            for nome, arquivo in list(self.arquivos.items()):
                id_arquivo = self._ids.get(nome)
                try:
                    mudou |= self._salvar_arquivo(id_arquivo, arquivo)
                except NaoEncontrado:          # excluído noutra janela
                    continue
            ativo = self._ids.get(self.aba_ativa)
            sessao = ([i for i in map(self._ids.get, self.arquivos) if i], ativo)
            if sessao != self._sessao_salva:
                self.projeto.salvar_sessao(*sessao)
                self._sessao_salva = sessao
            return mudou

    # --- Desfazer / Refazer (por arquivo, só o da aba) ----------------------

    def pode_desfazer(self, nome_aba) -> int:
        historico = self._historicos.get(self._ids.get(nome_aba))
        return len(historico.desfazer) if historico else 0

    def pode_refazer(self, nome_aba) -> int:
        historico = self._historicos.get(self._ids.get(nome_aba))
        return len(historico.refazer) if historico else 0

    def desfazer(self, nome_aba) -> bool:
        """Volta o arquivo da aba um passo. False se não há o que desfazer."""
        return self._voltar_para(nome_aba, refazer=False)

    def refazer(self, nome_aba) -> bool:
        """Avança de novo um passo desfeito. False se não há o que refazer."""
        return self._voltar_para(nome_aba, refazer=True)

    def _voltar_para(self, nome_aba, refazer) -> bool:
        id_arquivo = self._ids.get(nome_aba)
        historico = self._historicos.get(id_arquivo)
        if historico is None:
            return False
        with self._trava:
            # O que ainda não foi gravado (a ação em curso) entra antes como passo.
            self._salvar_arquivo(id_arquivo, self.arquivos[nome_aba])
            foto = historico.avancar() if refazer else historico.voltar()
            if foto is None:
                return False
            try:
                arquivo = self.projeto.restaurar_estado(id_arquivo, foto)
            except Exception:
                historico.desfazer_movimento(refazer)
                raise
            arquivo.nome = nome_aba          # renomear (pela árvore) não é desfeito
            self.arquivos[nome_aba] = arquivo
            self._memorias[id_arquivo] = memoria = Memoria()
        if arquivo.reabrir_grafico:
            arquivo.figura = construir_figura_serie_temporal(self, nome_aba)
            arquivo.reabrir_grafico = False
        # Reaberto, o arquivo pode sair gravado com uma diferença mínima
        # (o nome, o gráfico redesenhado): grava já, sem contar como passo,
        # senão o próximo salvar apagaria o Refazer.
        self.projeto.salvar(id_arquivo, arquivo, memoria, manter=historico.tabelas() | persistencia.tabelas_do_estado(foto))
        historico.atual = self.projeto.ler_estado(id_arquivo)
        return True

    # --- Vínculos (Add to file): mãe <-> filha ----------------------------

    def _codigo(self, serie) -> str:
        conhecido = self._codigos.get(id(serie))
        if conhecido is None or conhecido[0] is not serie:
            conhecido = self._codigos[id(serie)] = (serie, codigo_da_serie(serie))
        return conhecido[1]

    def _sincronizar_vinculos(self) -> bool:
        """
        Para cada arquivo aberto: acerta os arquivos vinculados às análises
        dele (os dados depois de um Recalcular, o nome, o ⚠) e, se ele mesmo
        é vinculado e teve a análise renomeada, acerta a mãe fechada. Os
        abertos são gravados logo depois, em salvar(); os fechados, aqui.
        """
        mudou = False
        for nome, arquivo in list(self.arquivos.items()):
            id_arquivo = self._ids.get(nome)
            if id_arquivo is None:
                continue
            try:
                mudou |= self._como_mae(id_arquivo, arquivo)
                mudou |= self._como_filha(id_arquivo, arquivo)
            except NaoEncontrado:
                continue
        return mudou

    def _como_mae(self, id_mae, mae) -> bool:
        mudou = False
        for filho in self.projeto.vinculados(id_mae):
            canal = mae.canais_derivados.get(filho.canal_vinculo)
            if canal is None:
                # A análise saiu de "Análises do arquivo" (ou da árvore da
                # Nova Amostragem): o arquivo dela vai para a Lixeira.
                aba = self.aba_do_id(filho.id)
                if aba is not None:
                    self._salvar_arquivo(filho.id, self.arquivos[aba])
                for i in self.projeto.excluir_arquivo(filho.id):
                    self._fechar_sem_salvar(self.aba_do_id(i))
                self.arvore_mudou = mudou = True
                continue
            if self.projeto.marcar_pendente(filho.id, mae.canal_derivado_desatualizado(canal.nome)):
                self.arvore_mudou = True
            codigo, aba = self._codigo(canal.serie), self.aba_do_id(filho.id)
            if aba is None and self._sincronizados.get(filho.id) == (codigo, canal.rotulo):
                continue
            filha = self.arquivos[aba] if aba is not None else self.projeto.abrir(filho.id)
            if filha.vinculo is None:          # desvinculado sem passar pelo projeto: acerta o banco
                self.projeto.desvincular(filho.id)
                self.arvore_mudou = True
                continue
            com_grafico = filha.grafico_gerado
            mudou_mae, mudou_filha = sincronizar(mae, filha, canal.nome, codigo)
            if mudou_filha and aba is None:
                self.projeto.salvar(filho.id, filha)
            elif mudou_filha and com_grafico and not filha.grafico_gerado:
                filha.figura = construir_figura_serie_temporal(self, aba)    # aberta: o gráfico continua na tela
            mudou |= mudou_mae or mudou_filha
            self._sincronizados[filho.id] = (filha.vinculo['codigo'], filha.vinculo['rotulo'])
        return mudou

    def _como_filha(self, id_filha, filha) -> bool:
        vinculo = filha.vinculo
        if vinculo is None or filha.rotulo(vinculo['y']) == vinculo['rotulo']:
            return False
        info = self.projeto.arquivo_info(id_filha)
        if not info.vinculado or self.aba_do_id(info.pai_id) is not None:
            return False                       # mãe aberta: _como_mae dela cuida
        mae = self.projeto.abrir(info.pai_id)
        if info.canal_vinculo not in mae.canais_derivados:
            return False
        mudou_mae, mudou_filha = sincronizar(mae, filha, info.canal_vinculo)
        if mudou_mae:
            self.projeto.salvar(info.pai_id, mae)
        self._sincronizados[id_filha] = (vinculo['codigo'], vinculo['rotulo'])
        return mudou_mae or mudou_filha

    def _salvar_arquivo(self, id_arquivo, arquivo) -> bool:
        if id_arquivo is None:
            return False
        memoria = self._memorias.setdefault(id_arquivo, Memoria())
        historico = self._historicos.setdefault(id_arquivo, _Historico())
        for tentativa in range(5):
            try:
                if historico.atual is None:
                    historico.atual = self.projeto.ler_estado(id_arquivo)
                mudou = self.projeto.salvar(id_arquivo, arquivo, memoria, manter=historico.tabelas())
                if mudou:
                    historico.registrar(self.projeto.ler_estado(id_arquivo))
                return mudou
            except RuntimeError:
                # Outro pedido mexeu numa lista do arquivo enquanto ela era
                # lida. Ele também salva ao terminar: nada se perde.
                if tentativa == 4:
                    log.warning('%s ocupado: será salvo no próximo pedido.', arquivo.nome)
        return False


class _Historico:
    """
    Passos do Desfazer/Refazer de um arquivo: fotos (arquivo.json) do jeito
    que ele foi gravado depois de cada ação. Guarda PASSOS_DESFAZER passos.
    Gravações em menos de JANELA_PASSO segundos contam como um passo só:
    uma ação do usuário às vezes vira vários pedidos seguidos.
    """
    def __init__(self):
        self.atual = None          # a foto do que está gravado agora
        self.desfazer = []         # fotos anteriores, a mais nova no fim
        self.refazer = []          # fotos desfeitas, a próxima no fim
        self._ultimo = 0.0

    def registrar(self, nova):
        agora = time.monotonic()
        if self.atual is not None and nova != self.atual:
            if not (self.desfazer and agora - self._ultimo < JANELA_PASSO):
                self.desfazer.append(self.atual)
                del self.desfazer[:-PASSOS_DESFAZER]
            self.refazer.clear()
        self.atual = nova
        self._ultimo = agora

    def voltar(self):
        if not self.desfazer:
            return None
        self.refazer.append(self.atual)
        self.atual = self.desfazer.pop()
        self._ultimo = 0.0
        return self.atual

    def avancar(self):
        if not self.refazer:
            return None
        self.desfazer.append(self.atual)
        self.atual = self.refazer.pop()
        self._ultimo = 0.0
        return self.atual

    def desfazer_movimento(self, refazer):
        """Restaurar falhou: põe as fotos de volta onde estavam."""
        if refazer:
            self.refazer.append(self.atual)
            self.atual = self.desfazer.pop()
        else:
            self.desfazer.append(self.atual)
            self.atual = self.refazer.pop()

    def tabelas(self) -> set:
        """
        Tabelas que as fotos guardadas usam: não podem sair da pasta. Inclui
        a atual, que vira passo antigo justamente na gravação que vem.
        """
        codigos = set()
        for foto in self.desfazer + self.refazer + ([self.atual] if self.atual else []):
            codigos |= persistencia.tabelas_do_estado(foto)
        return codigos
