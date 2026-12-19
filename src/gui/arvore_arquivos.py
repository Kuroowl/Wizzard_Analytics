"""
Árvore de arquivos do projeto: a barra estreita na borda esquerda, com um
botão que abre e fecha o painel dos arquivos, e a Lixeira no pé dele.

Aqui é onde o arquivo MORA; a aba é só a visualização. Ver
src/callbacks/arvore_arquivos.py e src/core/projeto.py.
"""
from dash import dcc, html

from src.core.projeto import DIAS_NA_LIXEIRA, TIPO_GRAFICO, TIPO_IMAGEM
from src.gui.components import icone, icone_lapis, icone_lixeira

# Ícones da árvore (src/gui/assets/icones/system_icon/). A cor vem do CSS.
ICONE_ARQUIVO = 'system_icon/blank-file-icon.svg'
ICONE_IMAGEM = 'system_icon/image-icon.svg'
ICONE_DESVINCULAR = 'system_icon/broken-link-icon.svg'
TAMANHO_ICONE_TIPO = 14


def montar_barra_arquivos(estado):
    """Barra + painel (fechado até o navegador dizer o contrário: 'arvore-aberta-store')."""
    return [
        html.Div(className='barra-lateral', children=[
            html.Button(icone('file.svg', tamanho=20), id='arvore-alternar', className='barra-lateral-btn',
                        title='Arquivos do projeto', n_clicks=0),
        ]),
        html.Div(id='arvore-painel', className='arvore-painel', children=renderizar_arvore(estado)),
        # Divisória entre a árvore e o painel do arquivo: arrastar muda a
        # largura da árvore (scripts_js.py); o botão do meio abre/fecha,
        # como o botão da barra estreita. A seta (CSS) aponta para onde vai.
        html.Div(id='arvore-divisor', className='arvore-divisor', children=[
            html.Button(html.Span(className='arvore-rebater-seta'), id='arvore-rebater', className='arvore-rebater',
                        n_clicks=0, title='Mostrar os arquivos do projeto',
                        **{'aria-label': 'Mostrar ou recolher os arquivos do projeto'}),
        ]),
    ]


def renderizar_arvore(estado, em_edicao=None, lixeira_aberta=False, recolhidos=()):
    """
    Os arquivos do projeto em árvore: cada arquivo com o que saiu dele
    debaixo (análises do Add to file, gráficos salvos), recolhível pela seta.

    A árvore é aninhada de verdade: cada arquivo é um bloco '.arvore-no' com a
    linha dele e, logo abaixo, '.arvore-filhos' com os blocos dos filhos. As
    linhas-guia (vertical e o braço até cada filho) são desenhadas só pelo CSS
    em cima dessa estrutura (tree_menu.css).
    """
    if estado.projeto is None:
        return []
    arquivos = estado.projeto.arquivos()
    por_id = {a.id: a for a in arquivos}
    filhos = {}
    for info in arquivos:
        filhos.setdefault(info.pai_id if info.pai_id in por_id else None, []).append(info)
    recolhidos = set(recolhidos or ())

    def bloco(info):
        dele = filhos.get(info.id, [])
        recolhido = info.id in recolhidos
        conteudo = [_linha(estado, info, por_id.get(info.pai_id), bool(dele), recolhido, info.id == em_edicao)]
        if dele and not recolhido:
            conteudo.append(html.Div(className='arvore-filhos', children=[bloco(f) for f in dele]))
        classes = 'arvore-no' + ('' if dele else ' folha') + (' vinculado' if info.vinculado else '')
        return html.Div(className=classes, children=conteudo)

    linhas = [bloco(info) for info in filhos.get(None, [])]
    if not linhas:
        linhas = [html.Div('Nenhum arquivo no projeto.', className='arvore-vazia')]
    return [
        html.Div('Arquivos do projeto', className='arvore-titulo'),
        html.Div(className='arvore-lista', children=linhas),
        _lixeira(estado.projeto.lixeira(), lixeira_aberta),
    ]


def _simbolo(info):
    """Ícone do tipo: imagem (inclui gráfico salvo), análise vinculada ou arquivo de dados."""
    if info.tipo in (TIPO_IMAGEM, TIPO_GRAFICO):
        return icone(ICONE_IMAGEM, tamanho=TAMANHO_ICONE_TIPO), 'imagem'
    return icone(ICONE_ARQUIVO, tamanho=TAMANHO_ICONE_TIPO), 'vinculado' if info.vinculado else 'dados'


def _linha(estado, info, mae, tem_filhos, recolhido, editando):
    aba = estado.aba_do_id(info.id)
    classes = 'arvore-item'
    if aba is not None:
        classes += ' aberto' + (' ativo' if aba == estado.aba_ativa else '')
    if info.vinculado:
        classes += ' vinculado'
    if tem_filhos:
        seta = html.Button(html.Span(className='arvore-chevron'), id={'type': 'arvore-recolher', 'id': info.id},
                           className='arvore-seta' + (' recolhida' if recolhido else ''), n_clicks=0,
                           title='Mostrar o que saiu deste arquivo' if recolhido else 'Recolher')
    else:
        seta = html.Span(className='arvore-seta')
    dica = info.nome
    if info.nome_original not in (None, info.nome):
        dica += f'\nEnviado como {info.nome_original}'
    if info.vinculado and mae is not None:
        dica += f"\nVinculado à análise de '{mae.nome}': acompanha o Recalcular de lá."
    if editando:
        rotulo = dcc.Input(id={'type': 'arvore-nome', 'id': info.id}, type='text', value=info.nome, autoFocus=True,
                           debounce=False, className='canal-rotulo-input', maxLength=150)
    else:
        simbolo, tipo = _simbolo(info)
        rotulo = html.Button(
            [html.Span(simbolo, className='arvore-simbolo ' + tipo), html.Span(info.nome, className='arvore-nome')],
            # Imagem não é arquivo de dados: abre por cima da tela, não numa aba.
            id={'type': 'arvore-imagem' if info.tipo == TIPO_IMAGEM else 'arvore-abrir', 'id': info.id},
            className='canal-rotulo canal-rotulo-btn arvore-rotulo', n_clicks=0,
            title=dica + ('\nClique para ver a imagem' if info.tipo == TIPO_IMAGEM else ''))
    extras = []
    if info.pendente and mae is not None:
        extras.append(html.Span('⚠', className='arvore-pendente',
                                title=f"A análise de origem está desatualizada em '{mae.nome}'. "
                                      'Use Recalcular lá para atualizar este arquivo.'))
    if info.vinculado and mae is not None:
        extras.append(html.Button(icone(ICONE_DESVINCULAR, tamanho=12), id={'type': 'arvore-desvincular', 'id': info.id},
                                  className='canal-editar-btn arvore-desvincular-btn',
                                  title=f"Desvincular de '{mae.nome}': vira um arquivo independente, que não "
                                        'acompanha mais a análise de origem', n_clicks=0))
    return html.Div(className=classes + (' editando' if editando else ''), children=[
        seta,
        rotulo,
        *extras,
        html.Button(icone_lapis(), id={'type': 'arvore-renomear', 'id': info.id}, className='canal-editar-btn',
                    title=f"Renomear '{info.nome}'", n_clicks=0),
        html.Button(icone_lixeira(), id={'type': 'arvore-excluir', 'id': info.id}, className='canal-lixeira-btn',
                    title=f"Mandar '{info.nome}' para a Lixeira" + (' (com o que está debaixo dele)' if tem_filhos
                                                                    else ''), n_clicks=0),
    ])


def _dias(n):
    return 'último dia' if n <= 1 else f'{n} dias'


def _lixeira(itens, aberta):
    conteudo = []
    if aberta and itens:
        conteudo = [html.Div(className='lixeira-item', children=[
            html.Span(i.arquivo.nome + (f' (+{i.n_dependentes})' if i.n_dependentes else ''), className='canal-rotulo',
                      title=i.arquivo.nome + (f'\nCom {i.n_dependentes} arquivo(s) que estavam debaixo dele'
                                              if i.n_dependentes else '')),
            html.Span(_dias(i.dias_restantes), className='lixeira-dias', title='Tempo até ser apagado de vez'),
            html.Button('Restaurar', id={'type': 'lixeira-restaurar', 'id': i.arquivo.id},
                        className='lixeira-restaurar', title=f"Devolver '{i.arquivo.nome}' ao projeto", n_clicks=0),
        ]) for i in itens]
    elif aberta:
        conteudo = [html.Div('A Lixeira está vazia.', className='arvore-vazia')]
    return html.Div(className='lixeira' + (' aberta' if aberta else ''), children=[
        html.Button([icone_lixeira(), html.Span(f"Lixeira{f' ({len(itens)})' if itens else ''}")], id={'type': 'lixeira-alternar', 'id': ''},
                    className='lixeira-btn', n_clicks=0,
                    title=f'Arquivos excluídos ficam aqui por {DIAS_NA_LIXEIRA} dias e depois são apagados de vez'),
        html.Div(className='lixeira-lista', children=conteudo),
    ])
