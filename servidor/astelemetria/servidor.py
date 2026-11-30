"""Servidor local: página do celular, API e o canal com o app do jogo.

- Escuta em todas as interfaces na porta [SERVIDOR] PORTA (padrão 8650), para
  o celular na mesma rede Wi-Fi conseguir abrir.
- Quem não está no próprio PC precisa do link secreto (o QR code leva ele).
  O app do jogo fala por 127.0.0.1 e não precisa.
- Erros vão para Documentos\\Assetto Corsa\\Astelemetria\\logs\\servidor.log.
- No Windows o processo roda com prioridade abaixo do normal, para não
  disputar processador com o jogo.
"""

from __future__ import annotations

import argparse
import hmac
import json
import logging
import logging.handlers
import secrets
import socket
import sys
import threading
import webbrowser
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import VERSAO
from .pastas import Pastas
from .servico import Servico

log = logging.getLogger("astelemetria.servidor")

WEB = Path(__file__).resolve().parent / "web"
ESTATICOS = {
    "app.js": "application/javascript; charset=utf-8",
    "estilo.css": "text/css; charset=utf-8",
}
COOKIE = "ast_t"


def configurar_log(pastas: Pastas, detalhado: bool = False) -> Path:
    pastas.logs.mkdir(parents=True, exist_ok=True)
    arquivo = pastas.logs / "servidor.log"
    raiz = logging.getLogger("astelemetria")
    raiz.setLevel(logging.DEBUG if detalhado else logging.INFO)
    for h in list(raiz.handlers):
        raiz.removeHandler(h)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S")
    arq = logging.handlers.RotatingFileHandler(arquivo, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    arq.setFormatter(fmt)
    raiz.addHandler(arq)
    tela = logging.StreamHandler(sys.stdout)
    tela.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))
    tela.setLevel(logging.INFO)
    raiz.addHandler(tela)
    return arquivo


def prioridade_baixa() -> None:
    if sys.platform == "win32":
        try:
            import ctypes
            BELOW_NORMAL = 0x00004000
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), BELOW_NORMAL)
        except Exception:  # noqa: BLE001
            log.warning("não consegui baixar a prioridade do servidor")


def token_do_celular(pastas: Pastas) -> str:
    try:
        t = pastas.token.read_text(encoding="utf-8").strip()
        if len(t) >= 16:
            return t
    except OSError:
        pass
    t = secrets.token_urlsafe(18)
    pastas.token.parent.mkdir(parents=True, exist_ok=True)
    pastas.token.write_text(t, encoding="utf-8")
    return t


def ips_locais() -> list[str]:
    ips = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # não envia nada: só escolhe a placa de rede
            ips.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.append(info[4][0])
    except OSError:
        pass
    vistos, saida = set(), []
    for ip in ips:
        if ip.startswith("127.") or ip in vistos:
            continue
        vistos.add(ip)
        saida.append(ip)
    privado = [ip for ip in saida if ip.startswith(("192.168.", "10.")) or
               (ip.startswith("172.") and 16 <= int(ip.split(".")[1]) <= 31)]
    return privado + [ip for ip in saida if ip not in privado]


def qr_svg(texto: str) -> str | None:
    try:
        import segno
    except ImportError:
        return None
    qr = segno.make(texto, error="m")
    return qr.svg_inline(scale=8, dark="#000", light="#fff", border=2)


def qr_terminal(texto: str) -> None:
    try:
        import segno
    except ImportError:
        return
    try:
        segno.make(texto, error="m").terminal(compact=True)
    except Exception:  # noqa: BLE001 - console sem suporte: só não mostra
        pass


class App:
    def __init__(self, pastas: Pastas, porta: int):
        self.pastas = pastas
        self.porta = porta
        self.token = token_do_celular(pastas)
        self.servico = Servico(pastas)
        self.ips = ips_locais()
        ip = self.ips[0] if self.ips else "127.0.0.1"
        self.url_celular = f"http://{ip}:{porta}/?t={self.token}"
        self.servico.url_celular = self.url_celular


def _criar_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "Astelemetria/" + VERSAO
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):  # o log padrão do http.server é barulhento
            log.debug("%s %s", self.address_string(), fmt % args)

        # ---------------------------------------------------- utilidades
        @property
        def local(self) -> bool:
            return self.client_address[0] in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

        def _query(self) -> dict[str, str]:
            q = parse_qs(urlparse(self.path).query)
            return {k: v[0] for k, v in q.items() if v}

        def _token_ok(self) -> bool:
            if self.local:
                return True
            t = self._query().get("t")
            if not t and self.headers.get("Cookie"):
                c = cookies.SimpleCookie()
                try:
                    c.load(self.headers["Cookie"])
                except cookies.CookieError:
                    return False
                if COOKIE in c:
                    t = c[COOKIE].value
            return bool(t) and hmac.compare_digest(t.encode(), app.token.encode())

        def _enviar(self, status: int, corpo: bytes, tipo: str, extra: dict | None = None):
            self.send_response(status)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(corpo)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(corpo)

        def _json(self, dados, status: int = 200):
            self._enviar(status, json.dumps(dados, ensure_ascii=False).encode("utf-8"),
                         "application/json; charset=utf-8")

        def _texto(self, texto: str, status: int = 200):
            self._enviar(status, texto.encode("utf-8"), "text/plain; charset=utf-8")

        def _html(self, nome: str, extra: dict | None = None):
            self._enviar(200, (WEB / nome).read_bytes(), "text/html; charset=utf-8", extra)

        def _negado(self):
            self._enviar(403, (
                "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
                "<body style='background:#0b0d10;color:#eee;font:20px system-ui;padding:24px'>"
                "<h2>Link inválido</h2><p>Abra pelo QR code que aparece no PC quando você liga o "
                "<b>iniciar.bat</b>.</p></body>").encode("utf-8"), "text/html; charset=utf-8")

        def _corpo(self) -> dict:
            tamanho = int(self.headers.get("Content-Length") or 0)
            if tamanho <= 0 or tamanho > 100_000:
                return {}
            try:
                return json.loads(self.rfile.read(tamanho).decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                return {}

        # ---------------------------------------------------- rotas
        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            try:
                self._get()
            except BrokenPipeError:
                pass
            except Exception:  # noqa: BLE001
                log.exception("erro em GET %s", self.path)
                self._json({"erro": "erro interno, veja logs/servidor.log"}, 500)

        def do_POST(self):
            try:
                self._post()
            except BrokenPipeError:
                pass
            except Exception:  # noqa: BLE001
                log.exception("erro em POST %s", self.path)
                self._json({"erro": "erro interno, veja logs/servidor.log"}, 500)

        def _get(self):
            rota = urlparse(self.path).path
            q = self._query()

            if rota == "/api/jogo/sync":
                if not self.local:
                    return self._negado()
                return self._texto("\n".join(app.servico.sincronizar_jogo(q)) + "\n")

            if rota == "/pc":
                if not self.local:
                    return self._negado()
                return self._html("pc.html")

            if rota == "/qr.svg":
                if not self.local:
                    return self._negado()
                svg = qr_svg(app.url_celular)
                if svg is None:
                    return self._texto("sem QR (pacote segno não instalado)", 404)
                return self._enviar(200, svg.encode("utf-8"), "image/svg+xml")

            if not self._token_ok():
                return self._negado()

            if rota in ("/", "/index.html"):
                extra = {}
                if q.get("t"):
                    extra["Set-Cookie"] = f"{COOKIE}={app.token}; Path=/; Max-Age=31536000; SameSite=Strict"
                return self._html("index.html", extra)
            if rota.startswith("/static/"):
                nome = rota[len("/static/"):]
                if nome not in ESTATICOS:
                    return self._texto("não achei", 404)
                return self._enviar(200, (WEB / nome).read_bytes(), ESTATICOS[nome])
            if rota == "/api/info":
                return self._json({
                    "versao": VERSAO, "url_celular": app.url_celular, "ips": app.ips,
                    "sessao_atual": app.servico.id_atual(), "ao_vivo": app.servico.estado_ao_vivo(),
                    "pasta": str(app.pastas.base),
                })
            if rota == "/api/sessoes":
                return self._json(app.servico.listar())
            if rota == "/api/sessao":
                analise = app.servico.analisar(q.get("id"))
                if analise is None:
                    return self._json({"erro": "nenhuma sessão gravada ainda"}, 404)
                return self._json(analise)
            if rota == "/api/setups":
                return self._json(app.servico.historico_setups(q.get("carro"), q.get("pista")))
            return self._texto("não achei", 404)

        def _post(self):
            rota = urlparse(self.path).path
            if not self._token_ok():
                return self._negado()
            corpo = self._corpo()
            if rota == "/api/salvar":
                try:
                    return self._json(app.servico.salvar(str(corpo.get("id") or ""), str(corpo.get("nome") or "")))
                except LookupError as erro:
                    return self._json({"erro": str(erro)}, 404)
            if rota == "/api/pista/refazer":
                try:
                    mapa = app.servico.refazer_mapa(str(corpo.get("id") or ""))
                    return self._json({"curvas": len(mapa.get("curvas") or [])})
                except LookupError as erro:
                    return self._json({"erro": str(erro)}, 404)
            return self._texto("não achei", 404)

    return Handler


def criar_servidor(pastas: Pastas, porta: int, host: str = "0.0.0.0") -> tuple[ThreadingHTTPServer, App]:
    app = App(pastas, porta)
    servidor = ThreadingHTTPServer((host, porta), _criar_handler(app))
    servidor.daemon_threads = True
    return servidor, app


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Servidor do Astelemetria")
    parser.add_argument("--porta", type=int, default=None)
    parser.add_argument("--dados", default=None, help="pasta de dados (padrão: Documentos\\Assetto Corsa\\Astelemetria)")
    parser.add_argument("--sem-navegador", action="store_true")
    parser.add_argument("--detalhado", action="store_true")
    args = parser.parse_args(argv)

    pastas = Pastas(Path(args.dados) if args.dados else None)
    pastas.criar()
    arquivo_log = configurar_log(pastas, args.detalhado)
    prioridade_baixa()
    cfg = Servico(pastas).cfg()
    porta = args.porta or int(cfg.PORTA)
    try:
        servidor, app = criar_servidor(pastas, porta)
    except OSError as erro:
        log.error("não consegui abrir a porta %s (%s). Já tem outro iniciar.bat aberto? "
                  "Feche a outra janela preta ou mude [SERVIDOR] PORTA no astelemetria.ini.", porta, erro)
        return 1

    print()
    print("=" * 64)
    print(f" Astelemetria {VERSAO} ligado. Deixe esta janela aberta.")
    print(f" No celular (mesmo Wi-Fi), leia o QR code ou abra:")
    print(f"   {app.url_celular}")
    if len(app.ips) > 1:
        print(f" (outros endereços deste PC: {', '.join(app.ips[1:])})")
    print(f" Arquivos: {pastas.base}")
    print(f" Log:      {arquivo_log}")
    print(" Para desligar: feche esta janela (ou Ctrl+C).")
    print("=" * 64)
    qr_terminal(app.url_celular)
    log.info("servidor %s na porta %s; dados em %s", VERSAO, porta, pastas.base)

    if cfg.ABRIR_NAVEGADOR and not args.sem_navegador:
        threading.Timer(1.0, lambda: webbrowser.open(f"http://127.0.0.1:{porta}/pc")).start()
    try:
        servidor.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()
        log.info("servidor desligado")
    return 0
