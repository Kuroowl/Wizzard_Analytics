from src.core.arquivo import Arquivo


class EstadoApp:
    """
    Estado global da execução, adaptado para múltiplos arquivos.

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

    def __init__(self):
        self.arquivos: dict[str, Arquivo] = {}
        self.canais_selecionados = set()
        self.coluna_x = "Tempo_decorrido_s"

    def adicionar_arquivo(self, nome_arquivo, df, avisos=None, info=None):
        """
        Adiciona um novo arquivo ao estado.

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
        self.arquivos[nome_arquivo] = Arquivo.criar_de_leitura(nome_arquivo, df, avisos, info)

    def adicionar_arquivo_fundido(self, arquivo):
        """
        Abre um arquivo montado pela fusão (src/core/fusao.py). O nome não
        pode repetir o de um arquivo já aberto (é a chave da aba).
        """
        if arquivo.nome in self.arquivos:
            raise ValueError(f"Já existe um arquivo aberto chamado '{arquivo.nome}'.")
        self.arquivos[arquivo.nome] = arquivo

    def nome_livre(self, base):
        """'fundido' -> 'fundido (2)', '(3)'... se já houver uma aba com esse nome."""
        nome, n = base, 1
        while nome in self.arquivos:
            n += 1
            nome = f'{base} ({n})'
        return nome

    def remover_arquivo(self, nome_arquivo):
        """Remove o arquivo e limpa os canais dele da seleção global."""
        if nome_arquivo in self.arquivos:
            del self.arquivos[nome_arquivo]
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
