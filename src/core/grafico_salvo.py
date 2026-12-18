"""
Salvar gráfico: uma cópia do arquivo como está desenhado agora — dados
(todos os pontos, não a amostra da tela), eixos, curvas e análises no Y,
estilos e títulos. Vira um arquivo do projeto do tipo gráfico, debaixo do
arquivo de onde veio.

É uma CÓPIA: mexer no arquivo de origem depois não muda o gráfico, e o
gráfico pode ter a aparência editada no painel de sempre.
"""
import copy
from dataclasses import fields

from src.core.arquivo import Arquivo
from src.core.derivados import ArvoreDerivados
from src.core.fusao import nome_curto

# Estado de tela e o que não vai para a cópia (o histórico da Nova
# Amostragem fica no arquivo de origem).
FORA = {'figura', 'preview_amostragem', 'arvore', 'vinculo', 'reabrir_grafico'}


def nome_do_grafico(arquivo: Arquivo) -> str:
    return f'Gráfico {nome_curto(arquivo.nome)}'[:140]


def copia_do_grafico(arquivo: Arquivo, nome: str) -> Arquivo:
    if not arquivo.grafico_gerado:
        raise ValueError('Gere o gráfico antes de salvá-lo.')
    copia = Arquivo(**{f.name: copy.deepcopy(getattr(arquivo, f.name)) for f in fields(Arquivo)
                       if f.name not in FORA},
                    arvore=ArvoreDerivados(), reabrir_grafico=True)
    copia.nome = nome
    copia.info = {**copia.info, 'grafico_de': arquivo.nome}
    # Só as análises que estão no gráfico.
    copia.canais_derivados = {n: c for n, c in copia.canais_derivados.items() if n in copia.eixos_y_derivados}
    return copia
