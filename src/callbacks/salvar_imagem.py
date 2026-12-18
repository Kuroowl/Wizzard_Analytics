"""
Salvar gráfico: o modo (liga/desliga), gerar a imagem e mostrar uma imagem
do projeto. Telas em src/gui/salvar_imagem.py.

A imagem é feita NO NAVEGADOR, pelo próprio Plotly (Plotly.toImage), no
tamanho pedido, independente do tamanho do gráfico na tela: assim a
proporção final é a escolhida. O servidor só grava a resolução (DPI) no
arquivo e o guarda no projeto.

Ligar/desligar o modo é só aparência: fica no navegador. Ligar desliga os
outros modos clicando no botão deles (cada um sabe sair do seu jeito).
"""
import base64
import binascii

from dash import ALL, Input, Output, State, ctx, no_update
from dash.exceptions import PreventUpdate

from src.callbacks._comum import processar_cliques_padrao
from src.core.imagem import FORMATOS, ImagemInvalida, com_dpi, dimensoes, dpi, formato_de, nome_com_extensao
from src.core.projeto import ErroDeProjeto
from src.gui.feedback import Feedback, saida_feedback
from src.gui.salvar_imagem import MAXIMO_PIXELS, renderizar_visualizador

ESCONDIDO, VISIVEL = {'display': 'none'}, {'display': 'flex'}

# Botões que desligam o modo ao ligar outra coisa.
OUTROS_MODOS = ('nova-analise', 'nova-amostra', 'fundir-arquivos', 'aparar-dados', 'excluir-dados', 'iniciar-edicao',
                'exportar-dados')

JS_ALTERNAR = """
function (n, ativo, aba) {
    if (!n) return window.dash_clientside.no_update;
    var nu = window.dash_clientside.no_update;
    if (ativo) return [false, 'toolbar-upload', {display: 'none'}, nu, nu, nu];
    // Os outros modos saem pelo botão deles; enquanto isso, o desligar
    // deste modo (abaixo) ignora esses cliques.
    window._wizzardLigandoSalvar = true;
    ['nova-analise', 'nova-amostra', 'fundir-arquivos'].forEach(function (id) {
        var b = document.getElementById(id);
        if (b && /\\bativo\\b/.test(b.className)) b.click();
    });
    setTimeout(function () { window._wizzardLigandoSalvar = false; }, 300);
    var g = document.querySelector('#container-grafico .js-plotly-plot');
    var nome = 'Gráfico ' + String(aba || '').replace(/\\.[^.]+$/, '');
    var largura = g ? Math.round(g.clientWidth / 10) * 10 : 1200;
    var altura = g ? Math.round(g.clientHeight / 10) * 10 : 750;
    return [true, 'toolbar-upload ativo', {display: 'flex'}, nome, largura, altura];
}
"""

JS_DESLIGAR = """
function () {
    if (window._wizzardLigandoSalvar) return window.dash_clientside.no_update;
    var nu = window.dash_clientside.no_update;
    var algum = window.dash_clientside.callback_context.triggered.some(function (t) { return t.value; });
    if (!algum) return [nu, nu, nu];
    return [false, 'toolbar-upload', {display: 'none'}];
}
"""

# Tamanho final, a moldura com a proporção e o resumo.
JS_TAMANHO = """
function (modo, lcm, acm, dpi, lpx, apx) {
    var px = modo === 'pixels';
    var l = px ? lpx : Math.round(lcm / 2.54 * dpi), a = px ? apx : Math.round(acm / 2.54 * dpi);
    var ok = l > 0 && a > 0 && l <= 10000 && a <= 10000;
    var texto = ok ? ('Imagem final: ' + l + ' × ' + a + ' px' + (px ? '' : ' (' + lcm + ' × ' + acm + ' cm a ' + dpi + ' DPI)'))
                   : 'Tamanho inválido: cada lado precisa ficar entre 1 e 10000 px.';
    var caixa = document.querySelector('.salvar-moldura-caixa');
    var W = (caixa && caixa.clientWidth) || 300, H = 110;
    var k = ok ? Math.min(W / l, H / a) : 0;
    var moldura = ok ? {width: Math.round(l * k) + 'px', height: Math.round(a * k) + 'px'} : {width: '0px', height: '0px'};
    return [{display: px ? 'none' : 'grid'}, {display: px ? 'grid' : 'none'}, texto, moldura, !ok];
}
"""

JS_PROPORCAO = """
function (_n, modo, lcm, lpx) {
    var t = window.dash_clientside.callback_context.triggered_id;
    if (!t || !window.dash_clientside.callback_context.triggered[0].value) return window.dash_clientside.no_update;
    var p = t.p.split(':'), k = Number(p[1]) / Number(p[0]), nu = window.dash_clientside.no_update;
    if (modo === 'pixels') return [nu, Math.round(lpx * k)];
    return [Math.round(lcm * k * 10) / 10, nu];
}
"""

# Plotly.toImage no tamanho pedido. No modo de impressão, o gráfico é
# montado com o tamanho físico (96 px por polegada, como a tela) e ampliado
# até o DPI: letras e linhas ficam com o tamanho certo no papel.
JS_GERAR = """
function (n, nome, formato, modo, lcm, acm, dpi, lpx, apx, aba) {
    if (!n) return window.dash_clientside.no_update;
    var g = document.querySelector('#container-grafico .js-plotly-plot');
    if (!g || !window.Plotly) return {erro: 'Abra o gráfico antes de gerar a imagem.'};
    var px = modo === 'pixels';
    var largura = px ? lpx : lcm / 2.54 * 96, altura = px ? apx : acm / 2.54 * 96, escala = px ? 1 : dpi / 96;
    return window.Plotly.toImage(g, {format: formato, width: Math.round(largura), height: Math.round(altura), scale: escala})
        .then(function (url) {
            return {conteudo: url, nome: nome, formato: formato, dpi: px ? null : dpi, aba: aba, pedido: n};
        })
        .catch(function (e) { return {erro: 'O navegador não conseguiu gerar a imagem: ' + e}; });
}
"""


def registrar_callbacks_salvar_imagem(app, estado):

    app.clientside_callback(
        JS_ALTERNAR,
        Output('modo-salvar-store', 'data'),
        Output('exportar-grafico', 'className'),
        Output('area-modo-salvar-edicao', 'style'),
        Output('salvar-nome', 'value'),
        Output('salvar-largura-px', 'value'),
        Output('salvar-altura-px', 'value'),
        Input('exportar-grafico', 'n_clicks'),
        State('modo-salvar-store', 'data'),
        State('aba-ativa-store', 'data'),
        prevent_initial_call=True,
    )
    app.clientside_callback(
        JS_DESLIGAR,
        Output('modo-salvar-store', 'data', allow_duplicate=True),
        Output('exportar-grafico', 'className', allow_duplicate=True),
        Output('area-modo-salvar-edicao', 'style', allow_duplicate=True),
        *[Input(id_, 'n_clicks') for id_ in OUTROS_MODOS],
        Input('aba-ativa-store', 'data'),
        prevent_initial_call=True,
    )
    app.clientside_callback(
        JS_TAMANHO,
        Output('salvar-tamanho-impressao', 'style'),
        Output('salvar-tamanho-pixels', 'style'),
        Output('salvar-resumo', 'children'),
        Output('salvar-moldura', 'style'),
        Output('salvar-gerar', 'disabled'),
        Input('salvar-modo-tamanho', 'value'),
        Input('salvar-largura-cm', 'value'),
        Input('salvar-altura-cm', 'value'),
        Input('salvar-dpi', 'value'),
        Input('salvar-largura-px', 'value'),
        Input('salvar-altura-px', 'value'),
    )
    app.clientside_callback(
        JS_PROPORCAO,
        Output('salvar-altura-cm', 'value'),
        Output('salvar-altura-px', 'value', allow_duplicate=True),
        Input({'type': 'salvar-proporcao', 'p': ALL}, 'n_clicks'),
        State('salvar-modo-tamanho', 'value'),
        State('salvar-largura-cm', 'value'),
        State('salvar-largura-px', 'value'),
        prevent_initial_call=True,
    )
    app.clientside_callback(
        JS_GERAR,
        Output('salvar-imagem-store', 'data'),
        Input('salvar-gerar', 'n_clicks'),
        State('salvar-nome', 'value'),
        State('salvar-formato', 'value'),
        State('salvar-modo-tamanho', 'value'),
        State('salvar-largura-cm', 'value'),
        State('salvar-altura-cm', 'value'),
        State('salvar-dpi', 'value'),
        State('salvar-largura-px', 'value'),
        State('salvar-altura-px', 'value'),
        State('aba-ativa-store', 'data'),
        prevent_initial_call=True,
    )

    def preparar(pedido):
        """(aba, nome, conteúdo com DPI, largura, altura) da imagem gerada. ValueError com o motivo."""
        if not pedido:
            raise ValueError('Gere a imagem de novo.')
        if pedido.get('erro'):
            raise ValueError(pedido['erro'])
        aba = pedido.get('aba')
        if aba not in estado.arquivos:
            raise ValueError('Abra o arquivo do gráfico antes de gerar a imagem.')
        try:
            conteudo = base64.b64decode(pedido['conteudo'].split(',', 1)[1])
        except (IndexError, KeyError, binascii.Error):
            raise ValueError('o navegador mandou uma imagem incompleta.') from None
        largura, altura = dimensoes(conteudo)
        if max(largura, altura) > MAXIMO_PIXELS * 1.01:
            raise ImagemInvalida(f'a imagem passa de {MAXIMO_PIXELS} px de lado.')
        if pedido.get('dpi'):
            conteudo = com_dpi(conteudo, int(pedido['dpi']))
        nome = nome_com_extensao(pedido.get('nome') or f'Gráfico {aba}', formato_de(conteudo))
        return aba, nome, conteudo, largura, altura

    @app.callback(
        Output('visualizador-imagem', 'style', allow_duplicate=True),
        Output('visualizador-conteudo', 'children', allow_duplicate=True),
        Output('visualizador-rodape', 'style', allow_duplicate=True),
        saida_feedback('grafico-salvar'),
        Input('salvar-imagem-store', 'data'),
        running=[(Output('salvar-gerar', 'disabled'), True, False)],
        prevent_initial_call=True,
    )
    def mostrar_previa(pedido):
        """Gerar imagem: mostra a prévia por cima da tela; gravar é no botão de lá."""
        if not pedido:
            raise PreventUpdate
        try:
            _, nome, conteudo, largura, altura = preparar(pedido)
        except ValueError as erro:
            return no_update, no_update, no_update, Feedback.erro(f'Não deu para gerar a imagem: {erro}')
        endereco = f"data:{FORMATOS[formato_de(conteudo)][1]};base64,{base64.b64encode(conteudo).decode()}"
        return (VISIVEL, renderizar_visualizador(nome, endereco, largura, altura, dpi(conteudo), previa=True),
                VISIVEL, Feedback.info('Confira a prévia. Gravar no projeto a põe em Arquivos do projeto.'))

    @app.callback(
        Output('visualizador-imagem', 'style', allow_duplicate=True),
        Output('visualizador-rodape', 'style', allow_duplicate=True),
        Output('salvar-imagem-store', 'data', allow_duplicate=True),
        Output('arvore-aberta-store', 'data', allow_duplicate=True),
        Output('arvore-recolhidos-store', 'data', allow_duplicate=True),
        Output('arvore-versao-store', 'data', allow_duplicate=True),
        saida_feedback('imagem-gravar'),
        Input('visualizador-gravar', 'n_clicks'),
        State('salvar-imagem-store', 'data'),
        State('arvore-recolhidos-store', 'data'),
        State('arvore-versao-store', 'data'),
        running=[(Output('visualizador-gravar', 'disabled'), True, False)],
        prevent_initial_call=True,
    )
    def gravar(n_clicks, pedido, recolhidos, versao):
        if not n_clicks or not pedido:
            raise PreventUpdate
        try:
            aba, nome, conteudo, largura, altura = preparar(pedido)
            info = estado.salvar_imagem(aba, nome, conteudo)
        except (ValueError, ErroDeProjeto, OSError) as erro:
            return (no_update,) * 6 + (Feedback.erro(f'Não deu para gravar a imagem: {erro}'),)
        recolhidos = [i for i in (recolhidos or []) if i != info.pai_id]      # mostra onde ela entrou
        return (ESCONDIDO, ESCONDIDO, None, True, recolhidos, (versao or 0) + 1,
                Feedback.sucesso(f"Imagem '{info.nome}' ({largura} × {altura} px) gravada no projeto. "
                                 'Clique nela, em Arquivos do projeto, para ver.'))

    @app.callback(
        Output('visualizador-imagem', 'style'),
        Output('visualizador-conteudo', 'children'),
        Output('visualizador-rodape', 'style'),
        saida_feedback('imagem-ver'),
        Input({'type': 'arvore-imagem', 'id': ALL}, 'n_clicks'),
        prevent_initial_call=True,
    )
    def ver_imagem(_n):
        gatilho = processar_cliques_padrao(ctx.inputs_list)
        if gatilho is None:
            raise PreventUpdate
        try:
            info = estado.projeto.arquivo_info(gatilho['id'])
            conteudo = estado.projeto.ler_imagem(gatilho['id'])
            largura, altura = dimensoes(conteudo)
        except (ErroDeProjeto, ValueError) as erro:
            return no_update, no_update, no_update, Feedback.erro(str(erro))
        endereco = f"/projeto/{estado.projeto.id}/imagem/{info.id}?v={info.modificado_em.timestamp():.0f}"
        # Já está no projeto: sem o Gravar.
        return VISIVEL, renderizar_visualizador(info.nome, endereco, largura, altura, dpi(conteudo)), ESCONDIDO, no_update

    # ✕, Esc ou Descartar: fecha sem gravar (a prévia se perde).
    app.clientside_callback(
        """function () {
            var nu = window.dash_clientside.no_update;
            var algum = window.dash_clientside.callback_context.triggered.some(function (t) { return t.value; });
            return algum ? [{display: 'none'}, {display: 'none'}] : [nu, nu];
        }""",
        Output('visualizador-imagem', 'style', allow_duplicate=True),
        Output('visualizador-rodape', 'style', allow_duplicate=True),
        Input('visualizador-fechar', 'n_clicks'),
        Input('visualizador-descartar', 'n_clicks'),
        prevent_initial_call=True,
    )
