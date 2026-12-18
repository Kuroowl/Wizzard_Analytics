"""
Add to file: uma análise da Nova Amostragem vira um arquivo próprio do
projeto (filho do arquivo de origem na árvore de arquivos), com o X, o
resultado e os erros (σ, erro padrão) que ela tiver.

O arquivo fica VINCULADO à análise (Arquivo.vinculo):
    - mãe -> filha: um Recalcular na mãe atualiza os dados da filha
      (sincronizar); as colunas calculadas na filha são refeitas;
    - filha -> mãe: só o nome da análise;
    - na filha, as colunas da análise são protegidas (sem corte, sem
      sobrescrever), porque o próximo Recalcular as refaria. Desvincular
      (Arquivo.desvincular) libera tudo.
"""
import copy
import hashlib
import logging

import numpy as np

import pandas as pd

log = logging.getLogger(__name__)

from src.core.arquivo import ORIGEM_ANALISE, ORIGEM_SIGMA, Arquivo, PreferenciasCanal, StatusCanal
from src.core.operations.calculadora import avaliar_expressao_calculadora
from src.core.bloco import Bloco
from src.core.derivados import ERRO_PADRAO, ERRO_SIGMA, Serie, erros_da_serie
from src.core.fusao import PREFIXO_ERRO, nome_curto
from src.core.operations.amostragem import rotulo_operacao
from src.core.rotulos import sanitizar_rotulo_para_nome_coluna

TAMANHO_MAXIMO = 140          # sobra para o projeto numerar, se precisar


def nome_do_arquivo(arquivo: Arquivo, rotulo: str) -> str:
    """'Média móvel p' de 'ensaio1.csv' -> 'Média móvel p (ensaio1).txt'."""
    fim = f' ({nome_curto(arquivo.nome)})'[:60] + '.txt'
    return rotulo[:TAMANHO_MAXIMO - len(fim)].strip() + fim


def arquivo_da_analise(arquivo: Arquivo, nome_canal: str, nome: str | None = None) -> Arquivo:
    """
    Arquivo novo com a análise 'nome_canal' de "Análises do arquivo". Já
    nasce com o X e a curva escolhidos, e abre com o gráfico desenhado.
    """
    canal = arquivo.canal_derivado(nome_canal)
    serie = canal.serie
    rotulo_x = arquivo.rotulo(canal.eixo_x)
    erros = erros_da_serie(serie)
    colunas = [(rotulo_x, serie.x), (canal.rotulo, serie.y)]
    colunas += [(f'{PREFIXO_ERRO[tipo]} {canal.rotulo}', getattr(serie, tipo)) for tipo in erros]

    internos, dados = [], {}
    for rotulo, valores in colunas:
        base = sanitizar_rotulo_para_nome_coluna(rotulo) or 'coluna'
        interno, n = base, 1
        while interno in dados:
            n += 1
            interno = f'{base}_{n}'
        internos.append(interno)
        dados[interno] = valores
    nome = nome or nome_do_arquivo(arquivo, canal.rotulo)
    df = pd.DataFrame(dados)
    novo = Arquivo(nome=nome, blocos=[Bloco.de_tabela(nome, df)],
                   info={'encoding': 'amostragem', 'n_linhas': len(df), 'n_colunas': len(df.columns),
                         'analise_de': arquivo.nome})
    for interno, (rotulo, _) in zip(internos, colunas):
        novo.canais[interno].rotulo = rotulo
    x, y = internos[:2]
    curva = novo.canais[y]
    curva.origem = ORIGEM_ANALISE
    no = arquivo.arvore.no(canal.no_origem) if canal.no_origem in arquivo.arvore else None
    curva.formula = f"{arquivo.nome}: {rotulo_operacao(no.operacao) if no else canal.formula or ''}"
    curva.erros_visiveis = set(canal.erros_visiveis)
    for tipo, interno in zip(erros, internos[2:]):
        # Mostrados pelos ícones σ/EP da curva, como num arquivo fundido.
        novo.canais[interno].origem = ORIGEM_SIGMA
        novo.canais[interno].status = StatusCanal.OCULTO
        if tipo == ERRO_SIGMA:
            curva.coluna_sigma = interno
        elif tipo == ERRO_PADRAO:
            curva.coluna_erro_padrao = interno
    prefs = arquivo.preferencias.por_canal.get(nome_canal)
    # Sem estilo escolhido: linha com pontos, como em "Análises do arquivo".
    novo.preferencias.por_canal[y] = copy.deepcopy(prefs) if prefs is not None else PreferenciasCanal(
        espessura=1.5, marcador='circle', tamanho_marcador=5)
    novo.mover_para_eixo_x(x)
    novo.mover_para_eixo_y(y)
    novo.reabrir_grafico = True
    novo.vinculo = {'colunas': internos, 'y': y, 'mae': arquivo.nome, 'codigo': codigo_da_serie(serie),
                    'rotulo': canal.rotulo}
    return novo


def codigo_da_serie(serie: Serie) -> str:
    """Muda se qualquer valor da série mudar."""
    h = hashlib.sha1()
    for campo in ('x', 'y', 'sigma', 'erro_padrao'):
        valores = getattr(serie, campo)
        h.update(campo.encode())
        if valores is not None:
            h.update(np.ascontiguousarray(valores, dtype=float).tobytes())
    return h.hexdigest()


def sincronizar(mae: Arquivo, filha: Arquivo, nome_canal: str, codigo: str | None = None) -> tuple:
    """
    Acerta a filha com a análise 'nome_canal' da mãe, e a mãe com o nome
    dado na filha. Devolve (mudou_a_mae, mudou_a_filha). 'codigo': o da
    série atual, se já calculado.
    """
    vinculo = filha.vinculo
    canal = mae.canal_derivado(nome_canal)
    y = vinculo['y']
    mudou_mae = mudou_filha = False

    # Nome: quem mudou desde a última vez ganha. Os dois mudaram: a filha
    # (é onde a pessoa está mexendo agora).
    rotulo_filha, conhecido = filha.rotulo(y), vinculo['rotulo']
    if rotulo_filha != conhecido:
        mae.renomear_canal_derivado(nome_canal, rotulo_filha)
        _renomear_na_filha(filha, rotulo_filha, conhecido)      # σ e EP acompanham
        mudou_mae = True
    elif canal.rotulo != conhecido:
        _renomear_na_filha(filha, canal.rotulo, conhecido)
        mudou_filha = True
    if vinculo['rotulo'] != canal.rotulo:
        vinculo['rotulo'] = canal.rotulo
        mudou_filha = True
    if vinculo['mae'] != mae.nome:
        vinculo['mae'] = mae.nome
        mudou_filha = True

    codigo = codigo or codigo_da_serie(canal.serie)
    if codigo != vinculo['codigo']:
        _trocar_dados(filha, canal.serie)
        vinculo['codigo'] = codigo
        mudou_filha = True
    return mudou_mae, mudou_filha


def _renomear_na_filha(filha, novo, antigo):
    for nome in filha.vinculo['colunas'][1:]:
        rotulo = filha.rotulo(nome)
        if rotulo == antigo or rotulo.endswith(' ' + antigo):
            filha.renomear_canal(nome, rotulo[:len(rotulo) - len(antigo)] + novo)


def _trocar_dados(filha: Arquivo, serie: Serie) -> None:
    """
    Põe a série nova nas colunas da análise e refaz as colunas calculadas
    da filha (as contas feitas nela), na ordem em que foram criadas. Uma
    conta que não dá mais (ex.: usava uma coluna que mudou de tamanho) sai,
    com aviso no ⚠ do rodapé.
    """
    colunas = filha.vinculo['colunas']
    bloco = filha.bloco_da_coluna(colunas[0])
    curva = filha.canais[colunas[1]]
    papeis = {colunas[0]: 'x', colunas[1]: 'y', curva.coluna_sigma: ERRO_SIGMA, curva.coluna_erro_padrao: ERRO_PADRAO}
    dados = {}
    for nome in bloco.colunas:
        if nome in colunas and papeis.get(nome):
            valores = getattr(serie, papeis[nome])
            dados[nome] = valores if valores is not None else np.full(len(serie.x), np.nan)
    df = pd.DataFrame(dados)
    perdidas = []
    for nome in bloco.colunas:
        if nome in dados:
            continue
        canal = filha.canais.get(nome)
        bloco.df_editado = df                     # a conta enxerga os dados novos
        try:
            if canal is None or canal.origem != 'calculado' or not canal.formula:
                raise ValueError('não é uma conta')
            df[nome] = np.asarray(avaliar_expressao_calculadora(canal.formula, filha, None), dtype=float)
        except Exception as erro:                 # noqa: BLE001 — qualquer falha: a coluna sai
            log.info('Coluna %s não foi refeita: %s', nome, erro)
            perdidas.append(filha.rotulo(nome))
            if canal is not None:
                canal.excluir()
                if filha.eixo_x_manual == nome:
                    filha.eixo_x_manual = None
                if nome in filha.eixos_y_manual:
                    filha.eixos_y_manual.remove(nome)
    bloco.df_original = df.copy()
    bloco.df_editado = df
    filha._dados_alterados(list(df.columns))
    filha.preview_amostragem = None
    filha.invalidar_grafico()
    if perdidas:
        filha.avisos.append(f"A análise de origem mudou e estas contas não puderam ser refeitas: "
                            f"{', '.join(perdidas)}.")
