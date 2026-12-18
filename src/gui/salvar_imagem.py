"""
Modo Salvar gráfico (botão da toolbar, liga/desliga): painel da direita com
nome, formato e tamanho da imagem; "Gerar imagem" mostra a prévia por cima da tela,
onde "Gravar no projeto" a guarda debaixo do arquivo, na árvore de arquivos.

E o visualizador: clicar numa imagem da árvore a mostra por cima da tela
(não é um arquivo de dados, então não abre numa aba).

Ver src/callbacks/salvar_imagem.py.
"""
from dash import dcc, html

from src.core.imagem import JPEG, PNG

MODO_PIXELS = 'pixels'
MODO_IMPRESSAO = 'impressao'

# Tamanho de impressão padrão: meia página A4 de largura útil.
LARGURA_CM, ALTURA_CM, DPI = 16, 10, 300
MAXIMO_PIXELS = 10000           # por lado


def _campo(rotulo, id_, valor, minimo, maximo, passo=1, unidade=''):
    return html.Div(className='salvar-campo', children=[
        html.Label(rotulo, htmlFor=id_, className='fundir-campo-rotulo'),
        html.Div(className='salvar-campo-linha', children=[
            dcc.Input(id=id_, type='number', value=valor, min=minimo, max=maximo, step=passo, className='fundir-campo'),
            html.Span(unidade, className='salvar-unidade'),
        ]),
    ])


def renderizar_painel_salvar():
    """Esqueleto fixo do painel (montado uma vez, no layout)."""
    return [
        html.Div('Salvar gráfico', className='fundir-painel-titulo'),
        html.Div(className='calculadora-grupo', children=[
            html.Div('Imagem', className='calculadora-grupo-titulo'),
            html.Label('Nome', className='fundir-campo-rotulo', htmlFor='salvar-nome'),
            dcc.Input(id='salvar-nome', type='text', value='', maxLength=140, className='fundir-campo',
                      autoComplete='off'),
            html.Label('Formato', className='fundir-campo-rotulo'),
            dcc.RadioItems(id='salvar-formato', value=PNG, inline=True, className='salvar-opcoes',
                           options=[{'label': 'PNG', 'value': PNG}, {'label': 'JPG', 'value': JPEG}]),
        ]),
        html.Div(className='calculadora-grupo', children=[
            html.Div('Tamanho', className='calculadora-grupo-titulo'),
            dcc.RadioItems(id='salvar-modo-tamanho', value=MODO_IMPRESSAO, className='salvar-opcoes',
                           options=[{'label': 'Para imprimir (cm e DPI)', 'value': MODO_IMPRESSAO},
                                    {'label': 'Em pixels', 'value': MODO_PIXELS}]),
            html.Div(id='salvar-tamanho-impressao', className='salvar-grade', children=[
                _campo('Largura', 'salvar-largura-cm', LARGURA_CM, 2, 100, 0.1, 'cm'),
                _campo('Altura', 'salvar-altura-cm', ALTURA_CM, 2, 100, 0.1, 'cm'),
                _campo('Resolução', 'salvar-dpi', DPI, 72, 1200, 1, 'DPI'),
            ]),
            html.Div(id='salvar-tamanho-pixels', className='salvar-grade', style={'display': 'none'}, children=[
                _campo('Largura', 'salvar-largura-px', 1200, 100, MAXIMO_PIXELS, 1, 'px'),
                _campo('Altura', 'salvar-altura-px', 750, 100, MAXIMO_PIXELS, 1, 'px'),
            ]),
            html.Div(className='salvar-proporcoes', children=[
                html.Span('Proporção:', className='fundir-campo-rotulo'),
                *[html.Button(p, id={'type': 'salvar-proporcao', 'p': p}, className='fundir-botao-sec', n_clicks=0,
                              title=f'Altura = largura × {p.split(":")[1]}/{p.split(":")[0]}')
                  for p in ('16:10', '4:3', '1:1')],
            ]),
            # A moldura tem a proporção da imagem final: é ela que mostra que
            # a imagem NÃO tem o formato do gráfico na tela.
            html.Div(className='salvar-moldura-caixa', children=[html.Div(id='salvar-moldura', className='salvar-moldura')]),
            html.Div(id='salvar-resumo', className='fundir-resumo-linha'),
        ]),
        html.Button('Gerar imagem', id='salvar-gerar', className='salvar-gerar', n_clicks=0),
        html.Div('A imagem é uma foto do gráfico agora: não muda se os dados mudarem depois.',
                 className='fundir-resumo-linha'),
    ]


def montar_visualizador():
    """A camada por cima da tela onde uma imagem do projeto é mostrada (escondida até clicar numa)."""
    return html.Div(id='visualizador-imagem', className='visualizador-imagem', style={'display': 'none'}, children=[
        html.Div(className='visualizador-caixa', role='dialog', **{'aria-modal': 'true'}, children=[
            html.Div(id='visualizador-conteudo', className='visualizador-conteudo'),
            # Só na prévia do Salvar gráfico: a imagem ainda não está no projeto.
            html.Div(id='visualizador-rodape', className='visualizador-rodape', style={'display': 'none'}, children=[
                html.Span('Prévia: a imagem ainda não está no projeto.', className='visualizador-aviso'),
                html.Div(className='visualizador-acoes', children=[
                    html.Button('Descartar', id='visualizador-descartar', className='fundir-botao-sec', n_clicks=0),
                    html.Button('Gravar no projeto', id='visualizador-gravar', className='salvar-gerar', n_clicks=0),
                ]),
            ]),
            html.Button('✕', id='visualizador-fechar', className='visualizador-fechar', title='Fechar (Esc)',
                        n_clicks=0, **{'aria-label': 'Fechar'}),
        ]),
    ])


def renderizar_visualizador(nome, endereco, largura, altura, dpi, previa=False):
    """
    'previa': a imagem acabou de ser gerada e ainda não foi gravada
    ('endereco' é o próprio conteúdo, data:...): sem os links de abrir e
    baixar, e com o rodapé Descartar / Gravar no projeto.
    """
    medidas = f'{largura} × {altura} px'
    if dpi:
        medidas += f' · {dpi} DPI · {largura / dpi * 2.54:.1f} × {altura / dpi * 2.54:.1f} cm'
    acoes = [] if previa else [
        html.A('Abrir em nova guia', href=endereco, target='_blank', rel='noopener', className='fundir-botao-sec'),
        html.A('Baixar', href=endereco + '&baixar=1', className='fundir-botao-sec'),
    ]
    return [
        html.Div(className='visualizador-topo', children=[
            html.Div([html.Div(('Prévia — ' if previa else '') + nome, className='visualizador-nome'),
                      html.Div(medidas, className='visualizador-medidas')]),
            html.Div(className='visualizador-acoes', children=acoes),
        ]),
        html.Div(className='visualizador-imagem-area', children=[html.Img(src=endereco, alt=nome)]),
    ]
