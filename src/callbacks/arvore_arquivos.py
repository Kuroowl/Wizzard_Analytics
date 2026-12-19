"""
Callbacks da árvore de arquivos: abrir e fechar o painel, renomear, e a
Lixeira. Abrir e excluir um arquivo mudam a aba ativa, então moram em
abas.py (gerenciar_abas), junto com trocar e fechar aba.
"""
from dash import ALL, Input, Output, State, ctx, no_update
from dash.exceptions import PreventUpdate

from src.callbacks._comum import processar_cliques_padrao
from src.core.persistencia import ErroAoAbrir
from src.core.projeto import ErroDeProjeto
from src.gui.arvore_arquivos import renderizar_arvore
from src.gui.feedback import Feedback, id_feedback, saida_feedback


def registrar_callbacks_arvore_arquivos(app, estado):

    # Só no navegador: abrir o painel não muda nada no projeto. A escolha fica
    # guardada nele (storage local).
    # Dois botões fazem o mesmo: o da barra estreita e o do meio da divisória.
    app.clientside_callback(
        "function (n, n2, aberta) { return (n || n2) ? !aberta : window.dash_clientside.no_update; }",
        Output('arvore-aberta-store', 'data'),
        Input('arvore-alternar', 'n_clicks'),
        Input('arvore-rebater', 'n_clicks'),
        State('arvore-aberta-store', 'data'),
        prevent_initial_call=True,
    )
    app.clientside_callback(
        """function (aberta) {
            setTimeout(function () { window.dispatchEvent(new Event('wizzard-arvore')); }, 0);
            return ['arvore-painel' + (aberta ? ' aberta' : ''), 'barra-lateral-btn' + (aberta ? ' ativo' : ''),
                    'arvore-divisor' + (aberta ? ' aberta' : ''),
                    aberta ? 'Recolher os arquivos do projeto' : 'Mostrar os arquivos do projeto'];
        }""",
        Output('arvore-painel', 'className'),
        Output('arvore-alternar', 'className'),
        Output('arvore-divisor', 'className'),
        Output('arvore-rebater', 'title'),
        Input('arvore-aberta-store', 'data'),
    )

    # A árvore acompanha as abas (gravar 'aba-ativa-store' dispara mesmo com o
    # valor repetido) e o que muda só nela ('arvore-versao-store').
    @app.callback(
        Output('arvore-painel', 'children'),
        Input('aba-ativa-store', 'data'),
        Input('arvore-versao-store', 'data'),
        Input('arvore-edicao-store', 'data'),
        Input('lixeira-aberta-store', 'data'),
        Input('arvore-recolhidos-store', 'data'),
        # Nova Amostragem: o Add to file cria um arquivo sem trocar de aba.
        Input(id_feedback('amostragem-arvore'), 'data'),
        prevent_initial_call=True,
    )
    def desenhar_arvore(aba_ativa, _versao, em_edicao, lixeira_aberta, recolhidos, _amostragem):
        estado.aba_ativa = aba_ativa
        return renderizar_arvore(estado, em_edicao, lixeira_aberta, recolhidos)

    @app.callback(
        Output('arvore-edicao-store', 'data'),
        Output('arvore-versao-store', 'data', allow_duplicate=True),
        Output('aba-ativa-store', 'data', allow_duplicate=True),
        saida_feedback('arvore-renomear'),
        Input({'type': 'arvore-renomear', 'id': ALL}, 'n_clicks'),
        Input({'type': 'arvore-nome', 'id': ALL}, 'n_submit'),
        State({'type': 'arvore-nome', 'id': ALL}, 'value'),
        State('arvore-edicao-store', 'data'),
        State('arvore-versao-store', 'data'),
        State('aba-ativa-store', 'data'),
        prevent_initial_call=True,
    )
    def renomear(_lapis, _enter, valores, em_edicao, versao, aba_ativa):
        """Como nos canais: o lápis abre o campo; Enter ou o lápis de novo salvam."""
        gatilho = processar_cliques_padrao(ctx.inputs_list)
        if gatilho is None:
            raise PreventUpdate
        id_arquivo = gatilho['id']
        aba, feedback = no_update, no_update
        if em_edicao and valores and valores[0] is not None:     # só há um campo aberto por vez
            try:
                antes = estado.projeto.arquivo_info(em_edicao).nome
                aba_antes = estado.aba_do_id(em_edicao)
                depois = estado.renomear_no_projeto(em_edicao, valores[0]) if valores[0].strip() else antes
            except ErroDeProjeto as erro:
                return no_update, no_update, no_update, Feedback.erro(str(erro))
            if depois != antes:
                feedback = Feedback.sucesso(f"'{antes}' agora se chama '{depois}'.")
                if aba_antes is not None:                        # as abas mostram o nome
                    aba = depois if aba_ativa == aba_antes else aba_ativa
        fechar = gatilho['type'] == 'arvore-nome' or id_arquivo == em_edicao
        return None if fechar else id_arquivo, (versao or 0) + 1, aba, feedback

    @app.callback(
        Output('lixeira-aberta-store', 'data'),
        Input({'type': 'lixeira-alternar', 'id': ALL}, 'n_clicks'),
        State('lixeira-aberta-store', 'data'),
        prevent_initial_call=True,
    )
    def alternar_lixeira(_n, aberta):
        if processar_cliques_padrao(ctx.inputs_list) is None:
            raise PreventUpdate
        return not aberta

    @app.callback(
        Output('arvore-versao-store', 'data', allow_duplicate=True),
        saida_feedback('arvore-restaurar'),
        Input({'type': 'lixeira-restaurar', 'id': ALL}, 'n_clicks'),
        State('arvore-versao-store', 'data'),
        prevent_initial_call=True,
    )
    def restaurar(_n, versao):
        gatilho = processar_cliques_padrao(ctx.inputs_list)
        if gatilho is None:
            raise PreventUpdate
        try:
            info, desvinculado = estado.restaurar_do_projeto(gatilho['id'])
        except (ErroDeProjeto, ErroAoAbrir) as erro:
            return (versao or 0) + 1, Feedback.erro(str(erro))
        if desvinculado:
            return (versao or 0) + 1, Feedback.aviso(
                f"'{info.nome}' voltou como arquivo independente: a análise de origem não está mais no arquivo mãe.")
        return (versao or 0) + 1, Feedback.sucesso(f"'{info.nome}' voltou para o projeto. Clique nele para abrir.")

    @app.callback(
        Output('arvore-versao-store', 'data', allow_duplicate=True),
        saida_feedback('arvore-desvincular'),
        Input({'type': 'arvore-desvincular', 'id': ALL}, 'n_clicks'),
        State('arvore-versao-store', 'data'),
        prevent_initial_call=True,
    )
    def desvincular(_n, versao):
        gatilho = processar_cliques_padrao(ctx.inputs_list)
        if gatilho is None:
            raise PreventUpdate
        try:
            nome = estado.desvincular_no_projeto(gatilho['id'])
        except (ErroDeProjeto, ErroAoAbrir) as erro:
            return (versao or 0) + 1, Feedback.erro(str(erro))
        return (versao or 0) + 1, Feedback.sucesso(
            f"'{nome}' agora é independente: não acompanha mais a análise de origem, e todos os dados dele "
            'podem ser editados.')

    @app.callback(
        Output('arvore-recolhidos-store', 'data'),
        Input({'type': 'arvore-recolher', 'id': ALL}, 'n_clicks'),
        State('arvore-recolhidos-store', 'data'),
        prevent_initial_call=True,
    )
    def recolher(_n, recolhidos):
        gatilho = processar_cliques_padrao(ctx.inputs_list)
        if gatilho is None:
            raise PreventUpdate
        recolhidos = set(recolhidos or [])
        recolhidos ^= {gatilho['id']}
        return sorted(recolhidos)
