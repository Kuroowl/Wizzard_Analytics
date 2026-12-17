"""
Callbacks da Nova Amostragem (botão 'nova-amostra' da toolbar).

Liga/desliga o modo (barra de operações em cima do gráfico + painel
direito com a árvore de dados e a configuração), escolhe a operação e a
origem (clicando na árvore), gera o Preview, registra na árvore (Apply) e
cuida das ações sobre as análises (olho, renomear, excluir, Recalcular,
Manter, Add to file). A mesma análise (mesma origem, operação e
parâmetros) não é registrada duas vezes.

Apply: a análise vai pra árvore, a operação da barra desmarca e a análise
nova fica selecionada (e é a origem da próxima operação). Add to file é
uma ação sobre a análise SELECIONADA — dá pra fazer a qualquer momento,
clicando nela na árvore. Excluir na árvore tira do arquivo os canais da
cadeia; se houver algum, a 🗑 pede um segundo clique.

Regras de convivência (decisões da Fase 4):
  - Nova Amostragem, Nova Análise e Merge nunca ficam ligados juntos:
    ligar um desliga os outros;
  - Aparar/Excluir, fechar o gráfico e trocar/fechar aba desligam a Nova
    Amostragem (ela parte do X e dos Y desenhados na aba ativa).
  - O Preview some ao trocar de operação, ao desligar o modo e ao dar Apply
    (o resultado passa a estar na árvore); um novo Preview substitui o
    anterior.

O cálculo mora no core (src/core/operations/amostragem.py, Arquivo); a
aparência em src/gui/amostragem.py; o desenho do preview no plotter. Aqui
só a orquestração.
"""
import functools

from dash import ALL, Input, Output, State, ctx, no_update
from dash.exceptions import PreventUpdate

from src.callbacks._comum import processar_cliques_padrao
from src.core.derivados import DerivadoDuplicado
from src.core.operations.amostragem import OPERACOES
from src.core.plotting.plotter import construir_figura_serie_temporal, resolver_eixo_x
from src.gui.amostragem import (
    CAMPOS_PARAMETROS, CONTEXTO_VAZIO, OPERACOES_BARRA, classe_botao_operacao,
    contexto_normalizado, minimo_origens, origem_efetiva, origens_validas, renderizar_painel_amostragem,
    renderizar_resultado_amostragem, varias_origens,
)
from src.gui.analises import renderizar_analises_da_aba_ativa
from src.gui.feedback import Feedback, saida_feedback
from src.gui.renderizadores import renderizar_grafico_com_fechar, renderizar_selecao_eixos

ESCONDIDO = {'display': 'none'}
VISIVEL = {'display': 'flex'}
CLASSE_BOTAO_TOOLBAR = 'toolbar-upload'
FIGURA_GRAFICO = Output('grafico-plotly-real', 'figure', allow_duplicate=True)
PAINEL = Output('area-modo-nova-amostragem-edicao', 'children', allow_duplicate=True)
CONTEXTO = Output('amostragem-contexto-store', 'data', allow_duplicate=True)
OPERACAO = Output('amostragem-operacao-store', 'data', allow_duplicate=True)
CLASSES_BARRA = Output({'type': 'amostragem-op', 'op': ALL}, 'className', allow_duplicate=True)
LISTA_ANALISES = Output('lista-analises-aba', 'children', allow_duplicate=True)
CAIXA_EIXOS = Output('selecao-eixos-container', 'children', allow_duplicate=True)


def _classes_barra(operacao):
    """className de cada botão da barra, na ordem do layout (Output com ALL)."""
    return [classe_botao_operacao(chave, operacao) for chave, _, _ in OPERACOES_BARRA]


# Output com ALL não aceita um 'no_update' só: precisa de um por botão.
BARRA_SEM_MUDANCA = [no_update] * len(OPERACOES_BARRA)


def _eixo_x(estado, arquivo):
    return resolver_eixo_x(estado, arquivo) if arquivo is not None else None


def _parametros_do_painel(estados_params):
    """{nome: valor} a partir do State com ALL dos campos de parâmetro."""
    return {item['id']['nome']: item.get('value') for item in estados_params}


def _faltando(operacao, parametros):
    return [CAMPOS_PARAMETROS[operacao][nome][0] for nome, valor in parametros.items() if valor is None]


def _origem_das_curvas(arquivo, eixo_x, origens, operacao, parametros):
    """
    Operação que aceita várias origens: (canal_y, eixo da origem, pai) e os
    parâmetros prontos — com 2 ou mais curvas, 'origens' vai nos parâmetros
    (canal_y/pai saem delas no core); com 1 só, é a operação de sempre sobre
    ela. Devolve None se faltam curvas.
    """
    minimo = minimo_origens(operacao)
    if not origens or len(origens) < minimo:
        return None
    if len(origens) == 1:
        canal_y, pai = arquivo.origem_principal(origens)
        eixo = arquivo.arvore.no(pai).eixo_x if pai else eixo_x
        return canal_y, eixo, pai, parametros
    return None, eixo_x, None, {**parametros, 'origens': origens}


def _aviso_curvas(operacao):
    minimo = minimo_origens(operacao)
    return Feedback.aviso('Escolha a origem dos dados clicando na árvore.' if minimo == 1 else
                          f'Escolha pelo menos {minimo} curvas clicando na árvore.')


def registrar_callbacks_nova_amostragem(app, estado):

    def com_lista_de_analises(funcao):
        """
        Acrescenta 'Análises do arquivo:' e a caixa Y: (menu da esquerda)
        redesenhadas ao fim da resposta: recalcular, manter ou excluir uma
        análise muda o ⚠ e o vínculo dos canais que vieram dela. O último
        argumento do callback é a aba ativa.
        """
        @functools.wraps(funcao)
        def envolvida(*args):
            return (*funcao(*args), renderizar_analises_da_aba_ativa(estado, args[-1]),
                    renderizar_selecao_eixos(estado, args[-1]))
        return envolvida

    def arquivo_da(aba_ativa):
        return estado.arquivos.get(aba_ativa) if aba_ativa else None

    def painel(aba_ativa, operacao, contexto):
        arquivo = arquivo_da(aba_ativa)
        return renderizar_painel_amostragem(estado, aba_ativa, _eixo_x(estado, arquivo), operacao, contexto)

    def redesenhar(nome):
        """Remonta a figura de um arquivo (e o cache dela). Devolve a figura."""
        fig = construir_figura_serie_temporal(estado, nome)
        estado.arquivos[nome].figura = fig
        return fig

    def tirar_preview(aba_ativa):
        """
        Tira o preview da aba ativa. Devolve a figura nova pro Output do
        gráfico, ou no_update se não havia preview (nada a redesenhar).
        """
        arquivo = arquivo_da(aba_ativa)
        if arquivo is None or not arquivo.grafico_gerado:
            return no_update
        if not arquivo.limpar_preview_amostragem():
            return no_update
        return redesenhar(aba_ativa)

    def sair_do_modo(aba_ativa):
        """
        Saindo da Nova Amostragem com o gráfico na tela: preview e análises
        com o olho aceso saem dele. Devolve a figura nova (ou no_update).
        """
        arquivo = arquivo_da(aba_ativa)
        if arquivo is None or not arquivo.grafico_gerado:
            return no_update
        if not arquivo.sair_da_amostragem():
            return no_update
        return redesenhar(aba_ativa)

    def sair_do_modo_em_segundo_plano():
        """
        Mesma limpeza em TODOS os arquivos sem tocar no gráfico da tela —
        pra quando a aba mudou (as camadas eram de outra aba, que só precisa
        do cache sem elas pra quando o usuário voltar).
        """
        for nome, arquivo in list(estado.arquivos.items()):
            tinha_grafico = arquivo.grafico_gerado
            if arquivo.sair_da_amostragem() and tinha_grafico:
                redesenhar(nome)

    # ------------------------------------------------------------------
    # Liga/desliga. Ligar desliga a Nova Análise (mesmas áreas da tela) e
    # começa sem nada selecionado na árvore (o canal escolhido fica).
    # Desligar esquece a operação escolhida e tira o preview.
    # 'nova-amostra' é id fixo, nunca redesenhado: basta 'not n_clicks'.
    # O modo só liga com gráfico na tela (botão desabilitado sem ele), então
    # 'grafico-plotly-real' sempre existe quando o preview precisa sair.
    # ------------------------------------------------------------------
    @app.callback(
        Output('modo-nova-amostragem-store', 'data'),
        Output('nova-amostra', 'className'),
        Output('area-modo-nova-amostragem', 'style'),
        Output('area-modo-nova-amostragem-edicao', 'style'),
        Output('area-modo-nova-amostragem-edicao', 'children'),
        Output('amostragem-operacao-store', 'data'),
        Output({'type': 'amostragem-op', 'op': ALL}, 'className'),
        Output('amostragem-contexto-store', 'data'),
        saida_feedback('amostragem-modo'),
        Output('modo-nova-analise-store', 'data', allow_duplicate=True),
        Output('nova-analise', 'className', allow_duplicate=True),
        Output('area-modo-nova-analise', 'style', allow_duplicate=True),
        Output('area-modo-nova-analise-edicao', 'style', allow_duplicate=True),
        FIGURA_GRAFICO,
        Input('nova-amostra', 'n_clicks'),
        State('modo-nova-amostragem-store', 'data'),
        State('modo-nova-analise-store', 'data'),
        State('aba-ativa-store', 'data'),
        State('amostragem-contexto-store', 'data'),
        prevent_initial_call=True,
    )
    def alternar_modo_nova_amostragem(n_clicks, ativo, analise_ativa, aba_ativa, contexto):
        if not n_clicks:
            raise PreventUpdate

        if ativo:
            return (False, CLASSE_BOTAO_TOOLBAR, ESCONDIDO, ESCONDIDO, no_update,
                    None, _classes_barra(None), no_update, Feedback.info('Nova Amostragem desligada.'),
                    no_update, no_update, no_update, no_update,
                    sair_do_modo(aba_ativa))

        contexto = dict(CONTEXTO_VAZIO)     # a origem começa vazia: o usuário clica na árvore
        desligar_analise = (False, CLASSE_BOTAO_TOOLBAR, ESCONDIDO, ESCONDIDO) if analise_ativa \
            else (no_update,) * 4
        feedback = Feedback.instrucao(
            'Nova Amostragem: clique num canal na árvore (origem) e escolha uma operação na barra.')
        return (True, CLASSE_BOTAO_TOOLBAR + ' ativo', VISIVEL, VISIVEL,
                painel(aba_ativa, None, contexto), None, _classes_barra(None), contexto, feedback,
                *desligar_analise, no_update)

    # ------------------------------------------------------------------
    # Desliga quando outro modo/ação toma a tela. Callbacks à parte (em vez
    # de Outputs a mais nos callbacks da Nova Análise, do corte, do gráfico
    # e das abas) pelo mesmo motivo de 'desligar_calculadora_ao_iniciar_
    # corte': cada módulo cuida do próprio estado.
    # ------------------------------------------------------------------
    SAIDAS_DESLIGAR = (
        Output('modo-nova-amostragem-store', 'data', allow_duplicate=True),
        Output('nova-amostra', 'className', allow_duplicate=True),
        Output('area-modo-nova-amostragem', 'style', allow_duplicate=True),
        Output('area-modo-nova-amostragem-edicao', 'style', allow_duplicate=True),
        OPERACAO,
        CLASSES_BARRA,
    )
    DESLIGADO = (False, CLASSE_BOTAO_TOOLBAR, ESCONDIDO, ESCONDIDO, None, _classes_barra(None))

    # Aparar / Excluir: só existem com gráfico na tela, que continua lá —
    # o preview sai redesenhando a figura no lugar ('figure', não o
    # container inteiro: o corte liga o clique no gráfico que já está na
    # tela). O corte já diz o que está acontecendo (sem mensagem aqui).
    @app.callback(
        *SAIDAS_DESLIGAR,
        FIGURA_GRAFICO,
        Input('aparar-dados', 'n_clicks'),
        Input('excluir-dados', 'n_clicks'),
        State('modo-nova-amostragem-store', 'data'),
        State('aba-ativa-store', 'data'),
        prevent_initial_call=True,
    )
    def desligar_nova_amostragem_ao_cortar(_aparar, _excluir, ativo, aba_ativa):
        if not ativo or processar_cliques_padrao(ctx.inputs_list) is None:
            raise PreventUpdate
        return (*DESLIGADO, sair_do_modo(aba_ativa))

    # Nova Análise / Merge: esses botões funcionam SEM gráfico na tela, e um
    # callback com 'grafico-plotly-real' como saída não pode disparar sem
    # ele (o Dash acusa "nonexistent object" — acontecia ao ligar a Nova
    # Análise sem gráfico). Aqui o gráfico, quando precisa sair o preview,
    # é redesenhado pelo container, que sempre existe.
    @app.callback(
        *SAIDAS_DESLIGAR,
        saida_feedback('amostragem-desligar'),
        Output('container-grafico', 'children', allow_duplicate=True),
        Input('nova-analise', 'n_clicks'),
        Input('fundir-arquivos', 'n_clicks'),
        State('modo-nova-amostragem-store', 'data'),
        State('aba-ativa-store', 'data'),
        prevent_initial_call=True,
    )
    def desligar_nova_amostragem(_analise, _fundir, ativo, aba_ativa):
        if not ativo or processar_cliques_padrao(ctx.inputs_list) is None:
            raise PreventUpdate
        # A Nova Análise não fala nada ao ligar, então a mensagem vem daqui
        # (senão ficaria a última instrução da Amostragem). O Merge tem a
        # instrução dele (fusao.py).
        feedback = no_update
        if ctx.triggered_id == 'nova-analise':
            feedback = Feedback.info('Nova Análise ligada. A Nova Amostragem foi desligada.')
        figura = sair_do_modo(aba_ativa)
        grafico = no_update if figura is no_update else renderizar_grafico_com_fechar(figura)
        return (*DESLIGADO, feedback, grafico)

    # Troca/abertura/fechamento de aba: o gráfico da tela já é de outra aba
    # (quem desenha é o callback das abas) — o preview sai só do cache.
    @app.callback(
        *SAIDAS_DESLIGAR,
        Input('aba-ativa-store', 'data'),
        State('modo-nova-amostragem-store', 'data'),
        prevent_initial_call=True,
    )
    def desligar_nova_amostragem_ao_trocar_aba(_aba, ativo):
        if not ativo:
            raise PreventUpdate
        sair_do_modo_em_segundo_plano()
        return DESLIGADO

    # 'fechar-grafico' só existe enquanto há gráfico (nasce dentro dele, a
    # cada redesenho): num callback só dele, pra a ausência do botão não
    # atrapalhar os gatilhos acima. O gráfico está sendo fechado: o preview
    # só é esquecido (a figura é descartada pelo próprio fechar_grafico).
    @app.callback(
        *SAIDAS_DESLIGAR,
        Input('fechar-grafico', 'n_clicks'),
        State('modo-nova-amostragem-store', 'data'),
        State('aba-ativa-store', 'data'),
        prevent_initial_call=True,
    )
    def desligar_nova_amostragem_ao_fechar_grafico(n_clicks, ativo, aba_ativa):
        if not ativo or not n_clicks:
            raise PreventUpdate
        arquivo = arquivo_da(aba_ativa)
        if arquivo is not None:
            arquivo.sair_da_amostragem()
        return DESLIGADO

    # ------------------------------------------------------------------
    # Escolher a operação na barra. Os botões são fixos no layout, mas usam
    # padrão coringa: o filtro anti-fantasma vale do mesmo jeito. Trocar de
    # operação tira o preview da anterior e fecha o cartão do nó (a origem
    # continua a mesma).
    # ------------------------------------------------------------------
    @app.callback(
        OPERACAO, CLASSES_BARRA, PAINEL, CONTEXTO,
        saida_feedback('amostragem-operacao'),
        FIGURA_GRAFICO,
        Input({'type': 'amostragem-op', 'op': ALL}, 'n_clicks'),
        State('amostragem-operacao-store', 'data'),
        State('aba-ativa-store', 'data'),
        State('amostragem-contexto-store', 'data'),
        prevent_initial_call=True,
    )
    def escolher_operacao_amostragem(_cliques, operacao_atual, aba_ativa, contexto):
        gatilho = processar_cliques_padrao(ctx.inputs_list)
        if gatilho is None:
            raise PreventUpdate
        operacao = gatilho.get('op')
        if operacao not in OPERACOES or operacao == operacao_atual:
            raise PreventUpdate
        contexto = {**contexto_normalizado(contexto), 'recalculando': None, 'renomeando': None}
        figura = tirar_preview(aba_ativa)
        if varias_origens(operacao):
            # A origem que já estava escolhida entra como a 1ª curva da média.
            arquivo = arquivo_da(aba_ativa)
            if arquivo is not None and not origens_validas(arquivo, contexto):
                canal_y, _, pai = origem_efetiva(arquivo, _eixo_x(estado, arquivo), contexto)
                contexto['origens'] = [['no', pai]] if pai else ([['canal', canal_y]] if canal_y else [])
            feedback = Feedback.instrucao(
                f'{OPERACOES[operacao].rotulo}: clique em 2 ou mais curvas ou análises na árvore '
                '(de novo para tirar) e clique em Preview.')
        else:
            feedback = Feedback.instrucao(
                f'{OPERACOES[operacao].rotulo}: escolha a origem e os parâmetros e clique em Preview.')
        return (operacao, _classes_barra(operacao), painel(aba_ativa, operacao, contexto),
                contexto, feedback, figura)

    # ------------------------------------------------------------------
    # Preview: calcula sobre os dados atuais da origem (canal ou nó) e
    # desenha por cima do gráfico, sem registrar nada. Clicar de novo (com
    # outros parâmetros) substitui. Botão dentro da configuração
    # redesenhada: filtro anti-fantasma.
    # ------------------------------------------------------------------
    @app.callback(
        FIGURA_GRAFICO,
        Output('amostragem-resultado', 'children'),
        saida_feedback('amostragem-preview'),
        Input('amostragem-preview', 'n_clicks'),
        State({'type': 'amostragem-param', 'nome': ALL}, 'value'),
        State('amostragem-operacao-store', 'data'),
        State('amostragem-contexto-store', 'data'),
        State('aba-ativa-store', 'data'),
        prevent_initial_call=True,
    )
    def gerar_preview_amostragem(_n, _valores, operacao, contexto, aba_ativa):
        if processar_cliques_padrao(ctx.inputs_list) is None:
            raise PreventUpdate
        arquivo = arquivo_da(aba_ativa)
        if arquivo is None or operacao not in OPERACOES:
            raise PreventUpdate
        parametros = _parametros_do_painel(ctx.states_list[0])
        faltando = _faltando(operacao, parametros)
        if varias_origens(operacao):
            escolha = _origem_das_curvas(arquivo, _eixo_x(estado, arquivo), origens_validas(arquivo, contexto),
                                         operacao, parametros)
            if escolha is None:
                return no_update, no_update, _aviso_curvas(operacao)
            canal_y, eixo_origem, pai, parametros = escolha
        else:
            canal_y, eixo_origem, pai = origem_efetiva(arquivo, _eixo_x(estado, arquivo), contexto)
            if canal_y is None:
                return no_update, no_update, Feedback.aviso('Escolha a origem dos dados clicando na árvore.')
        if faltando:
            return no_update, no_update, Feedback.aviso(f"Preencha: {', '.join(faltando)}.")
        try:
            preview = arquivo.gerar_preview_amostragem(operacao, parametros, canal_y, eixo_origem, pai)
        except ValueError as erro:
            # Nada mudou: o preview anterior (se havia) continua no gráfico.
            return no_update, no_update, Feedback.erro(f'Preview não gerado: {erro}')

        if parametros.get('origens'):
            nome = arquivo.nome_media(operacao, parametros['origens'])
        else:
            nome = OPERACOES[operacao].rotulo + ' ' + arquivo.rotulo_origem(canal_y, pai)
        feedback = Feedback.sucesso(f'Preview de {nome}: {len(preview.serie)} pontos no gráfico.')
        return redesenhar(aba_ativa), renderizar_resultado_amostragem(preview), feedback

    # ------------------------------------------------------------------
    # Apply: registra na árvore o que está configurado (mesma conta do
    # Preview, refeita sobre os dados atuais — o resultado é o mesmo que
    # está sendo visto). O preview sai do gráfico, a operação da barra
    # desmarca e o nó novo fica selecionado (e vira a origem da próxima
    # operação). Já existia igual: seleciona o que existe. Com o Recalcular
    # parado num nó ('recalculando'), o mesmo botão (rótulo 'Recalcular')
    # recalcula aquele nó com estes parâmetros e segue a cadeia.
    # ------------------------------------------------------------------
    @app.callback(
        PAINEL, CONTEXTO, OPERACAO, CLASSES_BARRA,
        saida_feedback('amostragem-ok'),
        FIGURA_GRAFICO,
        LISTA_ANALISES, CAIXA_EIXOS,
        Input('amostragem-ok', 'n_clicks'),
        State({'type': 'amostragem-param', 'nome': ALL}, 'value'),
        State('amostragem-operacao-store', 'data'),
        State('amostragem-contexto-store', 'data'),
        State('aba-ativa-store', 'data'),
        prevent_initial_call=True,
    )
    @com_lista_de_analises
    def registrar_ok_amostragem(_n, _valores, operacao, contexto, aba_ativa):
        if processar_cliques_padrao(ctx.inputs_list) is None:
            raise PreventUpdate
        arquivo = arquivo_da(aba_ativa)
        if arquivo is None or operacao not in OPERACOES:
            raise PreventUpdate
        contexto = contexto_normalizado(contexto)
        parametros = _parametros_do_painel(ctx.states_list[0])
        faltando = _faltando(operacao, parametros)
        if faltando:
            return (no_update, no_update, no_update, BARRA_SEM_MUDANCA,
                    Feedback.aviso(f"Preencha: {', '.join(faltando)}."), no_update)

        if contexto['recalculando'] and contexto['recalculando'] in arquivo.arvore:
            return resultado_recalculo(arquivo, aba_ativa, contexto['recalculando'], parametros, operacao)

        if varias_origens(operacao):
            ultimos = {**(contexto['ultimos'] or {}), operacao: dict(parametros)}
            escolha = _origem_das_curvas(arquivo, _eixo_x(estado, arquivo), origens_validas(arquivo, contexto),
                                         operacao, parametros)
            if escolha is None:
                return (no_update, no_update, no_update, BARRA_SEM_MUDANCA, _aviso_curvas(operacao), no_update)
            canal_y, eixo_origem, pai, parametros = escolha
            if parametros.get('origens'):
                canal_y, pai = arquivo.origem_principal(parametros['origens'])
        else:
            canal_y, eixo_origem, pai = origem_efetiva(arquivo, _eixo_x(estado, arquivo), contexto)
            if canal_y is None:
                return (no_update, no_update, no_update, BARRA_SEM_MUDANCA,
                        Feedback.aviso('Escolha a origem dos dados clicando na árvore.'), no_update)
            ultimos = {**(contexto['ultimos'] or {}), operacao: parametros}

        def selecionar(no):
            return {**CONTEXTO_VAZIO, 'canal_y': no.canal_raiz, 'pai': no.id, 'selecionado': no.id,
                    'detalhes': contexto['detalhes'], 'ultimos': ultimos}

        existente = arquivo.derivado_equivalente(operacao, parametros, canal_y, eixo_origem, pai)
        if existente is not None:
            # Mesma origem, operação e parâmetros: não duplica — seleciona a
            # que existe (dá pra fazer o Add to file dela).
            contexto = selecionar(existente)
            return (painel(aba_ativa, None, contexto), contexto, None, _classes_barra(None),
                    Feedback.aviso(f"Essa análise já existe: '{existente.nome}' (selecionada)."),
                    tirar_preview(aba_ativa))
        try:
            arquivo.gerar_preview_amostragem(operacao, parametros, canal_y, eixo_origem, pai)
            no = arquivo.registrar_preview_amostragem()
        except DerivadoDuplicado as erro:     # (checado acima; aqui só por garantia)
            redesenhar(aba_ativa)
            return (no_update, no_update, no_update, BARRA_SEM_MUDANCA, Feedback.aviso(str(erro)), no_update)
        except ValueError as erro:
            return (no_update, no_update, no_update, BARRA_SEM_MUDANCA,
                    Feedback.erro(f'Não registrado: {erro}'), no_update)
        figura = redesenhar(aba_ativa)
        contexto = selecionar(no)
        feedback = Feedback.sucesso(
            f"'{no.nome}' gravada na árvore e selecionada. Add to file põe ela em Análises do arquivo; "
            'outra operação da barra parte dela.')
        return (painel(aba_ativa, None, contexto), contexto, None, _classes_barra(None),
                feedback, figura)

    def resultado_recalculo(arquivo, aba_ativa, id_no, parametros=None, operacao_atual=None):
        """
        Roda o Recalcular e devolve (painel, contexto, operação, classes da
        barra, feedback, figura). Parou num nó -> ele fica selecionado, com a
        operação dele na barra e os parâmetros no painel pra ajustar. Uma
        análise da calculadora não tem parâmetros pra ajustar aqui: ela fica
        aberta com o motivo (refazer na calculadora, Manter ou excluir).
        """
        relatorio = arquivo.recalcular_derivado(id_no, parametros)
        feito = len(relatorio.recalculados)
        figura = no_update
        def aparece_no_grafico(id_no):
            canal = arquivo.canal_da_analise(id_no)
            return arquivo.arvore.no(id_no).visivel or (canal is not None and canal.nome in arquivo.eixos_y_derivados)
        if any(aparece_no_grafico(i) for i in relatorio.recalculados):
            figura = redesenhar(aba_ativa)
        if relatorio.concluido:
            # Como no clique na árvore: a análise vira a origem; a operação
            # escolhida na barra continua a mesma.
            no = arquivo.arvore.no(id_no)
            operacao = operacao_atual
            contexto = {**CONTEXTO_VAZIO, 'canal_y': no.canal_raiz, 'pai': id_no, 'selecionado': id_no}
            feedback = Feedback.sucesso(f'Recalculado: {feito} análise(s) com os dados atuais.')
        else:
            pendencia = relatorio.pendencias[0]
            if parametros is not None and pendencia.id == id_no and not feito:
                # Os parâmetros novos também não serviram: o painel fica como
                # está (com o que o usuário digitou), só o mago avisa.
                return (no_update, no_update, no_update, BARRA_SEM_MUDANCA,
                        Feedback.aviso(pendencia.mensagem), figura)
            no = arquivo.arvore.no(pendencia.id)
            if no.operacao in OPERACOES:
                # Pra refazer a análise, a origem é a de ONDE ela saiu (o pai
                # dela — ou, na média entre curvas, as curvas dela).
                operacao = no.operacao
                contexto = {**CONTEXTO_VAZIO, 'canal_y': no.canal_raiz, 'pai': no.pai, 'selecionado': no.id,
                            'recalculando': no.id, 'motivo': pendencia.mensagem,
                            'origens': list(no.parametros.get('origens') or
                                            ([['no', no.pai]] if no.pai else [['canal', no.canal_raiz]]))}
            else:
                operacao = operacao_atual
                contexto = {**CONTEXTO_VAZIO, 'canal_y': no.canal_raiz, 'pai': no.id, 'selecionado': no.id,
                            'parou': no.id, 'motivo': pendencia.mensagem}
            prefixo = f'{feito} análise(s) recalculada(s); ' if feito else ''
            feedback = Feedback.aviso(f"{prefixo}parou em '{no.nome}'. Veja o motivo no painel.")
        return (painel(aba_ativa, operacao, contexto), contexto, operacao, _classes_barra(operacao),
                feedback, figura)

    # ------------------------------------------------------------------
    # Árvore e análise selecionada: clicar num canal ou numa análise (vira
    # a origem; a análise fica selecionada), olho / 👁 Mostrar no gráfico,
    # lápis (renomear; Enter ou o lápis de novo salvam), lixeira (exclui
    # com o que saiu dela — e os canais deles no arquivo, com confirmação),
    # Recalcular, Manter e Add to file. Tudo nasce dentro do painel
    # redesenhado: filtro anti-fantasma.
    # ------------------------------------------------------------------
    @app.callback(
        PAINEL, CONTEXTO, OPERACAO, CLASSES_BARRA,
        saida_feedback('amostragem-arvore'),
        FIGURA_GRAFICO,
        LISTA_ANALISES, CAIXA_EIXOS,
        Input({'type': 'amostragem-raiz', 'canal': ALL}, 'n_clicks'),
        Input({'type': 'amostragem-no', 'id': ALL}, 'n_clicks'),
        Input({'type': 'amostragem-acao', 'acao': ALL, 'no': ALL}, 'n_clicks'),
        Input({'type': 'amostragem-nome-input', 'no': ALL}, 'n_submit'),
        State({'type': 'amostragem-nome-input', 'no': ALL}, 'value'),
        State('amostragem-operacao-store', 'data'),
        State('amostragem-contexto-store', 'data'),
        State('aba-ativa-store', 'data'),
        prevent_initial_call=True,
    )
    @com_lista_de_analises
    def acao_arvore_amostragem(_raizes, _nos, _acoes, _enter, _nomes, operacao, contexto, aba_ativa):
        gatilho = processar_cliques_padrao(ctx.inputs_list)
        arquivo = arquivo_da(aba_ativa)
        if gatilho is None or arquivo is None:
            raise PreventUpdate
        contexto = contexto_normalizado(contexto)
        # A confirmação da 🗑 vale só pro clique seguinte.
        confirmando = contexto['confirmar']
        contexto = {**contexto, 'confirmar': None}
        nomes_digitados = {item['id']['no']: item.get('value') for item in ctx.states_list[0]}
        tipo = gatilho.get('type')
        figura = no_update

        def salvar_nome(id_no):
            """Grava o nome digitado. Devolve (feedback, figura)."""
            if id_no not in arquivo.arvore:
                return no_update, no_update
            no = arquivo.arvore.no(id_no)
            novo = (nomes_digitados.get(id_no) or '').strip()
            if not novo:
                return Feedback.aviso('O nome da análise não pode ficar vazio.'), no_update
            if novo == no.nome:
                return Feedback.manter(), no_update
            antigo = no.nome
            arquivo.renomear_derivado(id_no, novo)
            return Feedback.sucesso(f"'{antigo}' agora se chama '{novo}'."), redesenhar(aba_ativa)

        if tipo in ('amostragem-raiz', 'amostragem-no') and varias_origens(operacao):
            # Operação de várias origens: o clique põe/tira a curva da lista.
            item = ['canal', gatilho['canal']] if tipo == 'amostragem-raiz' else ['no', gatilho['id']]
            if item[0] == 'no' and item[1] not in arquivo.arvore:
                raise PreventUpdate
            origens = origens_validas(arquivo, contexto)
            if item in origens:
                origens.remove(item)
            elif item[0] == 'no' and not arquivo.derivado_compativel_com_x(item[1], _eixo_x(estado, arquivo)):
                no = arquivo.arvore.no(item[1])
                return (no_update, no_update, no_update, BARRA_SEM_MUDANCA,
                        Feedback.aviso(f"'{no.nome}' foi calculada com X = '{arquivo.rotulo(no.eixo_x)}': "
                                       'não entra com o X do gráfico.'), no_update)
            else:
                origens.append(item)
            contexto = {**contexto, 'origens': origens, 'recalculando': None}
            nomes = arquivo.rotulos_das_origens(origens)
            minimo = minimo_origens(operacao)
            feedback = Feedback.instrucao(
                f"Curvas de origem: {', '.join(nomes)}." + ('' if len(nomes) >= minimo else f' Escolha pelo menos {minimo}.')
                if nomes else 'Nenhuma curva escolhida: clique nas curvas na árvore.')
            figura = tirar_preview(aba_ativa)

        elif tipo == 'amostragem-raiz':
            contexto = {**CONTEXTO_VAZIO, 'canal_y': gatilho['canal'], 'detalhes': contexto['detalhes']}
            feedback = Feedback.instrucao(f"Origem: canal '{arquivo.rotulo(gatilho['canal'])}'.")

        elif tipo == 'amostragem-no':
            id_no = gatilho['id']
            if id_no not in arquivo.arvore:
                raise PreventUpdate
            no = arquivo.arvore.no(id_no)
            contexto = {**CONTEXTO_VAZIO, 'canal_y': no.canal_raiz, 'pai': id_no, 'selecionado': id_no,
                        'detalhes': contexto['detalhes']}
            if arquivo.derivado_compativel_com_x(id_no, _eixo_x(estado, arquivo)):
                feedback = Feedback.instrucao(f"Origem: '{no.nome}'.")
            else:
                feedback = Feedback.aviso(
                    f"'{no.nome}' foi calculada com X = '{arquivo.rotulo(no.eixo_x)}': "
                    'coloque esse X no gráfico para operar sobre ela.')

        elif tipo == 'amostragem-nome-input':
            feedback, figura = salvar_nome(gatilho['no'])
            contexto = {**contexto, 'renomeando': None}

        else:
            acao, id_no = gatilho['acao'], gatilho['no']
            if id_no not in arquivo.arvore:
                raise PreventUpdate
            no = arquivo.arvore.no(id_no)
            if acao == 'recalcular':
                return resultado_recalculo(arquivo, aba_ativa, id_no, operacao_atual=operacao)
            elif acao == 'manter':
                arquivo.manter_derivado(id_no)
                contexto = {**contexto, 'recalculando': None}
                feedback = Feedback.info('Resultado mantido como está. O alerta foi removido.')
            elif acao == 'detalhes':
                contexto = {**contexto, 'detalhes': not contexto['detalhes']}
                feedback = no_update
            elif acao in ('olho', 'mostrar'):
                visivel = arquivo.alternar_visibilidade_derivado(id_no)
                figura = redesenhar(aba_ativa)
                feedback = Feedback.info(f"'{no.nome}' {'no gráfico' if visivel else 'fora do gráfico'}.")
            elif acao == 'renomear':
                if contexto['renomeando'] == id_no:
                    feedback, figura = salvar_nome(id_no)
                    contexto = {**contexto, 'renomeando': None}
                else:
                    contexto = {**contexto, 'renomeando': id_no}
                    feedback = Feedback.instrucao('Digite o novo nome e aperte Enter.')
            elif acao == 'add':
                try:
                    canal = arquivo.adicionar_canal_derivado(id_no)
                except ValueError as erro:           # já virou canal antes
                    feedback = Feedback.aviso(str(erro))
                else:
                    feedback = Feedback.sucesso(
                        f"'{canal.rotulo}' está em Análises do arquivo (menu da esquerda): "
                        'clique nela para pôr no gráfico.')
                    try:
                        nome_novo = estado.guardar_analise(aba_ativa, canal.nome)
                    except (ValueError, OSError) as erro:
                        feedback = Feedback.erro(f"'{canal.rotulo}' está em Análises do arquivo, mas não deu para "
                                                 f"criar o arquivo dela: {erro}")
                    else:
                        if nome_novo:
                            feedback = Feedback.sucesso(
                                f"Arquivo '{nome_novo}' criado no projeto.")
            elif acao == 'excluir' and arquivo.canais_da_cadeia(id_no) and confirmando != id_no:
                canais = arquivo.canais_da_cadeia(id_no)
                nomes = ', '.join(f"'{c.rotulo}'" for c in canais)
                contexto = {**contexto, 'confirmar': id_no}
                feedback = Feedback.aviso(
                    f"Excluir '{no.nome}' tira também de Análises do arquivo: {nomes}. "
                    'Clique na 🗑 de novo para confirmar.')
            elif acao == 'excluir':
                canais = arquivo.canais_da_cadeia(id_no)
                tinha_visivel = any(n.visivel for n in [no] + arquivo.arvore.descendentes(id_no)) \
                    or any(c.nome in arquivo.eixos_y_derivados for c in canais)
                removidos = arquivo.excluir_derivado(id_no)
                if contexto['pai'] in removidos:
                    contexto = {**contexto, 'canal_y': None, 'pai': None}
                if contexto['selecionado'] in removidos or contexto['recalculando'] in removidos:
                    contexto = {**contexto, 'selecionado': None, 'recalculando': None}
                if contexto['renomeando'] in removidos:
                    contexto = {**contexto, 'renomeando': None}
                preview = arquivo.preview_amostragem
                if preview is not None and preview.pai in removidos:
                    arquivo.limpar_preview_amostragem()
                    tinha_visivel = True
                if tinha_visivel:
                    figura = redesenhar(aba_ativa)
                extra = f' (e {len(removidos) - 1} análise(s) que saíram dela)' if len(removidos) > 1 else ''
                do_arquivo = (' Também saiu de Análises do arquivo: ' if len(canais) == 1 else
                              ' Também saíram de Análises do arquivo: ') + \
                    ', '.join(f"'{c.rotulo}'" for c in canais) + '.' if canais else ''
                feedback = Feedback.info(f"'{no.nome}' excluída{extra}.{do_arquivo}")
            else:
                raise PreventUpdate

        return (painel(aba_ativa, operacao, contexto), contexto, no_update, BARRA_SEM_MUDANCA,
                feedback, figura)

    # ------------------------------------------------------------------
    # O painel acompanha o gráfico: sempre que X/Y mudam (clique nos
    # canais, renomear, excluir...) 'selecao-eixos-container' é redesenhado
    # — é esse o sinal, sem precisar de Outputs a mais em canais.py.
    # Se o X mudou, o preview (calculado com o X antigo) é esquecido: a
    # figura nova já foi montada sem ele.
    # ------------------------------------------------------------------
    @app.callback(
        PAINEL,
        Input('selecao-eixos-container', 'children'),
        State('modo-nova-amostragem-store', 'data'),
        State('amostragem-operacao-store', 'data'),
        State('aba-ativa-store', 'data'),
        State('amostragem-contexto-store', 'data'),
        prevent_initial_call=True,
    )
    def sincronizar_painel_amostragem(_eixos, ativo, operacao, aba_ativa, contexto):
        if not ativo:
            raise PreventUpdate
        arquivo = arquivo_da(aba_ativa)
        if arquivo is not None and arquivo.preview_amostragem is not None \
                and arquivo.preview_amostragem.eixo_x != _eixo_x(estado, arquivo):
            arquivo.limpar_preview_amostragem(invalidar_grafico=False)
        return painel(aba_ativa, operacao, contexto)
