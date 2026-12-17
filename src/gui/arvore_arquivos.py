"""
Árvore de arquivos do projeto: a barra estreita na borda esquerda, com um
botão que abre e fecha o painel dos arquivos, e a Lixeira no pé dele.

Aqui é onde o arquivo MORA; a aba é só a visualização. Ver
src/callbacks/arvore_arquivos.py e src/core/projeto.py.
"""
from dash import dcc, html

from src.core.projeto import DIAS_NA_LIXEIRA, TIPO_DADOS, TIPO_GRAFICO
from src.gui.components import icone

GRUPOS = ((TIPO_DADOS, 'Dados', '📄'), (TIPO_GRAFICO, 'Gráficos', '📈'))


def montar_barra_arquivos(estado):
    """Barra + painel (fechado até o navegador dizer o contrário: 'arvore-aberta-store')."""
    return [
        html.Div(className='barra-lateral', children=[
            html.Button(icone('file.svg', tamanho=20), id='arvore-alternar', className='barra-lateral-btn',
                        title='Arquivos do projeto', n_clicks=0),
        ]),
        html.Div(id='arvore-painel', className='arvore-painel', children=renderizar_arvore(estado)),
    ]


def renderizar_arvore(estado, em_edicao=None, lixeira_aberta=False):
    if estado.projeto is None:
        return []
    arquivos = estado.projeto.arquivos()
    grupos = []
    for tipo, titulo, simbolo in GRUPOS:
        do_grupo = [a for a in arquivos if a.tipo == tipo]
        if do_grupo:
            grupos.append(html.Div(titulo, className='sidebar-secao-titulo'))
            grupos.extend(_linha(estado, info, simbolo, info.id == em_edicao) for info in do_grupo)
    if not grupos:
        grupos = [html.Div('Nenhum arquivo no projeto.', className='arvore-vazia')]
    return [
        html.Div('Arquivos do projeto', className='arvore-titulo'),
        html.Div(className='arvore-lista', children=grupos),
        _lixeira(estado.projeto.lixeira(), lixeira_aberta),
    ]


def _linha(estado, info, simbolo, editando):
    aba = estado.aba_do_id(info.id)
    classes = 'coluna-item arvore-item'
    if aba is not None:
        classes += ' aberto' + (' ativo' if aba == estado.aba_ativa else '')
    if editando:
        rotulo = dcc.Input(id={'type': 'arvore-nome', 'id': info.id}, type='text', value=info.nome, autoFocus=True,
                           debounce=False, className='canal-rotulo-input', maxLength=150)
    else:
        rotulo = html.Button(
            [html.Span(simbolo, className='arvore-simbolo'), info.nome],
            id={'type': 'arvore-abrir', 'id': info.id}, className='canal-rotulo canal-rotulo-btn', n_clicks=0,
            title=info.nome + ('' if info.nome_original in (None, info.nome) else f'\nEnviado como {info.nome_original}'))
    return html.Div(className=classes + (' editando' if editando else ''), children=[
        rotulo,
        html.Button('✏️', id={'type': 'arvore-renomear', 'id': info.id}, className='canal-editar-btn',
                    title=f"Renomear '{info.nome}'", n_clicks=0),
        html.Button('🗑', id={'type': 'arvore-excluir', 'id': info.id}, className='canal-lixeira-btn',
                    title=f"Mandar '{info.nome}' para a Lixeira", n_clicks=0),
    ])


def _dias(n):
    return 'último dia' if n <= 1 else f'{n} dias'


def _lixeira(itens, aberta):
    conteudo = []
    if aberta and itens:
        conteudo = [html.Div(className='lixeira-item', children=[
            html.Span(i.arquivo.nome, className='canal-rotulo', title=i.arquivo.nome),
            html.Span(_dias(i.dias_restantes), className='lixeira-dias', title='Tempo até ser apagado de vez'),
            html.Button('Restaurar', id={'type': 'lixeira-restaurar', 'id': i.arquivo.id},
                        className='lixeira-restaurar', title=f"Devolver '{i.arquivo.nome}' ao projeto", n_clicks=0),
        ]) for i in itens]
    elif aberta:
        conteudo = [html.Div('A Lixeira está vazia.', className='arvore-vazia')]
    return html.Div(className='lixeira' + (' aberta' if aberta else ''), children=[
        html.Button(f"🗑 Lixeira{f' ({len(itens)})' if itens else ''}", id={'type': 'lixeira-alternar', 'id': ''},
                    className='lixeira-btn', n_clicks=0,
                    title=f'Arquivos excluídos ficam aqui por {DIAS_NA_LIXEIRA} dias e depois são apagados de vez'),
        html.Div(className='lixeira-lista', children=conteudo),
    ])
