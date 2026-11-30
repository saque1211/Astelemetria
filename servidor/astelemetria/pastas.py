"""Onde ficam os arquivos do Astelemetria.

O app do jogo grava em  Documentos\\Assetto Corsa\\Astelemetria  (a pasta
"Documentos" do Windows, que pode estar dentro do OneDrive). O servidor lê e
escreve na mesma pasta. Para testes, a variável de ambiente ASTELEMETRIA_DADOS
troca a pasta.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _documentos_windows() -> Path | None:
    """Pasta Documentos de verdade (respeita OneDrive e pastas movidas)."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                        ("Data3", wintypes.WORD), ("Data4", wintypes.BYTE * 8)]

        # FOLDERID_Documents {FDD39AD0-238F-46AF-ADB4-6C85480369C7}
        guid = GUID(0xFDD39AD0, 0x238F, 0x46AF,
                    (wintypes.BYTE * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))
        caminho = ctypes.c_wchar_p()
        shell32 = ctypes.windll.shell32
        if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(caminho)) != 0:
            return None
        resultado = Path(caminho.value)
        ctypes.windll.ole32.CoTaskMemFree(caminho)
        return resultado
    except Exception:  # noqa: BLE001 - qualquer falha cai no plano B
        return None


def pasta_dados() -> Path:
    if os.environ.get("ASTELEMETRIA_DADOS"):
        return Path(os.environ["ASTELEMETRIA_DADOS"])
    docs = _documentos_windows() or Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Documents"
    return docs / "Assetto Corsa" / "Astelemetria"


class Pastas:
    def __init__(self, base: Path | None = None):
        self.base = Path(base) if base else pasta_dados()

    @property
    def sessoes(self) -> Path:
        return self.base / "sessoes"

    @property
    def parcial(self) -> Path:
        return self.sessoes / "_parcial"

    @property
    def pistas(self) -> Path:
        return self.base / "pistas"

    @property
    def analises(self) -> Path:
        return self.base / "analises"

    @property
    def logs(self) -> Path:
        return self.base / "logs"

    @property
    def config(self) -> Path:
        return self.base / "config" / "astelemetria.ini"

    @property
    def token(self) -> Path:
        return self.base / "config" / "link_celular.txt"

    @property
    def salvas(self) -> Path:
        return self.base / "salvas.json"

    def criar(self) -> None:
        for p in (self.sessoes, self.pistas, self.analises, self.logs, self.config.parent):
            p.mkdir(parents=True, exist_ok=True)
