"""Pré-análise da sessão: problemas que se repetem, onde mandei melhor e o texto do rádio.

Regra do problema de setup: um vício só vira problema se aparecer na mesma
curva em pelo menos PROBLEMA_MIN_VOLTAS voltas válidas do mesmo stint (cada
stint tem um setup). Erro isolado (uma rodada, um corte) aparece como
"isolado, não é setup".

Onde mandei melhor: para cada curva, a volta com o menor tempo do ponto A
(antes da freada) até a saída. Não é a maior velocidade: é quem fez o trecho
todo mais rápido. Valem as voltas válidas e as que só foram invalidadas por
algo que aconteceu em outra curva.
"""

from __future__ import annotations

import math
from collections import Counter

from . import curvas as mod_curvas
from .curvas import NOME_RODA, NOME_ZONA

MOTIVOS = {
    "saida_box": "saída do box",
    "entrada_box": "entrada no box",
    "invalida_ac": "AC invalidou",
    "corte": "cortou a pista",
    "rodada": "rodada",
    "batida": "batida",
    "reset": "reset/teleporte",
    "incompleta": "incompleta",
    "sem_tempo": "sem tempo",
}
INCIDENTES = ("corte", "rodada", "batida")


def tempo_txt(ms) -> str:
    if not isinstance(ms, (int, float)) or ms <= 0:
        return "--:--.---"
    ms = int(round(ms))
    return f"{ms // 60000}:{(ms // 1000) % 60:02d}.{ms % 1000:03d}"


def _eixo(roda: str) -> str:
    return "dianteira" if roda in ("fl", "fr") else "traseira"


def _texto_rodas(rodas: Counter, eixo: str) -> str:
    total = sum(rodas.values())
    roda, qtd = rodas.most_common(1)[0]
    if len(rodas) == 1 or qtd >= math.ceil(total * 0.75):
        return "a " + NOME_RODA[roda]
    return "as dianteiras" if eixo == "dianteira" else "as traseiras"


def _texto_zonas(zonas: Counter) -> str:
    total = sum(zonas.values())
    ordem = [z for z, _ in zonas.most_common()]
    if zonas[ordem[0]] >= math.ceil(total * 0.6) or len(ordem) == 1:
        return NOME_ZONA[ordem[0]]
    a, b = sorted(ordem[:2], key=["entrada", "meio", "saida"].index)
    return f"{NOME_ZONA[a]} e {NOME_ZONA[b].replace('no meio da curva', 'no meio')}"


def _setup_por_nome(stint: dict) -> dict[str, dict]:
    ajustes = ((stint.get("setup") or {}).get("ajustes")) or []
    return {a["nome"]: a for a in ajustes if isinstance(a, dict) and a.get("nome")}


def mudancas_de_setup(anterior: dict | None, atual: dict) -> list[dict]:
    if not anterior:
        return []
    a, b = _setup_por_nome(anterior), _setup_por_nome(atual)
    saida = []
    for nome, depois in b.items():
        antes = a.get(nome)
        if antes is not None and antes.get("valor") != depois.get("valor"):
            saida.append({"nome": nome, "rotulo": depois.get("rotulo") or nome,
                          "antes": antes.get("valor"), "depois": depois.get("valor")})
    return saida


def _eventos_com_curva(volta, mapa) -> list[dict]:
    saida = []
    for ev in volta.eventos:
        dist = ev.get("dist_m")
        saida.append({"tipo": ev.get("tipo"), "dist_m": dist, "vel_kmh": ev.get("vel_kmh"),
                      "curva": mod_curvas.curva_do_ponto(mapa, dist) if dist is not None else None,
                      "detalhe": ev.get("detalhe")})
    return saida


def _pode_comparar_na_curva(volta, curva: dict, eventos: list[dict]) -> bool:
    if not volta.completa:
        return False
    if volta.conta:
        return True
    if not set(volta.motivos) <= set(INCIDENTES):
        return False
    for ev in eventos:
        d = ev.get("dist_m")
        if d is None or curva["ponto_a_m"] - 50 <= d <= curva["saida_m"] + 50:
            return False
    return True


def _problemas_do_stint(validas: list, medidas: dict[int, dict], mapa: dict, cfg) -> tuple[list, list]:
    grupos: dict[tuple, dict] = {}
    voltas_por_curva: Counter = Counter()
    for v in validas:
        med = medidas.get(v.numero) or {}
        for curva, m in med.items():
            voltas_por_curva[curva] += 1
            vistos = set()
            for vicio in m["vicios"]:
                tipo = vicio["tipo"]
                grupo = _eixo(vicio["roda"]) if "roda" in vicio else ""
                chave = (curva, tipo, grupo)
                g = grupos.setdefault(chave, {"voltas": set(), "zonas": Counter(), "rodas": Counter(),
                                              "valores": []})
                g["zonas"][vicio["zona"]] += 1
                if "roda" in vicio:
                    g["rodas"][vicio["roda"]] += 1
                if chave not in vistos:
                    g["voltas"].add(v.numero)
                    g["valores"].append(vicio.get("valor") or vicio.get("segundos") or 0)
                    vistos.add(chave)
    problemas, isolados = [], []
    nomes = {c["numero"]: c["nome"] for c in mapa.get("curvas") or []}
    for (curva, tipo, grupo), g in grupos.items():
        n, total = len(g["voltas"]), voltas_por_curva[curva]
        item = {
            "curva": curva, "nome": nomes.get(curva, f"C{curva}"), "tipo": tipo, "eixo": grupo or None,
            "voltas": sorted(g["voltas"]), "n": n, "de": total,
            "zonas": dict(g["zonas"]), "rodas": dict(g["rodas"]),
            "intensidade": round(sum(g["valores"]) / len(g["valores"]), 2) if g["valores"] else None,
        }
        if tipo in ("frente", "traseira"):
            item["onde"] = _texto_zonas(g["zonas"])
        else:
            item["onde"] = NOME_ZONA["freada"] if tipo == "trava" else NOME_ZONA["saida"]
            item["quem"] = _texto_rodas(g["rodas"], grupo)
        (problemas if n >= cfg.PROBLEMA_MIN_VOLTAS else isolados).append(item)
    problemas.sort(key=lambda p: (-p["n"], -(p["intensidade"] or 0), p["curva"]))
    isolados.sort(key=lambda p: (-p["n"], p["curva"]))
    return problemas, isolados


def frase_problema(p: dict) -> str:
    conta = f"({p['n']} de {p['de']} voltas)"
    if p["tipo"] == "frente":
        return f"{p['nome']}: saindo de frente {p['onde']} {conta}."
    if p["tipo"] == "traseira":
        return f"{p['nome']}: traseira escapando {p['onde']} {conta}."
    if p["tipo"] == "trava":
        return f"{p['nome']}: travando {p['quem']} na freada {conta}."
    return f"{p['nome']}: patinando {p['quem']} na saída {conta}."


def _nome_evento(tipo: str) -> str:
    return {"rodada": "rodada", "batida": "batida", "corte": "corte"}.get(tipo, tipo)


def _texto_stint(stint: dict, voltas: list, validas: list, problemas: list, eventos: list, cfg) -> list[str]:
    linhas = []
    tempos = [(v.tempo_ms, v.numero) for v in validas if v.tempo_ms]
    if not validas:
        linhas.append(f"Stint {stint['numero']}: nenhuma volta válida ainda ({len(voltas)} gravadas).")
    else:
        melhor = min(tempos) if tempos else None
        media = sum(t for t, _ in tempos) / len(tempos) if tempos else None
        cab = f"Stint {stint['numero']}: {len(validas)} voltas válidas"
        if melhor:
            cab += f", melhor {tempo_txt(melhor[0])} (V{melhor[1]})"
        if media and len(tempos) > 1:
            cab += f", média {tempo_txt(media)}"
        linhas.append(cab + ".")
    minimo = int(cfg.PROBLEMA_MIN_VOLTAS)
    if 0 < len(validas) < minimo:
        linhas.append(f"Com só {len(validas)} válidas não dá pra cravar problema de setup (preciso de {minimo}).")
    elif validas and not problemas:
        linhas.append(f"Nada se repetiu em {minimo} voltas ou mais. Sem vício claro de setup.")
    for p in problemas[:5]:
        linhas.append(frase_problema(p))
    if len(problemas) > 5:
        linhas.append(f"E mais {len(problemas) - 5} pontos menores no celular.")
    if eventos:
        partes = []
        for e in eventos[:3]:
            onde = f" perto da C{e['curva']}" if e.get("curva") else ""
            partes.append(f"{_nome_evento(e['tipo'])} na V{e['volta']}{onde}")
        linhas.append("Isolado, não é setup: " + "; ".join(partes) + ".")
    return linhas


def analisar_sessao(sessao, mapa: dict, cfg, medir=None) -> dict:
    """Tudo o que o celular e o jogo mostram sobre uma sessão."""
    comprimento = mapa.get("comprimento_m") or sessao.comprimento
    if medir is None:
        def medir(volta):
            return mod_curvas.medir_volta(volta.colunas(), comprimento, mapa, cfg)

    medidas: dict[int, dict] = {}
    for v in sessao.voltas:
        if v.completa:
            medidas[v.numero] = medir(v) or {}

    eventos_por_volta = {v.numero: _eventos_com_curva(v, mapa) for v in sessao.voltas}
    validas_todas = [v for v in sessao.voltas if v.conta and v.tempo_ms]
    melhor_volta = min(validas_todas, key=lambda v: v.tempo_ms) if validas_todas else None

    voltas_saida = []
    for v in sessao.voltas:
        voltas_saida.append({
            "numero": v.numero, "stint": v.stint, "tempo_ms": v.tempo_ms, "tempo": tempo_txt(v.tempo_ms),
            "conta": v.conta, "motivos": [MOTIVOS.get(m, m) for m in v.motivos],
            "eventos": eventos_por_volta[v.numero], "hora": v.info.get("hora"),
            "melhor": melhor_volta is not None and v.numero == melhor_volta.numero,
        })

    # onde mandei melhor
    melhor_por_curva = {}
    for c in mapa.get("curvas") or []:
        candidatos = []
        for v in sessao.voltas:
            m = (medidas.get(v.numero) or {}).get(c["numero"])
            if m and m.get("tempo_s") and _pode_comparar_na_curva(v, c, eventos_por_volta[v.numero]):
                candidatos.append((m["tempo_s"], v, m))
        if candidatos:
            tempo, v, m = min(candidatos, key=lambda x: x[0])
            melhor_por_curva[str(c["numero"])] = {
                "volta": v.numero, "stint": v.stint, "tempo_s": tempo,
                "ponto_freada_m": m["ponto_freada_m"], "vel_freada_kmh": m["vel_freada_kmh"],
                "vel_min_kmh": m["vel_min_kmh"], "marcha": m["marcha"], "vel_saida_kmh": m["vel_saida_kmh"],
                "freada_x": m["freada_x"], "freada_z": m["freada_z"],
                "voltas_comparadas": len(candidatos),
                "diferenca_media_s": round(sum(x[0] for x in candidatos) / len(candidatos) - tempo, 3),
            }

    # stints
    stints_saida, anterior = [], None
    for s in sessao.stints:
        voltas = [v for v in sessao.voltas if v.stint == s.get("numero")]
        validas = [v for v in voltas if v.conta and v.completa]
        problemas, isolados = _problemas_do_stint(validas, medidas, mapa, cfg)
        eventos = []
        for v in voltas:
            for e in eventos_por_volta[v.numero]:
                if e["tipo"] in INCIDENTES:
                    eventos.append(dict(e, volta=v.numero))
        tempos = [v.tempo_ms for v in validas if v.tempo_ms]
        setup = s.get("setup") or {}
        stints_saida.append({
            "numero": s.get("numero"), "meta": s.get("meta"), "contadas": s.get("contadas"),
            "inicio": s.get("inicio"), "fim": s.get("fim"), "ar_c": s.get("ar_c"), "pista_c": s.get("pista_c"),
            "voltas": [v.numero for v in voltas], "validas": len(validas),
            "melhor_ms": min(tempos) if tempos else None, "melhor": tempo_txt(min(tempos)) if tempos else None,
            "media_ms": sum(tempos) / len(tempos) if tempos else None,
            "setup_arquivo": setup.get("arquivo"), "ajustes": setup.get("ajustes") or [],
            "mudancas": mudancas_de_setup(anterior, s),
            "preanalise": {
                "linhas": _texto_stint(s, voltas, validas, problemas, eventos, cfg),
                "problemas": problemas, "isolados": isolados, "eventos": eventos,
            },
        })
        anterior = s

    # a pré-análise "da vez" é a do último stint que tem volta
    atual = next((s for s in reversed(stints_saida) if s["voltas"]), stints_saida[-1] if stints_saida else None)

    return {
        "sessao": {
            "id": sessao.id, "carro": sessao.carro.get("nome") or sessao.carro.get("id"),
            "carro_id": sessao.carro.get("id"), "pista": sessao.pista.get("nome") or sessao.pista.get("id"),
            "pista_id": sessao.chave_pista, "criado_em": sessao.meta.get("criado_em"),
            "atualizado_em": sessao.meta.get("atualizado_em"), "encerrada": bool(sessao.meta.get("encerrada")),
            "comprimento_m": comprimento,
        },
        "mapa": {
            "curvas": mapa.get("curvas") or [], "tracado": mapa.get("tracado") or {"x": [], "z": []},
            "provisorio": bool(mapa.get("provisorio")), "criado_em": mapa.get("criado_em"),
            "sessao_origem": mapa.get("sessao_origem"),
        },
        "voltas": voltas_saida,
        "melhor_volta": melhor_volta.numero if melhor_volta else None,
        "melhor_tempo": tempo_txt(melhor_volta.tempo_ms) if melhor_volta else None,
        "stints": stints_saida,
        "melhor_por_curva": melhor_por_curva,
        "medidas": {str(k): {str(c): m for c, m in v.items()} for k, v in medidas.items()},
        "preanalise": {"stint": atual["numero"], **atual["preanalise"]} if atual else None,
    }


def resumo_para_jogo(analise: dict, stint: int | None = None) -> list[str]:
    """Linhas curtas para a janela do jogo (no box)."""
    if not analise or not analise.get("stints"):
        return ["Sem voltas gravadas ainda."]
    alvo = None
    if stint is not None:
        alvo = next((s for s in analise["stints"] if s["numero"] == stint), None)
    if alvo is None:
        alvo = next((s for s in reversed(analise["stints"]) if s["voltas"]), analise["stints"][-1])
    return list(alvo["preanalise"]["linhas"])

