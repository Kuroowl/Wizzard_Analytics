"""
Fundir arquivos (Fase 5): monta um arquivo novo D com dados escolhidos de
dois ou mais arquivos abertos.

O que vem de cada arquivo de origem (EscolhaFusao):
    - colunas da tabela (originais ou calculadas) + o X dele, que vem junto
      mesmo sem ter sido escolhido;
    - análises finalizadas: as de "Análises do arquivo" (pares x′, y′, e σ
      quando a análise tem).
    A árvore da Nova Amostragem NÃO vem: D nasce com a árvore vazia, e o
    que foi importado é dado fixo (pode ser origem de análises novas em D).

Como D guarda isso (fusão "fictícia" — os dados não se misturam):
    - as colunas de A formam um bloco (a tabela de A, só com o que foi
      escolhido); cada análise importada vira um bloco próprio (x′, y′, σ);
    - o X de cada bloco (Bloco.eixo_x) é "o mesmo eixo": o X comum de D
      (Arquivo.eixo_comum). Cada curva é desenhada com o X do seu bloco.
    - D é uma CÓPIA: mexer em A depois não muda D, e vice-versa.

Nomes: os internos são únicos em D (sufixo _2, _3... quando repetem); um
rótulo que aparece em mais de um arquivo de origem ganha o nome do arquivo:
"P1 (ensaio1)", "P1 (ensaio2)".
"""

import copy
import os
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from src.core.arquivo import (
    EIXO_COMUM, ORIGEM_ANALISE, ORIGEM_EIXO, ORIGEM_EIXO_COMUM, ORIGEM_SIGMA, Arquivo, StatusCanal,
)
from src.core.bloco import Bloco
from src.core.derivados import ERRO_PADRAO, ERRO_SIGMA, erros_da_serie
from src.core.operations import sincronia as sinc
from src.core.rotulos import sanitizar_rotulo_para_nome_coluna


@dataclass
class EscolhaFusao:
    """
    O que entra em D de UM arquivo de origem.

    arquivo   o arquivo aberto
    colunas   nomes internos de colunas da tabela (Y); o X não precisa estar aqui
    analises  nomes internos de "Análises do arquivo" (arquivo.canais_derivados)
    eixo_x    a coluna X deste arquivo. Sem ela: o X do gráfico dele, ou (só
              com análises) o X de onde as análises vieram.
    """
    arquivo: Arquivo
    colunas: list = field(default_factory=list)
    analises: list = field(default_factory=list)
    eixo_x: str | None = None

    @property
    def vazia(self) -> bool:
        return not self.colunas and not self.analises


def nome_curto(nome_arquivo: str) -> str:
    """'ensaio1.csv' -> 'ensaio1' (o nome que vai entre parênteses nos rótulos)."""
    return os.path.splitext(nome_arquivo)[0] or nome_arquivo


def _do_add_to_file(arquivo) -> bool:
    """Arquivo criado pelo Add to file (o nome já é '<análise> (<ensaio>)')."""
    return bool((arquivo.info or {}).get('analise_de'))


# ============================================================================
# Validação de cada escolha
# ============================================================================

def _x_da_escolha(escolha: EscolhaFusao) -> str:
    arq = escolha.arquivo
    analises = [arq.canal_derivado(n) for n in escolha.analises]   # KeyError se não existe
    eixo_x = escolha.eixo_x
    if eixo_x is None:
        if escolha.colunas:
            eixo_x = arq.eixo_x_manual
        elif analises:
            eixo_x = analises[0].eixo_x
    if eixo_x is None:
        raise ValueError(f"Escolha qual coluna é o X de '{arq.nome}'.")
    canal_x = arq.canais.get(eixo_x)
    if canal_x is None or canal_x.excluido or not arq.tem_coluna(eixo_x):
        raise ValueError(f"A coluna X escolhida em '{arq.nome}' não existe.")
    for canal in analises:
        if canal.eixo_x != eixo_x:
            raise ValueError(
                f"'{canal.rotulo}' ({arq.nome}) foi calculada com X = '{arq.rotulo(canal.eixo_x)}', "
                f"e o X de '{arq.nome}' na fusão é '{arq.rotulo(eixo_x)}'.")
    return eixo_x


def _colunas_da_escolha(escolha: EscolhaFusao, eixo_x: str) -> list:
    arq = escolha.arquivo
    colunas = []
    for nome in escolha.colunas:
        canal = arq.canais.get(nome)
        if canal is None or canal.excluido or not arq.tem_coluna(nome):
            raise ValueError(f"A coluna '{nome}' não existe em '{arq.nome}'.")
        if nome != eixo_x and nome not in colunas:
            colunas.append(nome)
    if colunas:
        arq.bloco_das_colunas([eixo_x] + colunas)   # ValueError se vêm de tabelas diferentes
    return colunas


# ============================================================================
# Fundir
# ============================================================================

# Prefixo do rótulo da coluna de erro de uma análise importada.
PREFIXO_ERRO = {ERRO_SIGMA: 'σ', ERRO_PADRAO: 'EP'}


@dataclass
class _Item:
    """Uma coluna que vai existir em D, antes dos nomes finais."""
    bloco: int            # índice do bloco em D
    rotulo: str
    fonte: str            # nome curto do arquivo de origem
    origem: str           # origem do Canal em D
    status: StatusCanal = StatusCanal.VISIVEL
    numerar: bool = False  # origem é um arquivo do Add to file: se repetir, '(1)', '(2)'
    formula: str | None = None
    prefs: object = None  # PreferenciasCanal de origem (copiada)
    papel: str = 'y'      # 'x' | 'y' | 'sigma'
    ler: object = None    # função sem argumentos que devolve os valores (cópia)
    sigma_de: int | None = None   # (σ / EP) índice do item y a que pertence
    erro: str = ERRO_SIGMA        # (papel 'sigma') qual erro: σ ou erro padrão
    erros_visiveis: set = field(default_factory=set)   # (y de análise) erros ligados
    arquivo: str = ''     # nome do arquivo de origem
    ref: tuple = ()       # ('coluna' | 'analise', nome interno na origem) — só nos y


@dataclass
class _BlocoPlano:
    nome: str
    origem: str           # arquivo de origem
    idx: list             # índices dos itens (o X incluído)
    ix: int               # índice do item X
    analise: bool         # análise importada (fechada: vai como está)


@dataclass
class Sincronia:
    """
    X comum SINCRONIZADO (em vez de cada arquivo com o seu X): os arquivos
    são deslocados para começar junto com o 'base' e reamostrados numa
    grade só — ver src/core/operations/sincronia.py. t_inicial, delta e
    n_pontos None = os do base.
    """
    base: str
    t_inicial: float | None = None
    delta: float | None = None
    n_pontos: int | None = None


@dataclass
class EstatisticaArquivo:
    """O que o painel mostra de cada arquivo ao sincronizar."""
    arquivo: str
    resumo: object                     # sinc.ResumoX do X do arquivo
    deslocamento: float | None = None  # quanto o X foi deslocado (com sincronia)
    interpolados: int | None = None
    extrapolados: int | None = None


@dataclass
class PlanoFusao:
    """
    O arquivo fundido antes de existir: os itens com os rótulos finais, os
    blocos e os avisos — sem copiar nenhum dado (a prévia da tela do merge
    refaz isto a cada clique). 'fundir' executa o plano.
    """
    itens: list
    blocos: list          # [_BlocoPlano]
    avisos: list
    rotulos_x: list
    arquivos: list        # nomes dos arquivos de origem, na ordem

    def arquivos_com_dados(self) -> list:
        """Arquivos com colunas da tabela (as análises importadas não entram na sincronia)."""
        return list(dict.fromkeys(b.origem for b in self.blocos if not b.analise))

    def x_do_arquivo(self, arquivo: str):
        bloco = next(b for b in self.blocos if b.origem == arquivo and not b.analise)
        return self.itens[bloco.ix].ler()

    def grade(self, sincronia: Sincronia):
        """Os instantes da grade comum. ValueError se o base ou os parâmetros não servem."""
        if sincronia.base not in self.arquivos_com_dados():
            raise ValueError('escolha o arquivo base entre os que têm dados destacados.')
        return sinc.montar_grade(self.x_do_arquivo(sincronia.base), sincronia.t_inicial,
                                 sincronia.delta, sincronia.n_pontos)

    def estatisticas(self, sincronia: Sincronia | None = None) -> list:
        """
        Uma EstatisticaArquivo por arquivo com dados: n, Δt, início e fim do
        X dele; com sincronia, também o deslocamento e quantos pontos da
        grade são interpolados/extrapolados nele.
        """
        estatisticas = [EstatisticaArquivo(a, sinc.resumo_x(self.x_do_arquivo(a)))
                        for a in self.arquivos_com_dados()]
        if sincronia is None:
            return estatisticas
        grade = self.grade(sincronia)
        inicio_base = sinc.resumo_x(self.x_do_arquivo(sincronia.base)).inicio
        for est in estatisticas:
            est.deslocamento = inicio_base - est.resumo.inicio
            x = self.x_do_arquivo(est.arquivo) + est.deslocamento
            est.interpolados, est.extrapolados = sinc.contagem(x, grade)
        return estatisticas

    def grupos(self) -> list:
        """
        [(arquivo de origem, [item y, ...]), ...] — o que a prévia lista,
        agrupado por arquivo (os X e os σ não aparecem: vão junto).
        """
        grupos = {}
        for item in self.itens:
            if item.papel == 'y':
                grupos.setdefault(item.arquivo, []).append(item)
        return [(arquivo, grupos[arquivo]) for arquivo in self.arquivos if arquivo in grupos]


def planejar_fusao(escolhas: list) -> PlanoFusao:
    """
    Valida cada escolha e calcula os rótulos finais, sem copiar dados.
    Escolhas vazias são ignoradas. Não exige 2 arquivos (a prévia mostra o
    que já foi escolhido); quem exige é 'fundir'. ValueError com mensagem
    para o usuário se alguma escolha não fecha.
    """
    escolhas = [e for e in escolhas if not e.vazia]
    itens: list[_Item] = []
    blocos_brutos = []        # (nome do bloco, origem, índices dos itens, índice do X)
    avisos = []
    rotulos_x = []

    def novo_item(**kw):
        itens.append(_Item(**kw))
        return len(itens) - 1

    for escolha in escolhas:
        arq = escolha.arquivo
        fonte = nome_curto(arq.nome)
        numerar = _do_add_to_file(arq)
        eixo_x = _x_da_escolha(escolha)
        colunas = _colunas_da_escolha(escolha, eixo_x)
        rotulo_x = arq.rotulo(eixo_x)
        rotulos_x.append(rotulo_x)

        def item_x(bloco, ler, visivel=False):
            # O X da tabela de um arquivo fica VISÍVEL na lista (dá para
            # renomear e recalcular, ex.: deslocar o tempo); o x′ de uma
            # análise importada fica escondido (ela é fechada).
            return novo_item(bloco=bloco, rotulo=rotulo_x, fonte=fonte, numerar=numerar, origem=ORIGEM_EIXO,
                             status=StatusCanal.VISIVEL if visivel else StatusCanal.OCULTO, papel='x',
                             ler=ler, arquivo=arq.nome, prefs=arq.preferencias.por_canal.get(eixo_x))

        # Bloco da tabela: o X + as colunas escolhidas, com as linhas de agora.
        if colunas:
            tabela = arq.tabela_da_coluna(eixo_x)
            b = len(blocos_brutos)
            ix = item_x(b, lambda t=tabela, c=eixo_x: t[c].to_numpy(copy=True), visivel=True)
            idx = [ix]
            for coluna in colunas:
                canal = arq.canais[coluna]
                formula = f'{arq.nome}: {canal.formula}' if canal.formula else None
                idx.append(novo_item(bloco=b, rotulo=canal.rotulo, fonte=fonte, numerar=numerar, origem=canal.origem
                                     if canal.origem != 'indice' else 'original',
                                     formula=formula, ler=lambda t=tabela, c=coluna: t[c].to_numpy(copy=True),
                                     prefs=arq.preferencias.por_canal.get(coluna),
                                     arquivo=arq.nome, ref=('coluna', coluna)))
            blocos_brutos.append(_BlocoPlano(fonte, arq.nome, idx, ix, analise=False))

        # Um bloco por análise: x′, y′ (e σ).
        for nome_analise in escolha.analises:
            canal = arq.canal_derivado(nome_analise)
            if canal.vinculado and arq.canal_derivado_desatualizado(nome_analise):
                avisos.append(f"'{canal.rotulo}' ({arq.nome}) estava desatualizada (⚠) quando foi fundida.")
            if canal.x_editado:
                avisos.append(f"O x′ de '{canal.rotulo}' ({arq.nome}) foi reescrito na calculadora: "
                              f"pode não corresponder mais a '{rotulo_x}'.")
            b = len(blocos_brutos)
            serie = canal.serie
            ix = item_x(b, lambda s=serie: np.array(s.x, dtype=float))
            iy = novo_item(bloco=b, rotulo=canal.rotulo, fonte=fonte, numerar=numerar, origem=ORIGEM_ANALISE,
                           formula=f'{arq.nome}: {canal.formula}' if canal.formula else None,
                           ler=lambda s=serie: np.array(s.y, dtype=float),
                           prefs=arq.preferencias.por_canal.get(nome_analise),
                           arquivo=arq.nome, ref=('analise', nome_analise),
                           erros_visiveis=set(canal.erros_visiveis))
            idx = [ix, iy]
            for tipo in erros_da_serie(serie):
                idx.append(novo_item(bloco=b, rotulo=f'{PREFIXO_ERRO[tipo]} {canal.rotulo}', fonte=fonte, numerar=numerar,
                                     origem=ORIGEM_SIGMA, status=StatusCanal.OCULTO, papel='sigma', sigma_de=iy,
                                     arquivo=arq.nome, erro=tipo,
                                     ler=lambda s=serie, t=tipo: np.array(getattr(s, t), dtype=float)))
            blocos_brutos.append(_BlocoPlano(canal.rotulo, arq.nome, idx, ix, analise=True))

    _resolver_rotulos(itens)
    return PlanoFusao(itens=itens, blocos=blocos_brutos, avisos=avisos, rotulos_x=rotulos_x,
                      arquivos=list(dict.fromkeys(e.arquivo.nome for e in escolhas)))


def fundir(nome: str, escolhas: list, rotulo_eixo: str | None = None,
           sincronia: Sincronia | None = None) -> Arquivo:
    """
    Arquivo novo 'nome' com o que foi escolhido em cada arquivo. Precisa de
    itens de pelo menos 2 arquivos. 'rotulo_eixo' é o nome do X comum (sem
    ele, o rótulo do X do primeiro arquivo). ValueError com mensagem para o
    usuário se alguma escolha não fecha.

    Sem 'sincronia' (concatenar): cada arquivo leva o seu X sem mudar
    nenhum valor (uma tabela por arquivo). Com 'sincronia': as colunas de
    todos os arquivos vão para UMA tabela, no X da grade comum (deslocadas
    para começar junto com o base e reamostradas). As análises importadas
    vão sempre como estão.
    """
    nome = (nome or '').strip()
    if not nome:
        raise ValueError('Dê um nome para o arquivo fundido.')
    if len({id(e.arquivo) for e in escolhas if not e.vazia}) < 2:
        raise ValueError('Escolha dados de pelo menos 2 arquivos para fundir.')
    plano = planejar_fusao(escolhas)
    itens, blocos_brutos, avisos, rotulos_x = plano.itens, plano.blocos, plano.avisos, plano.rotulos_x

    # Nomes internos únicos em D, a partir dos rótulos finais.
    usados, nomes = {EIXO_COMUM}, []
    for item in itens:
        base = sanitizar_rotulo_para_nome_coluna(item.rotulo) or 'coluna'
        nome_interno, n = base, 1
        while nome_interno in usados:
            n += 1
            nome_interno = f'{base}_{n}'
        usados.add(nome_interno)
        nomes.append(nome_interno)

    blocos = []
    if sincronia is not None:
        blocos.append(_bloco_sincronizado(plano, sincronia, nomes, avisos))
    for b in blocos_brutos:
        if sincronia is not None and not b.analise:
            continue              # já está na tabela sincronizada
        df = pd.DataFrame({nomes[i]: itens[i].ler() for i in b.idx})
        blocos.append(Bloco.de_tabela(b.nome, df, origem=b.origem, eixo_x=nomes[b.ix], analise=b.analise))

    fundido = Arquivo(
        nome=nome, blocos=blocos, avisos=avisos,
        info={'fundido_de': plano.arquivos, 'encoding': 'fundido',
              'n_linhas': sum(len(b) for b in blocos), 'n_colunas': sum(len(b.colunas) for b in blocos)},
        eixo_comum=(rotulo_eixo or '').strip() or rotulos_x[0],
    )
    for item, nome_interno in zip(itens, nomes):
        canal = fundido.canais.get(nome_interno)
        if canal is None:
            continue              # X de um arquivo que foi sincronizado (substituído pela grade)
        canal.arquivo_origem = item.arquivo
        canal.rotulo = item.rotulo
        canal.origem = item.origem
        canal.status = item.status
        canal.formula = item.formula
        if item.sigma_de is not None:
            dono = fundido.canais[nomes[item.sigma_de]]
            if item.erro == ERRO_PADRAO:
                dono.coluna_erro_padrao = nome_interno
            else:
                dono.coluna_sigma = nome_interno
        if item.erros_visiveis:
            canal.erros_visiveis = set(item.erros_visiveis)
        if item.prefs is not None:
            fundido.preferencias.por_canal[nome_interno] = copy.deepcopy(item.prefs)
    # O X comum: um canal sem coluna (cada curva usa o X da tabela dela),
    # já na caixa X: — clicar nas curvas da lista põe direto no Y.
    fundido.registrar_canal(EIXO_COMUM, rotulo=fundido.eixo_comum, origem=ORIGEM_EIXO_COMUM)
    fundido.mover_para_eixo_x(EIXO_COMUM)
    fundido.invalidar_grafico()
    return fundido


def _bloco_sincronizado(plano: PlanoFusao, sincronia: Sincronia, nomes: list, avisos: list) -> Bloco:
    """
    A tabela única do X sincronizado: a grade (no lugar do X do base) e as
    colunas de todos os arquivos, deslocadas para começar junto com o base
    e reamostradas na grade.
    """
    grade = plano.grade(sincronia)
    inicio_base = sinc.resumo_x(plano.x_do_arquivo(sincronia.base)).inicio
    base = next(b for b in plano.blocos if b.origem == sincronia.base and not b.analise)
    colunas = {nomes[base.ix]: grade}
    for b in plano.blocos:
        if b.analise:
            continue
        x = plano.itens[b.ix].ler()
        x = x + (inicio_base - sinc.resumo_x(x).inicio)
        extrapolados = 0
        for i in b.idx:
            if i == b.ix:
                continue
            try:
                colunas[nomes[i]], _, extrapolados = sinc.reamostrar(x, plano.itens[i].ler(), grade)
            except ValueError as erro:
                raise ValueError(f"'{plano.itens[i].rotulo}' ({b.origem}): {erro.args[0]}") from None
        if extrapolados:
            avisos.append(f"{extrapolados} ponto(s) de '{b.origem}' foram extrapolados (fora do trecho dele, "
                          f"pela tendência linear dos últimos {sinc.N_TENDENCIA} pontos).")
    if any(b.analise for b in plano.blocos):
        avisos.append('As análises importadas vão como estão: não são deslocadas nem reamostradas.')
    return Bloco.de_tabela(f'sincronizado (base: {sincronia.base})', pd.DataFrame(colunas),
                           origem=sincronia.base, eixo_x=nomes[base.ix])


def _resolver_rotulos(itens: list) -> None:
    """
    Rótulo que aparece em mais de um arquivo de origem ganha o nome do
    arquivo: 'P1 (ensaio1)'. Se algum desses arquivos foi criado pelo Add
    to file (o nome dele já é '<análise> (<ensaio>)' e daria 'Média móvel
    (Média móvel (ensaioA))'), o grupo todo é numerado na ordem da fusão,
    como no explorador de arquivos: 'Média móvel (1)', 'Média móvel (2)'.
    Se ainda repetir (ex.: duas análises com o mesmo nome no mesmo
    arquivo), numera: 'P1 (ensaio1) (2)'.
    Os X (escondidos, um por bloco) também ganham a origem se repetirem.
    """
    fontes_por_rotulo = {}
    numerar_rotulo = {}
    for item in itens:
        if item.papel != 'sigma':
            fontes = fontes_por_rotulo.setdefault(item.rotulo, [])
            if item.fonte not in fontes:
                fontes.append(item.fonte)
            numerar_rotulo[item.rotulo] = numerar_rotulo.get(item.rotulo, False) or item.numerar
    for item in itens:
        fontes = fontes_por_rotulo.get(item.rotulo, [])
        if item.papel != 'sigma' and len(fontes) > 1:
            sufixo = str(fontes.index(item.fonte) + 1) if numerar_rotulo[item.rotulo] else item.fonte
            item.rotulo = f'{item.rotulo} ({sufixo})'
    vistos = {}
    for item in itens:
        if item.papel == 'x':
            continue          # um X por bloco: o mesmo rótulo repete de propósito
        base = item.rotulo
        vistos[base] = vistos.get(base, 0) + 1
        if vistos[base] > 1:
            item.rotulo = f'{base} ({vistos[base]})'
    for item in itens:
        if item.papel == 'sigma':
            item.rotulo = f'{PREFIXO_ERRO[item.erro]} {itens[item.sigma_de].rotulo}'
