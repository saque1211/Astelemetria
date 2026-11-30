"""Leitura dos arquivos de sessão gravados pelo app do jogo.

Uma sessão pode estar:
  - fechada num .zip (sessoes/<id>.zip), ou
  - ainda solta em sessoes/_parcial/<id>/ (sessão em andamento ou que caiu).

As colunas de cada volta viram listas de float (vazio vira NaN). Os arquivos já
lidos ficam guardados na memória pela data de modificação, para a análise ao
vivo só ler a volta nova.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import math
import threading
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger("astelemetria.sessao")

NAN = float("nan")

_cache_lock = threading.Lock()
_cache_csv: dict[tuple, dict[str, list[float]]] = {}
_CACHE_MAX = 400


def _para_float(texto: str) -> float:
    if not texto:
        return NAN
    try:
        return float(texto)
    except ValueError:
        return NAN


def ler_colunas(texto: str, separador: str = ",") -> dict[str, list[float]]:
    leitor = csv.reader(io.StringIO(texto), delimiter=separador)
    try:
        cabecalho = next(leitor)
    except StopIteration:
        return {}
    linhas = [l for l in leitor if len(l) == len(cabecalho)]
    colunas: dict[str, list[float]] = {}
    for i, nome in enumerate(cabecalho):
        colunas[nome] = [_para_float(l[i]) for l in linhas]
    return colunas


def _guardar(chave: tuple, valor: dict[str, list[float]]) -> None:
    with _cache_lock:
        if len(_cache_csv) >= _CACHE_MAX:
            for k in list(_cache_csv)[: _CACHE_MAX // 4]:
                del _cache_csv[k]
        _cache_csv[chave] = valor


def _do_cache(chave: tuple):
    with _cache_lock:
        return _cache_csv.get(chave)


@dataclass
class Volta:
    info: dict
    sessao: "Sessao"
    _colunas: dict[str, list[float]] | None = field(default=None, repr=False)

    @property
    def numero(self) -> int:
        return int(self.info.get("numero") or 0)

    @property
    def stint(self) -> int | None:
        return self.info.get("stint")

    @property
    def conta(self) -> bool:
        return bool(self.info.get("conta"))

    @property
    def motivos(self) -> list[str]:
        return list(self.info.get("motivos") or [])

    @property
    def eventos(self) -> list[dict]:
        return list(self.info.get("eventos") or [])

    @property
    def tempo_ms(self) -> float | None:
        t = self.info.get("tempo_ms")
        return float(t) if isinstance(t, (int, float)) and t > 0 else None

    @property
    def completa(self) -> bool:
        """Cruzou a linha no começo e no fim (dá para comparar com as outras)."""
        return bool(self.info.get("inteira")) and self.info.get("fim") == "linha" and self.tem_dados

    @property
    def tem_dados(self) -> bool:
        return bool(self.info.get("arquivo")) and self.sessao.tem_arquivo(self.info["arquivo"])

    def colunas(self) -> dict[str, list[float]]:
        if self._colunas is None:
            self._colunas = self.sessao.ler_volta(self.info.get("arquivo") or "")
        return self._colunas


class Sessao:
    """Uma sessão (zip ou pasta parcial)."""

    def __init__(self, caminho: Path):
        self.caminho = Path(caminho)
        self.eh_zip = self.caminho.suffix.lower() == ".zip"
        self._nomes: set[str] = set()
        self._assinatura: tuple = ()
        if self.eh_zip:
            with zipfile.ZipFile(self.caminho) as z:
                self.meta = json.loads(z.read("sessao.json").decode("utf-8"))
                infos = z.infolist()
                self._nomes = {i.filename for i in infos}
                self._assinatura = tuple(sorted((i.filename, i.file_size, i.CRC) for i in infos))
        else:
            self.meta = json.loads((self.caminho / "sessao.json").read_text(encoding="utf-8"))
            pasta = self.caminho / "voltas"
            arquivos = sorted(pasta.glob("*.csv")) if pasta.is_dir() else []
            self._nomes = {"voltas/" + a.name for a in arquivos}
            st = (self.caminho / "sessao.json").stat()
            self._assinatura = (("sessao.json", st.st_size, st.st_mtime_ns),) + tuple(
                (a.name, a.stat().st_size, a.stat().st_mtime_ns) for a in arquivos)
        self.separador = (self.meta.get("csv") or {}).get("separador", ",")
        self.voltas = [Volta(v, self) for v in self.meta.get("voltas") or []]

    # ------------------------------------------------------------------
    @property
    def id(self) -> str:
        return str(self.meta.get("id") or self.caminho.stem)

    @property
    def assinatura(self) -> tuple:
        """Muda sempre que a sessão ganha volta nova (para o cache da análise)."""
        return self._assinatura

    @property
    def carro(self) -> dict:
        return self.meta.get("carro") or {}

    @property
    def pista(self) -> dict:
        return self.meta.get("pista") or {}

    @property
    def chave_pista(self) -> str:
        p = self.pista
        chave = str(p.get("id") or "pista")
        if p.get("layout"):
            chave += "-" + str(p["layout"])
        return chave

    @property
    def comprimento(self) -> float:
        c = self.pista.get("comprimento_m")
        return float(c) if isinstance(c, (int, float)) and c > 0 else 0.0

    @property
    def stints(self) -> list[dict]:
        return list(self.meta.get("stints") or [])

    def tem_arquivo(self, nome: str) -> bool:
        return nome in self._nomes

    def ler_volta(self, nome: str) -> dict[str, list[float]]:
        if not nome or nome not in self._nomes:
            return {}
        if self.eh_zip:
            st = self.caminho.stat()
            chave = (str(self.caminho), st.st_mtime_ns, nome)
        else:
            arq = self.caminho / nome
            st = arq.stat()
            chave = (str(arq), st.st_mtime_ns, st.st_size)
        guardado = _do_cache(chave)
        if guardado is not None:
            return guardado
        try:
            if self.eh_zip:
                with zipfile.ZipFile(self.caminho) as z:
                    texto = z.read(nome).decode("utf-8")
            else:
                texto = (self.caminho / nome).read_text(encoding="utf-8")
        except (OSError, KeyError, zipfile.BadZipFile, UnicodeDecodeError) as erro:
            log.warning("não consegui ler %s de %s: %s", nome, self.caminho, erro)
            return {}
        colunas = ler_colunas(texto, self.separador)
        _guardar(chave, colunas)
        return colunas


_cache_resumo: dict[str, tuple[int, dict | None]] = {}


def resumo_rapido(caminho: Path) -> dict | None:
    """Só o cabeçalho da sessão (para listas), sem ler as voltas. Guardado até o arquivo mudar."""
    try:
        alvo = caminho if caminho.suffix.lower() == ".zip" else caminho / "sessao.json"
        marca = alvo.stat().st_mtime_ns
    except OSError:
        return None
    guardado = _cache_resumo.get(str(caminho))
    if guardado and guardado[0] == marca:
        return dict(guardado[1]) if guardado[1] else None
    resumo = _ler_resumo(caminho)
    _cache_resumo[str(caminho)] = (marca, resumo)
    return dict(resumo) if resumo else None


def _ler_resumo(caminho: Path) -> dict | None:
    try:
        if caminho.suffix.lower() == ".zip":
            with zipfile.ZipFile(caminho) as z:
                meta = json.loads(z.read("sessao.json").decode("utf-8"))
        else:
            meta = json.loads((caminho / "sessao.json").read_text(encoding="utf-8"))
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as erro:
        log.warning("sessão ilegível %s: %s", caminho, erro)
        return None
    voltas = meta.get("voltas") or []
    tempos = [v["tempo_ms"] for v in voltas if v.get("conta") and isinstance(v.get("tempo_ms"), (int, float))]
    return {
        "id": meta.get("id") or caminho.stem,
        "criado_em": meta.get("criado_em"),
        "atualizado_em": meta.get("atualizado_em"),
        "encerrada": bool(meta.get("encerrada")),
        "carro": (meta.get("carro") or {}).get("nome") or (meta.get("carro") or {}).get("id"),
        "carro_id": (meta.get("carro") or {}).get("id"),
        "pista": (meta.get("pista") or {}).get("nome") or (meta.get("pista") or {}).get("id"),
        "pista_id": (meta.get("pista") or {}).get("id"),
        "layout": (meta.get("pista") or {}).get("layout"),
        "voltas": len(voltas),
        "validas": sum(1 for v in voltas if v.get("conta")),
        "melhor_ms": min(tempos) if tempos else None,
    }


def listar(pasta_sessoes: Path) -> list[dict]:
    """Todas as sessões, mais nova primeiro. Pasta parcial com .zip igual fica de fora."""
    itens: dict[str, dict] = {}
    if pasta_sessoes.is_dir():
        for z in pasta_sessoes.glob("*.zip"):
            r = resumo_rapido(z)
            if r:
                r.update(caminho=str(z), tipo="zip", mtime=z.stat().st_mtime)
                itens[r["id"]] = r
        parcial = pasta_sessoes / "_parcial"
        if parcial.is_dir():
            for p in parcial.iterdir():
                meta = p / "sessao.json"
                if not meta.exists():
                    continue
                mt = meta.stat().st_mtime
                atual = itens.get(p.name)
                # a pasta parcial é mais nova que o zip quando a sessão ainda está rodando
                if atual and atual["mtime"] >= mt - 1:
                    continue
                r = resumo_rapido(p)
                if r:
                    r.update(caminho=str(p), tipo="parcial", mtime=mt)
                    itens[r["id"]] = r
    return sorted(itens.values(), key=lambda r: r["mtime"], reverse=True)


def eh_numero(v) -> bool:
    return isinstance(v, (int, float)) and not math.isnan(v)
