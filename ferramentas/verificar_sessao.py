"""Confere um arquivo de sessão do Astelemetria, sem abrir o jogo.

Uso:
    python verificar_sessao.py                 -> pega a sessão mais recente
    python verificar_sessao.py caminho.zip     -> confere esse arquivo
    python verificar_sessao.py pasta_parcial   -> confere uma sessão que não virou .zip

Mostra carro, pista, stints, cada volta (tempo, se contou e por quê) e quantas
amostras por segundo foram gravadas. Só usa a biblioteca padrão do Python.
"""

from __future__ import annotations

import csv
import io
import json
import os
import sys
import zipfile
from pathlib import Path

MOTIVOS_PADRAO = {
    "saida_box": "saída do box",
    "entrada_box": "entrada no box",
    "invalida_ac": "AC invalidou a volta",
    "corte": "cortou a pista",
    "rodada": "rodada",
    "batida": "batida",
    "reset": "reset/teleporte",
    "incompleta": "volta incompleta",
    "sem_tempo": "sem tempo de volta",
}


def pasta_padrao() -> Path:
    docs = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Documents"
    return docs / "Assetto Corsa" / "Astelemetria" / "sessoes"


def carregar(caminho: Path) -> tuple[dict, dict[str, str]]:
    """Devolve (sessao.json, {nome_do_csv: texto}) de um .zip ou de uma pasta parcial."""
    csvs: dict[str, str] = {}
    if caminho.is_dir():
        meta = json.loads((caminho / "sessao.json").read_text(encoding="utf-8"))
        for arq in sorted((caminho / "voltas").glob("*.csv")):
            csvs["voltas/" + arq.name] = arq.read_text(encoding="utf-8")
        return meta, csvs
    with zipfile.ZipFile(caminho) as z:
        meta = json.loads(z.read("sessao.json").decode("utf-8"))
        for nome in sorted(z.namelist()):
            if nome.startswith("voltas/") and nome.endswith(".csv"):
                csvs[nome] = z.read(nome).decode("utf-8")
    return meta, csvs


def ler_csv(texto: str, separador: str = ",") -> tuple[list[str], list[list[str]]]:
    linhas = list(csv.reader(io.StringIO(texto), delimiter=separador))
    if not linhas:
        return [], []
    return linhas[0], linhas[1:]


def tempo(ms) -> str:
    if not isinstance(ms, (int, float)) or ms <= 0:
        return "--:--.---"
    ms = int(round(ms))
    return f"{ms // 60000}:{(ms // 1000) % 60:02d}.{ms % 1000:03d}"


def taxa_amostras(cabecalho: list[str], linhas: list[list[str]]) -> float | None:
    if "t_s" not in cabecalho or len(linhas) < 2:
        return None
    i = cabecalho.index("t_s")
    try:
        t0, t1 = float(linhas[0][i]), float(linhas[-1][i])
    except ValueError:
        return None
    if t1 <= t0:
        return None
    return (len(linhas) - 1) / (t1 - t0)


def resumo(meta: dict, csvs: dict[str, str]) -> tuple[list[str], list[str]]:
    """Texto do resumo e lista de problemas encontrados."""
    out: list[str] = []
    problemas: list[str] = []
    motivos = {**MOTIVOS_PADRAO, **(meta.get("motivos") or {})}
    sep = (meta.get("csv") or {}).get("separador", ",")

    carro = meta.get("carro") or {}
    pista = meta.get("pista") or {}
    out.append(f"Sessão: {meta.get('id')}")
    out.append(f"Carro:  {carro.get('nome')} ({carro.get('id')})")
    layout = f" / {pista['layout']}" if pista.get("layout") else ""
    out.append(f"Pista:  {pista.get('nome')} ({pista.get('id')}{layout}), {pista.get('comprimento_m')} m")
    out.append(f"CSP:    {(meta.get('csp') or {}).get('versao')}   app {meta.get('app_versao')}")
    out.append(f"Criada: {meta.get('criado_em')}   atualizada: {meta.get('atualizado_em')}"
               f"   encerrada: {'sim' if meta.get('encerrada') else 'não'}")
    ausentes = (meta.get("csv") or {}).get("ausentes") or []
    if ausentes:
        problemas.append("colunas sem dado: " + ", ".join(ausentes))
    if meta.get("funcoes_ausentes"):
        problemas.append("funções do CSP ausentes: " + ", ".join(meta["funcoes_ausentes"]))

    out.append("")
    for s in meta.get("stints") or []:
        setup = s.get("setup") or {}
        n_aj = len(setup.get("ajustes") or [])
        out.append(f"Stint {s.get('numero')}: {s.get('contadas')}/{s.get('meta')} voltas válidas"
                   f"  (saiu {s.get('inicio')}, ar {s.get('ar_c')}°C, pista {s.get('pista_c')}°C,"
                   f" {n_aj} ajustes de setup lidos)")

    out.append("")
    out.append(" Nº  stint  tempo       contou  amostras  por seg  motivo / eventos")
    for v in meta.get("voltas") or []:
        nome = v.get("arquivo")
        hz_txt = "   -  "
        if nome:
            if nome not in csvs:
                problemas.append(f"volta {v.get('numero')}: arquivo {nome} não está na sessão")
            else:
                cab, linhas = ler_csv(csvs[nome], sep)
                hz = taxa_amostras(cab, linhas)
                hz_txt = f"{hz:6.1f}" if hz else "   -  "
                if any(len(l) != len(cab) for l in linhas):
                    problemas.append(f"{nome}: linha com número errado de colunas")
        elif v.get("erro_arquivo"):
            problemas.append(f"volta {v.get('numero')}: erro ao salvar: {v['erro_arquivo']}")
        texto_motivos = ", ".join(motivos.get(m, m) for m in v.get("motivos") or [])
        eventos = ", ".join(
            f"{ev.get('tipo')}@{ev.get('dist_m') if ev.get('dist_m') is not None else ev.get('spline')}"
            for ev in v.get("eventos") or []
        )
        extra = texto_motivos + (f"  [{eventos}]" if eventos else "")
        out.append(f"{v.get('numero'):3}  {str(v.get('stint')):>5}  {tempo(v.get('tempo_ms')):>9}"
                   f"   {'SIM' if v.get('conta') else 'não':>4}  {v.get('amostras', 0):8}  {hz_txt}   {extra}")

    soltos = set(csvs) - {v.get("arquivo") for v in meta.get("voltas") or []}
    if soltos:
        out.append("")
        out.append(f"(arquivos de volta sem registro no sessao.json: {', '.join(sorted(soltos))})")
    return out, problemas


def mais_recente(pasta: Path) -> Path | None:
    zips = sorted(pasta.glob("*.zip"), key=lambda p: p.stat().st_mtime)
    return zips[-1] if zips else None


def main(argv: list[str]) -> int:
    if len(argv) > 1:
        caminho = Path(argv[1])
    else:
        caminho = mais_recente(pasta_padrao())
        if caminho is None:
            print(f"Nenhuma sessão em {pasta_padrao()}")
            return 1
    if not caminho.exists():
        print(f"Não achei {caminho}")
        return 1
    try:
        meta, csvs = carregar(caminho)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as erro:
        print(f"Não consegui ler {caminho}: {erro}")
        return 1
    linhas, problemas = resumo(meta, csvs)
    print(f"Arquivo: {caminho}")
    print("\n".join(linhas))
    print()
    if problemas:
        print("PROBLEMAS:")
        for p in problemas:
            print("  - " + p)
        return 2
    print("Tudo certo com o arquivo.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
