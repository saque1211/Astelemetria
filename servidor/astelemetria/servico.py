"""O que o servidor sabe fazer, sem HTTP: listar, analisar, salvar, histórico e o recado para o jogo."""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from collections import OrderedDict
from pathlib import Path

from . import config as mod_config
from . import sessao as mod_sessao
from .analise import curvas as mod_curvas
from .analise import pista as mod_pista
from .analise import preanalise
from .pastas import Pastas

log = logging.getLogger("astelemetria.servico")

AO_VIVO_VALIDADE_S = 10


class Servico:
    def __init__(self, pastas: Pastas):
        self.pastas = pastas
        self._lock = threading.RLock()
        self._cfg = None
        self._cfg_mtime = None
        self._analises: dict[str, tuple] = {}
        self._medidas: OrderedDict = OrderedDict()
        self.ao_vivo: dict = {}
        self.url_celular: str | None = None

    # ------------------------------------------------------------ config
    def cfg(self):
        caminho = self.pastas.config
        mtime = caminho.stat().st_mtime if caminho.exists() else None
        with self._lock:
            if self._cfg is None or mtime != self._cfg_mtime:
                self._cfg = mod_config.carregar(caminho)
                self._cfg_mtime = mtime
            return self._cfg

    def _cfg_id(self, cfg) -> str:
        return hashlib.sha1(json.dumps(cfg.como_dict(), sort_keys=True).encode()).hexdigest()[:10]

    # ------------------------------------------------------------ sessões
    def salvas(self) -> dict[str, dict]:
        try:
            dados = json.loads(self.pastas.salvas.read_text(encoding="utf-8"))
            return {d["id"]: d for d in dados if isinstance(d, dict) and d.get("id")}
        except (OSError, ValueError):
            return {}

    def listar(self) -> list[dict]:
        lista = mod_sessao.listar(self.pastas.sessoes)
        salvas = self.salvas()
        vivo = self.estado_ao_vivo()
        for item in lista:
            s = salvas.get(item["id"])
            item["salva"] = s.get("nome") if s else None
            item["ao_vivo"] = bool(vivo and vivo.get("sessao") == item["id"])
            item["melhor"] = preanalise.tempo_txt(item.get("melhor_ms"))
        return lista

    def _caminho(self, sessao_id: str | None) -> tuple[str, Path] | None:
        lista = mod_sessao.listar(self.pastas.sessoes)
        if not lista:
            return None
        if not sessao_id:
            vivo = self.estado_ao_vivo()
            sessao_id = vivo.get("sessao") if vivo else None
        if not sessao_id:
            return lista[0]["id"], Path(lista[0]["caminho"])
        for item in lista:
            if item["id"] == sessao_id:
                return item["id"], Path(item["caminho"])
        return None

    def id_atual(self) -> str | None:
        r = self._caminho(None)
        return r[0] if r else None

    # ------------------------------------------------------------ mapa
    def mapa_para(self, s: mod_sessao.Sessao, cfg, forcar: bool = False) -> dict:
        if not forcar:
            mapa = mod_pista.carregar(self.pastas.pistas, s.chave_pista)
            if mapa:
                return mapa
        boas = [v for v in s.voltas if v.completa and v.conta]
        if len(boas) < cfg.MAPA_VOLTAS_MIN:
            boas += [v for v in s.voltas if v.completa and not v.conta
                     and set(v.motivos) <= {"corte", "invalida_ac"}]
        colunas = [v.colunas() for v in boas[:8]]
        mapa = mod_pista.detectar(colunas, s.comprimento, cfg)
        if mapa["curvas"] and (len(boas) >= cfg.MAPA_VOLTAS_MIN or (forcar and boas)):
            return mod_pista.salvar(self.pastas.pistas, s.chave_pista, mapa, s.id)
        mapa["provisorio"] = True
        return mapa

    def refazer_mapa(self, sessao_id: str) -> dict:
        r = self._caminho(sessao_id)
        if not r:
            raise LookupError("sessão não encontrada")
        s = mod_sessao.Sessao(r[1])
        with self._lock:
            mapa = self.mapa_para(s, self.cfg(), forcar=True)
            self._analises.clear()
        log.info("mapa de curvas refeito a partir da sessão %s", s.id)
        return mapa

    # ------------------------------------------------------------ análise
    def analisar(self, sessao_id: str | None = None) -> dict | None:
        r = self._caminho(sessao_id)
        if not r:
            return None
        sid, caminho = r
        with self._lock:
            s = mod_sessao.Sessao(caminho)
            cfg = self.cfg()
            mapa = self.mapa_para(s, cfg)
            mapa_id = hashlib.sha1(json.dumps(mapa.get("curvas"), sort_keys=True).encode()).hexdigest()[:10]
            chave = (str(caminho), s.assinatura, mapa_id, self._cfg_id(cfg))
            guardado = self._analises.get(sid)
            if guardado and guardado[0] == chave:
                resultado = guardado[1]
            else:
                inicio = time.time()
                assin = {nome: (tam, marca) for nome, tam, marca in
                         ((a[0] if "/" in a[0] else "voltas/" + a[0], a[1], a[2]) for a in s.assinatura)}
                comprimento = mapa.get("comprimento_m") or s.comprimento

                def medir(volta):
                    k = (str(caminho), volta.info.get("arquivo"), assin.get(volta.info.get("arquivo")),
                         mapa_id, chave[3])
                    m = self._medidas.get(k)
                    if m is None:
                        m = mod_curvas.medir_volta(volta.colunas(), comprimento, mapa, cfg)
                        self._medidas[k] = m
                        while len(self._medidas) > 600:
                            self._medidas.popitem(last=False)
                    return m

                resultado = preanalise.analisar_sessao(s, mapa, cfg, medir)
                resultado["config"] = cfg.secoes.get("ANALISE", {})
                self._analises[sid] = (chave, resultado)
                log.info("sessão %s analisada em %.2f s (%d voltas)", sid, time.time() - inicio, len(s.voltas))
        saida = dict(resultado)
        saida["ao_vivo"] = self.estado_ao_vivo(sid)
        salva = self.salvas().get(sid)
        saida["salva"] = salva.get("nome") if salva else None
        return saida

    # ------------------------------------------------------------ salvar
    def salvar(self, sessao_id: str, nome: str) -> dict:
        analise = self.analisar(sessao_id)
        if not analise:
            raise LookupError("sessão não encontrada")
        sid = analise["sessao"]["id"]
        nome = (nome or "").strip()[:80] or sid
        with self._lock:
            salvas = self.salvas()
            salvas[sid] = {"id": sid, "nome": nome, "salva_em": time.strftime("%Y-%m-%d %H:%M:%S"),
                           "carro": analise["sessao"]["carro"], "pista": analise["sessao"]["pista"]}
            self.pastas.salvas.parent.mkdir(parents=True, exist_ok=True)
            self.pastas.salvas.write_text(json.dumps(list(salvas.values()), ensure_ascii=False, indent=1),
                                          encoding="utf-8")
            self.pastas.analises.mkdir(parents=True, exist_ok=True)
            (self.pastas.analises / f"{_seguro(sid)}.json").write_text(
                json.dumps(analise, ensure_ascii=False), encoding="utf-8")
        log.info("sessão salva: %s (%s)", sid, nome)
        return salvas[sid]

    # ------------------------------------------------------------ histórico de setups
    def historico_setups(self, carro_id: str | None, pista_id: str | None) -> list[dict]:
        """Stints de todas as sessões com o mesmo carro e pista (só do sessao.json, rápido)."""
        saida = []
        for item in mod_sessao.listar(self.pastas.sessoes)[:60]:
            if carro_id and item.get("carro_id") != carro_id:
                continue
            chave = str(item.get("pista_id") or "") + (("-" + item["layout"]) if item.get("layout") else "")
            if pista_id and chave != pista_id:
                continue
            try:
                s = mod_sessao.Sessao(Path(item["caminho"]))
            except (OSError, ValueError, KeyError) as erro:
                log.warning("sessão ilegível no histórico %s: %s", item["caminho"], erro)
                continue
            anterior = None
            for st in s.stints:
                tempos = [v.tempo_ms for v in s.voltas if v.stint == st.get("numero") and v.conta and v.tempo_ms]
                setup = st.get("setup") or {}
                saida.append({
                    "sessao": s.id, "criado_em": s.meta.get("criado_em"), "stint": st.get("numero"),
                    "setup_arquivo": setup.get("arquivo"), "validas": len(tempos),
                    "melhor": preanalise.tempo_txt(min(tempos)) if tempos else None,
                    "melhor_ms": min(tempos) if tempos else None,
                    "media": preanalise.tempo_txt(sum(tempos) / len(tempos)) if tempos else None,
                    "mudancas": preanalise.mudancas_de_setup(anterior, st),
                    "ar_c": st.get("ar_c"), "pista_c": st.get("pista_c"),
                })
                anterior = st
        return saida

    # ------------------------------------------------------------ jogo
    def estado_ao_vivo(self, sessao_id: str | None = None) -> dict | None:
        v = self.ao_vivo
        if not v or time.time() - v.get("recebido", 0) > AO_VIVO_VALIDADE_S:
            return None
        if sessao_id and v.get("sessao") != sessao_id:
            return None
        return {k: val for k, val in v.items() if k != "recebido"}

    def sincronizar_jogo(self, params: dict[str, str]) -> list[str]:
        """Recebe o estado do app do jogo e devolve as linhas que ele mostra."""
        def inteiro(nome):
            try:
                return int(params.get(nome, ""))
            except ValueError:
                return None
        self.ao_vivo = {
            "sessao": params.get("sessao") or None, "stint": inteiro("stint"),
            "contadas": inteiro("cont"), "meta": inteiro("meta"),
            "box": params.get("box") == "1", "gravando": params.get("grav") == "1",
            "recebido": time.time(),
        }
        linhas = ["OK"]
        if self.url_celular:
            linhas.append("URL " + self.url_celular)
        if self.ao_vivo["box"]:
            try:
                analise = self.analisar(self.ao_vivo["sessao"])
                if analise and analise["sessao"]["id"] == self.ao_vivo["sessao"]:
                    for l in preanalise.resumo_para_jogo(analise, self.ao_vivo["stint"]):
                        linhas.append("L " + l)
                else:
                    linhas.append("L Esperando as voltas desta sessão chegarem no disco...")
            except Exception:  # noqa: BLE001 - o jogo não pode ficar sem resposta
                log.exception("erro na pré-análise para o jogo")
                linhas.append("L Pré-análise falhou: veja logs/servidor.log")
        return linhas


def _seguro(texto: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in texto)
