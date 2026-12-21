"""
Callbacks de abas: trocar e fechar a aba ativa, abrir e excluir pela árvore
de arquivos, e manter a interface
(abas, lista de canais, seleção de eixos, botões da calculadora) em
sincronia com ela.
"""
from dash import ALL, Input, Output, State, ctx, no_update
from dash.exceptions import PreventUpdate

from src.callbacks._comum import (
    classe_painel_direito, estados_toolbar, processar_cliques_padrao,
)
from src.core.persistencia import ErroAoAbrir
from src.core.projeto import DIAS_NA_LIXEIRA, ErroDeProjeto
from src.gui.analises import renderizar_analises_da_aba_ativa
from src.gui.feedback import Feedback, saida_feedback
from src.gui.renderizadores import (
    renderizar_abas_estilo_chrome, renderizar_area_grafico, renderizar_calculadora_botoes,
    renderizar_colunas_da_aba_ativa, renderizar_grafico_com_fechar,
    renderizar_painel_direito_padrao, renderizar_selecao_eixos,
)
from src.gui.rodape import obter_estado_rodape


def registrar_callbacks_abas(app, estado):

    # ------------------------------------------------------------------
    # Abas ('aba-item' pra trocar, 'botao-fechar-aba' pra fechar) — os
    # dois padrão coringa, então sujeitos ao mesmo "disparo fantasma"
    # de remontagem que processar_cliques_padrao (src/callbacks/_comum.py)
    # existe pra filtrar: fechar/trocar de aba reconstrói a lista de
    # abas inteira, então clicar em QUALQUER botão de aba dispararia
    # este callback de novo sozinho sem o guard.
    # ------------------------------------------------------------------

    @app.callback(
        # Abas, lista de canais e seleção de eixos NÃO são desenhadas aqui:
        # gravar 'aba-ativa-store' dispara sincronizar_interface_por_aba
        # (logo abaixo), que desenha as três — inclusive ao fechar uma aba
        # que não é a ativa (o Dash dispara mesmo com o valor repetido).
        # Antes as três eram desenhadas duas vezes a cada clique de aba.
        Output('aba-ativa-store', 'data', allow_duplicate=True),
        saida_feedback('abas'),
        Output('nova-analise', 'disabled', allow_duplicate=True),
        Output('fundir-arquivos', 'disabled', allow_duplicate=True),
        Output('container-grafico', 'children', allow_duplicate=True),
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
        Output('modo-nova-analise-store', 'data', allow_duplicate=True),
        Output('nova-analise', 'className', allow_duplicate=True),
        Output('area-modo-nova-analise', 'style', allow_duplicate=True),
        Output('area-modo-nova-analise-edicao', 'style', allow_duplicate=True),
        Output('arvore-versao-store', 'data'),
        Input({'type': 'aba-item', 'arquivo': ALL}, 'n_clicks'),
        Input({'type': 'botao-fechar-aba', 'arquivo': ALL}, 'n_clicks'),
        Input({'type': 'arvore-abrir', 'id': ALL}, 'n_clicks'),
        Input({'type': 'arvore-excluir', 'id': ALL}, 'n_clicks'),
        Input('menu-desfazer', 'n_clicks'),
        Input('menu-refazer', 'n_clicks'),
        State('aba-ativa-store', 'data'),
        State('modo-nova-analise-store', 'data'),
        State('arvore-versao-store', 'data'),
        prevent_initial_call=True,
    )
    def gerenciar_abas(_c_item, _c_fechar, _c_abrir, _c_excluir, _c_desfazer, _c_refazer,
                       aba_ativa, modo_calculadora_ativo, versao):
        if ctx.triggered_id in ('menu-desfazer', 'menu-refazer'):
            gatilho_id = {'type': ctx.triggered_id}
        else:
            gatilho_id = processar_cliques_padrao(ctx.inputs_list)
        if gatilho_id is None:
            raise PreventUpdate

        tipo = gatilho_id.get('type')
        arquivo_alvo = gatilho_id.get('arquivo')

        mensagem = None

        def so_mensagem(feedback):
            # Nada muda nas abas nem nos modos ligados; a árvore é redesenhada.
            return (no_update, feedback) + (no_update,) * 19 + ((versao or 0) + 1,)

        try:
            if tipo == 'botao-fechar-aba':
                # Fecha só a visualização: o arquivo continua no projeto.
                estado.remover_arquivo(arquivo_alvo)
            elif tipo == 'aba-item':
                aba_ativa = arquivo_alvo
            elif tipo == 'arvore-abrir':
                if estado.aba_do_id(gatilho_id['id']) == aba_ativa and aba_ativa is not None:
                    raise PreventUpdate          # já está na tela
                aba_ativa = estado.abrir_do_projeto(gatilho_id['id'])
            elif tipo in ('menu-desfazer', 'menu-refazer'):
                # Desfazer/Refazer: o arquivo da aba volta (ou avança) um
                # passo e a aba é redesenhada como numa troca de aba (os
                # modos ligados se desligam, como ao trocar de aba).
                refazer = tipo == 'menu-refazer'
                if aba_ativa not in estado.arquivos:
                    return so_mensagem(Feedback.info('Nenhum arquivo aberto para desfazer.'))
                feito = estado.refazer(aba_ativa) if refazer else estado.desfazer(aba_ativa)
                if not feito:
                    return so_mensagem(Feedback.info(
                        'Nada para refazer.' if refazer else 'Nada para desfazer neste arquivo.'))
                restam = estado.pode_refazer(aba_ativa) if refazer else estado.pode_desfazer(aba_ativa)
                acao = 'Refeito' if refazer else 'Desfeito'
                mensagem = Feedback.info(f"{acao}: '{aba_ativa}' {'avançou' if refazer else 'voltou'} um passo "
                                         f"({restam} {'para refazer' if refazer else 'para desfazer'}).")
            elif tipo == 'arvore-excluir':
                abertas_antes = set(estado.arquivos)
                nome, juntos = estado.excluir_do_projeto(gatilho_id['id'])
                junto = f' (com {juntos} arquivo{"s" if juntos > 1 else ""} debaixo dele)' if juntos else ''
                mensagem = Feedback.info(
                    f"'{nome}'{junto} foi para a Lixeira. Dá para restaurar por {DIAS_NA_LIXEIRA} dias.")
                if set(estado.arquivos) == abertas_antes:
                    return so_mensagem(mensagem)
            else:
                raise PreventUpdate
        except (ErroDeProjeto, ErroAoAbrir) as erro:
            return so_mensagem(Feedback.erro(str(erro)))
        except OSError:
            return so_mensagem(Feedback.erro('Não foi possível gravar o projeto. A aba continua aberta.'))

        if aba_ativa not in estado.arquivos:
            # A aba fechada era a ativa — escolhe a última restante
            # (ou None, se não sobrar nenhuma).
            aba_ativa = next(reversed(estado.arquivos), None)

        # Trocar/fechar aba cancela a "próxima instrução" pendente de uma
        # mensagem temporária da aba anterior (Feedback.manter()).
        if mensagem is not None:
            feedback = mensagem
        elif estado.arquivos:
            feedback = Feedback.manter()
        else:
            feedback = Feedback.instrucao('Nenhum arquivo aberto. Abra um em Arquivos do projeto, '
                                          'na barra da esquerda, ou carregue um novo.')

        # A área central precisa refletir o estado de VERDADE da nova
        # aba ativa — se ela já tinha um gráfico gerado antes (o
        # usuário só trocou de aba e voltou), mostra ELE de novo, não a
        # grade de opções do zero.
        arquivo_ativo = estado.arquivos.get(aba_ativa) if aba_ativa else None
        if arquivo_ativo and arquivo_ativo.grafico_gerado and arquivo_ativo.figura is not None:
            area_grafico = renderizar_grafico_com_fechar(arquivo_ativo.figura)
        else:
            area_grafico = renderizar_area_grafico(estado)

        sem_arquivo, sem_2_arquivos, sem_grafico_da_aba = estados_toolbar(estado, aba_ativa)

        # Trocar/fechar aba SEMPRE desliga o modo 'Nova Análise' se
        # estava ligado — mesmo princípio já aplicado ao painel de
        # edição logo abaixo ('classe_painel_direito(ativo=False)'):
        # o estado da calculadora (expressão em andamento, colunas do
        # teclado) é sobre UM arquivo específico, não faz sentido
        # continuar mostrando numa aba DIFERENTE. Sem isto, fechar o
        # arquivo com a calculadora aberta deixava a barra e o teclado
        # visíveis e o botão 'nova-analise' preso no visual "ativo".
        if modo_calculadora_ativo:
            modo_novo = False
            classe_botao_calc = 'toolbar-upload'
            estilo_area_calc = {'display': 'none'}
            estilo_area_edicao = {'display': 'none'}
        else:
            modo_novo = no_update
            classe_botao_calc = no_update
            estilo_area_calc = no_update
            estilo_area_edicao = no_update

        return (aba_ativa,
                feedback, sem_arquivo, sem_2_arquivos, area_grafico,
                sem_grafico_da_aba, sem_grafico_da_aba, sem_grafico_da_aba, sem_grafico_da_aba, sem_arquivo,
                sem_grafico_da_aba,
                classe_painel_direito(ativo=False),
                renderizar_painel_direito_padrao(disabled=sem_grafico_da_aba),
                # Trocar/fechar aba muda qual arquivo é "o ativo": info, badge
                # e popup do rodapé precisam refletir a NOVA aba.
                *obter_estado_rodape(estado, aba_ativa),
                modo_novo, classe_botao_calc, estilo_area_calc, estilo_area_edicao, no_update)

    @app.callback(
        Output('container-abas-chrome', 'children', allow_duplicate=True),
        Output('lista-canais-aba', 'children', allow_duplicate=True),
        Output('selecao-eixos-container', 'children', allow_duplicate=True),
        Output('area-modo-nova-analise-edicao', 'children', allow_duplicate=True),
        Output('lista-analises-aba', 'children', allow_duplicate=True),
        Input('aba-ativa-store', 'data'),
        State('modo-nova-analise-store', 'data'),
        prevent_initial_call=True,
    )
    def sincronizar_interface_por_aba(aba_ativa, modo_calculadora_ativo):
        # Os botões de COLUNA da calculadora (grupo 'Colunas', ver
        # renderizar_calculadora_botoes) dependem de qual arquivo está
        # ativo — sem isto, trocar de aba com o modo 'Nova Análise'
        # ligado deixava o painel de edição mostrando as colunas do
        # arquivo ANTERIOR, mesmo já estando noutra aba.
        estado.aba_ativa = aba_ativa
        botoes_calculadora = no_update
        if modo_calculadora_ativo:
            botoes_calculadora = renderizar_calculadora_botoes(estado, aba_ativa)
        return (renderizar_abas_estilo_chrome(estado, aba_ativa), renderizar_colunas_da_aba_ativa(estado, aba_ativa),
                renderizar_selecao_eixos(estado, aba_ativa),
                botoes_calculadora, renderizar_analises_da_aba_ativa(estado, aba_ativa))
