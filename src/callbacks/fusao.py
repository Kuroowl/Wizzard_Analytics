"""
Callbacks do modo Merge (botão 'fundir-arquivos' da toolbar).

Liga/desliga o modo (a área central vira a tela do merge e o painel direito
o auxiliar de configurações), destaca/tira itens clicando nas colunas dos
arquivos ou na prévia, troca o X de cada arquivo, escolhe como juntar os X
(concatenar ou sincronizar numa grade comum, com arquivo base, t inicial,
Δt e nº de pontos), e o botão Merge (no pé da prévia) cria o arquivo novo,
que abre numa aba própria.

Pergunta do mago: quando dados de 2 ou mais arquivos com time stamp são
destacados, o espaço de confirmação da toolbar (o mesmo do Aparar) pergunta
uma vez se os tempos são concatenados ou sincronizados. A resposta vai para
o painel, onde dá para trocar depois.

Regras de convivência:
  - Merge, Nova Análise e Nova Amostragem nunca ficam ligados juntos: ligar
    o Merge desliga a Nova Análise (aqui) e a Nova Amostragem (que escuta
    o botão, em nova_amostragem.py); ligar qualquer um deles, ou Aparar /
    Excluir, desliga o Merge.
  - Trocar, abrir ou fechar aba desliga o Merge. O que estava destacado
    fica guardado ('fundir-selecao-store') para quando o modo voltar.

A fusão em si mora no core (src/core/fusao.py); a aparência em
src/gui/fusao.py. Aqui só a orquestração.
"""
from dash import ALL, Input, Output, State, ctx, no_update
from dash.exceptions import PreventUpdate

from src.callbacks._comum import classe_painel_direito, estados_toolbar, processar_cliques_padrao
from src.core.fusao import fundir, planejar_fusao
from src.gui.feedback import Feedback, saida_feedback
from src.gui.fusao import (
    MODO_CONCATENAR, MODO_SINCRONIZAR, NOME_PADRAO, analise_compativel, arquivos_com_time_stamp,
    colunas_de_dados, escolhas_da_selecao, grade_do_base, merge_desligado,
    renderizar_colunas_fundir, renderizar_estatisticas_fundir, renderizar_previa_fundir,
    renderizar_resumo_fundir, selecao_normalizada, sincronia_do_painel,
)
from src.gui.renderizadores import renderizar_area_grafico, renderizar_painel_direito_padrao
from src.gui.rodape import obter_estado_rodape

ESCONDIDO = {'display': 'none'}
VISIVEL = {'display': 'flex'}
VISIVEL_BLOCO = {'display': 'block'}
CLASSE_BOTAO_TOOLBAR = 'toolbar-upload'

# Tudo o que a tela do merge mostra e depende da seleção e do X comum.
SAIDAS_TELA = (
    Output('fundir-colunas', 'children', allow_duplicate=True),
    Output('fundir-previa-lista', 'children', allow_duplicate=True),
    Output('fundir-resumo', 'children', allow_duplicate=True),
    Output('fundir-executar', 'disabled', allow_duplicate=True),
    Output('fundir-estatisticas', 'children', allow_duplicate=True),
)
SAIDAS_BASE = (
    Output('fundir-base', 'options', allow_duplicate=True),
    Output('fundir-base', 'value', allow_duplicate=True),
)
# Os campos do X comum, lidos como State: modo, base, t inicial, Δt, nº de pontos.
ESTADOS_SINC = (
    State('fundir-modo-x', 'value'),
    State('fundir-base', 'value'),
    State('fundir-t0', 'value'),
    State('fundir-dt', 'value'),
    State('fundir-n', 'value'),
)

PERGUNTA = Output('toolbar-pergunta-fundir', 'style', allow_duplicate=True)
SAIDAS_DESLIGAR = (
    Output('modo-fundir-store', 'data', allow_duplicate=True),
    Output('fundir-arquivos', 'className', allow_duplicate=True),
    Output('area-modo-fundir', 'style', allow_duplicate=True),
    Output('area-modo-fundir-edicao', 'style', allow_duplicate=True),
    PERGUNTA,
)
DESLIGADO = (False, CLASSE_BOTAO_TOOLBAR, ESCONDIDO, ESCONDIDO, ESCONDIDO)


def _sinc(modo, base, t0, dt, n):
    return {'modo': modo, 'base': base, 't0': t0, 'dt': dt, 'n': n}


def registrar_callbacks_fusao(app, estado):

    def tela(selecao, nome, rotulo_eixo, sinc):
        return (renderizar_colunas_fundir(estado, selecao),
                renderizar_previa_fundir(estado, selecao, nome, rotulo_eixo, sinc),
                renderizar_resumo_fundir(estado, selecao, nome, rotulo_eixo, sinc),
                merge_desligado(estado, selecao, nome, rotulo_eixo, sinc),
                renderizar_estatisticas_fundir(estado, selecao, sinc))

    def opcoes_base(selecao, base_atual):
        """Opções do arquivo base (os arquivos com dados destacados) e o valor que fica."""
        try:
            plano = planejar_fusao([e for e in escolhas_da_selecao(estado, selecao) if not e.vazia])
            arquivos = plano.arquivos_com_dados()
        except (ValueError, KeyError):
            arquivos = []
        valor = base_atual if base_atual in arquivos else (arquivos[0] if arquivos else None)
        return [{'label': a, 'value': a} for a in arquivos], valor

    # ------------------------------------------------------------------
    # Liga/desliga. 'fundir-arquivos' é id fixo, nunca redesenhado: basta
    # 'not n_clicks'. Ao ligar, o nome do arquivo novo nasce livre
    # ('fundido', 'fundido (2)'...) se o campo estiver vazio ou já usado.
    # ------------------------------------------------------------------
    @app.callback(
        Output('modo-fundir-store', 'data'),
        Output('fundir-arquivos', 'className'),
        Output('area-modo-fundir', 'style'),
        Output('area-modo-fundir-edicao', 'style'),
        Output('fundir-selecao-store', 'data'),
        Output('fundir-nome', 'value'),
        *SAIDAS_TELA,
        *SAIDAS_BASE,
        PERGUNTA,
        saida_feedback('fundir-modo'),
        Output('modo-nova-analise-store', 'data', allow_duplicate=True),
        Output('nova-analise', 'className', allow_duplicate=True),
        Output('area-modo-nova-analise', 'style', allow_duplicate=True),
        Output('area-modo-nova-analise-edicao', 'style', allow_duplicate=True),
        Input('fundir-arquivos', 'n_clicks'),
        State('modo-fundir-store', 'data'),
        State('modo-nova-analise-store', 'data'),
        State('fundir-selecao-store', 'data'),
        State('fundir-nome', 'value'),
        State('fundir-eixo', 'value'),
        *ESTADOS_SINC,
        prevent_initial_call=True,
    )
    def alternar_modo_fundir(n_clicks, ativo, analise_ativa, selecao, nome, rotulo_eixo, *sinc):
        if not n_clicks:
            raise PreventUpdate
        if ativo:
            return (*DESLIGADO[:4], no_update, no_update, *(no_update,) * 5, no_update, no_update, ESCONDIDO,
                    Feedback.info('Merge desligado. O que estava destacado fica guardado.'),
                    *(no_update,) * 4)

        selecao = selecao_normalizada(estado, selecao)
        nome = (nome or '').strip()
        if not nome or nome in estado.arquivos:
            nome = estado.nome_livre(NOME_PADRAO)
        opcoes, base = opcoes_base(selecao, sinc[1])
        sinc = _sinc(sinc[0], base, *sinc[2:])
        desligar_analise = (False, CLASSE_BOTAO_TOOLBAR, ESCONDIDO, ESCONDIDO) if analise_ativa \
            else (no_update,) * 4
        feedback = Feedback.instrucao(
            'Merge: clique nos dados e análises de cada arquivo para levá-los ao arquivo novo.')
        return (True, CLASSE_BOTAO_TOOLBAR + ' ativo', VISIVEL, VISIVEL, selecao, nome,
                *tela(selecao, nome, rotulo_eixo, sinc), opcoes, base, ESCONDIDO, feedback, *desligar_analise)

    # ------------------------------------------------------------------
    # Desliga quando outro modo/ação toma a tela, ou a aba muda.
    # ------------------------------------------------------------------
    @app.callback(
        *SAIDAS_DESLIGAR,
        saida_feedback('fundir-desligar'),
        Input('nova-analise', 'n_clicks'),
        Input('nova-amostra', 'n_clicks'),
        Input('aparar-dados', 'n_clicks'),
        Input('excluir-dados', 'n_clicks'),
        State('modo-fundir-store', 'data'),
        prevent_initial_call=True,
    )
    def desligar_fundir(_analise, _amostra, _aparar, _excluir, ativo):
        if not ativo or processar_cliques_padrao(ctx.inputs_list) is None:
            raise PreventUpdate
        feedback = no_update
        if ctx.triggered_id in ('nova-analise', 'nova-amostra'):
            nome = 'Nova Análise' if ctx.triggered_id == 'nova-analise' else 'Nova Amostragem'
            feedback = Feedback.info(f'{nome} ligada. O Merge foi desligado.')
        return (*DESLIGADO, feedback)

    @app.callback(
        *SAIDAS_DESLIGAR,
        Input('aba-ativa-store', 'data'),
        State('modo-fundir-store', 'data'),
        prevent_initial_call=True,
    )
    def desligar_fundir_ao_trocar_aba(_aba, ativo):
        if not ativo:
            raise PreventUpdate
        return DESLIGADO

    # ------------------------------------------------------------------
    # Destacar / tirar / trocar o X. As colunas e a prévia são redesenhadas
    # a cada mudança: os cliques passam pelo filtro anti-fantasma, e um
    # dropdown recém-desenhado só conta se o valor dele mudou de verdade.
    # Nome e X comum (campos do painel, 'debounce': Enter ou sair do campo)
    # só atualizam a prévia e o resumo. Quando 2 ou mais arquivos com time
    # stamp passam a ter dados destacados, a pergunta do mago aparece (uma
    # vez por merge).
    # ------------------------------------------------------------------
    @app.callback(
        Output('fundir-selecao-store', 'data', allow_duplicate=True),
        *SAIDAS_TELA,
        *SAIDAS_BASE,
        PERGUNTA,
        Output('fundir-pergunta-store', 'data', allow_duplicate=True),
        saida_feedback('fundir-selecao'),
        Input({'type': 'fundir-item', 'arquivo': ALL, 'tipo': ALL, 'nome': ALL}, 'n_clicks'),
        Input({'type': 'fundir-previa-item', 'arquivo': ALL, 'tipo': ALL, 'nome': ALL}, 'n_clicks'),
        Input({'type': 'fundir-x', 'arquivo': ALL}, 'value'),
        Input('fundir-nome', 'value'),
        Input('fundir-eixo', 'value'),
        State('fundir-selecao-store', 'data'),
        State('modo-fundir-store', 'data'),
        State('fundir-pergunta-store', 'data'),
        *ESTADOS_SINC,
        prevent_initial_call=True,
    )
    def interagir_fundir(_itens, _previa, _xs, nome, rotulo_eixo, selecao, ativo, perguntou, *sinc):
        if not ativo:
            raise PreventUpdate
        selecao = selecao_normalizada(estado, selecao)
        feedback = no_update
        gatilho = ctx.triggered_id

        clique = processar_cliques_padrao(ctx.inputs_list[:2])
        if clique is not None:
            feedback = _alternar_item(selecao, clique)
        elif isinstance(gatilho, dict) and gatilho.get('type') == 'fundir-x':
            feedback = _x_alterados(selecao, ctx.inputs_list[2])
            if feedback is None:
                raise PreventUpdate
        elif gatilho not in ('fundir-nome', 'fundir-eixo'):
            raise PreventUpdate

        opcoes, base = opcoes_base(selecao, sinc[1])
        sinc = _sinc(sinc[0], base, *sinc[2:])
        pergunta, perguntou_agora = no_update, no_update
        if not perguntou and sinc['modo'] != MODO_SINCRONIZAR and len(arquivos_com_time_stamp(estado, selecao)) >= 2:
            pergunta, perguntou_agora = VISIVEL, True
            feedback = Feedback.instrucao('Esses arquivos têm time stamp: concatenar os tempos ou sincronizar? '
                                          'Responda na barra de cima (dá para trocar depois no painel).')
        return (selecao, *tela(selecao, nome, rotulo_eixo, sinc), opcoes, base, pergunta, perguntou_agora,
                feedback)

    def _alternar_item(selecao, clique):
        nome_arquivo, tipo, nome = clique['arquivo'], clique['tipo'], clique['nome']
        arquivo = estado.arquivos.get(nome_arquivo)
        if arquivo is None or nome_arquivo not in selecao:
            raise PreventUpdate
        item = selecao[nome_arquivo]
        lista = item['colunas'] if tipo == 'coluna' else item['analises']
        if nome in lista:
            lista.remove(nome)
            return no_update
        if tipo == 'coluna' and nome not in colunas_de_dados(arquivo, item['eixo_x']):
            raise PreventUpdate
        if tipo == 'analise':
            if nome not in arquivo.canais_derivados:
                raise PreventUpdate
            if not analise_compativel(arquivo, nome, item['eixo_x']):
                canal = arquivo.canal_derivado(nome)
                return Feedback.aviso(
                    f"'{canal.rotulo}' foi calculada com X = '{arquivo.rotulo(canal.eixo_x)}'. "
                    f"Escolha esse X no topo da coluna de '{nome_arquivo}' para levá-la.")
        lista.append(nome)
        return no_update

    def _x_alterados(selecao, itens_dropdown):
        """
        Aplica os X que mudaram de verdade (um dropdown recém-desenhado chega
        com o mesmo valor guardado e não conta). Devolve o Feedback, ou None
        se nada mudou.
        """
        mudou, mensagens = False, []
        for item_dd in itens_dropdown:
            nome_arquivo = item_dd['id']['arquivo']
            valor = item_dd.get('value')
            item = selecao.get(nome_arquivo)
            arquivo = estado.arquivos.get(nome_arquivo)
            if item is None or arquivo is None or not valor or valor == item['eixo_x']:
                continue
            mudou = True
            item['eixo_x'] = valor
            if valor in item['colunas']:
                item['colunas'].remove(valor)
            fora = [a for a in item['analises'] if not analise_compativel(arquivo, a, valor)]
            for a in fora:
                item['analises'].remove(a)
            if fora:
                rotulos = ', '.join(f"'{arquivo.canal_derivado(a).rotulo}'" for a in fora)
                mensagens.append(f'{rotulos} saiu da prévia: foi calculada com outro X.')
        if not mudou:
            return None
        return Feedback.info(' '.join(mensagens)) if mensagens else no_update

    # ------------------------------------------------------------------
    # X comum: concatenar × sincronizar, arquivo base e a grade. Escolher o
    # base (ou "Voltar à grade do base") preenche t inicial, Δt e nº de
    # pontos com os do base; editar um deles muda só a grade.
    # ------------------------------------------------------------------
    @app.callback(
        Output('fundir-sinc', 'style'),
        Output('fundir-t0', 'value'),
        Output('fundir-dt', 'value'),
        Output('fundir-n', 'value'),
        *SAIDAS_TELA,
        Input('fundir-modo-x', 'value'),
        Input('fundir-base', 'value'),
        Input('fundir-t0', 'value'),
        Input('fundir-dt', 'value'),
        Input('fundir-n', 'value'),
        Input('fundir-grade-padrao', 'n_clicks'),
        State('fundir-selecao-store', 'data'),
        State('fundir-nome', 'value'),
        State('fundir-eixo', 'value'),
        State('modo-fundir-store', 'data'),
        prevent_initial_call=True,
    )
    def ajustar_x_comum(modo, base, t0, dt, n, _padrao, selecao, nome, rotulo_eixo, ativo):
        if not ativo:
            raise PreventUpdate
        selecao = selecao_normalizada(estado, selecao)
        gatilho = ctx.triggered_id
        valores = (no_update,) * 3
        if modo == MODO_SINCRONIZAR and (gatilho in ('fundir-base', 'fundir-grade-padrao')
                                         or (gatilho == 'fundir-modo-x' and t0 is None)):
            plano = planejar_fusao([e for e in escolhas_da_selecao(estado, selecao) if not e.vazia]) \
                if base else None
            grade = grade_do_base(plano, base)
            if grade is not None:
                t0, dt, n = grade
                valores = (t0, dt, n)
        estilo = VISIVEL_BLOCO if modo == MODO_SINCRONIZAR else ESCONDIDO
        return (estilo, *valores, *tela(selecao, nome, rotulo_eixo, _sinc(modo, base, t0, dt, n)))

    # ------------------------------------------------------------------
    # Resposta à pergunta do mago (espaço de confirmação da toolbar).
    # ------------------------------------------------------------------
    @app.callback(
        Output('fundir-modo-x', 'value'),
        PERGUNTA,
        saida_feedback('fundir-pergunta'),
        Input('fundir-resp-concatenar', 'n_clicks'),
        Input('fundir-resp-sincronizar', 'n_clicks'),
        prevent_initial_call=True,
    )
    def responder_pergunta_tempo(_concatenar, _sincronizar):
        if processar_cliques_padrao(ctx.inputs_list) is None:
            raise PreventUpdate
        if ctx.triggered_id == 'fundir-resp-sincronizar':
            return (MODO_SINCRONIZAR, ESCONDIDO, Feedback.instrucao(
                'Sincronizar: escolha o arquivo base no painel e confira a grade (t inicial, Δt, nº de pontos).'))
        return (MODO_CONCATENAR, ESCONDIDO,
                Feedback.info('Concatenar: cada arquivo leva o seu tempo, sem mudar nenhum valor.'))

    # ------------------------------------------------------------------
    # Merge: cria o arquivo, abre numa aba nova e sai do modo. O que estava
    # destacado é esquecido (o merge foi feito).
    # ------------------------------------------------------------------
    @app.callback(
        Output('aba-ativa-store', 'data', allow_duplicate=True),
        Output('fundir-selecao-store', 'data', allow_duplicate=True),
        Output('fundir-pergunta-store', 'data', allow_duplicate=True),
        *SAIDAS_DESLIGAR,
        saida_feedback('fundir-executar'),
        Output('container-grafico', 'children', allow_duplicate=True),
        Output('nova-analise', 'disabled', allow_duplicate=True),
        Output('fundir-arquivos', 'disabled', allow_duplicate=True),
        Output('aparar-dados', 'disabled', allow_duplicate=True),
        Output('excluir-dados', 'disabled', allow_duplicate=True),
        Output('nova-amostra', 'disabled', allow_duplicate=True),
        Output('exportar-grafico', 'disabled', allow_duplicate=True),
        Output('exportar-dados', 'disabled', allow_duplicate=True),
        Output('iniciar-edicao', 'disabled', allow_duplicate=True),
        Output('painel-direito', 'className', allow_duplicate=True),
        Output('painel-direito-conteudo', 'children', allow_duplicate=True),
        Output('rodape-info-arquivo', 'children', allow_duplicate=True),
        Output('rodape-alerta-badge', 'children', allow_duplicate=True),
        Output('rodape-alerta-badge', 'className', allow_duplicate=True),
        Output('rodape-alerta-popup', 'children', allow_duplicate=True),
        Input('fundir-executar', 'n_clicks'),
        State('fundir-selecao-store', 'data'),
        State('fundir-nome', 'value'),
        State('fundir-eixo', 'value'),
        State('modo-fundir-store', 'data'),
        *ESTADOS_SINC,
        prevent_initial_call=True,
    )
    def executar_fundir(n_clicks, selecao, nome, rotulo_eixo, ativo, *sinc):
        if not n_clicks or not ativo:
            raise PreventUpdate
        selecao = selecao_normalizada(estado, selecao)
        nome = (nome or '').strip()
        try:
            if nome in estado.arquivos:
                raise ValueError(f"Já existe uma aba chamada '{nome}'.")
            novo = fundir(nome, escolhas_da_selecao(estado, selecao), rotulo_eixo,
                          sincronia=sincronia_do_painel(_sinc(*sinc)))
            estado.adicionar_arquivo_fundido(novo)
        except (ValueError, KeyError) as erro:
            texto = erro.args[0] if erro.args else str(erro)
            return (no_update,) * 3 + (no_update,) * 5 + (Feedback.erro(f'Não deu para fundir: {texto}'),) \
                + (no_update,) * 15

        sem_arquivo, sem_2_arquivos, sem_grafico = estados_toolbar(estado, nome)
        origens = ', '.join(f"'{o}'" for o in novo.info['fundido_de'])
        como = ' (sincronizado)' if sincronia_do_painel(_sinc(*sinc)) else ''
        feedback = Feedback.sucesso(
            f"Arquivo '{nome}' criado a partir de {origens}{como}.",
            depois=Feedback.instrucao('Os dados de cada arquivo estão na lista ao lado, agrupados pela origem.'))
        return (nome, {}, False, *DESLIGADO, feedback,
                renderizar_area_grafico(estado),
                sem_arquivo, sem_2_arquivos, sem_grafico, sem_grafico, sem_grafico, sem_grafico,
                sem_arquivo, sem_grafico,
                classe_painel_direito(ativo=False), renderizar_painel_direito_padrao(disabled=sem_grafico),
                *obter_estado_rodape(estado, nome))
