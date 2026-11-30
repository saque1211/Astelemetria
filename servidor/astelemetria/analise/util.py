"""Contas pequenas usadas na análise (sem numpy, para a instalação ficar simples)."""

from __future__ import annotations

import bisect
import math

NAN = float("nan")


def ok(v) -> bool:
    return isinstance(v, (int, float)) and not math.isnan(v)


def media(valores) -> float:
    vs = [v for v in valores if ok(v)]
    return sum(vs) / len(vs) if vs else NAN


def percentil(valores, p: float) -> float:
    vs = sorted(v for v in valores if ok(v))
    if not vs:
        return NAN
    k = (len(vs) - 1) * p / 100.0
    i = int(math.floor(k))
    j = min(i + 1, len(vs) - 1)
    return vs[i] + (vs[j] - vs[i]) * (k - i)


def distancia_da_volta(colunas: dict[str, list[float]], comprimento: float) -> list[float]:
    """Distância desde a linha (m), sempre crescente dentro da volta.

    Usa spline × comprimento; corrige o "pulo" perto da linha (spline 0,999 na
    primeira amostra ou 0,001 na última) e força a série a nunca voltar.
    """
    spline = colunas.get("spline") or []
    n = len(spline)
    if comprimento <= 0 or n == 0:
        d = colunas.get("dist_m") or []
        base = list(d)
    else:
        base = []
        for i, s in enumerate(spline):
            if not ok(s):
                base.append(NAN)
                continue
            if i < n * 0.1 and s > 0.9:
                s -= 1.0
            elif i > n * 0.9 and s < 0.1:
                s += 1.0
            base.append(s * comprimento)
    saida, maior = [], -math.inf
    for v in base:
        if ok(v):
            maior = max(maior, v)
        saida.append(maior if maior > -math.inf else NAN)
    return saida


def interpolar(xs: list[float], ys: list[float], x: float) -> float:
    """y em x, com xs crescente. NaN fora da faixa."""
    if not xs or not ok(x) or x < xs[0] or x > xs[-1]:
        return NAN
    i = bisect.bisect_left(xs, x)
    if i < len(xs) and xs[i] == x:
        return ys[i]
    if i == 0:
        return ys[0]
    x0, x1, y0, y1 = xs[i - 1], xs[i], ys[i - 1], ys[i]
    if not (ok(y0) and ok(y1)):
        return y0 if ok(y0) else y1
    if x1 == x0:
        return y0
    return y0 + (y1 - y0) * (x - x0) / (x1 - x0)


def reamostrar(xs: list[float], ys: list[float], grade: list[float]) -> list[float]:
    """ys reamostrado nos pontos da grade (xs crescente)."""
    saida, j, n = [], 0, len(xs)
    for g in grade:
        while j < n - 1 and xs[j + 1] < g:
            j += 1
        if n == 0 or g < xs[0] or g > xs[-1]:
            saida.append(NAN)
            continue
        if j >= n - 1:
            saida.append(ys[-1])
            continue
        x0, x1, y0, y1 = xs[j], xs[j + 1], ys[j], ys[j + 1]
        if not (ok(y0) and ok(y1)):
            saida.append(y0 if ok(y0) else y1)
        elif x1 == x0:
            saida.append(y0)
        else:
            saida.append(y0 + (y1 - y0) * (g - x0) / (x1 - x0))
    return saida


def suavizar_circular(vs: list[float], meia_janela: int) -> list[float]:
    n = len(vs)
    if n == 0 or meia_janela <= 0:
        return list(vs)
    saida = []
    for i in range(n):
        soma, cont = 0.0, 0
        for k in range(i - meia_janela, i + meia_janela + 1):
            v = vs[k % n]
            if ok(v):
                soma += v
                cont += 1
        saida.append(soma / cont if cont else NAN)
    return saida


def indice_em(xs: list[float], x: float) -> int:
    """Primeiro índice com xs[i] >= x (xs crescente)."""
    return bisect.bisect_left(xs, x)
