"""
Modo Exportar dados (botão da toolbar, liga/desliga): painel da direita
com os arquivos do projeto para marcar, a versão (modificado e/ou
original) e o formato. Ver src/callbacks/exportar.py e src/core/exportar.py.

O projeto inteiro (.zip) é baixado na tela de projetos (src/gui/projetos.py).
"""
from dash import dcc, html

from src.core.exportar import CSV, CSV_EXCEL, MODIFICADO, ORIGINAL, TXT
from src.core.projeto import TIPO_IMAGEM
from src.gui.arvore_arquivos import _simbolo


def renderizar_painel_exportar():
    """Esqueleto fixo do painel (montado uma vez, no layout). A lista vem ao ligar o modo."""
    return [
        html.Div('Exportar dados', className='fundir-painel-titulo'),
        html.Div(className='calculadora-grupo', children=[
            html.Div(className='exportar-cabecalho', children=[
                html.Div('Arquivos do projeto', className='calculadora-grupo-titulo'),
                html.Div([html.Button('Todos', id='exportar-todos', className='fundir-botao-sec', n_clicks=0),
                          html.Button('Nenhum', id='exportar-nenhum', className='fundir-botao-sec', n_clicks=0)],
                         className='exportar-atalhos'),
            ]),
            dcc.Checklist(id='exportar-selecao', options=[], value=[], className='exportar-lista'),
        ]),
        html.Div(className='calculadora-grupo', children=[
            html.Div('Versão dos dados', className='calculadora-grupo-titulo'),
            dcc.Checklist(id='exportar-versoes', value=[MODIFICADO], className='salvar-opcoes', options=[
                {'label': 'Modificado (como está no app: cortes, contas, nomes)', 'value': MODIFICADO},
                {'label': 'Original (o arquivo como foi enviado)', 'value': ORIGINAL},
            ]),
        ]),
        html.Div(className='calculadora-grupo', children=[
            html.Div('Formato dos dados modificados', className='calculadora-grupo-titulo'),
            dcc.RadioItems(id='exportar-formato', value=CSV, className='salvar-opcoes', options=[
                {'label': 'CSV (vírgula, ponto decimal)', 'value': CSV},
                {'label': 'CSV para Excel em português (ponto e vírgula, vírgula decimal)', 'value': CSV_EXCEL},
                {'label': 'TXT tabulado', 'value': TXT},
            ]),
            html.Div('Imagens saem como estão (PNG/JPG). O original sai no formato em que foi enviado.',
                     className='fundir-resumo-linha'),
        ]),
        html.Div(id='exportar-resumo', className='fundir-resumo-linha'),
        html.Button('Exportar', id='exportar-executar', className='salvar-gerar', n_clicks=0, disabled=True),
        dcc.Download(id='exportar-download'),
    ]


def opcoes_dos_arquivos(projeto) -> list:
    """Os arquivos do projeto na ordem e no recuo da árvore de arquivos."""
    arquivos = projeto.arquivos()
    ids = {a.id for a in arquivos}
    filhos = {}
    for info in arquivos:
        filhos.setdefault(info.pai_id if info.pai_id in ids else None, []).append(info)
    opcoes = []

    def descer(pai, nivel):
        for info in filhos.get(pai, []):
            dica = 'imagem' if info.tipo == TIPO_IMAGEM else (
                f'enviado como {info.nome_original}' if info.nome_original else 'sem original (criado no app)')
            opcoes.append({'value': info.id, 'label': html.Span(
                [html.Span(_simbolo(info), className='arvore-simbolo'), info.nome],
                title=dica, className='exportar-item', style={'paddingLeft': f'{16 * nivel}px'})})
            descer(info.id, nivel + 1)
    descer(None, 0)
    return opcoes
