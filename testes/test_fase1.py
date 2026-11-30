"""Testes da Fase 1: roda o app Lua de verdade num host falso do CSP.

Precisa de: pip install lupa   (traz o LuaJIT 2.1, o mesmo motor do CSP)
Rodar:      python -m unittest discover -s testes -v
"""

from __future__ import annotations

import fnmatch
import io
import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from lupa import luajit21

RAIZ = Path(__file__).resolve().parent.parent
APP = RAIZ / "app" / "Astelemetria"
TESTES = RAIZ / "testes"
sys.path.insert(0, str(RAIZ / "ferramentas"))
import verificar_sessao  # noqa: E402

BOTAO = "__APP_ASTELEMETRIA_MAIS_VOLTAS"


class Jogo:
    """Uma execução do jogo com o app carregado."""

    def __init__(self, docs: Path, servidor_web=None):
        """`servidor_web(url) -> (status, corpo)` imita o servidor do PC; None = desligado."""
        self.lua = luajit21.LuaRuntime(encoding=None, unpack_returned_tuples=True)
        self.servidor_web = servidor_web
        g = self.lua.globals()
        g.PY = self.lua.table_from({
            b"fazerZip": self._fazer_zip,
            b"listarZip": self._listar_zip,
            b"listarPasta": self._listar_pasta,
            b"pastaExiste": lambda p: Path(p.decode()).is_dir(),
            b"webGet": self._web_get,
        })
        self.lua.execute(f"package.path = '{APP}/?.lua;{TESTES}/?.lua;' .. package.path".encode())
        self.lua.execute((TESTES / "host_falso.lua").read_bytes())
        g.Falso.pastaDocs = str(docs).encode()
        g.Falso.pastaApp = str(APP).encode()
        self.lua.execute((TESTES / "simulador.lua").read_bytes())
        self.lua.execute((APP / "Astelemetria.lua").read_bytes())
        self.sim = g.Sim
        self.falso = g.Falso
        self.script = g.script

    def _web_get(self, url):
        if self.servidor_web is None:
            return None
        status, corpo = self.servidor_web(url.decode())
        return status, corpo.encode("utf-8")

    def textos(self) -> list[str]:
        t = self.falso.textos
        return [t[i].decode() for i in range(1, len(t) + 1)]

    def limpar_textos(self):
        self.lua.execute(b"Falso.textos = {}")

    def _fazer_zip(self, entradas):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for i in range(1, len(entradas) + 1):
                nome, dados = entradas[i][1], entradas[i][2]
                z.writestr(nome.decode(), bytes(dados))
        return buf.getvalue()

    def _listar_zip(self, caminho):
        with zipfile.ZipFile(caminho.decode()) as z:
            return self.lua.table_from([n.encode() for n in z.namelist()])

    def _listar_pasta(self, pasta, mascara):
        p = Path(pasta.decode())
        if not p.is_dir():
            return self.lua.table_from([])
        nomes = sorted(x.name for x in p.iterdir() if fnmatch.fnmatch(x.name, mascara.decode()))
        return self.lua.table_from([n.encode() for n in nomes])

    def desenhar(self):
        """Desenha as duas janelas do app (pega erro no código das janelas)."""
        self.script.windowMain(0.016)
        self.script.windowSettings(0.016)

    def rodar(self, segundos, fps=120):
        self.sim.rodar(segundos, fps)

    def ate(self, voltas, fps=120):
        self.sim.ate(voltas, fps)

    def mensagens(self) -> list[str]:
        m = self.falso.mensagens
        return [m[i].decode() for i in range(1, len(m) + 1)]


def ler_zip(caminho: Path) -> tuple[dict, dict[str, str]]:
    return verificar_sessao.carregar(caminho)


class TestFase1(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="astelemetria_"))
        self.docs = self.tmp / "Documents" / "Assetto Corsa"
        self.base = self.docs / "Astelemetria"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def zips(self) -> list[Path]:
        return sorted((self.base / "sessoes").glob("*.zip"))

    def test_sessao_completa(self):
        j = Jogo(self.docs)
        j.rodar(2.5)                                 # parado no box: não grava
        j.desenhar()
        log = (self.base / "logs" / "astelemetria_lua.log").read_text(encoding="utf-8")
        self.assertIn("todas as funções do CSP usadas pelo app foram encontradas", log)
        self.assertTrue((self.base / "config" / "astelemetria.ini").exists(), "config não foi criada")
        self.assertEqual(len(self.zips()), 0)

        # Stint 1 -----------------------------------------------------------
        j.sim.sair()
        j.ate(1)                                     # sai do box e cruza a linha no pit lane
        j.ate(1)                                     # volta de saída (começa no pit lane)
        j.ate(2)                                     # 2 válidas
        j.sim.incidente(b"corte", 0.3, 0.5, False)   # corte que o AC pegou
        j.ate(1)
        j.sim.incidente(b"corte", 0.3, 0.5, True)    # corte que só o app pegou
        j.ate(1)
        j.sim.callbackAtrasado = True                # dados do AC chegam depois
        j.ate(1)                                     # válida (3)
        j.sim.incidente(b"rodada", 0.4, 0.6)
        j.ate(1)
        j.sim.incidente(b"batida", 0.6, 0.2)
        j.ate(1)
        j.ate(2)                                     # válidas (4, 5) -> BOX
        self.assertTrue(any(m.startswith("BOX BOX") and "5/5" in m for m in j.mensagens()), j.mensagens())
        j.desenhar()

        j.sim.apertar(BOTAO.encode())                # +3 -> meta 8
        self.assertTrue(any("meta agora 8" in m for m in j.mensagens()), j.mensagens())
        j.ate(3)                                     # 6, 7, 8 -> BOX de novo
        self.assertTrue(any("8/8" in m for m in j.mensagens()), j.mensagens())
        j.ate(1)                                     # 9/8: continua contando
        j.sim.entrar()
        j.ate(1)                                     # entra no box antes da linha
        self.assertEqual(j.sim.modo, b"box")
        j.rodar(3)
        self.assertEqual(len(self.zips()), 1, "o .zip deveria existir depois de parar no box")
        j.desenhar()
        self.assertTrue(j.falso.botoes[BOTAO.encode()].desenhado, "campo de escolher o botão não apareceu")

        # Stint 2: +3 no box vale para o próximo ------------------------------
        j.sim.apertar(BOTAO.encode())
        j.sim.sair()
        j.ate(1)
        j.ate(1)                                     # saída
        j.ate(1)                                     # válida (1/8)
        j.rodar(10)
        j.sim.teleporteBox()                         # reset no meio da volta
        j.rodar(3)

        # Sessão reiniciada no AC: novo arquivo --------------------------------
        j.sim.reiniciarSessao()
        j.rodar(1)
        j.sim.sair()
        j.ate(3)
        j.sim.fecharJogo()

        zips = self.zips()
        self.assertEqual(len(zips), 2, [z.name for z in zips])
        meta, csvs = ler_zip(zips[0])

        self.assertEqual(meta["formato"], "astelemetria-sessao")
        self.assertEqual(meta["carro"]["id"], "ks_mazda_mx5_cup")
        self.assertEqual(meta["csv"]["ausentes"], [])
        self.assertTrue(meta["encerrada"])

        st = meta["stints"]
        self.assertEqual(len(st), 2)
        self.assertEqual((st[0]["contadas"], st[0]["meta"]), (9, 8))
        self.assertEqual((st[1]["contadas"], st[1]["meta"]), (1, 8))
        self.assertEqual(st[0]["setup"]["ajustes"][0]["nome"], "WING_1")
        self.assertIn("[WING_1]", st[0]["setup"]["ini"])
        self.assertEqual(st[0]["ar_c"], 24.3)

        motivos = [(v["stint"], v["conta"], v["motivos"]) for v in meta["voltas"]]
        esperado = [
            (1, False, ["incompleta", "saida_box"]),        # box -> linha
            (1, False, ["saida_box"]),                      # volta de saída
            (1, True, []), (1, True, []),
            (1, False, ["invalida_ac", "corte"]),
            (1, False, ["corte"]),
            (1, True, []),
            (1, False, ["rodada"]),
            (1, False, ["batida"]),
            (1, True, []), (1, True, []),
            (1, True, []), (1, True, []), (1, True, []),
            (1, True, []),                                  # 9/8
            (1, False, ["incompleta", "entrada_box"]),      # entrou no box
            (2, False, ["incompleta", "saida_box"]),
            (2, False, ["saida_box"]),
            (2, True, []),
            (2, False, ["incompleta", "reset"]),
        ]
        self.assertEqual(motivos, esperado)

        # Eventos registrados mesmo nas voltas que não contam
        rodada = meta["voltas"][7]
        self.assertEqual(rodada["eventos"][0]["tipo"], "rodada")
        self.assertGreaterEqual(rodada["eventos"][0]["detalhe"]["angulo_graus"], 110)
        self.assertIsNotNone(rodada["eventos"][0]["dist_m"])

        # Tempo de volta e CSV
        valida = meta["voltas"][2]
        self.assertAlmostEqual(valida["tempo_ms"], 4000 / (160 / 3.6) * 1000, delta=50)
        cab, linhas = verificar_sessao.ler_csv(csvs[valida["arquivo"]])
        self.assertEqual(len(cab), len(meta["csv"]["colunas"]))
        self.assertEqual(len(cab), 23 + 7 * 4)
        hz = verificar_sessao.taxa_amostras(cab, linhas)
        self.assertAlmostEqual(hz, 60, delta=1.5)
        self.assertTrue(all(len(l) == len(cab) for l in linhas))
        linha = dict(zip(cab, linhas[100]))
        self.assertEqual(linha["temp_meio_fl"], "82.0")
        self.assertEqual(linha["pit"], "0")

        # Ferramenta de conferência não acha problema
        texto, problemas = verificar_sessao.resumo(meta, csvs)
        self.assertEqual(problemas, [], "\n".join(texto))

        # Segunda sessão (após reinício)
        meta2, _ = ler_zip(zips[1])
        self.assertEqual(meta2["stints"][0]["numero"], 1)
        self.assertTrue(meta2["voltas"])

    def test_recupera_sessao_que_nao_virou_zip(self):
        j = Jogo(self.docs)
        j.sim.sair()
        j.ate(4)
        j.rodar(2)
        zips = self.zips()
        self.assertEqual(len(zips), 1)
        # simula o jogo travando: o .zip some e ficam só as sobras em _parcial
        zips[0].unlink()
        parcial = self.base / "sessoes" / "_parcial"
        id_antigo = next(parcial.iterdir()).name

        Jogo(self.docs).rodar(1)                     # abre o jogo de novo
        recuperado = self.base / "sessoes" / f"{id_antigo}.zip"
        self.assertTrue(recuperado.exists(), "deveria ter montado o .zip que faltou")
        meta, csvs = ler_zip(recuperado)
        self.assertEqual(len(csvs), len([v for v in meta["voltas"] if v.get("arquivo")]))
        self.assertEqual(list((parcial / id_antigo / "voltas").glob("*.csv")), [],
                         "sobras deveriam ser apagadas depois de conferir o .zip")

    def test_fps_baixo_grava_no_ritmo_do_fps(self):
        j = Jogo(self.docs)
        j.sim.sair()
        j.ate(3, 45)
        j.rodar(2, 45)
        meta, csvs = ler_zip(self.zips()[0])
        v = meta["voltas"][-1]
        cab, linhas = verificar_sessao.ler_csv(csvs[v["arquivo"]])
        self.assertAlmostEqual(verificar_sessao.taxa_amostras(cab, linhas), 45, delta=1.5)

    def test_fps_alto_fica_em_60(self):
        j = Jogo(self.docs)
        j.sim.sair()
        j.ate(3, 144)
        j.rodar(2, 144)
        meta, csvs = ler_zip(self.zips()[0])
        v = meta["voltas"][-1]
        cab, linhas = verificar_sessao.ler_csv(csvs[v["arquivo"]])
        self.assertAlmostEqual(verificar_sessao.taxa_amostras(cab, linhas), 60, delta=3)

    def test_config_editada_muda_meta(self):
        cfg = self.base / "config" / "astelemetria.ini"
        cfg.parent.mkdir(parents=True)
        cfg.write_text("[VOLTAS]\nMETA_INICIAL = 2 ; teste\nEXTRA_POR_TOQUE = 999\n", encoding="utf-8")
        j = Jogo(self.docs)
        j.sim.sair()
        j.ate(4)
        self.assertTrue(any("2/2" in m for m in j.mensagens()), j.mensagens())
        log = (self.base / "logs" / "astelemetria_lua.log").read_text(encoding="utf-8")
        self.assertIn("EXTRA_POR_TOQUE = 999 fora da faixa", log)


if __name__ == "__main__":
    unittest.main()
