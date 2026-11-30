"""Limites da análise e do servidor, lidos do mesmo astelemetria.ini do app do jogo.

O arquivo fica em Documentos\\Assetto Corsa\\Astelemetria\\config\\astelemetria.ini.
Chave que faltar usa o valor padrão daqui; valor fora da faixa é ajustado e
avisado no log do servidor.
"""

from __future__ import annotations

import configparser
import logging
from pathlib import Path

log = logging.getLogger("astelemetria.config")

# (seção, chave, padrão, mínimo, máximo)
CAMPOS = [
    # --- curvas (mapa da pista) ---
    ("ANALISE", "CURVA_FRACAO_G_PICO", 0.35, 0.1, 0.9),
    ("ANALISE", "CURVA_G_MIN", 0.35, 0.1, 3.0),
    ("ANALISE", "CURVA_JUNTAR_M", 30, 0, 200),
    ("ANALISE", "CURVA_COMPRIMENTO_MIN_M", 25, 5, 500),
    ("ANALISE", "MAPA_VOLTAS_MIN", 2, 1, 20),
    # --- trechos de cada curva ---
    ("ANALISE", "JANELA_ANTES_M", 250, 50, 1000),
    ("ANALISE", "SAIDA_EXTRA_M", 40, 0, 300),
    ("ANALISE", "MEIO_FRACAO", 0.2, 0.05, 0.45),
    ("ANALISE", "MEIO_MIN_M", 10, 2, 100),
    ("ANALISE", "FREIO_LIGADO", 0.1, 0.01, 0.9),
    # --- saída de frente / de traseira ---
    ("ANALISE", "G_CURVA_MIN", 0.3, 0.05, 3.0),
    ("ANALISE", "RAZAO_SAIDA_FRENTE", 1.4, 1.05, 5.0),
    ("ANALISE", "RAZAO_SAIDA_TRASEIRA", 1.3, 1.05, 5.0),
    ("ANALISE", "EQUILIBRIO_MIN_AMOSTRAS", 6, 1, 600),
    # --- roda travando na freada ---
    ("ANALISE", "TRAVA_SLIP_RATIO", 0.3, 0.05, 1.0),
    ("ANALISE", "TRAVA_FREIO_MIN", 0.2, 0.01, 1.0),
    ("ANALISE", "TRAVA_VEL_MIN_KMH", 30, 0, 300),
    ("ANALISE", "TRAVA_MIN_SEGUNDOS", 0.1, 0.0, 3.0),
    # --- roda patinando na saída ---
    ("ANALISE", "PATINA_SLIP_RATIO", 0.2, 0.05, 1.0),
    ("ANALISE", "PATINA_ACELERADOR_MIN", 0.5, 0.05, 1.0),
    ("ANALISE", "PATINA_MIN_SEGUNDOS", 0.15, 0.0, 3.0),
    # --- regra do problema de setup ---
    ("ANALISE", "PROBLEMA_MIN_VOLTAS", 3, 1, 50),
    # --- servidor ---
    ("SERVIDOR", "PORTA", 8650, 1024, 65535),
    ("SERVIDOR", "ABRIR_NAVEGADOR", 1, 0, 1),
]


class Config:
    def __init__(self, valores: dict[str, float], secoes: dict[str, dict[str, float]]):
        self._v = valores
        self.secoes = secoes

    def __getattr__(self, nome: str):
        try:
            return self._v[nome]
        except KeyError:
            raise AttributeError(nome) from None

    def como_dict(self) -> dict[str, float]:
        return dict(self._v)


def carregar(caminho: Path | None) -> Config:
    ini = configparser.ConfigParser(inline_comment_prefixes=(";", "#"), strict=False)
    if caminho and Path(caminho).exists():
        try:
            ini.read(caminho, encoding="utf-8-sig")
        except (configparser.Error, UnicodeDecodeError) as erro:
            log.warning("não consegui ler %s (%s); usando valores padrão", caminho, erro)
    valores: dict[str, float] = {}
    secoes: dict[str, dict[str, float]] = {}
    for secao, chave, padrao, minimo, maximo in CAMPOS:
        v = padrao
        if ini.has_option(secao, chave):
            texto = ini.get(secao, chave).strip()
            try:
                v = float(texto.replace(",", "."))
            except ValueError:
                log.warning("%s/%s = %r não é número; usando %s", secao, chave, texto, padrao)
        if v < minimo or v > maximo:
            ajustado = max(minimo, min(maximo, v))
            log.warning("%s/%s = %s fora da faixa %s..%s; usando %s", secao, chave, v, minimo, maximo, ajustado)
            v = ajustado
        if isinstance(padrao, int) and float(v).is_integer():
            v = int(v)
        valores[chave] = v
        secoes.setdefault(secao, {})[chave] = v
    return Config(valores, secoes)
