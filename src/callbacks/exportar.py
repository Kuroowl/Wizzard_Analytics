"""
Exportar dados (dentro do projeto): o modo, a lista do que exportar e o
download. Telas em src/gui/exportar.py; o conteúdo em src/core/exportar.py.

Como o Salvar gráfico, ligar/desligar fica no navegador; ligar desliga os
modos que mexem na tela (clicando no botão deles).
"""
from dash import Input, Output, State, ctx, dcc, no_update
from dash.exceptions import PreventUpdate

from src.core.exportar import MODIFICADO, ORIGINAL, exportar_selecao
from src.core.persistencia import ErroAoAbrir
from src.core.projeto import TIPO_IMAGEM, ErroDeProjeto
from src.gui.exportar import opcoes_dos_arquivos
from src.gui.feedback import Feedback, saida_feedback

JS_ALTERNAR = """
function (n, ativo) {
    if (!n) return window.dash_clientside.no_update;
    if (ativo) return [false, 'toolbar-upload', {display: 'none'}];
    window._wizzardLigandoExportar = true;
    ['nova-analise', 'nova-amostra', 'fundir-arquivos'].forEach(function (id) {
        var b = document.getElementById(id);
        if (b && /\\bativo\\b/.test(b.className)) b.click();
    });
    setTimeout(function () { window._wizzardLigandoExportar = false; }, 300);
    return [true, 'toolbar-upload ativo', {display: 'flex'}];
}
"""

JS_DESLIGAR = """
function () {
    var nu = window.dash_clientside.no_update;
    if (window._wizzardLigandoExportar) return [nu, nu, nu];
    var algum = window.dash_clientside.callback_context.triggered.some(function (t) { return t.value; });
    return algum ? [false, 'toolbar-upload', {display: 'none'}] : [nu, nu, nu];
}
"""

OUTROS_MODOS = ('nova-analise', 'nova-amostra', 'fundir-arquivos', 'aparar-dados', 'excluir-dados',
                'iniciar-edicao', 'exportar-grafico')


def registrar_callbacks_exportar(app, estado):

    app.clientside_callback(
        JS_ALTERNAR,
        Output('modo-exportar-store', 'data'),
        Output('exportar-dados', 'className'),
        Output('area-modo-exportar-edicao', 'style'),
        Input('exportar-dados', 'n_clicks'),
        State('modo-exportar-store', 'data'),
        prevent_initial_call=True,
    )
    app.clientside_callback(
        JS_DESLIGAR,
        Output('modo-exportar-store', 'data', allow_duplicate=True),
        Output('exportar-dados', 'className', allow_duplicate=True),
        Output('area-modo-exportar-edicao', 'style', allow_duplicate=True),
        *[Input(id_, 'n_clicks') for id_ in OUTROS_MODOS],
        prevent_initial_call=True,
    )

    @app.callback(
        Output('exportar-selecao', 'options'),
        Output('exportar-selecao', 'value'),
        Input('modo-exportar-store', 'data'),
        State('aba-ativa-store', 'data'),
        prevent_initial_call=True,
    )
    def preencher(ativo, aba_ativa):
        """Ao ligar: a lista atual do projeto, com o arquivo da aba já marcado."""
        if not ativo or estado.projeto is None:
            raise PreventUpdate
        opcoes = opcoes_dos_arquivos(estado.projeto)
        marcado = estado.id_da_aba(aba_ativa)
        return opcoes, [marcado] if marcado else []

    @app.callback(
        Output('exportar-selecao', 'value', allow_duplicate=True),
        Input('exportar-todos', 'n_clicks'),
        Input('exportar-nenhum', 'n_clicks'),
        State('exportar-selecao', 'options'),
        prevent_initial_call=True,
    )
    def marcar_todos(todos, nenhum, opcoes):
        if ctx.triggered_id == 'exportar-todos' and todos:
            return [o['value'] for o in opcoes or []]
        if ctx.triggered_id == 'exportar-nenhum' and nenhum:
            return []
        raise PreventUpdate

    @app.callback(
        Output('exportar-resumo', 'children'),
        Output('exportar-executar', 'disabled'),
        Input('exportar-selecao', 'value'),
        Input('exportar-versoes', 'value'),
    )
    def resumir(ids, versoes):
        if estado.projeto is None or not ids:
            return 'Marque os arquivos que quer exportar.', True
        if not versoes:
            return 'Marque a versão: modificado, original ou os dois.', True
        infos = [i for i in estado.projeto.arquivos() if i.id in set(ids)]
        n = 0
        for info in infos:
            if info.tipo == TIPO_IMAGEM:
                n += 1
            else:
                n += (MODIFICADO in versoes) + (ORIGINAL in versoes and info.nome_original is not None)
        if n == 0:
            return 'Nenhum dos marcados tem original: só arquivos enviados têm.', True
        return ('1 arquivo: baixa direto.' if n == 1 else f'{n} arquivos: baixam juntos num .zip.'), False

    @app.callback(
        Output('exportar-download', 'data'),
        saida_feedback('exportar'),
        Input('exportar-executar', 'n_clicks'),
        State('exportar-selecao', 'value'),
        State('exportar-versoes', 'value'),
        State('exportar-formato', 'value'),
        running=[(Output('exportar-executar', 'disabled'), True, False)],
        prevent_initial_call=True,
    )
    def exportar(n_clicks, ids, versoes, formato):
        if not n_clicks or estado.projeto is None:
            raise PreventUpdate
        try:
            nome, conteudo = exportar_selecao(estado.projeto, ids or [], versoes or [], formato,
                                              lambda id_: estado._arquivo(id_)[0])
        except (ValueError, ErroDeProjeto, ErroAoAbrir, OSError) as erro:
            return no_update, Feedback.erro(f'Não deu para exportar: {erro}')
        return dcc.send_bytes(conteudo, nome), Feedback.sucesso(f"Exportado: '{nome}'.")
