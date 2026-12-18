"""
Salvar gráfico (botão da toolbar): cria um arquivo do tipo gráfico no
projeto, debaixo do arquivo da aba ativa (src/core/grafico_salvo.py), e já
abre o campo do nome na árvore de arquivos, como no Overleaf.
"""
from dash import Input, Output, State, no_update
from dash.exceptions import PreventUpdate

from src.core.projeto import ErroDeProjeto
from src.gui.feedback import Feedback, saida_feedback


def registrar_callbacks_grafico_salvo(app, estado):

    @app.callback(
        Output('arvore-edicao-store', 'data', allow_duplicate=True),
        Output('arvore-aberta-store', 'data', allow_duplicate=True),
        Output('arvore-recolhidos-store', 'data', allow_duplicate=True),
        Output('arvore-versao-store', 'data', allow_duplicate=True),
        saida_feedback('grafico-salvar'),
        Input('exportar-grafico', 'n_clicks'),
        State('aba-ativa-store', 'data'),
        State('arvore-recolhidos-store', 'data'),
        State('arvore-versao-store', 'data'),
        running=[(Output('exportar-grafico', 'disabled'), True, False)],
        prevent_initial_call=True,
    )
    def salvar_grafico(n_clicks, aba_ativa, recolhidos, versao):
        if not n_clicks or aba_ativa not in estado.arquivos:
            raise PreventUpdate
        try:
            info = estado.salvar_grafico(aba_ativa)
        except (ValueError, ErroDeProjeto, OSError) as erro:
            return no_update, no_update, no_update, no_update, Feedback.erro(f'Não deu para salvar o gráfico: {erro}')
        recolhidos = [i for i in (recolhidos or []) if i != info.pai_id]       # mostra onde ele entrou
        return (info.id, True, recolhidos, (versao or 0) + 1,
                Feedback.sucesso(f"Gráfico salvo como '{info.nome}'. Digite outro nome e Enter, se quiser. "
                                 'Ele não muda se os dados mudarem depois.'))
