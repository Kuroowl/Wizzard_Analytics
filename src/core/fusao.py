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

@dataclass
class _Item:
    """Uma coluna que vai existir em D, antes dos nomes finais."""
    bloco: int            # índice do bloco em D
    rotulo: str
    fonte: str            # nome curto do arquivo de origem
    origem: str           # origem do Canal em D
    status: StatusCanal = StatusCanal.VISIVEL
    formula: str | None = None
    prefs: object = None  # PreferenciasCanal de origem (copiada)
    papel: str = 'y'      # 'x' | 'y' | 'sigma'
    ler: object = None    # função sem argumentos que devolve os valores (cópia)
    sigma_de: int | None = None   # (σ) índice do item y a que pertence
    arquivo: str = ''     # nome do arquivo de origem
    ref: tuple = ()       # ('coluna' | 'analise', nome interno na origem) — só nos y


@dataclass
class PlanoFusao:
    """
    O arquivo fundido antes de existir: os itens com os rótulos finais, os
    blocos e os avisos — sem copiar nenhum dado (a prévia da tela do merge
    refaz isto a cada clique). 'fundir' executa o plano.
    """
    itens: list
    blocos: list          # (nome do bloco, arquivo de origem, índices dos itens, índice do X)
    avisos: list
    rotulos_x: list
    arquivos: list        # nomes dos arquivos de origem, na ordem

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
        eixo_x = _x_da_escolha(escolha)
        colunas = _colunas_da_escolha(escolha, eixo_x)
        rotulo_x = arq.rotulo(eixo_x)
        rotulos_x.append(rotulo_x)

        def item_x(bloco, ler):
            return novo_item(bloco=bloco, rotulo=rotulo_x, fonte=fonte, origem=ORIGEM_EIXO,
                             status=StatusCanal.OCULTO, papel='x', ler=ler, arquivo=arq.nome,
                             prefs=arq.preferencias.por_canal.get(eixo_x))

        # Bloco da tabela: o X + as colunas escolhidas, com as linhas de agora.
        if colunas:
            tabela = arq.tabela_da_coluna(eixo_x)
            b = len(blocos_brutos)
            ix = item_x(b, lambda t=tabela, c=eixo_x: t[c].to_numpy(copy=True))
            idx = [ix]
            for coluna in colunas:
                canal = arq.canais[coluna]
                formula = f'{arq.nome}: {canal.formula}' if canal.formula else None
                idx.append(novo_item(bloco=b, rotulo=canal.rotulo, fonte=fonte, origem=canal.origem
                                     if canal.origem != 'indice' else 'original',
                                     formula=formula, ler=lambda t=tabela, c=coluna: t[c].to_numpy(copy=True),
                                     prefs=arq.preferencias.por_canal.get(coluna),
                                     arquivo=arq.nome, ref=('coluna', coluna)))
            blocos_brutos.append((fonte, arq.nome, idx, ix))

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
            iy = novo_item(bloco=b, rotulo=canal.rotulo, fonte=fonte, origem=ORIGEM_ANALISE,
                           formula=f'{arq.nome}: {canal.formula}' if canal.formula else None,
                           ler=lambda s=serie: np.array(s.y, dtype=float),
                           prefs=arq.preferencias.por_canal.get(nome_analise),
                           arquivo=arq.nome, ref=('analise', nome_analise))
            idx = [ix, iy]
            if serie.sigma is not None:
                idx.append(novo_item(bloco=b, rotulo=f'σ {canal.rotulo}', fonte=fonte, origem=ORIGEM_SIGMA,
                                     status=StatusCanal.OCULTO, papel='sigma', sigma_de=iy, arquivo=arq.nome,
                                     ler=lambda s=serie: np.array(s.sigma, dtype=float)))
            blocos_brutos.append((canal.rotulo, arq.nome, idx, ix))

    _resolver_rotulos(itens)
    return PlanoFusao(itens=itens, blocos=blocos_brutos, avisos=avisos, rotulos_x=rotulos_x,
                      arquivos=list(dict.fromkeys(e.arquivo.nome for e in escolhas)))


def fundir(nome: str, escolhas: list, rotulo_eixo: str | None = None) -> Arquivo:
    """
    Arquivo novo 'nome' com o que foi escolhido em cada arquivo. Precisa de
    itens de pelo menos 2 arquivos. 'rotulo_eixo' é o nome do X comum (sem
    ele, o rótulo do X do primeiro arquivo). ValueError com mensagem para o
    usuário se alguma escolha não fecha.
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
    for nome_bloco, origem, idx, ix in blocos_brutos:
        df = pd.DataFrame({nomes[i]: itens[i].ler() for i in idx})
        analise = any(itens[i].origem == ORIGEM_ANALISE for i in idx)
        blocos.append(Bloco.de_tabela(nome_bloco, df, origem=origem, eixo_x=nomes[ix], analise=analise))

    fundido = Arquivo(
        nome=nome, blocos=blocos, avisos=avisos,
        info={'fundido_de': plano.arquivos, 'encoding': 'fundido',
              'n_linhas': sum(len(b) for b in blocos), 'n_colunas': len(itens)},
        eixo_comum=(rotulo_eixo or '').strip() or rotulos_x[0],
    )
    for item, nome_interno in zip(itens, nomes):
        canal = fundido.canais[nome_interno]
        canal.rotulo = item.rotulo
        canal.origem = item.origem
        canal.status = item.status
        canal.formula = item.formula
        if item.sigma_de is not None:
            fundido.canais[nomes[item.sigma_de]].coluna_sigma = nome_interno
        if item.prefs is not None:
            fundido.preferencias.por_canal[nome_interno] = copy.deepcopy(item.prefs)
    # O X comum: um canal sem coluna (cada curva usa o X da tabela dela),
    # já na caixa X: — clicar nas curvas da lista põe direto no Y.
    fundido.registrar_canal(EIXO_COMUM, rotulo=fundido.eixo_comum, origem=ORIGEM_EIXO_COMUM)
    fundido.mover_para_eixo_x(EIXO_COMUM)
    fundido.invalidar_grafico()
    return fundido


def _resolver_rotulos(itens: list) -> None:
    """
    Rótulo que aparece em mais de um arquivo de origem ganha o nome do
    arquivo: 'P1 (ensaio1)'. Se ainda repetir (ex.: duas análises com o
    mesmo nome no mesmo arquivo), numera: 'P1 (ensaio1) (2)'.
    Os X (escondidos, um por bloco) também ganham a origem se repetirem.
    """
    fontes_por_rotulo = {}
    for item in itens:
        if item.papel != 'sigma':
            fontes_por_rotulo.setdefault(item.rotulo, set()).add(item.fonte)
    for item in itens:
        if item.papel != 'sigma' and len(fontes_por_rotulo[item.rotulo]) > 1:
            item.rotulo = f'{item.rotulo} ({item.fonte})'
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
            item.rotulo = f'σ {itens[item.sigma_de].rotulo}'
