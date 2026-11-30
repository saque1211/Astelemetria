"""Testes da Fase 2: mapa de curvas, pré-análise, servidor e a pré-análise na janela do jogo.

Rodar da raiz:  python -m unittest discover -s testes -v
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, urlparse

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "servidor"), str(RAIZ / "testes")]

from astelemetria import config as mod_config  # noqa: E402
from astelemetria import sessao as mod_sessao  # noqa: E402
from astelemetria.analise import pista as mod_pista  # noqa: E402
from astelemetria.analise import preanalise  # noqa: E402
from astelemetria.pastas import Pastas  # noqa: E402
from astelemetria.servico import Servico  # noqa: E402
from gerador_sessao import gerar_sessao  # noqa: E402

VICIOS = [
    {"tipo": "frente", "curva": 2, "zona": "meio", "voltas": [1, 2, 4, 5]},
    {"tipo": "trava", "curva": 0, "roda": "fl", "voltas": [2, 3, 5]},
    {"tipo": "patina", "curva": 4, "rodas": ["rl", "rr"], "voltas": [1, 3]},
    {"tipo": "traseira", "curva": 5, "zona": "saida", "voltas": [1, 2, 3, 4, 6]},
]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="astelemetria2_"))
        self.pastas = Pastas(self.tmp / "Astelemetria")
        self.pastas.criar()
        self.servico = Servico(self.pastas)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def zip(self, nome="2026-11-30_10-00-00_carro_teste_pista_teste", **kw):
        kw.setdefault("id_sessao", nome)
        return gerar_sessao(self.pastas.sessoes / f"{nome}.zip", **kw)


class TestAnalise(Base):
    def test_acha_curvas_e_problemas_repetidos(self):
        self.zip(vicios=VICIOS, incidentes={6: {"tipo": "rodada", "curva": 3}})
        a = self.servico.analisar(None)
        self.assertEqual([c["nome"] for c in a["mapa"]["curvas"]], ["C1", "C2", "C3", "C4", "C5", "C6"])
        self.assertFalse(a["mapa"]["provisorio"])

        pa = a["preanalise"]
        achados = {(p["nome"], p["tipo"]): p for p in pa["problemas"]}
        self.assertEqual(set(achados), {("C3", "frente"), ("C1", "trava"), ("C6", "traseira")})
        self.assertEqual(achados[("C3", "frente")]["n"], 4)
        self.assertEqual(achados[("C3", "frente")]["de"], 5)
        self.assertEqual(achados[("C1", "trava")]["quem"], "a dianteira esquerda")
        self.assertEqual(achados[("C6", "traseira")]["onde"], "na saída")
        # patinação só em 2 voltas: isolada, não é problema de setup
        self.assertEqual([(p["nome"], p["tipo"], p["n"]) for p in pa["isolados"]], [("C5", "patina", 2)])

        texto = "\n".join(pa["linhas"])
        self.assertIn("Stint 1: 5 voltas válidas", texto)
        self.assertIn("C3: saindo de frente no meio da curva (4 de 5 voltas).", texto)
        self.assertIn("C1: travando a dianteira esquerda na freada (3 de 5 voltas).", texto)
        self.assertIn("C6: traseira escapando na saída (4 de 5 voltas).", texto)
        self.assertIn("Isolado, não é setup: rodada na V6 perto da C4.", texto)

    def test_onde_mandei_melhor(self):
        self.zip(incidentes={2: {"tipo": "rodada", "curva": 1}})
        a = self.servico.analisar(None)
        melhor = a["melhor_por_curva"]
        self.assertEqual(set(melhor), {"1", "2", "3", "4", "5", "6"})
        for num, m in melhor.items():
            tempos = []
            for v in a["voltas"]:
                med = a["medidas"].get(str(v["numero"]), {}).get(num)
                if med and med["tempo_s"] and (v["conta"] or not (num == "2" and v["numero"] == 2)):
                    tempos.append((med["tempo_s"], v["numero"]))
            self.assertEqual(m["tempo_s"], min(tempos)[0], f"curva {num}")
            self.assertIsNotNone(m["ponto_freada_m"])
            self.assertGreater(m["ponto_freada_m"], 0)
            self.assertIsNotNone(m["vel_min_kmh"])
            self.assertIsNotNone(m["marcha"])
            self.assertIsNotNone(m["vel_saida_kmh"])
        # volta com rodada na C2 não vale para a C2, mas vale para as outras
        self.assertNotEqual(melhor["2"]["volta"], 2)
        self.assertEqual(melhor["2"]["voltas_comparadas"], 5)
        self.assertEqual(melhor["1"]["voltas_comparadas"], 6)

    def test_poucas_voltas_nao_aponta_problema(self):
        self.zip(voltas=2, vicios=[{"tipo": "frente", "curva": 2, "zona": "meio", "voltas": [1, 2]}])
        pa = self.servico.analisar(None)["preanalise"]
        self.assertEqual(pa["problemas"], [])
        self.assertIn("Com só 2 válidas não dá pra cravar problema de setup", "\n".join(pa["linhas"]))

    def test_comprimento_desconhecido_estima_pela_velocidade(self):
        info = self.zip(comprimento_informado=False)
        a = self.servico.analisar(None)
        self.assertAlmostEqual(a["sessao"]["comprimento_m"], info["comprimento"], delta=info["comprimento"] * 0.02)
        self.assertEqual(len(a["mapa"]["curvas"]), 6)

    def test_sessao_parcial_e_listagem(self):
        gerar_sessao(self.pastas.parcial / "2026-11-30_11-00-00_x", voltas=3, como_pasta=True,
                     id_sessao="2026-11-30_11-00-00_x")
        self.zip()
        lista = self.servico.listar()
        self.assertEqual({i["id"] for i in lista}, {"2026-11-30_11-00-00_x", "2026-11-30_10-00-00_carro_teste_pista_teste"})
        a = self.servico.analisar("2026-11-30_11-00-00_x")
        self.assertEqual(len(a["voltas"]), 3)
        self.assertIsNone(self.servico.analisar("nao_existe"))


class TestMapaEstavel(Base):
    def test_numeracao_fica_igual_entre_sessoes(self):
        self.zip()
        primeiro = self.servico.analisar(None)["mapa"]["curvas"]
        arq = mod_pista.arquivo_do_mapa(self.pastas.pistas, "pista_teste")
        self.assertTrue(arq.exists())
        conteudo = arq.read_text(encoding="utf-8")

        # outra sessão, outro "piloto": mesma pista, mesmo mapa (arquivo não muda)
        self.zip(nome="2026-12-01_10-00-00_carro_teste_pista_teste", seed=7, voltas=4)
        segundo = self.servico.analisar("2026-12-01_10-00-00_carro_teste_pista_teste")["mapa"]["curvas"]
        self.assertEqual(primeiro, segundo)
        self.assertEqual(arq.read_text(encoding="utf-8"), conteudo)

        # refazer pelo celular usa a sessão pedida
        self.servico.refazer_mapa("2026-12-01_10-00-00_carro_teste_pista_teste")
        self.assertIn("2026-12-01_10-00-00_carro_teste_pista_teste", arq.read_text(encoding="utf-8"))

    def test_mapa_provisorio_com_uma_volta(self):
        self.zip(voltas=1)
        a = self.servico.analisar(None)
        self.assertTrue(a["mapa"]["provisorio"])
        self.assertFalse(mod_pista.arquivo_do_mapa(self.pastas.pistas, "pista_teste").exists())


class TestConfig(unittest.TestCase):
    def test_le_o_ini_padrao_do_app(self):
        cfg = mod_config.carregar(RAIZ / "app" / "Astelemetria" / "config_padrao.ini")
        self.assertEqual(cfg.PORTA, 8650)
        self.assertEqual(cfg.RAZAO_SAIDA_FRENTE, 1.4)
        self.assertEqual(cfg.PROBLEMA_MIN_VOLTAS, 3)
        # todas as chaves da análise estão documentadas no ini padrão
        texto = (RAIZ / "app" / "Astelemetria" / "config_padrao.ini").read_text(encoding="utf-8")
        for secao, chave, *_ in mod_config.CAMPOS:
            self.assertIn(chave, texto, chave)

    def test_valor_fora_da_faixa(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "c.ini").write_text("[ANALISE]\nPROBLEMA_MIN_VOLTAS = 0 ; zero\nRAZAO_SAIDA_FRENTE = 1,6\n", encoding="utf-8")
            cfg = mod_config.carregar(tmp / "c.ini")
            self.assertEqual(cfg.PROBLEMA_MIN_VOLTAS, 1)
            self.assertEqual(cfg.RAZAO_SAIDA_FRENTE, 1.6)
        finally:
            shutil.rmtree(tmp)


class TestServidorHttp(Base):
    def setUp(self):
        super().setUp()
        from astelemetria.servidor import criar_servidor
        self.zip(vicios=VICIOS)
        self.srv, self.app = criar_servidor(self.pastas, 0)
        self.porta = self.srv.server_address[1]
        self.app.url_celular = self.app.url_celular.replace(":0/", f":{self.porta}/")
        self.app.servico.url_celular = self.app.url_celular
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def get(self, caminho, host="127.0.0.1"):
        with urllib.request.urlopen(f"http://{host}:{self.porta}{caminho}", timeout=10) as r:
            return r.status, r.read().decode("utf-8"), dict(r.headers)

    def test_api_local(self):
        status, corpo, _ = self.get("/api/sessao")
        self.assertEqual(status, 200)
        a = json.loads(corpo)
        self.assertEqual(len(a["mapa"]["curvas"]), 6)
        status, corpo, _ = self.get("/api/sessoes")
        self.assertEqual(len(json.loads(corpo)), 1)
        status, corpo, _ = self.get("/")
        self.assertIn("ASTELEMETRIA", corpo)
        status, corpo, _ = self.get("/static/app.js")
        self.assertIn("desenharMapa", corpo)
        with self.assertRaises(urllib.error.HTTPError):
            self.get("/static/../servidor.py")

    def test_jogo_recebe_preanalise_no_box(self):
        sid = "2026-11-30_10-00-00_carro_teste_pista_teste"
        _, corpo, _ = self.get(f"/api/jogo/sync?sessao={sid}&stint=1&cont=5&meta=5&box=1&grav=0")
        linhas = corpo.splitlines()
        self.assertEqual(linhas[0], "OK")
        self.assertTrue(linhas[1].startswith("URL http://"))
        # sem a rodada desta vez: 6 voltas válidas
        self.assertIn("L C3: saindo de frente no meio da curva (4 de 6 voltas).", linhas)
        _, corpo, _ = self.get(f"/api/jogo/sync?sessao={sid}&stint=1&cont=2&meta=5&box=0&grav=1")
        self.assertFalse([l for l in corpo.splitlines() if l.startswith("L ")], "fora do box não manda pré-análise")
        info = json.loads(self.get("/api/info")[1])
        self.assertEqual(info["ao_vivo"]["contadas"], 2)
        self.assertTrue(info["ao_vivo"]["gravando"])

    def test_salvar_sessao(self):
        req = urllib.request.Request(f"http://127.0.0.1:{self.porta}/api/salvar", method="POST",
                                     data=json.dumps({"id": "2026-11-30_10-00-00_carro_teste_pista_teste",
                                                      "nome": "Treino bom"}).encode())
        with urllib.request.urlopen(req, timeout=10) as r:
            self.assertEqual(json.loads(r.read())["nome"], "Treino bom")
        lista = json.loads(self.get("/api/sessoes")[1])
        self.assertEqual(lista[0]["salva"], "Treino bom")
        self.assertTrue(any(self.pastas.analises.glob("*.json")))

    def test_celular_precisa_do_link_secreto(self):
        ips = [ip for ip in self.app.ips if not ip.startswith("127.")]
        if not ips:
            self.skipTest("sem endereço de rede além do 127.0.0.1")
        ip = ips[0]
        for caminho in ("/", "/api/sessao", "/api/jogo/sync?box=1", "/pc"):
            with self.assertRaises(urllib.error.HTTPError) as erro:
                self.get(caminho, host=ip)
            self.assertEqual(erro.exception.code, 403, caminho)
        status, corpo, cab = self.get(f"/?t={self.app.token}", host=ip)
        self.assertEqual(status, 200)
        self.assertIn("ast_t=", cab.get("Set-Cookie", ""))
        status, corpo, _ = self.get(f"/api/sessao?t={self.app.token}", host=ip)
        self.assertEqual(status, 200)


class TestJogoComServidor(unittest.TestCase):
    """O app Lua de verdade gravando, e o servidor Python de verdade respondendo."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="astelemetria3_"))
        self.docs = self.tmp / "Documents" / "Assetto Corsa"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_preanalise_aparece_na_janela_no_box(self):
        from test_fase1 import Jogo
        servico = Servico(Pastas(self.docs / "Astelemetria"))
        servico.url_celular = "http://192.168.0.10:8650/?t=abc"

        def responder(url):
            u = urlparse(url)
            self.assertEqual(u.path, "/api/jogo/sync")
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            return 200, "\n".join(servico.sincronizar_jogo(q)) + "\n"

        j = Jogo(self.docs, servidor_web=responder)
        j.sim.sair()
        j.ate(6)
        self.assertTrue(servico.estado_ao_vivo()["gravando"])
        j.sim.entrar()
        j.ate(1)
        j.rodar(5)
        j.limpar_textos()
        j.desenhar()
        textos = j.textos()
        self.assertIn("PRÉ-ANÁLISE", textos)
        self.assertTrue(any(t.startswith("Stint 1: 4 voltas válidas") for t in textos), textos)
        self.assertIn("http://192.168.0.10:8650/?t=abc", textos)
        vivo = servico.estado_ao_vivo()
        self.assertTrue(vivo["box"])
        self.assertEqual((vivo["contadas"], vivo["meta"]), (4, 5))

    def test_servidor_desligado_avisa_na_janela(self):
        from test_fase1 import Jogo
        j = Jogo(self.docs)
        j.sim.sair()
        j.ate(3)
        j.sim.entrar()
        j.ate(1)
        j.rodar(3)
        j.limpar_textos()
        j.desenhar()
        self.assertIn("Servidor do PC desligado.", j.textos())


class TestLeitura(unittest.TestCase):
    def test_csv_com_vazios(self):
        cols = mod_sessao.ler_colunas("a,b\n1,\n2,3.5\n")
        self.assertEqual(cols["a"], [1.0, 2.0])
        self.assertTrue(cols["b"][0] != cols["b"][0])  # NaN
        self.assertEqual(cols["b"][1], 3.5)

    def test_tempo_txt(self):
        self.assertEqual(preanalise.tempo_txt(83456), "1:23.456")
        self.assertEqual(preanalise.tempo_txt(None), "--:--.---")


if __name__ == "__main__":
    unittest.main()
