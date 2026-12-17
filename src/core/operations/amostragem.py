"""
Operações da Nova Amostragem: recebem uma Serie (x, y) e devolvem um
ResultadoAmostragem (uma Serie nova + informações do resultado).

São funções puras, sem Dash e sem Arquivo: quem decide DE ONDE vem a
série (canal do gráfico ou nó da árvore) e ONDE o resultado vai parar
(preview, árvore, canal) é o chamador.

    resultado = executar_operacao('media_movel', serie, {'n_pontos': 100, 'delta_x': 0.5})
    resultado.serie.x, resultado.serie.y, resultado.serie.sigma, resultado.info

Toda operação espera a série ORDENADA por x (Serie.de_colunas já entrega
assim) e sem NaN.
"""

from dataclasses import dataclass, field

import numpy as np

from src.core.derivados import Serie


@dataclass(frozen=True)
class ResultadoAmostragem:
    serie: Serie
    info: dict = field(default_factory=dict)


def _exigir_pontos(serie: Serie, minimo: int, operacao: str):
    if len(serie) < minimo:
        raise ValueError(
            f'{operacao} precisa de pelo menos {minimo} ponto(s) válido(s); '
            f'a série tem {len(serie)}.')


def _inteiro_positivo(valor, nome: str, minimo: int = 1) -> int:
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        numero = float('nan')
    if not np.isfinite(numero) or not numero.is_integer():
        raise ValueError(f'{nome} precisa ser um número inteiro.')
    inteiro = int(numero)
    if inteiro < minimo:
        raise ValueError(f'{nome} precisa ser pelo menos {minimo}.')
    return inteiro


# ============================================================================
# 2.1 Downsampling
# ============================================================================

def downsampling(serie: Serie, n_pontos) -> ResultadoAmostragem:
    """
    Escolhe até 'n_pontos' pontos QUE JÁ EXISTEM na série, espalhados de
    forma aproximadamente uniforme em x: para cada alvo de um linspace
    entre x mínimo e x máximo, pega o ponto de x mais próximo (empate: o
    da esquerda). Nada é interpolado.

    Onde a aquisição é esparsa, dois alvos podem cair no mesmo ponto; o
    repetido é descartado, então o resultado pode ter MENOS que n_pontos
    (info['n_obtido']). Se n_pontos >= tamanho da série, devolve a série
    inteira.
    """
    n_pontos = _inteiro_positivo(n_pontos, 'A quantidade de pontos')
    _exigir_pontos(serie, 1, 'O downsampling')
    x, y = serie.x, serie.y

    if n_pontos >= len(x):
        indices = np.arange(len(x))
    else:
        alvos = np.linspace(x[0], x[-1], n_pontos)
        direita = np.clip(np.searchsorted(x, alvos, side='left'), 0, len(x) - 1)
        esquerda = np.clip(direita - 1, 0, len(x) - 1)
        usa_esquerda = np.abs(alvos - x[esquerda]) <= np.abs(x[direita] - alvos)
        indices = np.unique(np.where(usa_esquerda, esquerda, direita))

    return ResultadoAmostragem(
        Serie(x[indices], y[indices]),
        {'n_pedido': n_pontos, 'n_obtido': int(len(indices)), 'n_origem': int(len(x))},
    )


# ============================================================================
# 2.2 Média móvel
# ============================================================================

def media_movel(serie: Serie, n_pontos, delta_x) -> ResultadoAmostragem:
    """
    'n_pontos' subpontos x_i uniformes entre x mínimo e x máximo. Para cada
    um, a janela x_i - Δx <= x <= x_i + Δx: o resultado é a média dos y
    dentro dela, com o desvio padrão (populacional) desses y em 'sigma'.

    Bordas: a janela é TRUNCADA — perto dos extremos ela usa só os pontos
    que existem (menos pontos na média, sem inventar dados).
    Janelas sem nenhum ponto (buraco nos dados maior que 2Δx) são
    descartadas; quantas foram fica em info['janelas_vazias'].
    """
    n_pontos = _inteiro_positivo(n_pontos, 'A quantidade de pontos')
    try:
        delta_x = float(delta_x)
    except (TypeError, ValueError):
        raise ValueError('Δx precisa ser um número.') from None
    if not np.isfinite(delta_x) or delta_x <= 0:
        raise ValueError('Δx precisa ser maior que zero.')
    _exigir_pontos(serie, 1, 'A média móvel')
    x, y = serie.x, serie.y

    centros = np.linspace(x[0], x[-1], n_pontos)
    inicio = np.searchsorted(x, centros - delta_x, side='left')
    fim = np.searchsorted(x, centros + delta_x, side='right')

    medias, desvios, contagens, centros_validos = [], [], [], []
    for centro, a, b in zip(centros, inicio, fim):
        if b <= a:
            continue
        janela = y[a:b]
        centros_validos.append(centro)
        medias.append(janela.mean())
        desvios.append(janela.std())
        contagens.append(b - a)

    if not medias:
        raise ValueError('Nenhuma janela tem pontos. Aumente o Δx.')

    contagens = np.asarray(contagens)
    # Erro padrão da média de cada janela: desvio AMOSTRAL / √n = σ_pop/√(n−1)
    # (janela com 1 ponto: sem erro calculável, NaN).
    desvios = np.asarray(desvios)
    with np.errstate(divide='ignore', invalid='ignore'):
        erro_padrao = np.where(contagens > 1, desvios / np.sqrt(np.maximum(contagens - 1, 1)), np.nan)
    return ResultadoAmostragem(
        Serie(centros_validos, medias, sigma=desvios, erro_padrao=erro_padrao),
        {
            'n_pedido': n_pontos,
            'n_obtido': int(len(medias)),
            'janelas_vazias': int(n_pontos - len(medias)),
            'pontos_por_janela_min': int(contagens.min()),
            'pontos_por_janela_max': int(contagens.max()),
            'pontos_por_janela_media': float(contagens.mean()),
        },
    )


def delta_x_sugerido(serie: Serie, n_pontos) -> float:
    """
    Δx que faz as janelas encostarem uma na outra sem sobrepor: metade do
    espaçamento entre subpontos. Só um valor inicial pro campo do painel.
    """
    n_pontos = max(int(n_pontos), 2)
    if len(serie) < 2 or serie.x[-1] == serie.x[0]:
        return 1.0
    return float((serie.x[-1] - serie.x[0]) / (2 * (n_pontos - 1)))


# ============================================================================
# 2.3 Polynomial fit
# ============================================================================

GRAUS_POLINOMIO = (1, 2, 3)


def _r2(y, y_ajustado) -> float:
    ss_res = float(np.sum((y - y_ajustado) ** 2))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    if ss_tot == 0:
        return 1.0 if ss_res == 0 else 0.0
    return 1.0 - ss_res / ss_tot


def _equacao(coeficientes) -> str:
    """'y = 2·x² − 0.5·x + 1' a partir dos coeficientes (maior grau primeiro)."""
    grau = len(coeficientes) - 1
    termos = []
    for potencia, c in zip(range(grau, -1, -1), coeficientes):
        valor = f'{abs(c):.6g}'
        if potencia == 0:
            termo = valor
        elif potencia == 1:
            termo = f'{valor}·x'
        else:
            termo = f'{valor}·x{"²³"[potencia - 2] if potencia <= 3 else "^" + str(potencia)}'
        sinal = '−' if c < 0 else '+'
        termos.append((sinal, termo))
    primeiro_sinal, primeiro = termos[0]
    texto = ('−' if primeiro_sinal == '−' else '') + primeiro
    for sinal, termo in termos[1:]:
        texto += f' {sinal} {termo}'
    return f'y = {texto}'


def _juntar_pontos(series) -> Serie:
    """Os pontos de várias séries numa só, ordenados por x (cada ponto com o mesmo peso)."""
    x = np.concatenate([s.x for s in series])
    y = np.concatenate([s.y for s in series])
    ordem = np.argsort(x, kind='stable')
    return Serie(x[ordem], y[ordem])


def ajuste_polinomial(serie, grau, n_pontos) -> ResultadoAmostragem:
    """
    Ajusta y = c_n·x^n + ... + c_0 (grau 1, 2 ou 3) por mínimos quadrados
    e devolve a curva em 'n_pontos' pontos uniformes entre x mínimo e
    máximo dos dados.

    'serie' pode ser uma LISTA de séries (várias curvas de origem): o ajuste
    é feito sobre todos os pontos delas juntos, cada ponto com o mesmo peso
    (info['n_curvas']).

    O ajuste é feito numa escala normalizada de x (numpy Polynomial.fit),
    o que evita perder precisão quando x é grande (ex: tempo em segundos
    desde 1970); os coeficientes devolvidos são os do x ORIGINAL.

    info: 'coeficientes' (maior grau primeiro, como np.polyfit),
          'equacao', 'r2', 'n_origem'.
    """
    grau = _inteiro_positivo(grau, 'O grau')
    if grau not in GRAUS_POLINOMIO:
        raise ValueError(f'O grau precisa ser {", ".join(map(str, GRAUS_POLINOMIO))}.')
    n_pontos = _inteiro_positivo(n_pontos, 'A quantidade de pontos da curva', minimo=2)
    n_curvas = 1
    if isinstance(serie, (list, tuple)):
        n_curvas = len(serie)
        serie = _juntar_pontos(serie)
    x, y = serie.x, serie.y
    if len(np.unique(x)) < grau + 1:
        raise ValueError(
            f'Um polinômio de grau {grau} precisa de pelo menos {grau + 1} valores '
            f'diferentes de x; a série tem {len(np.unique(x))}.')

    polinomio = np.polynomial.Polynomial.fit(x, y, grau)
    coeficientes = polinomio.convert().coef[::-1]           # maior grau primeiro
    coeficientes = np.pad(coeficientes, (grau + 1 - len(coeficientes), 0))  # convert() corta zeros à direita

    x_curva = np.linspace(x[0], x[-1], n_pontos)
    return ResultadoAmostragem(
        Serie(x_curva, polinomio(x_curva)),
        {
            'grau': grau,
            'coeficientes': [float(c) for c in coeficientes],
            'equacao': _equacao(coeficientes),
            'r2': _r2(y, polinomio(x)),
            'n_origem': int(len(x)),
            'n_curvas': n_curvas,
        },
    )


# ============================================================================
# Média entre curvas (várias origens)
# ============================================================================

MAX_JANELAS_MEDIA_CURVAS = 1_000_000


def _series_validas(series, minimo_curvas=2):
    series = list(series or [])
    if len(series) < minimo_curvas:
        raise ValueError(f'escolha pelo menos {minimo_curvas} curvas de origem (clique nelas na árvore).')
    for s in series:
        _exigir_pontos(s, 1, 'A média entre curvas')
    return series


def delta_x_curvas(series) -> float:
    """
    Δx sugerido: com todas as curvas nos MESMOS pontos de X, o espaçamento
    deles (média ponto a ponto); senão, o maior espaçamento típico entre as
    curvas (cada janela tende a ter pelo menos um ponto de cada uma).
    """
    series = [s for s in series or [] if len(s) > 1]
    if not series:
        return 1.0
    espacamentos = [float(np.median(np.diff(s.x))) for s in series]
    espacamentos = [e for e in espacamentos if e > 0]
    return max(espacamentos) if espacamentos else 1.0


def media_entre_curvas(series, delta_x) -> ResultadoAmostragem:
    """
    Média de Y ENTRE curvas (não ao longo de X, como a média móvel): o eixo X
    é dividido em janelas de largura Δx, centradas em x₀, x₀+Δx, x₀+2Δx...
    (x₀ = o menor x de todas). Em cada janela, cada curva entra com UM valor
    (a média dos pontos dela ali — uma curva com mais pontos não pesa mais);
    o resultado é a média desses valores e o desvio padrão AMOSTRAL (N−1)
    entre as curvas, no centro da janela. Com as curvas nos mesmos pontos de
    X e Δx = o espaçamento deles, é a média ponto a ponto.

    Janelas com menos de 2 curvas não têm desvio: são descartadas (quantas
    em info['janelas_descartadas']).
    """
    series = _series_validas(series)
    try:
        delta_x = float(delta_x)
    except (TypeError, ValueError):
        raise ValueError('Δx precisa ser um número.') from None
    if not np.isfinite(delta_x) or delta_x <= 0:
        raise ValueError('Δx precisa ser maior que zero.')
    x0 = min(float(s.x[0]) for s in series)
    x1 = max(float(s.x[-1]) for s in series)
    n_janelas = int(np.floor((x1 - x0) / delta_x + 0.5)) + 1
    if n_janelas > MAX_JANELAS_MEDIA_CURVAS:
        raise ValueError('Δx muito pequeno para esse intervalo de X: aumente o Δx.')

    medias = np.full((len(series), n_janelas), np.nan)
    for i, s in enumerate(series):
        janela = np.clip(np.floor((s.x - x0) / delta_x + 0.5).astype(int), 0, n_janelas - 1)
        soma = np.bincount(janela, weights=s.y, minlength=n_janelas)
        conta = np.bincount(janela, minlength=n_janelas)
        com_pontos = conta > 0
        medias[i, com_pontos] = soma[com_pontos] / conta[com_pontos]

    n_curvas = np.sum(~np.isnan(medias), axis=0)
    validas = n_curvas >= 2
    if not validas.any():
        raise ValueError('as curvas não se sobrepõem em X (nenhuma janela com 2 curvas): '
                         'confira o Δx ou as curvas escolhidas.')
    centros = x0 + delta_x * np.arange(n_janelas)
    media = np.nanmean(medias[:, validas], axis=0)
    sigma = np.nanstd(medias[:, validas], axis=0, ddof=1)
    erro_padrao = sigma / np.sqrt(n_curvas[validas])
    return ResultadoAmostragem(
        Serie(centros[validas], media, sigma, erro_padrao),
        info={
            'n_obtido': int(validas.sum()),
            'n_curvas': len(series),
            'janelas_descartadas': int(((n_curvas > 0) & ~validas).sum()),
            'curvas_por_ponto_min': int(n_curvas[validas].min()),
            'curvas_por_ponto_max': int(n_curvas[validas].max()),
        },
    )


# ============================================================================
# Catálogo (o que a barra de operações oferece)
# ============================================================================

@dataclass(frozen=True)
class Operacao:
    chave: str
    rotulo: str          # nome na barra e no nome automático do nó
    funcao: object
    parametros_padrao: dict
    # Aceita várias origens: a função recebe uma LISTA de séries (ex.: média
    # entre curvas, Polynomial Fit sobre várias curvas) e os parâmetros
    # guardam também 'origens' (ver Arquivo). 'origens_minimas': quantas a
    # operação precisa (com 1 só, ela funciona como uma de origem única).
    multiplas_origens: bool = False
    origens_minimas: int = 1


OPERACAO_MEDIA_CURVAS = 'media_curvas'


OPERACOES = {
    op.chave: op for op in (
        Operacao('downsampling', 'Downsampling', downsampling, {'n_pontos': 500}),
        Operacao('media_movel', 'Média móvel', media_movel, {'n_pontos': 100, 'delta_x': None}),
        Operacao('ajuste_polinomial', 'Polynomial Fit', ajuste_polinomial, {'grau': 1, 'n_pontos': 200},
                 multiplas_origens=True),
        Operacao(OPERACAO_MEDIA_CURVAS, 'Média entre curvas', media_entre_curvas, {'delta_x': None},
                 multiplas_origens=True, origens_minimas=2),
    )
}


def operacao(chave: str) -> Operacao:
    try:
        return OPERACOES[chave]
    except KeyError:
        raise ValueError(f'Operação desconhecida: {chave!r}.') from None


def parametros_iniciais(chave: str, serie: Serie) -> dict:
    """Parâmetros padrão da operação, com os que dependem dos dados já preenchidos."""
    parametros = dict(operacao(chave).parametros_padrao)
    if chave == 'media_movel' and parametros.get('delta_x') is None:
        parametros['delta_x'] = delta_x_sugerido(serie, parametros['n_pontos'])
    if chave == OPERACAO_MEDIA_CURVAS and parametros.get('delta_x') is None:
        parametros['delta_x'] = delta_x_curvas(serie)        # 'serie' é a lista das séries de origem
    return parametros


def executar_operacao(chave: str, serie: Serie, parametros: dict) -> ResultadoAmostragem:
    """
    Roda a operação 'chave' sobre 'serie' (uma LISTA de séries nas operações
    de várias origens). Erros de parâmetro/dados: ValueError com texto pro
    usuário.
    """
    op = operacao(chave)
    faltando = [p for p in op.parametros_padrao if parametros.get(p) is None]
    if faltando:
        raise ValueError(f'Preencha: {", ".join(faltando)}.')
    argumentos = {p: parametros[p] for p in op.parametros_padrao}
    return op.funcao(serie, **argumentos)


def rotulo_operacao(chave: str) -> str:
    """Nome exibido de qualquer operação da árvore, inclusive 'calculadora'."""
    if chave == 'calculadora':
        return 'Calculadora'
    return operacao(chave).rotulo


def nome_padrao(chave: str, rotulo_origem: str) -> str:
    """'Downsampling Pressão', 'Média móvel Pressão'..."""
    return f'{operacao(chave).rotulo} {rotulo_origem}'
