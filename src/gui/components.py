from dash import html, get_asset_url


# Lápis e lixeira das listas do editor (canais, análises, Nova Amostragem,
# árvore de arquivos). 12 px cabem no botão de 18 px dessas listas; a cor
# segue o 'color' do botão (cinza parado; verde/vermelho no hover).
ICONE_LAPIS = 'system_icon/pencil-icon.svg'

# Logo do Wizard: PNG na tela de projetos, SVG no editor (onde, com o mouse
# em cima, vira o ícone de casa para voltar aos projetos).
LOGO_PNG = 'wizard-logo.png'
LOGO_SVG = 'wizard-logo.svg'
ICONE_CASA = 'system_icon/home-icon.svg'
TAMANHO_LOGO = 22
ICONE_LIXEIRA = 'system_icon/trash-icon.svg'
TAMANHO_ICONE_LISTA = 12

# Olho de mostrar/esconder no gráfico (Nova Amostragem)
ICONE_VER = 'system_icon/see-icon.svg'
ICONE_ESCONDER = 'system_icon/closed-eye-icon.svg'


# Marcas antes do nome de um canal que não veio do arquivo original:
# calculadora (Nova Análise) e Nova Amostragem. A cor vem da classe do
# lugar (roxo para cálculo, verde para amostragem).
ICONE_CALCULO = 'system_icon/calc-icon.svg'
ICONE_AMOSTRAGEM = 'system_icon/stocks-icon.svg'
TAMANHO_MARCA = 12


def marca_calculo(classe, tamanho=TAMANHO_MARCA):
    return html.Span(icone(ICONE_CALCULO, tamanho=tamanho), className=classe + ' marca-icone')


def marca_amostragem(classe, tamanho=TAMANHO_MARCA, **props):
    return html.Span(icone(ICONE_AMOSTRAGEM, tamanho=tamanho), className=classe + ' marca-icone', **props)


def icone_lapis():
    return icone(ICONE_LAPIS, tamanho=TAMANHO_ICONE_LISTA)


def icone_lixeira():
    return icone(ICONE_LIXEIRA, tamanho=TAMANHO_ICONE_LISTA)


def icone(nome_arquivo, tamanho=None):
    """
    Ícone via CSS mask-image: o SVG define só a FORMA, a COR e o TAMANHO vêm
    do CSS (classe .toolbar-icone em icon_menu.css). Assim o tamanho de
    todos os ícones fica controlado num lugar só (o CSS), sem precisar
    mexer em código Python pra ajustar.

    Uso: icone('abrir.svg') dentro de um html.Button/dcc.Upload com classe
    'toolbar-botao' ou 'toolbar-upload' — a cor, o hover e o tamanho já vêm
    de graça do CSS.

    Parâmetros:
        tamanho (int, opcional): só use se ESSE ícone específico precisar
            ser diferente do padrão de .toolbar-icone (sobrescreve via
            estilo inline, que sempre ganha da classe CSS). Deixe None pro
            caso comum, onde o CSS manda.

    Requisito do arquivo: os .svg em src/gui/assets/icones/ precisam ser uma
    forma SÓLIDA PREENCHIDA (fill="#000", sem stroke colorido) — a técnica
    de máscara usa a silhueta/opacidade do desenho; a cor de dentro do
    arquivo é ignorada.
    """
    caminho = get_asset_url(f'icones/{nome_arquivo}')
    estilo = {
        'WebkitMaskImage': f"url({caminho})", 'maskImage': f"url({caminho})",
    }
    if tamanho is not None:
        estilo['width'] = f'{tamanho}px'
        estilo['height'] = f'{tamanho}px'
    return html.Span(className='toolbar-icone', style=estilo)


def icone_colorido(nome_arquivo, tamanho=None):
    """
    Ícone com as CORES ORIGINAIS do arquivo preservadas — ao contrário de
    icone() (que usa mask-image e força uma cor só via CSS), este é um
    <img> comum. Funciona bem pra ícones já coloridos/com gradiente, tipo
    PNGs de verdade.

    Em troca, o hover NÃO recolore (não tem como reconstituir a cor certa
    de forma genérica) — o CSS aplica só uma leve mudança de opacidade.

    Use icone() pra ícones monocromáticos que devem seguir o tema (mudam
    de cor no hover); use icone_colorido() quando o ícone já tem a cor
    certa por si só e você quer preservá-la.
    """
    caminho = get_asset_url(f'icones/{nome_arquivo}')
    estilo = {}
    if tamanho is not None:
        estilo['width'] = f'{tamanho}px'
        estilo['height'] = f'{tamanho}px'
    return html.Img(src=caminho, className='toolbar-icone-colorido', style=estilo)