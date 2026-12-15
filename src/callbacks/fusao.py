"""
Callbacks do modo Merge (botão 'fundir-arquivos' da toolbar).

Liga/desliga o modo (a área central vira a tela do merge e o painel direito
o auxiliar de configurações), destaca/tira itens clicando nas colunas dos
arquivos ou na prévia, troca o X de cada arquivo, e o botão Merge (no pé da
prévia) cria o arquivo novo, que abre numa aba própria.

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
from src.core.fusao import fundir
from src.gui.feedback import Feedback, saida_feedback
from src.gui.fusao import (
    NOME_PADRAO, analise_compativel, colunas_de_dados, escolhas_da_selecao, merge_desligado,
    renderizar_colunas_fundir, renderizar_previa_fundir, renderizar_resumo_fundir,
    selecao_normalizada,
)
from src.gui.renderizadores import renderizar_area_grafico, renderizar_painel_direito_padrao
from src.gui.rodape import obter_estado_rodape

ESCONDIDO = {'display': 'none'}
VISIVEL = {'display': 'flex'}
CLASSE_BOTAO_TOOLBAR = 'toolbar-upload'

# Tudo o que a tela do merge mostra e depende da seleção.
SAIDAS_TELA = (
    Output('fundir-colunas', 'children', allow_duplicate=True),
    Output('fundir-previa-lista', 'children', allow_duplicate=True),
    Output('fundir-resumo', 'children', allow_duplicate=True),
    Output('fundir-executar', 'disabled', allow_duplicate=True),
)

SAIDAS_DESLIGAR = (
    Output('modo-fundir-store', 'data', allow_duplicate=True),
    Output('fundir-arquivos', 'className', allow_duplicate=True),
    Output('area-modo-fundir', 'style', allow_duplicate=True),
    Output('area-modo-fundir-edicao', 'style', allow_duplicate=True),
)
DESLIGADO = (False, CLASSE_BOTAO_TOOLBAR, ESCONDIDO, ESCONDIDO)


def registrar_callbacks_fusao(app, estado):

    def tela(selecao, nome, rotulo_eixo):
        return (renderizar_colunas_fundir(estado, selecao),
                renderizar_previa_fundir(estado, selecao, nome, rotulo_eixo),
                renderizar_resumo_fundir(estado, selecao, nome, rotulo_eixo),
                merge_desligado(estado, selecao, nome, rotulo_eixo))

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
        prevent_initial_call=True,
    )
    def alternar_modo_fundir(n_clicks, ativo, analise_ativa, selecao, nome, rotulo_eixo):
        if not n_clicks:
            raise PreventUpdate
        if ativo:
            return (*DESLIGADO, no_update, no_update, *(no_update,) * 4,
                    Feedback.info('Merge desligado. O que estava destacado fica guardado.'),
                    *(no_update,) * 4)

        selecao = selecao_normalizada(estado, selecao)
        nome = (nome or '').strip()
        if not nome or nome in estado.arquivos:
            nome = estado.nome_livre(NOME_PADRAO)
        desligar_analise = (False, CLASSE_BOTAO_TOOLBAR, ESCONDIDO, ESCONDIDO) if analise_ativa \
            else (no_update,) * 4
        feedback = Feedback.instrucao(
            'Merge: clique nos dados e análises de cada arquivo para levá-los ao arquivo novo.')
        return (True, CLASSE_BOTAO_TOOLBAR + ' ativo', VISIVEL, VISIVEL, selecao, nome,
                *tela(selecao, nome, rotulo_eixo), feedback, *desligar_analise)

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
    # só atualizam a prévia e o resumo.
    # ------------------------------------------------------------------
    @app.callback(
        Output('fundir-selecao-store', 'data', allow_duplicate=True),
        *SAIDAS_TELA,
        saida_feedback('fundir-selecao'),
        Input({'type': 'fundir-item', 'arquivo': ALL, 'tipo': ALL, 'nome': ALL}, 'n_clicks'),
        Input({'type': 'fundir-previa-item', 'arquivo': ALL, 'tipo': ALL, 'nome': ALL}, 'n_clicks'),
        Input({'type': 'fundir-x', 'arquivo': ALL}, 'value'),
        Input('fundir-nome', 'value'),
        Input('fundir-eixo', 'value'),
        State('fundir-selecao-store', 'data'),
        State('modo-fundir-store', 'data'),
        prevent_initial_call=True,
    )
    def interagir_fundir(_itens, _previa, _xs, nome, rotulo_eixo, selecao, ativo):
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

        return (selecao, *tela(selecao, nome, rotulo_eixo), feedback)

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
    # Merge: cria o arquivo, abre numa aba nova e sai do modo. O que estava
    # destacado é esquecido (o merge foi feito).
    # ------------------------------------------------------------------
    @app.callback(
        Output('aba-ativa-store', 'data', allow_duplicate=True),
        Output('fundir-selecao-store', 'data', allow_duplicate=True),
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
        prevent_initial_call=True,
    )
    def executar_fundir(n_clicks, selecao, nome, rotulo_eixo, ativo):
        if not n_clicks or not ativo:
            raise PreventUpdate
        selecao = selecao_normalizada(estado, selecao)
        nome = (nome or '').strip()
        try:
            if nome in estado.arquivos:
                raise ValueError(f"Já existe uma aba chamada '{nome}'.")
            novo = fundir(nome, escolhas_da_selecao(estado, selecao), rotulo_eixo)
            estado.adicionar_arquivo_fundido(novo)
        except (ValueError, KeyError) as erro:
            texto = erro.args[0] if erro.args else str(erro)
            return (no_update, no_update, *(no_update,) * 4, Feedback.erro(f'Não deu para fundir: {texto}'),
                    *(no_update,) * 15)

        sem_arquivo, sem_2_arquivos, sem_grafico = estados_toolbar(estado, nome)
        origens = ', '.join(f"'{o}'" for o in novo.info['fundido_de'])
        feedback = Feedback.sucesso(
            f"Arquivo '{nome}' criado a partir de {origens}.",
            depois=Feedback.instrucao('Os dados de cada arquivo estão na lista ao lado, agrupados pela origem.'))
        return (nome, {}, *DESLIGADO, feedback,
                renderizar_area_grafico(estado),
                sem_arquivo, sem_2_arquivos, sem_grafico, sem_grafico, sem_grafico, sem_grafico,
                sem_arquivo, sem_grafico,
                classe_painel_direito(ativo=False), renderizar_painel_direito_padrao(disabled=sem_grafico),
                *obter_estado_rodape(estado, nome))
