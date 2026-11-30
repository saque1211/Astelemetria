"""Mapa da pista: onde estão as curvas e qual o número de cada uma.

Como acha as curvas: curva é onde o carro puxa força G lateral de verdade.
Faz a média do G lateral de várias voltas ao longo da distância e marca os
trechos acima de uma fração do pico (CURVA_FRACAO_G_PICO), sempre virando para
o mesmo lado. Por isso uma curva rápida, que quase não tira velocidade, também
entra. Trechos curtos são descartados e pedaços muito próximos virando para o
mesmo lado são juntados. O ápice é o ponto mais lento do trecho.

Numeração estável: a primeira vez que uma pista é analisada com voltas
suficientes (MAPA_VOLTAS_MIN), o mapa é salvo em pistas/<pista>.json e passa a
ser usado em todas as sessões. Assim a C3 é sempre a mesma C3. Dá para refazer
o mapa pelo celular se o primeiro ficou ruim.
"""

from __future__ import annotations

import json
import logging
import math
import time
from pathlib import Path

from . import util

log = logging.getLogger("astelemetria.pista")

PASSO_M = 5.0
VERSAO_MAPA = 1


def estimar_comprimento(voltas: list[dict[str, list[float]]]) -> float:
    """Comprimento da pista integrando a velocidade (quando o jogo não informou)."""
    estimativas = []
    for c in voltas:
        t, v = c.get("t_ms") or [], c.get("vel_kmh") or []
        total = 0.0
        for i in range(1, min(len(t), len(v))):
            if util.ok(t[i]) and util.ok(t[i - 1]) and util.ok(v[i]):
                dt = (t[i] - t[i - 1]) / 1000.0
                if 0 < dt < 1:
                    total += v[i] / 3.6 * dt
        if total > 100:
            estimativas.append(total)
    estimativas.sort()
    return estimativas[len(estimativas) // 2] if estimativas else 0.0


def _regioes(sinal: list[float], limiar: float) -> list[tuple[int, int, int]]:
    """Trechos contínuos (início, fim inclusive, lado) acima do limiar."""
    regioes, ini, lado = [], None, 0
    for i, g in enumerate(sinal):
        s = 1 if (util.ok(g) and g > 0) else -1
        acima = util.ok(g) and abs(g) >= limiar
        if acima and ini is not None and s == lado:
            continue
        if ini is not None:
            regioes.append((ini, i - 1, lado))
            ini = None
        if acima:
            ini, lado = i, s
    if ini is not None:
        regioes.append((ini, len(sinal) - 1, lado))
    return regioes


def detectar(voltas: list[dict[str, list[float]]], comprimento: float, cfg) -> dict:
    """Monta o mapa a partir das colunas de algumas voltas completas."""
    if comprimento <= 0:
        comprimento = estimar_comprimento(voltas)
    if comprimento <= 0 or not voltas:
        return {"curvas": [], "tracado": {"x": [], "z": []}, "comprimento_m": comprimento}

    n = int(comprimento // PASSO_M)
    grade = [i * PASSO_M for i in range(n)]
    g_somas, v_somas = [0.0] * n, [0.0] * n
    g_cont, v_cont = [0] * n, [0] * n
    melhor, melhor_t = None, math.inf
    for c in voltas:
        d = util.distancia_da_volta(c, comprimento)
        g = util.reamostrar(d, c.get("g_lat") or [], grade)
        v = util.reamostrar(d, c.get("vel_kmh") or [], grade)
        for i in range(n):
            if util.ok(g[i]):
                g_somas[i] += g[i]
                g_cont[i] += 1
            if util.ok(v[i]):
                v_somas[i] += v[i]
                v_cont[i] += 1
        t = c.get("t_ms") or []
        tempo = t[-1] if t and util.ok(t[-1]) else math.inf
        if tempo < melhor_t:
            melhor, melhor_t = (c, d), tempo
    g_med = [g_somas[i] / g_cont[i] if g_cont[i] else util.NAN for i in range(n)]
    v_med = [v_somas[i] / v_cont[i] if v_cont[i] else util.NAN for i in range(n)]
    g_med = util.suavizar_circular(g_med, 1)

    # traçado para o desenho (da volta mais rápida), um ponto a cada 10 m
    c_ref, d_ref = melhor
    grade_mapa = grade[::2]
    xs = util.reamostrar(d_ref, c_ref.get("x") or [], grade_mapa)
    zs = util.reamostrar(d_ref, c_ref.get("z") or [], grade_mapa)
    tracado = {"x": [round(v, 1) if util.ok(v) else None for v in xs],
               "z": [round(v, 1) if util.ok(v) else None for v in zs],
               "passo_m": PASSO_M * 2}

    pico = util.percentil([abs(g) for g in g_med], 95)
    base = {"comprimento_m": round(comprimento, 1), "tracado": tracado, "pico_g": round(pico, 3)
            if util.ok(pico) else None, "curvas": []}
    if not util.ok(pico) or pico < 0.3:
        return base
    limiar = max(cfg.CURVA_FRACAO_G_PICO * pico, cfg.CURVA_G_MIN)
    base["limiar_g"] = round(limiar, 3)

    # Gira o sinal para começar numa reta (menor G), para nenhuma curva
    # ficar partida no fim da volta.
    k0 = min(range(n), key=lambda i: abs(g_med[i]) if util.ok(g_med[i]) else math.inf)
    girado = g_med[k0:] + g_med[:k0]
    regioes = _regioes(girado, limiar)

    # junta trechos do mesmo lado separados por pouco
    juntar = max(0, int(cfg.CURVA_JUNTAR_M // PASSO_M))
    juntas: list[list[int]] = []
    for ini, fim, lado in regioes:
        if juntas and juntas[-1][2] == lado and ini - juntas[-1][1] - 1 <= juntar:
            juntas[-1][1] = fim
        else:
            juntas.append([ini, fim, lado])
    minimo = max(1, int(math.ceil(cfg.CURVA_COMPRIMENTO_MIN_M / PASSO_M)))
    juntas = [r for r in juntas if r[1] - r[0] + 1 >= minimo]

    curvas = []
    for ini, fim, lado in juntas:
        idx = [(k0 + i) % n for i in range(ini, fim + 1)]
        com_vel = [i for i in idx if util.ok(v_med[i])]
        apice = min(com_vel, key=lambda i: v_med[i]) if com_vel else max(idx, key=lambda i: abs(g_med[i]))
        curvas.append({
            "inicio_m": round(grade[idx[0]], 1),
            "apice_m": round(grade[apice], 1),
            "fim_m": round(grade[idx[-1]] + PASSO_M, 1),
            "lado": lado,
            "g_pico": round(max(abs(g_med[i]) for i in idx), 3),
            "vel_min_ref": round(v_med[apice], 1) if util.ok(v_med[apice]) else None,
            "cruza_linha": grade[idx[0]] > grade[idx[-1]],
        })
    curvas.sort(key=lambda c: c["apice_m"])
    _completar_trechos(curvas, comprimento, cfg)
    for i, c in enumerate(curvas, start=1):
        c["numero"] = i
        c["nome"] = f"C{i}"
        for eixo in ("x", "z"):
            v = util.interpolar(d_ref, c_ref.get(eixo) or [], c["apice_m"])
            c[eixo] = round(v, 1) if util.ok(v) else None
    base["curvas"] = curvas
    return base


def _completar_trechos(curvas: list[dict], comprimento: float, cfg) -> None:
    """Ponto A (antes da freada) e ponto de saída de cada curva, fixos no mapa.

    O tempo de "onde mandei melhor" é medido de A até a saída: A fica no máximo
    JANELA_ANTES_M antes da curva e nunca antes do meio da reta anterior; a
    saída fica SAIDA_EXTRA_M depois da curva, sem invadir a próxima.
    """
    n = len(curvas)
    for i, c in enumerate(curvas):
        ant = curvas[i - 1] if n > 1 else None
        prox = curvas[(i + 1) % n] if n > 1 else None
        fim_ant = (ant["fim_m"] - (comprimento if i == 0 else 0)) if ant else c["inicio_m"] - cfg.JANELA_ANTES_M
        meio_reta = (fim_ant + c["inicio_m"]) / 2
        a = max(c["inicio_m"] - cfg.JANELA_ANTES_M, meio_reta)
        ini_prox = (prox["inicio_m"] + (comprimento if i == n - 1 else 0)) if prox else math.inf
        saida = min(c["fim_m"] + cfg.SAIDA_EXTRA_M, max(c["fim_m"], ini_prox))
        # cada volta começa e termina na linha: o trecho fica dentro dela
        c["ponto_a_m"] = round(max(0.0, a), 1)
        c["saida_m"] = round(min(comprimento - 1.0, saida), 1)
        # curva que atravessa a linha de chegada não dá para medir numa volta só
        c["mede"] = not c["cruza_linha"] and c["ponto_a_m"] < c["apice_m"] < c["saida_m"]


def arquivo_do_mapa(pasta_pistas: Path, chave_pista: str) -> Path:
    seguro = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in chave_pista)
    return pasta_pistas / f"{seguro}.json"


def carregar(pasta_pistas: Path, chave_pista: str) -> dict | None:
    arq = arquivo_do_mapa(pasta_pistas, chave_pista)
    if not arq.exists():
        return None
    try:
        mapa = json.loads(arq.read_text(encoding="utf-8"))
    except (OSError, ValueError) as erro:
        log.warning("mapa da pista ilegível %s: %s", arq, erro)
        return None
    return mapa if mapa.get("versao") == VERSAO_MAPA else None


def salvar(pasta_pistas: Path, chave_pista: str, mapa: dict, origem: str) -> dict:
    mapa = dict(mapa)
    mapa.update(versao=VERSAO_MAPA, pista=chave_pista, sessao_origem=origem,
                criado_em=time.strftime("%Y-%m-%d %H:%M:%S"))
    pasta_pistas.mkdir(parents=True, exist_ok=True)
    arq = arquivo_do_mapa(pasta_pistas, chave_pista)
    tmp = arq.with_suffix(".tmp")
    tmp.write_text(json.dumps(mapa, ensure_ascii=False), encoding="utf-8")
    tmp.replace(arq)
    log.info("mapa de curvas salvo: %s (%d curvas, sessão %s)", arq.name, len(mapa["curvas"]), origem)
    return mapa


def apagar(pasta_pistas: Path, chave_pista: str) -> None:
    arq = arquivo_do_mapa(pasta_pistas, chave_pista)
    if arq.exists():
        arq.unlink()
