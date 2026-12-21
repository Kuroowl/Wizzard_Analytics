from dash import dcc, html

from src.gui.amostragem import renderizar_amostragem_barra
from src.gui.analises import renderizar_analises_da_aba_ativa
from src.gui.arvore_arquivos import montar_barra_arquivos
from src.gui.exportar import renderizar_painel_exportar
from src.gui.salvar_imagem import montar_visualizador, renderizar_painel_salvar
from src.gui.components import ICONE_CASA, LOGO_SVG, TAMANHO_LOGO, icone, icone_colorido
from src.gui.fusao import renderizar_area_fundir, renderizar_painel_fundir
from src.gui.renderizadores import (
    renderizar_abas_estilo_chrome, renderizar_area_grafico, renderizar_colunas_da_aba_ativa,
    renderizar_grafico_com_fechar, renderizar_painel_direito_padrao, renderizar_selecao_eixos,
)
from src.gui.rodape import montar_rodape



def _item_menu(texto, acao=None, em_breve=None, id=None, atalho=None, apagado=False):
    """
    Um item de menu da barra do topo. Com 'acao', o clique é tratado no
    navegador (scripts_js.py: data-acao). Com 'em_breve', fica desabilitado
    e a dica conta o que vai ser.
    """
    props = {'data-acao': acao} if acao else {}
    if id:
        props['id'] = id
    conteudo = [html.Span(texto), html.Span(atalho, className='menubar-atalho')] if atalho else texto
    return html.Button(conteudo, className='menubar-opcao', disabled=bool(em_breve) or apagado,
                       title=f'Em breve: {em_breve}' if em_breve else None, n_clicks=0, **props)


def _menu_editar():
    """
    Menu Editar. Desfazer/Refazer valem para o arquivo da aba ativa
    (EstadoApp.desfazer/refazer); o clique vai para gerenciar_abas, que
    redesenha a aba como numa troca de aba. Ctrl+Z / Ctrl+Y (e Ctrl+Shift+Z)
    clicam nestes botões (scripts_js.py), fora dos campos de texto.
    """
    return html.Div(className='menubar-menu', children=[
        html.Button('Editar', className='menubar-item', n_clicks=0, **{'aria-haspopup': 'true'}),
        html.Div(className='menubar-lista', role='menu', children=[
            # Começam apagados; cada resposta do servidor diz se há passo
            # (cabeçalho X-Desfazer, sessoes.py) e o navegador acende.
            _item_menu('Desfazer', id='menu-desfazer', atalho='Ctrl+Z', apagado=True),
            _item_menu('Refazer', id='menu-refazer', atalho='Ctrl+Y', apagado=True),
        ]),
    ])


def _menu_arquivo():
    """
    Menu Arquivo. Abre e fecha só no navegador (scripts_js.py). 'Carregar
    arquivo' e 'Baixar' acionam os botões da barra de ferramentas
    (upload-arquivo e exportar-dados), então fazem exatamente o mesmo,
    inclusive ficar desabilitado quando o botão está.
    """
    return html.Div(className='menubar-menu', children=[
        html.Button('Arquivo', className='menubar-item', n_clicks=0, **{'aria-haspopup': 'true'}),
        html.Div(className='menubar-lista', role='menu', children=[
            _item_menu('Novo arquivo em branco', em_breve='criar um arquivo e montar os dados à mão'),
            _item_menu('Nova pasta', em_breve='pastas dentro do projeto'),
            html.Div(className='menubar-separador'),
            _item_menu('Carregar arquivo', acao='carregar'),
            _item_menu('Baixar', acao='baixar'),
            html.Div(className='menubar-separador'),
            _item_menu('Configurações', em_breve='configurações do Wizard'),
        ]),
    ])

def montar_layout(estado):
    """
    Monta a árvore de componentes do app. Os estados iniciais de habilitação
    dos botões são calculados a partir de 'estado' (em vez de fixos): a
    página é montada a cada carregamento, com as abas do projeto como
    estavam — é assim que o F5 volta ao mesmo ponto. Os modos (Nova Análise,
    Nova Amostragem, Merge) voltam desligados.
    """
    aba_ativa = estado.aba_ativa if estado.aba_ativa in estado.arquivos else None
    arquivo_ativo = estado.arquivos.get(aba_ativa)
    sem_arquivo = len(estado.arquivos) == 0
    menos_de_2_arquivos = len(estado.arquivos) < 2
    # Mesmos critérios de estados_toolbar (src/callbacks/_comum.py).
    sem_grafico = not (arquivo_ativo and arquivo_ativo.grafico_gerado)

    return html.Div(className='app-shell', children=[
        dcc.Store(id='aba-ativa-store', data=aba_ativa),
        # Árvore de arquivos (src/callbacks/arvore_arquivos.py): painel aberto
        # (guardado no navegador), arquivo sendo renomeado (id), Lixeira
        # aberta, e um contador que pede para redesenhá-la.
        dcc.Store(id='arvore-aberta-store', data=False, storage_type='local'),
        dcc.Store(id='arvore-edicao-store', data=None),
        dcc.Store(id='lixeira-aberta-store', data=False),
        dcc.Store(id='arvore-recolhidos-store', data=[], storage_type='local'),   # ids com os filhos recolhidos
        dcc.Store(id='arvore-versao-store', data=0),
        # Salvar gráfico (src/callbacks/salvar_imagem.py): modo ligado, e a
        # imagem que o navegador gerou, a caminho do projeto.
        dcc.Store(id='modo-salvar-store', data=False),
        dcc.Store(id='salvar-imagem-store', data=None),
        dcc.Store(id='modo-exportar-store', data=False),
        montar_visualizador(),
        # Espelha 'edicao-curva-dado'.value. Existe sempre (diferente do
        # dropdown, que só nasce quando o painel de edição está aberto) —
        # é isso que permite ler a curva em edição como State em callbacks
        # que disparam independente do painel estar aberto (ver
        # gerenciar_selecao_canais em callbacks.py), sem cair no erro
        # "A nonexistent object was used in an State of a Dash callback".
        dcc.Store(id='edicao-curva-dado-atual', data=None),

        # 'canal-em-edicao-store': None enquanto nenhum canal está sendo
        # renomeado; vira {'arquivo': <aba>, 'coluna': <nome_interno>}
        # entre o clique no lápis (✏️, ver alternar_edicao_canal em
        # callbacks.py) e a confirmação (Enter ou clicar fora, ver
        # confirmar_edicao_canal) — é isso que diz pra
        # renderizar_colunas_da_aba_ativa (renderizadores.py) qual linha
        # específica da lista deve nascer com um <input> editável no
        # lugar do rótulo estático, em vez de precisar reconstruir a
        # lista inteira num modo "tudo editável".
        dcc.Store(id='canal-em-edicao-store', data=None),
        # Mesma ideia, pras análises de 'Análises do arquivo:':
        # {'arquivo': <aba>, 'canal': <nome interno>} enquanto renomeia.
        dcc.Store(id='analise-em-edicao-store', data=None),

        # 'modo-nova-analise-store': True/False — 'Nova análise' na
        # toolbar deixou de ser um dcc.Upload (nunca esteve de fato
        # conectado a nenhum callback de 'contents', então clicar nele
        # só abria o seletor de arquivo do sistema à toa — ver
        # ao_fazer_upload em callbacks.py, que só reage a
        # 'upload-arquivo') e virou um BOTÃO DE LIGA/DESLIGA: um modo de
        # trabalho alternativo, onde a área central e o painel de
        # edição saem de cena (cobertos por uma camada opaca própria,
        # com watermark de analysis.svg/gear.svg) sem que nada por
        # baixo seja destruído — o gráfico e a edição continuam
        # exatamente como estavam (são 'propriedade do objeto', não
        # precisam de nenhum Store à parte pra isso), só ficam
        # temporariamente encobertos. Ver alternar_modo_nova_analise em
        # callbacks.py.
        dcc.Store(id='modo-nova-analise-store', data=False),

        # 'calc-expressao-store': lista de TOKENS da calculadora do modo
        # 'Nova Análise' (ver renderizar_calculadora, renderizadores.py,
        # e a barra de cálculo dentro de 'area-modo-nova-analise').
        # Cada token é {'display': <texto mostrado na barra>, 'codigo':
        # <fragmento de expressão Python de verdade, usado só na hora
        # de avaliar>} — os dois SEPARADOS de propósito: um botão de
        # coluna mostra o RÓTULO (ex: 'Vazão de entrada') mas o código
        # de verdade referencia a coluna por 'nome_interno' via um
        # dicionário seguro ('col["Vazao_s"]', nunca o nome bruto
        # solto na expressão — ver _avaliar_expressao_calculadora em
        # callbacks.py), então rótulos com espaço/acento/caractere
        # especial nunca quebram a avaliação. Uma LISTA (não uma string
        # só) também permite 'Apagar' (⌫) remover só o ÚLTIMO token
        # inteiro (um nome de coluna inteiro, uma função inteira como
        # 'sin(') em vez de um caractere por vez.
        dcc.Store(id='calc-expressao-store', data=[]),

        # Nova Amostragem: modo ligado/desligado e a operação escolhida na
        # barra ('downsampling' | 'media_movel' | 'ajuste_polinomial' | None).
        # Ver src/callbacks/nova_amostragem.py.
        dcc.Store(id='modo-nova-amostragem-store', data=False),
        dcc.Store(id='amostragem-operacao-store', data=None),
        # De onde a próxima operação parte e o que está selecionado na
        # árvore: {'canal_y', 'pai', 'selecionado', 'recalculando'} — ver
        # src/gui/amostragem.py. Sobrevive aos redesenhos do painel.
        dcc.Store(id='amostragem-contexto-store', data=None),

        # Merge (Fundir arquivos): modo ligado/desligado e o que está
        # destacado ({arquivo: {'eixo_x', 'colunas', 'analises'}}) — a
        # seleção sobrevive a sair e voltar ao modo. Ver src/callbacks/fusao.py.
        dcc.Store(id='modo-fundir-store', data=False),
        dcc.Store(id='fundir-selecao-store', data={}),
        # Se a pergunta do mago sobre o time stamp (concatenar × sincronizar)
        # já apareceu neste merge — ela aparece uma vez só.
        dcc.Store(id='fundir-pergunta-store', data=False),

        # 'corte-selecao-store': None enquanto nenhuma seleção de corte
        # está em andamento; durante 'Aparar dados' (e, no futuro,
        # 'Excluir dados' — mesma mecânica, ver aparar_dados/excluir_dados
        # em src/core/operations/sampling.py), guarda
        # {'tipo': 'aparar', 'aba': <arquivo>, 'primeiro': <x ou None>,
        # 'segundo': <x ou None>} — ver iniciar_selecao_corte/
        # registrar_clique_corte/confirmar_corte/cancelar_corte em
        # callbacks.py.
        dcc.Store(id='corte-selecao-store', data=None),
        # Ponte entre o clique real do usuário NO GRÁFICO (capturado via
        # JS puro — iniciarSelecaoCorte em scripts_js.py, que já resolve
        # pixel -> valor de dado usando o range atual do eixo, sem
        # round-trip nenhum pro servidor só pra isso) e um callback Dash
        # de verdade: o JS escreve o valor aqui (mesmo truque de setter
        # nativo + evento 'input' usado no seletor de cor) e
        # registrar_clique_corte (callbacks.py) reage a isso como um
        # Input comum. Fica escondido — não é um campo que o usuário
        # preenche à mão.
        dcc.Input(id='corte-clique-x', type='number', value=None, style={'display': 'none'}),
        # Mesma ponte, pra tecla Esc: o JS incrementa este contador
        # quando Esc é pressionado COM um corte em andamento, e
        # cancelar_corte (src/callbacks/corte.py) reage a isso.
        dcc.Input(id='corte-tecla-esc', type='number', value=None, style={'display': 'none'}),
        # Mesma ponte JS -> Dash de 'corte-clique-x', só que pro
        # ARRASTE das linhas de corte já confirmadas (só liberado
        # depois do 2º clique — ver 'arrastavel' em aplicar_guias_corte,
        # plotter.py) — um campo pra cada linha (não dá pra reaproveitar
        # um só: precisa saber QUAL corte moveu, e o nome do campo já
        # resolve isso sem precisar mandar um índice à parte). Ver
        # 'plotly_relayout' em iniciarSelecaoCorte (scripts_js.py) e
        # arrastar_corte (callbacks.py).
        dcc.Input(id='corte-arraste-primeiro', type='number', value=None, style={'display': 'none'}),
        dcc.Input(id='corte-arraste-segundo', type='number', value=None, style={'display': 'none'}),

        html.Div(className='menubar', children=[
            # Logo; com o mouse em cima vira a casinha (CSS). Leva para a lista de projetos.
            html.A([icone_colorido(LOGO_SVG, tamanho=TAMANHO_LOGO), icone(ICONE_CASA, tamanho=TAMANHO_LOGO)],
                   href='/', className='menubar-projetos', title='Voltar para a lista de projetos',
                   **{'aria-label': 'Voltar para a lista de projetos'}),
            _menu_arquivo(),
            _menu_editar(),
            html.Span('Ajuda', className='menubar-item'),
            html.Span(estado.projeto.info.titulo if estado.projeto else '', className='menubar-projeto'),
            # Escrito pelo navegador a cada resposta (cabeçalho X-Salvo, ver
            # scripts_js.py e src/gui/sessoes.py).
            html.Span(id='menubar-salvo', className='menubar-salvo'),
        ]),

        html.Div(className='toolbar', children=[
            html.Div(id='toolbar-icones', className='toolbar-icones', children=[
                dcc.Upload(
                    id='upload-arquivo',
                    children=html.Div([icone_colorido('AddFile_icon.png'), html.Span('Carregar arquivo', className='toolbar-tooltip')]),
                    className='toolbar-upload',
                    multiple=False,
                ),
                # 'aparar-dados'/'excluir-dados' são html.Button (não
                # dcc.Upload como os outros) — precisam de um clique DE
                # VERDADE (n_clicks) pra entrar no modo de seleção no
                # gráfico; um dcc.Upload abriria o seletor de arquivo
                # nativo do sistema, o que não faz sentido nenhum aqui.
                # Os dois usam o MESMO fluxo de 2 cliques (ver
                # iniciar_selecao_corte, callbacks.py) — só muda o
                # 'tipo' gravado em 'corte-selecao-store' e, por
                # tabela, onde a hachura aparece e qual operação de
                # dados roda no fim (aparar_dados vs excluir_dados,
                # src/core/operations/sampling.py).
                html.Button(
                    id='aparar-dados',
                    children=html.Div([icone_colorido('TrimData_icon.png'), html.Span('Aparar dados', className='toolbar-tooltip')]),
                    className='toolbar-upload', disabled=sem_grafico, n_clicks=0,
                ),
                html.Button(
                    id='excluir-dados',
                    children=html.Div([icone_colorido('CutData_icon.png'), html.Span('Excluir dados', className='toolbar-tooltip')]),
                    className='toolbar-upload', disabled=sem_grafico, n_clicks=0,
                ),
                # 'nova-analise' era um dcc.Upload, mas NUNCA esteve
                # ligado a nenhum callback de 'contents' (só
                # 'upload-arquivo' é — ver ao_fazer_upload,
                # callbacks.py) — clicar nele só abria o seletor de
                # arquivo do sistema sem fazer nada com o resultado.
                # Virou um <button> de verdade (mesmo motivo de
                # 'aparar-dados'/'excluir-dados' acima: precisa de
                # 'n_clicks' de verdade) porque agora é um LIGA/DESLIGA
                # — ver alternar_modo_nova_analise em callbacks.py, que
                # cobre a área central e o painel de edição com uma
                # camada própria (analysis.svg / gear.svg) enquanto
                # este modo está ativo. A classe 'ativo' (ver
                # icon_menu.css) dá o visual "pressionado".
                html.Button(
                    id='nova-analise',
                    children=html.Div([icone_colorido('NewAnalysis_icon.png'), html.Span('Nova análise', className='toolbar-tooltip')]),
                    className='toolbar-upload', disabled=sem_arquivo, n_clicks=0,
                ),
                # Liga/desliga, como 'nova-analise'. Depende do GRÁFICO da
                # aba ativa (as operações partem do X e dos Y desenhados),
                # não só de existir arquivo — ver estados_toolbar.
                html.Button(
                    id='nova-amostra',
                    children=html.Div([icone_colorido('SampleData_icon.png'), html.Span('Nova Amostragem', className='toolbar-tooltip')]),
                    className='toolbar-upload', disabled=sem_grafico, n_clicks=0,
                ),
                # Liga/desliga o modo Merge (era um dcc.Upload que só abria o
                # seletor de arquivos do sistema). Ver src/callbacks/fusao.py.
                html.Button(
                    id='fundir-arquivos',
                    children=html.Div([icone_colorido('MergeData_icon.png'), html.Span('Fundir arquivos', className='toolbar-tooltip')]),
                    className='toolbar-upload', disabled=menos_de_2_arquivos, n_clicks=0,
                ),
                # Liga/desliga o modo Salvar gráfico: imagem PNG/JPG no tamanho
                # escolhido (era um dcc.Upload que só abria o seletor de
                # arquivos). Ver src/callbacks/salvar_imagem.py.
                html.Button(
                    id='exportar-grafico',
                    children=html.Div([icone_colorido('ExportGraph_icon.png'), html.Span('Salvar gráfico', className='toolbar-tooltip')]),
                    className='toolbar-upload', disabled=sem_grafico, n_clicks=0,
                ),
                # Liga/desliga o modo Exportar dados: escolher arquivos do
                # projeto, versão e formato. Ver src/callbacks/exportar.py.
                html.Button(
                    id='exportar-dados',
                    children=html.Div([icone_colorido('ExportData_icon.png'), html.Span('Exportar dados', className='toolbar-tooltip')]),
                    className='toolbar-upload', disabled=sem_arquivo, n_clicks=0,
                ),
            ]),

            # Prompt 'Confirmar seleção?' — nasce escondido
            # (style display:none; ver iniciar_selecao_corte/
            # registrar_clique_corte em callbacks.py, que só o revela
            # depois do SEGUNDO clique no gráfico, quando os dois cortes
            # já estão marcados). Fica ao lado dos ícones (não no
            # rodapé) porque é uma decisão sobre a AÇÃO da toolbar que
            # está em andamento, não uma mensagem passageira do mago.
            html.Div(
                id='toolbar-confirmacao-corte',
                className='toolbar-confirmacao',
                style={'display': 'none'},
                children=[
                    # Barra de "algo está acontecendo" — mesmo padrão
                    # visual da barra do rodapé (reaproveita as classes
                    # 'rodape-carregando'/'rodape-concluido'), mas quem
                    # dispara ela agora é a PRÓPRIA transição deste
                    # 'style.display' pra 'flex' (ver
                    # iniciarBarraCarregamentoToolbar em scripts_js.py) —
                    # não mais o carregamento do Dash. Fica ATRÁS do
                    # grupo mago/texto/botões (position:absolute + o
                    # grupo com z-index implícito por cima via
                    # 'position: relative').
                    html.Div(id='toolbar-confirmacao-progresso', className='toolbar-confirmacao-progresso'),
                    # Mago + texto + botões agrupados num wrapper só —
                    # é ELE (não cada filho individualmente) que o JS
                    # esconde por um instante assim que o prompt aparece
                    # e revela só depois da barra "carregar" (ver
                    # '.toolbar-confirmacao-conteudo' em icon_menu.css),
                    # pra a barra chamar atenção PRIMEIRO, antes do
                    # usuário ler a pergunta.
                    html.Div(
                        className='toolbar-confirmacao-conteudo',
                        children=[
                            html.Span('🧙‍♂️', className='toolbar-confirmacao-mago'),
                            html.Span('Confirmar seleção?', className='toolbar-confirmacao-texto'),
                            html.Button('✓', id='corte-confirmar', className='toolbar-confirmacao-btn confirmar', n_clicks=0, title='Confirmar'),
                            html.Button('✕', id='corte-cancelar', className='toolbar-confirmacao-btn cancelar', n_clicks=0, title='Cancelar'),
                        ],
                    ),
                ],
            ),

            # Aviso do mago no Merge (mesmo espaço e mesmo surgimento do
            # 'Confirmar seleção?', com a barra de progresso): arquivos com
            # time stamp — explica onde escolher, no painel direito, entre
            # concatenar e sincronizar os tempos, e a diferença. O ✕ fecha.
            # Ver src/callbacks/fusao.py.
            html.Div(
                id='toolbar-pergunta-fundir',
                className='toolbar-confirmacao',
                style={'display': 'none'},
                children=[
                    html.Div(id='toolbar-pergunta-fundir-progresso', className='toolbar-confirmacao-progresso'),
                    html.Div(
                        className='toolbar-confirmacao-conteudo',
                        children=[
                            html.Span('🧙‍♂️', className='toolbar-confirmacao-mago'),
                            html.Div(className='toolbar-aviso-texto', children=[
                                html.Div('Arquivos com time stamp: escolha no painel à direita, em "X comum".',
                                         className='toolbar-confirmacao-texto'),
                                html.Div('Concatenar: cada um com o seu tempo · Sincronizar: grade comum, '
                                         'para contas entre arquivos.',
                                         className='toolbar-confirmacao-texto toolbar-aviso-detalhe'),
                            ]),
                            html.Button('✕', id='fundir-aviso-fechar', className='toolbar-confirmacao-btn cancelar',
                                        n_clicks=0, title='Fechar o aviso'),
                        ],
                    ),
                ],
            ),
        ]),

        html.Div(className='corpo', children=[

            *montar_barra_arquivos(estado),

            html.Div(id='sidebar-principal', className='sidebar', children=[
                html.Div(className='abas-wrapper', children=[
                    html.Button('‹', id='aba-nav-esquerda', className='aba-nav-btn', n_clicks=0),
                    html.Div(id='container-abas-chrome', className='tabs-chrome-container',
                             children=renderizar_abas_estilo_chrome(estado, aba_ativa)),
                    html.Button('›', id='aba-nav-direita', className='aba-nav-btn', n_clicks=0),
                ]),
                # Slots de atribuição manual de eixo X/Y do botão
                # 'Plotar Seleção' (era 'Gerar Série Temporal') — ver
                # renderizar_selecao_eixos, renderizadores.py, e
                # gerenciar_atribuicao_eixos, callbacks.py. Nasce VAZIO
                # e continua vazio até 'Plotar Seleção' ser clicado
                # pelo menos uma vez nesta aba (pedido explícito) —
                # 'renderizar_selecao_eixos' já devolve [] sozinha
                # nesse caso, incluindo o título 'Variáveis do
                # gráfico:' (mesmo estilo de 'Dados do arquivo:' logo
                # abaixo). Fica ACIMA da lista de colunas de propósito:
                # é o primeiro lugar que o olho encontra, antes das
                # colunas ainda não atribuídas.
                html.Div(id='selecao-eixos-container', children=renderizar_selecao_eixos(estado, aba_ativa)),
                html.Div('Dados do arquivo:', className='sidebar-secao-titulo'),
                html.Div(id='lista-canais-aba', className='menu-canais-container',
                         children=renderizar_colunas_da_aba_ativa(estado, aba_ativa)),
                # 'Análises do arquivo:' — análises da Nova Amostragem que
                # viraram canal (Add). Some quando não há nenhuma. Ver
                # src/gui/analises.py e src/callbacks/analises.py.
                html.Div(id='lista-analises-aba', className='menu-analises-container',
                         children=renderizar_analises_da_aba_ativa(estado, aba_ativa)),
            ]),

            html.Div(id='divisor-resize', className='divisor-resize'),

            # id='centro-grafico' — coluna com DUAS áreas:
            #   1) '#area-modo-nova-analise' (topo) — a barra de cálculo
            #      da Nova Análise; só aparece com o modo LIGADO e ocupa
            #      só a própria altura.
            #   2) '#area-grafico-normal' — o gráfico de sempre, SEMPRE
            #      visível e funcionando (clicar nos canais da esquerda
            #      atualiza ele, com ou sem Nova Análise). Ocupa o resto.
            # Histórico: numa versão anterior o gráfico era escondido e a
            # Nova Análise mostrava só uma miniatura estática dele, porque
            # a primeira tentativa de encaixar a barra junto do gráfico
            # não aparecia na tela. A causa era o '.area-grafico-container'
            # (position:absolute; inset:0) se ancorar no '.centro' inteiro
            # e cobrir a barra; agora ele se ancora no '#area-grafico-
            # normal' (position:relative), que fica abaixo dela.
            html.Div(id='centro-grafico', className='centro', children=[
                # Barra de cálculo da Nova Análise: fica EM CIMA do gráfico
                # e só ocupa a própria altura; o gráfico continua visível e
                # funcionando embaixo (ver '.centro' em central_menu.css).
                html.Div(
                    id='area-modo-nova-analise', className='area-modo-nova-analise-completa',
                    style={'display': 'none'},
                ),
                # Barra de operações da Nova Amostragem: mesmo lugar e mesma
                # ideia da barra da Nova Análise (os dois modos nunca ficam
                # ligados juntos). Montada uma vez aqui, nunca reconstruída.
                html.Div(
                    id='area-modo-nova-amostragem', className='area-modo-nova-amostragem',
                    style={'display': 'none'}, children=renderizar_amostragem_barra(),
                ),
                # Tela do Merge: cobre a área central inteira (colunas dos
                # arquivos + prévia). Esqueleto fixo; o conteúdo das colunas
                # e da prévia é redesenhado pelos callbacks de fusao.py.
                html.Div(
                    id='area-modo-fundir', className='area-modo-fundir',
                    style={'display': 'none'}, children=renderizar_area_fundir(),
                ),
                html.Div(id='area-grafico-normal', children=[
                    dcc.Loading(
                        id="loading-grafico",
                        type="circle",
                        children=html.Div(
                            id='container-grafico',
                            className='area-grafico-container',
                            children=(renderizar_area_grafico(estado) if sem_grafico
                                      else renderizar_grafico_com_fechar(arquivo_ativo.figura)),
                        ),
                    ),
                ]),
            ]),

            html.Div(id='divisor-resize-edit', className='divisor-resize'),

            # A cor/watermark de 'painel-direito' NÃO muda mais sozinha
            # quando um gráfico é gerado — só quando o usuário clica em
            # 'Iniciar edição' (ver ativar_modo_edicao em callbacks.py).
            # O botão em si nasce desabilitado (não há aba ativa ainda
            # neste ponto do carregamento da página; os callbacks reavaliam
            # isso a partir daqui olhando o gráfico da aba ativa — ver
            # estados_toolbar).
            #
            # 'iniciar-edicao' é FIXO aqui (fora de 'painel-direito-
            # -conteudo', que é o pedaço que troca de children entre o
            # estado 'padrão' e o card 'Curva'). Antes o botão nascia e
            # morria junto com esse conteúdo trocável — e qualquer
            # callback que tentasse setar seu 'disabled' enquanto o card
            # 'Curva' estava na tela (ex: subir um arquivo novo com outra
            # aba em edição) quebrava com "A nonexistent object was used
            # in an Output", porque o id não existia naquele instante.
            # Com o botão sempre presente, isso não acontece mais — a
            # visibilidade dele quando o card 'Curva' está aberto é só
            # CSS (.painel-direito.ativa .botao-iniciar-edicao, ver
            # edit_menu.css), não remoção do DOM.
            html.Div(id='painel-direito', className='painel-direito', children=[
                html.Div(
                    id='painel-direito-conteudo',
                    className='painel-direito-conteudo',
                    children=renderizar_painel_direito_padrao(disabled=sem_grafico),
                ),
                html.Button(
                    '🎨 Iniciar edição',
                    id='iniciar-edicao',
                    className='botao-iniciar-edicao',
                    disabled=sem_grafico,
                    n_clicks=0,
                ),
                # Camada do "modo Nova Análise" — cobre '#painel-direito'
                # inteiro por CIMA do conteúdo normal (repouso OU o
                # card 'Curva' aberto), sem remover/trocar nada por
                # baixo (ver docstring completa em edit_menu.css).
                # Mudança de proposta: a camada CENTRAL (irmã desta, em
                # '.centro') deixou de cobrir o gráfico — só esta,
                # aqui no painel de edição, continua cobrindo tudo por
                # completo, e agora é onde moram os GRUPOS de botões da
                # calculadora (Operações básicas / Colunas / Funções /
                # Operações rápidas — ver renderizar_calculadora_
                # botoes, renderizadores.py), não mais no meio do
                # gráfico. O watermark também trocou: era gear.svg,
                # agora é analysis.svg (mesmo SVG da barra central),
                # já que as DUAS partes — barra + botões — são a MESMA
                # calculadora, só espalhada em dois lugares da tela.
                html.Div(id='area-modo-nova-analise-edicao', className='area-modo-nova-analise-edicao', style={'display': 'none'}),
                # Camada da Nova Amostragem: árvore de dados em cima,
                # configuração da operação embaixo (src/gui/amostragem.py).
                html.Div(id='area-modo-nova-amostragem-edicao', className='area-modo-nova-amostragem-edicao', style={'display': 'none'}),
                # Camada do Merge: nome do arquivo novo, X comum e resumo.
                html.Div(id='area-modo-fundir-edicao', className='area-modo-fundir-edicao',
                         style={'display': 'none'}, children=renderizar_painel_fundir()),
                # Camada do Salvar gráfico: nome, formato e tamanho da imagem.
                html.Div(id='area-modo-salvar-edicao', className='area-modo-salvar-edicao',
                         style={'display': 'none'}, children=renderizar_painel_salvar()),
                # Camada do Exportar dados: arquivos, versão e formato.
                html.Div(id='area-modo-exportar-edicao', className='area-modo-salvar-edicao area-modo-exportar-edicao',
                         style={'display': 'none'}, children=renderizar_painel_exportar()),
            ]),
        ]),

        # --- Rodapé: montado por src/gui/rodape.py (dono da apresentação) ---
        montar_rodape(estado, aba_ativa),
    ])
