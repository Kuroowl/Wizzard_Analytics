"""
Add to file: uma análise da Nova Amostragem vira um arquivo próprio do
projeto, com o X, o resultado e os erros (σ, erro padrão) que ela tiver.

É uma CÓPIA, como o arquivo fundido e o gráfico salvo: mexer no arquivo de
origem depois (cortar, Recalcular, excluir) não muda este, e vice-versa.
"""
import copy

import pandas as pd

from src.core.arquivo import ORIGEM_ANALISE, ORIGEM_SIGMA, Arquivo, PreferenciasCanal, StatusCanal
from src.core.bloco import Bloco
from src.core.derivados import ERRO_PADRAO, ERRO_SIGMA, erros_da_serie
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
    return novo
