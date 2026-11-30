"""Gera arquivos de sessão sintéticos (mesmo formato do app do jogo) para testar a análise.

A pista é feita de retas e curvas de raio conhecido. A velocidade vem de uma
simulação simples (limite de aderência na curva, aceleração e freada nas
retas). Dá para "plantar" vícios em voltas escolhidas e conferir se a análise
acha.
"""

from __future__ import annotations

import io
import json
import math
import random
import zipfile
from pathlib import Path

G = 9.81
MU = 1.2            # aderência lateral (G)
V_MAX = 61.0        # m/s
A_ACEL = 5.0
A_FREIO = 11.0

PISTA_PADRAO = [
    ("reta", 400), ("curva", 60, 90, 1), ("reta", 250), ("curva", 120, 60, -1),
    ("reta", 300), ("curva", 40, 120, 1), ("reta", 200), ("curva", 200, 45, -1),
    ("reta", 350), ("curva", 70, 90, 1), ("reta", 300), ("curva", 50, 105, 1), ("reta", 150),
]

COLUNAS = ["t_ms", "t_s", "dist_m", "spline", "x", "y", "z", "vel_kmh", "acelerador", "freio", "volante",
           "marcha", "rpm", "g_lat", "g_lon", "g_vert", "yaw", "vel_lat", "vel_frente", "pit", "rodas_fora",
           "colisao", "valida_ac"]
for _r in ("fl", "fr", "rl", "rr"):
    COLUNAS += [f"slip_ang_{_r}", f"slip_ratio_{_r}", f"temp_in_{_r}", f"temp_meio_{_r}", f"temp_out_{_r}",
                f"pressao_{_r}", f"susp_{_r}"]


def montar_pista(segmentos=PISTA_PADRAO):
    """Um ponto por metro: x, z, raio com sinal (0 = reta), índice da curva."""
    x = z = ang = 0.0
    pts, curvas = [], []
    idx_curva = -1
    for seg in segmentos:
        if seg[0] == "reta":
            for _ in range(int(seg[1])):
                pts.append((x, z, 0.0, -1))
                x += math.cos(ang)
                z += math.sin(ang)
        else:
            _, raio, graus, lado = seg
            idx_curva += 1
            comp = int(raio * math.radians(graus))
            ini = len(pts)
            for _ in range(comp):
                pts.append((x, z, lado * raio, idx_curva))
                ang += lado / raio
                x += math.cos(ang)
                z += math.sin(ang)
            curvas.append({"inicio": ini, "fim": len(pts), "raio": raio})
    return pts, curvas


def perfil_velocidade(pts, fator=1.0):
    n = len(pts)
    lim = []
    for i, (_, _, r, c) in enumerate(pts):
        if r:
            v = math.sqrt(MU * fator * G * abs(r))
            lim.append(min(V_MAX, v))
        else:
            lim.append(V_MAX)
    # leve "mergulho" no meio de cada curva para o ápice ficar no meio
    i = 0
    while i < n:
        if pts[i][3] >= 0:
            j = i
            while j < n and pts[j][3] == pts[i][3]:
                j += 1
            for k in range(i, j):
                frac = (k - i) / max(1, j - i - 1)
                lim[k] *= 1 - 0.03 * math.sin(math.pi * frac)
            i = j
        else:
            i += 1
    v = lim[:]
    for _ in range(2):  # duas passadas para fechar a volta
        for i in range(1, n):
            v[i] = min(v[i], math.sqrt(v[i - 1] ** 2 + 2 * A_ACEL))
        v[0] = min(v[0], math.sqrt(v[-1] ** 2 + 2 * A_ACEL))
        for i in range(n - 2, -1, -1):
            v[i] = min(v[i], math.sqrt(v[i + 1] ** 2 + 2 * A_FREIO))
        v[-1] = min(v[-1], math.sqrt(v[0] ** 2 + 2 * A_FREIO))
    return v


def _marcha(kmh):
    for m, lim in enumerate((60, 95, 130, 165, 200), start=1):
        if kmh < lim:
            return m
    return 6


def gerar_volta(pts, curvas, numero, vicios, rng, t_sessao, fator=1.0, hz=60):
    """Linhas da volta (lista de listas) e o tempo em ms."""
    v = perfil_velocidade(pts, fator)
    n = len(pts)
    tempos = [0.0]
    for i in range(1, n):
        tempos.append(tempos[-1] + 2 / (v[i] + v[i - 1]))
    total = tempos[-1] + 2 / (v[0] + v[-1])
    linhas = []
    k, t = 0, 0.0
    while t < total - 1e-9:
        while k < n - 1 and tempos[k + 1] <= t:
            k += 1
        i = k
        vi = v[i]
        x, z, r, c = pts[i]
        dv = (v[(i + 1) % n] - v[i - 1]) / 2 * vi  # dv/dt aproximado
        glat = (vi * vi / abs(r) / G) * (1 if r > 0 else -1) if r else 0.0
        frei = min(1.0, max(0.0, -dv / A_FREIO)) if dv < -1.0 else 0.0
        acel = 1.0 if dv > 0.3 else (0.45 if r else (0.9 if not frei else 0.0))
        base = 3.0 * abs(glat)
        sa = {w: base * (1 + rng.uniform(-0.03, 0.03)) for w in ("fl", "fr", "rl", "rr")}
        sr = {w: (-0.03 if frei else 0.02) for w in ("fl", "fr", "rl", "rr")}
        for vi_ in vicios:
            if numero not in vi_["voltas"]:
                continue
            cv = curvas[vi_["curva"]]
            ini, fim = cv["inicio"], cv["fim"]
            meio = (ini + fim) // 2
            tipo = vi_["tipo"]
            if tipo in ("frente", "traseira") and c == vi_["curva"]:
                frac = (i - ini) / max(1, fim - ini)
                zona = "entrada" if frac < 0.3 else ("meio" if frac < 0.7 else "saida")
                if zona == vi_.get("zona", "meio"):
                    alvo = ("fl", "fr") if tipo == "frente" else ("rl", "rr")
                    for w in alvo:
                        sa[w] *= vi_.get("fator", 1.8)
            elif tipo == "trava" and frei > 0.3 and ini - 60 <= i < ini:
                sr[vi_["roda"]] = -0.6
            elif tipo == "patina" and meio + 5 <= i < fim + 30 and not frei:
                acel = 1.0
                for w in vi_["rodas"]:
                    sr[w] = 0.4
        linha = [t * 1000, t_sessao + t, float(i), i / n, x, 0.0, z, vi * 3.6, acel, frei, 0.0,
                 float(_marcha(vi * 3.6)), 3000 + vi * 80, glat, dv / G, 0.0, glat * G / max(vi, 1),
                 0.0, vi, 0, 0, 0.0, 1]
        for w in ("fl", "fr", "rl", "rr"):
            linha += [sa[w], sr[w], 80.0, 82.0, 78.0, 27.5, 0.05]
        linhas.append(linha)
        t += 1 / hz
    return linhas, total * 1000


def _csv(linhas):
    saida = [",".join(COLUNAS)]
    for l in linhas:
        saida.append(",".join(f"{v:.4f}" if isinstance(v, float) else str(v) for v in l))
    return "\n".join(saida) + "\n"


def gerar_sessao(destino: Path, voltas: int = 6, vicios=(), incidentes=None, id_sessao="2026-11-30_10-00-00_carro_teste",
                 pista_id="pista_teste", segmentos=PISTA_PADRAO, seed=1, stints=None, setups=None,
                 como_pasta=False, comprimento_informado=True):
    """Cria um .zip (ou pasta parcial) de sessão. `stints`: lista com quantas voltas cada stint tem."""
    rng = random.Random(seed)
    pts, curvas = montar_pista(segmentos)
    comprimento = float(len(pts))
    incidentes = incidentes or {}
    stints = stints or [voltas]
    setups = setups or [{"WING_1": 4, "PRESSURE_LF": 26}] * len(stints)
    arquivos, meta_voltas, meta_stints = {}, [], []
    numero, t_sessao = 0, 0.0
    for s_idx, qtd in enumerate(stints, start=1):
        st = {"numero": s_idx, "meta": 5, "contadas": 0, "voltas": [],
              "inicio": f"2026-11-30 10:{s_idx:02d}:00", "ar_c": 24.0, "pista_c": 31.0,
              "setup": {"arquivo": f"setup_{s_idx}.ini", "ajustes": [
                  {"nome": k, "rotulo": k, "valor": val, "min": 0, "max": 50, "passo": 1}
                  for k, val in setups[s_idx - 1].items()]}}
        for _ in range(qtd):
            numero += 1
            fator = 1.0 - rng.uniform(0, 0.012)
            linhas, tempo = gerar_volta(pts, curvas, numero, vicios, rng, t_sessao, fator)
            t_sessao += tempo / 1000
            nome = f"voltas/volta_{numero:03d}.csv"
            arquivos[nome] = _csv(linhas)
            inc = incidentes.get(numero)
            eventos, motivos = [], []
            if inc:
                motivos = [inc["tipo"]]
                cv = curvas[inc["curva"]]
                d = float(cv["inicio"] + 10)
                eventos = [{"tipo": inc["tipo"], "dist_m": d, "spline": d / comprimento, "vel_kmh": 80.0,
                            "t_ms": 1000.0, "detalhe": {}}]
            conta = not motivos
            if conta:
                st["contadas"] += 1
            st["voltas"].append(numero)
            meta_voltas.append({"numero": numero, "stint": s_idx, "conta": conta, "motivos": motivos,
                                "eventos": eventos, "tempo_ms": round(tempo), "inteira": True, "fim": "linha",
                                "arquivo": nome, "amostras": len(linhas), "contagem": st["contadas"] if conta else None})
        meta_stints.append(st)
    meta = {
        "formato": "astelemetria-sessao", "versao_formato": 1, "app_versao": "teste", "id": id_sessao,
        "criado_em": "2026-11-30 10:00:00", "atualizado_em": "2026-11-30 10:30:00", "encerrada": True,
        "csp": {"versao": "teste"}, "carro": {"id": "carro_teste", "nome": "Carro Teste"},
        "pista": {"id": pista_id, "layout": None, "nome": "Pista Teste",
                  "comprimento_m": comprimento if comprimento_informado else 0},
        "amostras_por_segundo": 60, "csv": {"separador": ",", "colunas": [], "ausentes": []},
        "stints": meta_stints, "voltas": meta_voltas,
    }
    destino = Path(destino)
    if como_pasta:
        (destino / "voltas").mkdir(parents=True, exist_ok=True)
        (destino / "sessao.json").write_text(json.dumps(meta), encoding="utf-8")
        for nome, texto in arquivos.items():
            (destino / nome).write_text(texto, encoding="utf-8")
    else:
        destino.parent.mkdir(parents=True, exist_ok=True)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("sessao.json", json.dumps(meta))
            for nome, texto in arquivos.items():
                z.writestr(nome, texto)
        destino.write_bytes(buf.getvalue())
    return {"curvas": curvas, "comprimento": comprimento, "meta": meta}
