"""
Como o modo Merge (Fundir arquivos) aparece.

Como os outros modos, não abre janela: a área central vira a tela do merge
e o painel direito vira o auxiliar de configurações.

  Área central ('#area-modo-fundir'): uma coluna por arquivo aberto, lado a
  lado, com o X dele no topo e as seções 'Dados' e 'Análises'. Clicar num
  item o destaca e ele aparece na coluna da PRÉVIA (à direita), já com o
  nome que vai ter no arquivo novo. O botão Merge fica no pé da prévia.

  Painel direito ('#area-modo-fundir-edicao'): nome do arquivo novo, nome
  do X comum, resumo e avisos.

O que está destacado vive em 'fundir-selecao-store' (ver
selecao_normalizada): {nome do arquivo: {'eixo_x', 'colunas', 'analises'}}.
As regras (nomes finais, o que pode e o que não pode) são do core
(src/core/fusao.py); aqui só a aparência.
"""
from dash import dcc, html

from src.core.arquivo import ORIGEM_ANALISE
from src.core.fusao import EscolhaFusao, planejar_fusao

NOME_PADRAO = 'fundido'


# ============================================================================
# Seleção (o que está destacado)
# ============================================================================

def candidatos_x(arquivo) -> list:
    """Colunas que podem ser o X de um arquivo na fusão (numéricas, não excluídas)."""
    candidatos = list(arquivo.colunas_disponiveis_calculo())
    for bloco in arquivo.blocos:          # arquivo já fundido: o X de cada bloco (escondido)
        if bloco.eixo_x and bloco.eixo_x not in candidatos:
            candidatos.append(bloco.eixo_x)
    return candidatos


def x_padrao(arquivo):
    """
    O X com que a coluna do arquivo nasce: o do gráfico dele; senão o tempo
    criado na leitura, o índice, ou a 1ª coluna numérica (a mesma ordem do
    'Plotar Seleção' sem X escolhido).
    """
    candidatos = candidatos_x(arquivo)
    for opcao in (arquivo.eixo_x_manual, 'Tempo_decorrido_s', arquivo.indice_implicito):
        if opcao and opcao in candidatos:
            return opcao
    return candidatos[0] if candidatos else None


def colunas_de_dados(arquivo, eixo_x) -> list:
    """As colunas listadas em 'Dados' (sem o X escolhido e sem os X de blocos)."""
    eixos = {b.eixo_x for b in arquivo.blocos if b.eixo_x} | {eixo_x}
    return [c for c in arquivo.colunas_disponiveis_calculo() if c not in eixos]


def selecao_normalizada(estado, selecao) -> dict:
    """
    A seleção guardada, conferida contra os arquivos abertos agora: arquivo
    fechado sai, coluna/análise que não existe mais sai, arquivo novo entra
    com o X padrão. Sobrevive a sair e voltar ao modo.
    """
    selecao = selecao or {}
    nova = {}
    for nome, arquivo in estado.arquivos.items():
        atual = selecao.get(nome) or {}
        eixo_x = atual.get('eixo_x')
        if eixo_x not in candidatos_x(arquivo):
            eixo_x = x_padrao(arquivo)
        colunas = [c for c in atual.get('colunas', []) if c in colunas_de_dados(arquivo, eixo_x)]
        analises = [a for a in atual.get('analises', []) if a in arquivo.canais_derivados]
        nova[nome] = {'eixo_x': eixo_x, 'colunas': colunas, 'analises': analises}
    return nova


def escolhas_da_selecao(estado, selecao) -> list:
    """A seleção como EscolhaFusao (core), na ordem das abas."""
    return [
        EscolhaFusao(estado.arquivos[nome], colunas=list(item['colunas']),
                     analises=list(item['analises']), eixo_x=item['eixo_x'])
        for nome, item in selecao.items() if nome in estado.arquivos
    ]


def analise_compativel(arquivo, nome_analise, eixo_x) -> bool:
    return eixo_x is None or arquivo.canal_derivado(nome_analise).eixo_x == eixo_x


# ============================================================================
# Situação do merge (pronto ou o que falta)
# ============================================================================

def situacao(estado, selecao, nome, rotulo_eixo):
    """
    (plano | None, problema | None, rótulo do X comum). 'problema' é a frase
    que explica por que o botão Merge está desligado.
    """
    escolhas = [e for e in escolhas_da_selecao(estado, selecao) if not e.vazia]
    try:
        plano = planejar_fusao(escolhas)
    except (ValueError, KeyError) as erro:
        return None, erro.args[0] if erro.args else str(erro), (rotulo_eixo or '').strip()
    eixo = (rotulo_eixo or '').strip() or (plano.rotulos_x[0] if plano.rotulos_x else '')
    nome = (nome or '').strip()
    if len(plano.arquivos) < 2:
        problema = 'Destaque dados de pelo menos 2 arquivos.'
    elif not nome:
        problema = 'Dê um nome ao arquivo novo.'
    elif nome in estado.arquivos:
        problema = f"Já existe uma aba chamada '{nome}'."
    else:
        problema = None
    return plano, problema, eixo


# ============================================================================
# Área central: colunas dos arquivos + prévia
# ============================================================================

def _item(arquivo, nome_arquivo, tipo, nome, rotulo, destacado, desligado=False, dica=''):
    marcador = None
    if tipo == 'analise':
        marcador = html.Span('◆', className='fundir-item-marcador')
    elif arquivo.canais.get(nome) and arquivo.canais[nome].origem == 'calculado':
        marcador = html.Span('ƒ', className='fundir-item-marcador')
    elif arquivo.canais.get(nome) and arquivo.canais[nome].origem == ORIGEM_ANALISE:
        marcador = html.Span('◆', className='fundir-item-marcador')
    classes = 'fundir-item' + (' destacado' if destacado else '') + (' desligado' if desligado else '')
    return html.Button(
        [marcador, html.Span(rotulo, className='fundir-item-rotulo')],
        id={'type': 'fundir-item', 'arquivo': nome_arquivo, 'tipo': tipo, 'nome': nome},
        className=classes, title=dica, n_clicks=0,
    )


def _coluna_arquivo(arquivo, nome_arquivo, item_selecao):
    eixo_x = item_selecao['eixo_x']
    opcoes = [{'label': arquivo.rotulo(c), 'value': c} for c in candidatos_x(arquivo)]
    dados = [
        _item(arquivo, nome_arquivo, 'coluna', c, arquivo.rotulo(c), c in item_selecao['colunas'],
              dica='Clique para levar ao arquivo novo (de novo para tirar).')
        for c in colunas_de_dados(arquivo, eixo_x)
    ]
    analises = []
    for nome, canal in arquivo.canais_derivados.items():
        compativel = analise_compativel(arquivo, nome, eixo_x)
        dica = ('Clique para levar ao arquivo novo (de novo para tirar).' if compativel else
                f"Calculada com X = '{arquivo.rotulo(canal.eixo_x)}': escolha esse X no topo da coluna para levá-la.")
        analises.append(_item(arquivo, nome_arquivo, 'analise', nome, canal.rotulo,
                              nome in item_selecao['analises'], desligado=not compativel, dica=dica))
    n = len(item_selecao['colunas']) + len(item_selecao['analises'])
    return html.Div(className='fundir-coluna' + (' com-itens' if n else ''), children=[
        html.Div(className='fundir-coluna-cabecalho', children=[
            html.Div(nome_arquivo, className='fundir-coluna-nome', title=nome_arquivo),
            html.Div(f'{n} destacado' + ('s' if n != 1 else '') if n else ' ', className='fundir-coluna-contagem'),
        ]),
        html.Div(className='fundir-x', children=[
            html.Span('X:', className='fundir-x-rotulo'),
            dcc.Dropdown(id={'type': 'fundir-x', 'arquivo': nome_arquivo}, options=opcoes, value=eixo_x,
                         clearable=False, searchable=False, placeholder='escolha o X',
                         className='fundir-x-dropdown'),
        ]),
        html.Div('Dados', className='fundir-secao-titulo'),
        html.Div(dados or [html.Div('nenhuma coluna', className='fundir-vazio')], className='fundir-lista'),
        html.Div('Análises', className='fundir-secao-titulo'),
        html.Div(analises or [html.Div('nenhuma análise', className='fundir-vazio')], className='fundir-lista'),
    ])


def renderizar_colunas_fundir(estado, selecao):
    """Conteúdo de '#fundir-colunas': uma coluna por arquivo aberto."""
    return [_coluna_arquivo(arquivo, nome, selecao[nome]) for nome, arquivo in estado.arquivos.items()
            if nome in selecao]


def renderizar_previa_fundir(estado, selecao, nome, rotulo_eixo):
    """Conteúdo de '#fundir-previa-lista': o arquivo novo como vai ficar."""
    plano, problema, eixo = situacao(estado, selecao, nome, rotulo_eixo)
    cabecalho = html.Div(className='fundir-previa-cabecalho', children=[
        html.Div((nome or '').strip() or '(sem nome)', className='fundir-previa-nome'),
        html.Div(f'X comum: {eixo}' if eixo else 'X comum: —', className='fundir-previa-x'),
    ])
    if plano is None or not plano.itens:
        corpo = [html.Div('Clique nos dados e análises dos arquivos ao lado para trazê-los para cá.',
                          className='fundir-vazio fundir-previa-instrucao')]
    else:
        corpo = []
        for arquivo, itens in plano.grupos():
            corpo.append(html.Div(arquivo, className='fundir-secao-titulo'))
            corpo.append(html.Div(className='fundir-lista', children=[
                html.Button(
                    [html.Span('◆', className='fundir-item-marcador') if item.ref[0] == 'analise' else None,
                     html.Span(item.rotulo, className='fundir-item-rotulo')],
                    id={'type': 'fundir-previa-item', 'arquivo': item.arquivo, 'tipo': item.ref[0],
                        'nome': item.ref[1]},
                    className='fundir-item destacado', title='Clique para tirar do arquivo novo.', n_clicks=0,
                )
                for item in itens
            ]))
    return [cabecalho, *corpo]


# ============================================================================
# Painel direito
# ============================================================================

def renderizar_resumo_fundir(estado, selecao, nome, rotulo_eixo):
    """Conteúdo de '#fundir-resumo': o que vai ser criado, avisos e o que falta."""
    plano, problema, eixo = situacao(estado, selecao, nome, rotulo_eixo)
    linhas = []
    if plano is not None and plano.itens:
        n_itens = sum(len(itens) for _, itens in plano.grupos())
        linhas.append(html.Div(
            f"{len(plano.arquivos)} arquivo{'s' if len(plano.arquivos) != 1 else ''}, "
            f"{n_itens} ite{'ns' if n_itens != 1 else 'm'}.", className='fundir-resumo-linha'))
        linhas.append(html.Div(f"X comum: '{eixo}' (o X de cada arquivo, sem mudar nenhum valor).",
                               className='fundir-resumo-linha'))
        for aviso in plano.avisos:
            linhas.append(html.Div(f'⚠ {aviso}', className='fundir-resumo-aviso'))
    if problema:
        linhas.append(html.Div(problema, className='fundir-resumo-problema'))
    else:
        linhas.append(html.Div('Pronto: clique em Merge, no pé da prévia.', className='fundir-resumo-pronto'))
    return linhas


def merge_desligado(estado, selecao, nome, rotulo_eixo) -> bool:
    plano, problema, _ = situacao(estado, selecao, nome, rotulo_eixo)
    return plano is None or problema is not None


def renderizar_area_fundir():
    """Esqueleto fixo da área central do modo (montado uma vez, no layout)."""
    return [
        html.Div(id='fundir-colunas', className='fundir-colunas'),
        html.Div(className='fundir-previa', children=[
            html.Div('Prévia do arquivo novo', className='fundir-previa-titulo'),
            html.Div(id='fundir-previa-lista', className='fundir-previa-lista'),
            html.Button('Merge', id='fundir-executar', className='fundir-executar', disabled=True, n_clicks=0),
        ]),
    ]


def renderizar_painel_fundir():
    """Esqueleto fixo do painel direito do modo (montado uma vez, no layout)."""
    return [
        html.Div('Fundir arquivos', className='fundir-painel-titulo'),
        html.Div(className='calculadora-grupo', children=[
            html.Div('Arquivo novo', className='calculadora-grupo-titulo'),
            html.Label('Nome', className='fundir-campo-rotulo', htmlFor='fundir-nome'),
            dcc.Input(id='fundir-nome', type='text', value='', debounce=True, maxLength=80,
                      className='fundir-campo'),
            html.Label('X comum', className='fundir-campo-rotulo', htmlFor='fundir-eixo'),
            dcc.Input(id='fundir-eixo', type='text', value='', debounce=True, maxLength=80,
                      placeholder='o X do 1º arquivo', className='fundir-campo'),
        ]),
        html.Div(className='calculadora-grupo', children=[
            html.Div('Resumo', className='calculadora-grupo-titulo'),
            html.Div(id='fundir-resumo'),
        ]),
        html.Div(className='calculadora-grupo fundir-ajuda', children=[
            html.Div('Como funciona', className='calculadora-grupo-titulo'),
            html.Div('Cada arquivo leva os seus dados e o seu X sem mudar nenhum valor: '
                     'o X comum vai do menor ao maior valor de todos.', className='fundir-resumo-linha'),
            html.Div('O arquivo novo é uma cópia: mexer nos originais depois não muda ele.',
                     className='fundir-resumo-linha'),
        ]),
    ]
