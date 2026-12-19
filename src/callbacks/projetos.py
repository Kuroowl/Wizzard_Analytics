"""
Callbacks da tela de projetos (src/gui/projetos.py): buscar, criar,
renomear, excluir e restaurar. Não usam 'estado' (que é o de um projeto
aberto): falam direto com o repositório, sempre com o dono de quem pede.
"""
from dash import ALL, Input, Output, State, ctx, no_update
from dash.exceptions import PreventUpdate

from src.callbacks._comum import processar_cliques_padrao
from src.core.projeto import DIAS_NA_LIXEIRA, ErroDeProjeto
from src.gui.projetos import CAMINHO_PROJETO, LIXEIRA, TODOS, renderizar_lateral, renderizar_lista
from src.gui.sessoes import dono_atual

MENSAGEM = 'projetos-mensagem'
CLASSE, CLASSE_ERRO = 'projetos-mensagem', 'projetos-mensagem erro'


def registrar_callbacks_projetos(app, repositorio):

    # Mostrar o campo do nome é só aparência: fica no navegador.
    app.clientside_callback(
        """function (n, classe) {
            if (!n) return window.dash_clientside.no_update;
            var abrir = classe.indexOf('aberto') < 0;
            if (abrir) setTimeout(function () {
                var campo = document.getElementById('projetos-novo-titulo');
                if (campo) campo.focus();
            }, 50);
            return 'projetos-form' + (abrir ? ' aberto' : '');
        }""",
        Output('projetos-form', 'className'),
        Input('projetos-novo', 'n_clicks'),
        State('projetos-form', 'className'),
        prevent_initial_call=True,
    )

    @app.callback(
        Output('projetos-endereco', 'href'),
        Output(MENSAGEM, 'children'),
        Output(MENSAGEM, 'className'),
        Input('projetos-criar', 'n_clicks'),
        Input('projetos-novo-titulo', 'n_submit'),
        State('projetos-novo-titulo', 'value'),
        # Enter duas vezes seguidas não cria dois.
        running=[(Output('projetos-criar', 'disabled'), True, False),
                 (Output('projetos-novo-titulo', 'disabled'), True, False)],
        prevent_initial_call=True,
    )
    def criar(_clique, _enter, titulo):
        try:
            projeto = repositorio.criar_projeto(dono_atual(), titulo)
        except ErroDeProjeto as erro:
            return no_update, str(erro), CLASSE_ERRO
        return CAMINHO_PROJETO + projeto.id, '', CLASSE

    @app.callback(
        Output('projetos-visao-store', 'data'),
        Output('projetos-edicao-store', 'data', allow_duplicate=True),
        Output(MENSAGEM, 'children', allow_duplicate=True),
        Input({'type': 'projetos-visao', 'visao': ALL}, 'n_clicks'),
        prevent_initial_call=True,
    )
    def trocar_visao(_n):
        gatilho = processar_cliques_padrao(ctx.inputs_list)
        if gatilho is None:
            raise PreventUpdate
        return gatilho['visao'], None, ''

    @app.callback(
        Output('projetos-lista', 'children'),
        Output('projetos-lateral', 'children'),
        Output('projetos-titulo-pagina', 'children'),
        Input('projetos-visao-store', 'data'),
        Input('projetos-edicao-store', 'data'),
        Input('projetos-versao-store', 'data'),
        Input('projetos-busca', 'value'),
        prevent_initial_call=True,
    )
    def desenhar(visao, em_edicao, _versao, busca):
        visao = LIXEIRA if visao == LIXEIRA else TODOS
        return (renderizar_lista(repositorio, dono_atual(), visao, busca, em_edicao),
                renderizar_lateral(repositorio, dono_atual(), visao),
                'Lixeira' if visao == LIXEIRA else 'Todos os projetos')

    @app.callback(
        Output('projetos-edicao-store', 'data'),
        Output('projetos-versao-store', 'data'),
        Output(MENSAGEM, 'children', allow_duplicate=True),
        Output(MENSAGEM, 'className', allow_duplicate=True),
        Input({'type': 'projetos-acao', 'acao': ALL, 'id': ALL}, 'n_clicks'),
        Input({'type': 'projetos-titulo', 'id': ALL}, 'n_submit'),
        State({'type': 'projetos-titulo', 'id': ALL}, 'value'),
        State('projetos-edicao-store', 'data'),
        State('projetos-versao-store', 'data'),
        prevent_initial_call=True,
    )
    def agir(_acoes, _enter, titulos, em_edicao, versao):
        gatilho = processar_cliques_padrao(ctx.inputs_list)
        if gatilho is None:
            raise PreventUpdate
        dono, id_projeto, acao = dono_atual(), gatilho['id'], gatilho.get('acao', 'confirmar')
        mensagem = ''
        try:
            # Como na árvore de arquivos: o lápis abre o campo; Enter, o lápis
            # de novo ou qualquer outra ação salvam o que foi digitado.
            if em_edicao and titulos and not (acao == 'excluir' and id_projeto == em_edicao):
                projeto = repositorio.projeto(dono, em_edicao)
                antes, digitado = projeto.info.titulo, (titulos[0] or '').strip()
                if digitado and digitado != antes:
                    projeto.renomear(digitado)
                    mensagem = f"'{antes}' agora se chama '{projeto.info.titulo}'."
            if acao == 'excluir':
                titulo = repositorio.projeto(dono, id_projeto).info.titulo
                repositorio.excluir_projeto(dono, id_projeto)
                mensagem = f"'{titulo}' foi para a Lixeira. Dá para restaurar por {DIAS_NA_LIXEIRA} dias."
            elif acao == 'copiar':
                copia = repositorio.copiar_projeto(dono, id_projeto)
                mensagem = f"Cópia criada: '{copia.info.titulo}'."
            elif acao == 'restaurar':
                mensagem = f"'{repositorio.restaurar_projeto(dono, id_projeto).info.titulo}' voltou para os projetos."
        except ErroDeProjeto as erro:
            return no_update, (versao or 0) + 1, str(erro), CLASSE_ERRO
        editar = id_projeto if acao == 'renomear' and id_projeto != em_edicao else None
        return editar, (versao or 0) + 1, mensagem, CLASSE
