"""
Tela de projetos (página '/'): a lista dos projetos de quem está usando, com
busca, criar, copiar, renomear, e a Lixeira. Abrir um projeto leva a /projeto/<id>,
que é o editor (src/gui/layout.py).

Ver src/callbacks/projetos.py e src/core/projeto.py.
"""
import getpass
from datetime import datetime, timezone

from dash import dcc, html

from src.core.projeto import DIAS_NA_LIXEIRA, DONO_LOCAL, TAMANHO_MAXIMO_NOME
from src.gui.components import LOGO_PNG, TAMANHO_LOGO, icone, icone_colorido

TODOS = 'todos'
LIXEIRA = 'lixeira'

CAMINHO_PROJETO = '/projeto/'

# Ícones de src/gui/assets/icones/system_icon/ (forma só; cor e hover vêm do CSS)
ICONE_PROJETO = 'system_icon/archive-line-icon.svg'
ICONE_COPIAR = 'system_icon/copied-icon.svg'
ICONE_BAIXAR = 'system_icon/download-icon.svg'
ICONE_RENOMEAR = 'system_icon/pencil-icon.svg'
ICONE_LIXEIRA = 'system_icon/trash-icon.svg'
ICONE_USUARIO = 'system_icon/user-icon.svg'
TAMANHO_ICONE_ACAO = 16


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

        html.Div(className='menubar', children=[html.Span([icone_colorido(LOGO_PNG, tamanho=TAMANHO_LOGO), html.Span('Wizard Analytics')],
                                                                     className='projetos-marca')]),

        html.Div(className='projetos-corpo', children=[
            html.Div(className='projetos-lateral', children=[
                # Só esta parte é redesenhada pelo callback (contadores, item ativo).
                html.Div(id='projetos-lateral', className='projetos-lateral-itens',
                         children=renderizar_lateral(repositorio, dono, TODOS)),
                renderizar_perfil(dono),
            ]),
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
    """'Todos os projetos' no topo; a Lixeira encostada embaixo (CSS), logo acima do perfil."""
    itens = ((TODOS, [html.Span('Todos os projetos')], len(repositorio.listar_projetos(dono)), ''),
             (LIXEIRA, [icone(ICONE_LIXEIRA, tamanho=14), html.Span('Lixeira')],
              len(repositorio.listar_excluidos(dono)), ' projetos-lateral-lixeira'))
    return [
        html.Button([html.Span(rotulo, className='projetos-lateral-rotulo'), html.Span(n, className='projetos-contador')],
                    id={'type': 'projetos-visao', 'visao': chave}, n_clicks=0,
                    className='projetos-lateral-btn' + extra + (' ativo' if chave == visao else ''))
        for chave, rotulo, n, extra in itens]


def nome_exibido(dono):
    """Nome no rodapé da barra. Sem login, o usuário do computador; com login, virá da conta."""
    if dono != DONO_LOCAL:
        return dono
    try:
        return getpass.getuser() or 'Usuário local'
    except Exception:
        return 'Usuário local'


def renderizar_perfil(dono):
    """Espaço reservado para o perfil de quem está usando. O menu ⋮ ganha função com o login."""
    nome = nome_exibido(dono)
    return html.Div(className='projetos-perfil', children=[
        icone(ICONE_USUARIO, tamanho=20),
        html.Span(nome, className='projetos-perfil-nome', title=nome),
        html.Button('⋮', id='projetos-perfil-menu', className='projetos-perfil-menu', disabled=True,
                    title='Opções da conta: chegam com o login', **{'aria-label': 'Opções da conta'}),
    ])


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


def _acao(conteudo, acao, projeto, dica, classe='projetos-acao'):
    return html.Button(conteudo, id={'type': 'projetos-acao', 'acao': acao, 'id': projeto.id}, title=dica,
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
        titulo = html.A([icone(ICONE_PROJETO, tamanho=16), html.Span(projeto.titulo)], href=CAMINHO_PROJETO + projeto.id,
                        className='projetos-link')
    return html.Tr(className='editando' if editando else '', children=[
        html.Td(titulo, className='projetos-titulo'),
        html.Td(projeto.n_arquivos, className='projetos-n'),
        _data(projeto.modificado_em, ha_quanto_tempo(projeto.modificado_em)),
        html.Td(className='projetos-acoes', children=[
            _acao(icone(ICONE_COPIAR, tamanho=TAMANHO_ICONE_ACAO), 'copiar', projeto,
                  f"Fazer uma cópia de '{projeto.titulo}'"),
            html.A(icone(ICONE_BAIXAR, tamanho=TAMANHO_ICONE_ACAO), href=f'/baixar/projeto/{projeto.id}',
                   className='projetos-acao projetos-baixar',
                   title=f"Baixar '{projeto.titulo}' inteiro (.zip, com a árvore de arquivos)",
                   **{'aria-label': f"Baixar '{projeto.titulo}' inteiro"}),
            _acao(icone(ICONE_RENOMEAR, tamanho=TAMANHO_ICONE_ACAO), 'renomear', projeto, f"Renomear '{projeto.titulo}'"),
            _acao(icone(ICONE_LIXEIRA, tamanho=TAMANHO_ICONE_ACAO), 'excluir', projeto,
                  f"Mandar '{projeto.titulo}' para a Lixeira"),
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
