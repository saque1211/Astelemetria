"""Medidas de cada curva numa volta.

Trechos de cada curva (distâncias fixas no mapa, iguais em todas as voltas):
  freada  : do começo da freada até o ápice
  entrada : do início da curva até um pouco antes do ápice
  meio    : em volta do ápice (MEIO_FRACAO do comprimento da curva, no mínimo MEIO_MIN_M)
  saída   : do fim do meio até o ponto de saída (SAIDA_EXTRA_M depois da curva)

Vícios procurados em cada trecho:
  saída de frente   : dianteira escorrega bem mais que a traseira
                      (média do ângulo de escorregamento da frente ÷ trás >= RAZAO_SAIDA_FRENTE)
  saída de traseira : o contrário (trás ÷ frente >= RAZAO_SAIDA_TRASEIRA)
  roda travando     : na freada, |taxa de escorregamento| >= TRAVA_SLIP_RATIO por TRAVA_MIN_SEGUNDOS
  roda patinando    : acelerando na saída, |taxa| >= PATINA_SLIP_RATIO por PATINA_MIN_SEGUNDOS

Só razões e valores absolutos são usados, então não importa se o CSP manda o
ângulo em graus ou radianos nem o sinal da taxa de escorregamento.
"""

from __future__ import annotations

from . import util

RODAS = ("fl", "fr", "rl", "rr")
NOME_RODA = {
    "fl": "dianteira esquerda",
    "fr": "dianteira direita",
    "rl": "traseira esquerda",
    "rr": "traseira direita",
}
ZONAS = ("entrada", "meio", "saida")
NOME_ZONA = {"entrada": "na entrada", "meio": "no meio da curva", "saida": "na saída", "freada": "na freada"}


def _passo_medio(t: list[float]) -> float:
    difs = sorted(t[i] - t[i - 1] for i in range(1, len(t))
                  if util.ok(t[i]) and util.ok(t[i - 1]) and 0 < t[i] - t[i - 1] < 500)
    return (difs[len(difs) // 2] / 1000.0) if difs else 1 / 60


def _maior_sequencia(indices: range, condicao, t: list[float], passo: float) -> tuple[float, int]:
    """Duração (s) da maior sequência seguida que cumpre a condição, e onde começa."""
    melhor, onde, ini = 0.0, -1, None
    ultimo = None
    for i in indices:
        if condicao(i):
            if ini is None:
                ini = i
            ultimo = i
        elif ini is not None:
            dur = _duracao(t, ini, ultimo, passo)
            if dur > melhor:
                melhor, onde = dur, ini
            ini = None
    if ini is not None:
        dur = _duracao(t, ini, ultimo, passo)
        if dur > melhor:
            melhor, onde = dur, ini
    return melhor, onde


def _duracao(t, a, b, passo) -> float:
    if util.ok(t[a]) and util.ok(t[b]):
        return (t[b] - t[a]) / 1000.0 + passo
    return (b - a + 1) * passo


def medir_volta(colunas: dict[str, list[float]], comprimento: float, mapa: dict, cfg) -> dict[int, dict]:
    """{número da curva: medidas} para uma volta completa."""
    if not colunas or comprimento <= 0:
        return {}
    d = util.distancia_da_volta(colunas, comprimento)
    n = len(d)
    vazio = [util.NAN] * n
    t = colunas.get("t_ms") or vazio
    vel = colunas.get("vel_kmh") or vazio
    freio = colunas.get("freio") or vazio
    gas = colunas.get("acelerador") or vazio
    marcha = colunas.get("marcha") or vazio
    glat = colunas.get("g_lat") or vazio
    xs, zs = colunas.get("x") or vazio, colunas.get("z") or vazio
    slip = {r: colunas.get("slip_ang_" + r) or vazio for r in RODAS}
    taxa = {r: colunas.get("slip_ratio_" + r) or vazio for r in RODAS}
    passo = _passo_medio(t)
    curvas = mapa.get("curvas") or []
    resultado: dict[int, dict] = {}

    for pos, c in enumerate(curvas):
        if not c.get("mede"):
            continue
        i_a = util.indice_em(d, c["ponto_a_m"])
        i_ini = util.indice_em(d, c["inicio_m"])
        i_ap = util.indice_em(d, c["apice_m"])
        i_fim = util.indice_em(d, c["fim_m"])
        i_sai = util.indice_em(d, c["saida_m"])
        if i_sai >= n or not (i_a < i_ap <= i_sai):
            continue

        # tempo do ponto A até a saída
        t_a = util.interpolar(d, t, c["ponto_a_m"])
        t_s = util.interpolar(d, t, c["saida_m"])
        tempo = (t_s - t_a) / 1000.0 if util.ok(t_a) and util.ok(t_s) else util.NAN

        # começo da freada: a freada que termina mais perto do ápice
        ant = curvas[pos - 1] if pos > 0 else None
        busca_m = max(0.0, c["ponto_a_m"] - 150.0, ant["apice_m"] if ant else 0.0)
        i_busca = util.indice_em(d, busca_m)
        k = None
        for i in range(i_ap, i_busca - 1, -1):
            if util.ok(freio[i]) and freio[i] >= cfg.FREIO_LIGADO:
                k = i
                break
        i_freada = None
        if k is not None:
            while k > i_busca and util.ok(freio[k - 1]) and freio[k - 1] >= cfg.FREIO_LIGADO * 0.5:
                k -= 1
            i_freada = k

        # velocidade mínima, marcha e saída
        trecho = [i for i in range(i_ini, min(i_fim, n - 1) + 1) if util.ok(vel[i])]
        i_min = min(trecho, key=lambda i: vel[i]) if trecho else i_ap
        med = {
            "tempo_s": round(tempo, 3) if util.ok(tempo) else None,
            "ponto_freada_m": round(c["inicio_m"] - d[i_freada], 1) if i_freada is not None else None,
            "freada_x": round(xs[i_freada], 1) if i_freada is not None and util.ok(xs[i_freada]) else None,
            "freada_z": round(zs[i_freada], 1) if i_freada is not None and util.ok(zs[i_freada]) else None,
            "vel_freada_kmh": round(vel[i_freada], 1) if i_freada is not None and util.ok(vel[i_freada]) else None,
            "vel_min_kmh": round(vel[i_min], 1) if util.ok(vel[i_min]) else None,
            "marcha": int(marcha[i_min]) if util.ok(marcha[i_min]) else None,
            "vel_saida_kmh": round(util.interpolar(d, vel, c["saida_m"]), 1)
            if util.ok(util.interpolar(d, vel, c["saida_m"])) else None,
            "equilibrio": {},
            "vicios": [],
        }

        # equilíbrio por trecho
        meia = max(cfg.MEIO_MIN_M, cfg.MEIO_FRACAO * (c["fim_m"] - c["inicio_m"]))
        limites = {
            "entrada": (c["inicio_m"], c["apice_m"] - meia),
            "meio": (c["apice_m"] - meia, c["apice_m"] + meia),
            "saida": (c["apice_m"] + meia, c["saida_m"]),
        }
        for zona, (de, ate) in limites.items():
            if ate <= de:
                continue
            soma_f = soma_t = 0.0
            cont = 0
            for i in range(util.indice_em(d, de), min(util.indice_em(d, ate), n)):
                if not (util.ok(glat[i]) and abs(glat[i]) >= cfg.G_CURVA_MIN):
                    continue
                f = (abs(slip["fl"][i]) + abs(slip["fr"][i])) / 2
                tr = (abs(slip["rl"][i]) + abs(slip["rr"][i])) / 2
                if util.ok(f) and util.ok(tr):
                    soma_f += f
                    soma_t += tr
                    cont += 1
            if cont < cfg.EQUILIBRIO_MIN_AMOSTRAS or soma_t <= 0 or soma_f <= 0:
                continue
            razao = soma_f / soma_t
            med["equilibrio"][zona] = {"razao": round(razao, 3), "amostras": cont}
            if razao >= cfg.RAZAO_SAIDA_FRENTE:
                med["vicios"].append({"tipo": "frente", "zona": zona, "valor": round(razao, 2)})
            elif razao <= 1.0 / cfg.RAZAO_SAIDA_TRASEIRA:
                med["vicios"].append({"tipo": "traseira", "zona": zona, "valor": round(1 / razao, 2)})

        # roda travando na freada
        ini_trava = i_freada if i_freada is not None else i_a
        for r in RODAS:
            sr = taxa[r]

            def travando(i, sr=sr):
                return (util.ok(freio[i]) and freio[i] >= cfg.TRAVA_FREIO_MIN and util.ok(vel[i])
                        and vel[i] >= cfg.TRAVA_VEL_MIN_KMH and util.ok(sr[i]) and abs(sr[i]) >= cfg.TRAVA_SLIP_RATIO)

            dur, onde = _maior_sequencia(range(ini_trava, i_ap + 1), travando, t, passo)
            if dur >= cfg.TRAVA_MIN_SEGUNDOS and onde >= 0:
                med["vicios"].append({"tipo": "trava", "zona": "freada", "roda": r, "segundos": round(dur, 2),
                                      "dist_m": round(d[onde], 1)})

        # roda patinando na saída
        for r in RODAS:
            sr = taxa[r]

            def patinando(i, sr=sr):
                return (util.ok(gas[i]) and gas[i] >= cfg.PATINA_ACELERADOR_MIN
                        and not (util.ok(freio[i]) and freio[i] >= 0.05)
                        and util.ok(sr[i]) and abs(sr[i]) >= cfg.PATINA_SLIP_RATIO)

            dur, onde = _maior_sequencia(range(i_ap, min(i_sai, n - 1) + 1), patinando, t, passo)
            if dur >= cfg.PATINA_MIN_SEGUNDOS and onde >= 0:
                med["vicios"].append({"tipo": "patina", "zona": "saida", "roda": r, "segundos": round(dur, 2),
                                      "dist_m": round(d[onde], 1)})

        resultado[c["numero"]] = med
    return resultado


def curva_do_ponto(mapa: dict, dist_m: float) -> int | None:
    """Número da curva mais perto de um ponto da pista (para eventos)."""
    if not util.ok(dist_m):
        return None
    melhor, menor = None, float("inf")
    for c in mapa.get("curvas") or []:
        if c["ponto_a_m"] <= dist_m <= c["saida_m"]:
            return c["numero"]
        dist = min(abs(dist_m - c["inicio_m"]), abs(dist_m - c["fim_m"]))
        if dist < menor:
            melhor, menor = c["numero"], dist
    return melhor if menor < 300 else None
