"""
Tela de projetos (página '/'): a lista dos projetos de quem está usando, com
busca, criar, renomear, e a Lixeira. Abrir um projeto leva a /projeto/<id>,
que é o editor (src/gui/layout.py).

Ver src/callbacks/projetos.py e src/core/projeto.py.
"""
from datetime import datetime, timezone

from dash import dcc, html

from src.core.projeto import DIAS_NA_LIXEIRA, TAMANHO_MAXIMO_NOME
from src.gui.components import icone

TODOS = 'todos'
LIXEIRA = 'lixeira'

CAMINHO_PROJETO = '/projeto/'


def ha_quanto_tempo(quando: datetime, agora: datetime | None = None) -> str:
    """'agora mesmo', 'há 5 minutos', 'ontem', 'há 3 meses'..."""
    agora = agora or datetime.now(timezone.utc)
    minutos = max(0, int((agora - quando).total_seconds() // 60))
    if minutos < 1:
        return 'agora mesmo'
    if minutos < 60:
        return _ha(minutos, 'minuto')
    if minutos < 24 * 60:
        return _ha(minutos // 60, 'hora')
    dias = minutos // (24 * 60)
    if dias == 1:
        return 'ontem'
    if dias < 30:
        return _ha(dias, 'dia')
    if dias < 365:
        return _ha(dias // 30, 'mês', 'meses')
    return _ha(dias // 365, 'ano')


def _ha(n, singular, plural=None):
    return f"há {n} {singular if n == 1 else plural or singular + 's'}"


def montar_pagina_projetos(repositorio, dono):
    sem_projetos = not repositorio.listar_projetos(dono)
    return html.Div(className='pagina-projetos', children=[
        dcc.Location(id='projetos-endereco', refresh=True),
        dcc.Store(id='projetos-visao-store', data=TODOS),
        dcc.Store(id='projetos-edicao-store', data=None),     # id do projeto sendo renomeado
        dcc.Store(id='projetos-versao-store', data=0),        # pede para redesenhar a lista

        html.Div(className='menubar', children=[html.Span('Wizard Analytics', className='projetos-marca')]),

        html.Div(className='projetos-corpo', children=[
            html.Div(id='projetos-lateral', className='projetos-lateral',
                     children=renderizar_lateral(repositorio, dono, TODOS)),
            html.Div(className='projetos-principal', children=[
                html.Div(className='projetos-topo', children=[
                    html.H1('Todos os projetos', id='projetos-titulo-pagina'),
                    html.Button('Novo projeto', id='projetos-novo', className='projetos-btn principal', n_clicks=0),
                ]),
                # Sem pop-up: o campo do nome aparece aqui. No primeiro uso já vem aberto.
                html.Div(id='projetos-form', className='projetos-form' + (' aberto' if sem_projetos else ''), children=[
                    dcc.Input(id='projetos-novo-titulo', type='text', placeholder='Nome do projeto',
                              maxLength=TAMANHO_MAXIMO_NOME, autoComplete='off', className='projetos-campo'),
                    html.Button('Criar', id='projetos-criar', className='projetos-btn principal', n_clicks=0),
                ]),
                dcc.Input(id='projetos-busca', type='search', placeholder='Buscar nos projetos…', debounce=0.2,
                          autoComplete='off', value='', className='projetos-campo projetos-busca'),
                html.Div(id='projetos-mensagem', className='projetos-mensagem', role='status'),
                html.Div(id='projetos-lista', className='projetos-lista',
                         children=renderizar_lista(repositorio, dono, TODOS)),
            ]),
        ]),
    ])


def renderizar_lateral(repositorio, dono, visao):
    itens = ((TODOS, 'Todos os projetos', len(repositorio.listar_projetos(dono))),
             (LIXEIRA, '🗑 Lixeira', len(repositorio.listar_excluidos(dono))))
    return [
        html.Button([html.Span(rotulo), html.Span(n, className='projetos-contador')],
                    id={'type': 'projetos-visao', 'visao': chave}, n_clicks=0,
                    className='projetos-lateral-btn' + (' ativo' if chave == visao else ''))
        for chave, rotulo, n in itens]


def renderizar_lista(repositorio, dono, visao, busca='', em_edicao=None):
    busca = (busca or '').strip()
    if visao == LIXEIRA:
        projetos = repositorio.listar_excluidos(dono, busca)
        vazio = f'A Lixeira está vazia. Projetos excluídos ficam aqui por {DIAS_NA_LIXEIRA} dias.'
        cabecalho, linha = ('Título', 'Arquivos', 'Apagado de vez em', ''), _linha_excluido
    else:
        projetos = repositorio.listar_projetos(dono, busca)
        vazio = 'Nenhum projeto ainda. Clique em Novo projeto para criar o primeiro.'
        cabecalho, linha = ('Título', 'Arquivos', 'Última modificação', ''), _linha
    if not projetos:
        return html.Div(f"Nenhum projeto com '{busca}' no título." if busca else vazio, className='projetos-vazio')
    return html.Table([
        html.Thead(html.Tr([html.Th(c) for c in cabecalho])),
        html.Tbody([linha(p, p.id == em_edicao) for p in projetos]),
    ])


def _acao(texto, acao, projeto, dica, classe='projetos-acao'):
    return html.Button(texto, id={'type': 'projetos-acao', 'acao': acao, 'id': projeto.id}, title=dica,
                       className=classe, n_clicks=0, **{'aria-label': dica})


def _data(quando, texto):
    return html.Td(texto, title=quando.astimezone().strftime('%d/%m/%Y %H:%M'), className='projetos-data')


def _linha(projeto, editando):
    if editando:
        titulo = dcc.Input(id={'type': 'projetos-titulo', 'id': projeto.id}, type='text', value=projeto.titulo,
                           autoFocus=True, debounce=False, maxLength=TAMANHO_MAXIMO_NOME, className='projetos-campo')
    else:
        # <a> comum (não dcc.Link): abrir é carregar outra página, e assim
        # funciona também abrir em outra aba do navegador.
        titulo = html.A([icone('file.svg', tamanho=16), html.Span(projeto.titulo)], href=CAMINHO_PROJETO + projeto.id,
                        className='projetos-link')
    return html.Tr(className='editando' if editando else '', children=[
        html.Td(titulo, className='projetos-titulo'),
        html.Td(projeto.n_arquivos, className='projetos-n'),
        _data(projeto.modificado_em, ha_quanto_tempo(projeto.modificado_em)),
        html.Td(className='projetos-acoes', children=[
            html.A('⬇', href=f'/baixar/projeto/{projeto.id}', className='projetos-acao projetos-baixar',
                   title=f"Baixar '{projeto.titulo}' inteiro (.zip, com a árvore de arquivos)",
                   **{'aria-label': f"Baixar '{projeto.titulo}' inteiro"}),
            _acao('✏️', 'renomear', projeto, f"Renomear '{projeto.titulo}'"),
            _acao('🗑', 'excluir', projeto, f"Mandar '{projeto.titulo}' para a Lixeira"),
        ]),
    ])


def _linha_excluido(projeto, _editando):
    n = projeto.dias_restantes
    return html.Tr([
        html.Td(projeto.titulo, className='projetos-titulo'),
        html.Td(projeto.n_arquivos, className='projetos-n'),
        html.Td('menos de 1 dia' if n <= 1 else f'{n} dias', className='projetos-data'),
        html.Td(_acao('Restaurar', 'restaurar', projeto, f"Devolver '{projeto.titulo}' à lista", 'projetos-btn'),
                className='projetos-acoes'),
    ])
