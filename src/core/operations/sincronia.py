"""
Sincronizar o X de vários arquivos numa grade comum (Merge com "X comum
sincronizado").

Ideia (desenho do usuário, 2026-12-16): escolhe-se um arquivo BASE. Cada
arquivo é deslocado para que o seu primeiro ponto caia no início do base
(os intervalos entre os pontos dele não mudam) e todos são reamostrados
nos instantes da grade — por padrão, os instantes do próprio base:

     base   _[|||||||]                 _[|||||||]   (os mesmos 7 pontos)
     B      __[|-|-|-|-|-|]     ->     _[|||||||]   (interpolados)
     C      [|--|]                     _[|||||||]   (interpolados e extrapolados)

Onde o arquivo tem dados, o valor é interpolado (linear entre os dois
pontos vizinhos). Fora do trecho dele, é extrapolado seguindo a tendência
linear dos últimos (ou primeiros) N_TENDENCIA pontos.

A grade é ajustável: t inicial, Δt e número de pontos. Enquanto ficam nos
valores do base, a grade são os instantes do próprio base (mesmo que ele
não seja perfeitamente uniforme); alterados, a grade é uniforme.
"""

from dataclasses import dataclass

import numpy as np

N_TENDENCIA = 5          # pontos usados para a tendência da extrapolação
MAX_PONTOS_GRADE = 1_000_000


def pontos_validos(x, y=None):
    """
    x (e y) só com os pares numéricos, ordenados por x e sem x repetido
    (fica o primeiro de cada x). Devolve (x,) ou (x, y).
    """
    x = np.asarray(x, dtype=float)
    if y is None:
        x = x[np.isfinite(x)]
        return (np.unique(x),)
    y = np.asarray(y, dtype=float)
    validos = np.isfinite(x) & np.isfinite(y)
    x, y = x[validos], y[validos]
    ordem = np.argsort(x, kind='stable')
    x, y = x[ordem], y[ordem]
    x, primeiros = np.unique(x, return_index=True)
    return x, y[primeiros]


@dataclass
class ResumoX:
    """Como os pontos de um X estão distribuídos — o que o painel mostra por arquivo."""
    n: int
    delta: float          # Δt típico: a mediana dos intervalos
    inicio: float
    fim: float


def resumo_x(x) -> ResumoX:
    (x,) = pontos_validos(x)
    if len(x) == 0:
        return ResumoX(0, float('nan'), float('nan'), float('nan'))
    delta = float(np.median(np.diff(x))) if len(x) > 1 else float('nan')
    return ResumoX(len(x), delta, float(x[0]), float(x[-1]))


def grade_padrao(x_base) -> tuple:
    """(t inicial, Δt, n) da grade do base: o início, o Δt típico e o nº de pontos dele."""
    resumo = resumo_x(x_base)
    if resumo.n < 2:
        raise ValueError('o arquivo base precisa de pelo menos 2 pontos para servir de grade.')
    return resumo.inicio, resumo.delta, resumo.n


def montar_grade(x_base, t_inicial=None, delta=None, n=None) -> np.ndarray:
    """
    Os instantes da grade. Sem ajuste (ou com os valores do base), os
    instantes do próprio base; ajustada, t_inicial + k·Δt, k = 0..n−1.
    """
    t0_base, dt_base, n_base = grade_padrao(x_base)
    t0 = t0_base if t_inicial is None else float(t_inicial)
    dt = dt_base if delta is None else float(delta)
    n = n_base if n is None else n
    if float(n) != int(n):
        raise ValueError('o nº de pontos da grade precisa ser um número inteiro.')
    n = int(n)
    if not np.isfinite(t0):
        raise ValueError('o t inicial da grade precisa ser um número.')
    if not np.isfinite(dt) or dt <= 0:
        raise ValueError('o Δt da grade precisa ser maior que zero.')
    if n < 2:
        raise ValueError('a grade precisa de pelo menos 2 pontos.')
    if n > MAX_PONTOS_GRADE:
        raise ValueError(f'a grade pode ter no máximo {MAX_PONTOS_GRADE:,} pontos.'.replace(',', '.'))
    if np.isclose(t0, t0_base) and np.isclose(dt, dt_base) and n == n_base:
        return pontos_validos(x_base)[0]
    return t0 + dt * np.arange(n)


def _coincidem(alvos, x):
    """Quantos 'alvos' caem (quase) exatamente num ponto de 'x' (x ordenado)."""
    if len(alvos) == 0 or len(x) == 0:
        return 0
    i = np.clip(np.searchsorted(x, alvos), 1, len(x) - 1)
    vizinho = np.where(np.abs(x[i - 1] - alvos) <= np.abs(x[i] - alvos), x[i - 1], x[i])
    return int(np.isclose(alvos, vizinho).sum())


def _tendencia(x, y, alvos):
    """Reta (mínimos quadrados) pelos pontos (x, y), avaliada nos 'alvos'."""
    if len(x) == 1:
        return np.full(len(alvos), y[0])
    inclinacao, intercepto = np.polyfit(x, y, 1)
    return inclinacao * alvos + intercepto


def reamostrar(x, y, grade) -> tuple:
    """
    Valores de (x, y) nos instantes da 'grade': interpolados dentro do
    trecho do arquivo, extrapolados fora (tendência linear dos últimos /
    primeiros N_TENDENCIA pontos). Devolve (valores, n interpolados, n
    extrapolados) — 'interpolados' não conta instantes que coincidem com
    um ponto do arquivo.
    """
    x, y = pontos_validos(x, y)
    if len(x) < 2:
        raise ValueError('precisa de pelo menos 2 pontos para sincronizar.')
    grade = np.asarray(grade, dtype=float)
    valores = np.interp(grade, x, y)
    antes, depois = grade < x[0], grade > x[-1]
    if antes.any():
        k = min(N_TENDENCIA, len(x))
        valores[antes] = _tendencia(x[:k], y[:k], grade[antes])
    if depois.any():
        k = min(N_TENDENCIA, len(x))
        valores[depois] = _tendencia(x[-k:], y[-k:], grade[depois])
    dentro = grade[~(antes | depois)]
    n_extrapolados = int(antes.sum() + depois.sum())
    return valores, len(dentro) - _coincidem(dentro, x), n_extrapolados


def contagem(x, grade) -> tuple:
    """(n interpolados, n extrapolados) sem precisar dos valores — para o resumo da tela."""
    (x,) = pontos_validos(x)
    grade = np.asarray(grade, dtype=float)
    if len(x) == 0:
        return 0, len(grade)
    fora = (grade < x[0]) | (grade > x[-1])
    dentro = grade[~fora]
    return len(dentro) - _coincidem(dentro, x), int(fora.sum())
