"""Registry adapter berdasarkan ekstensi berkas, plus konversi format lama lewat LibreOffice."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from .base import Adapter, AdapterOptions, Document, apply_replacements
from .docx import DocxAdapter
from .text import CsvAdapter, JsonAdapter, TextAdapter
from .xlsx import XlsxAdapter

ADAPTERS: list[type[Adapter]] = [DocxAdapter, XlsxAdapter, CsvAdapter, TextAdapter, JsonAdapter]
LEGACY = {".doc": "docx", ".xls": "xlsx", ".rtf": "docx", ".odt": "docx", ".ods": "xlsx"}


class UnsupportedFormat(ValueError):
    pass


def supported_extensions() -> list[str]:
    exts = [e for a in ADAPTERS for e in a.extensions]
    return exts + list(LEGACY)


def adapter_for(path: Path, options: AdapterOptions | None = None) -> Adapter:
    ext = Path(path).suffix.lower()
    for cls in ADAPTERS:
        if ext in cls.extensions:
            return cls(options)
    if ext in LEGACY:
        raise UnsupportedFormat(f"Format {ext} perlu dikonversi dulu (gunakan convert_legacy).")
    raise UnsupportedFormat(f"Format {ext or '(tanpa ekstensi)'} belum didukung.")


def find_soffice() -> str | None:
    for name in ("soffice", "libreoffice"):
        p = shutil.which(name)
        if p:
            return p
    mac = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
    return str(mac) if mac.exists() else None


def convert_legacy(path: Path, workdir: Path | None = None) -> Path:
    """Konversi .doc/.xls/.rtf/.odt/.ods ke OOXML memakai LibreOffice headless (lokal, tanpa jaringan)."""
    ext = Path(path).suffix.lower()
    target = LEGACY.get(ext)
    if not target:
        raise UnsupportedFormat(f"{ext} bukan format lama yang dikenal.")
    soffice = find_soffice()
    if not soffice:
        raise UnsupportedFormat("LibreOffice belum terpasang. Pasang LibreOffice dulu, atau simpan ulang berkas sebagai .docx/.xlsx.")
    out_dir = Path(workdir or tempfile.mkdtemp(prefix="sadasanonim-"))
    subprocess.run([soffice, "--headless", "--norestore", "--convert-to", target, "--outdir", str(out_dir), str(path)],
                   check=True, capture_output=True, timeout=300)
    out = out_dir / (Path(path).stem + "." + target)
    if not out.exists():
        raise UnsupportedFormat("Konversi lewat LibreOffice gagal.")
    return out


__all__ = ["Adapter", "AdapterOptions", "Document", "apply_replacements", "adapter_for", "convert_legacy",
           "supported_extensions", "UnsupportedFormat", "find_soffice"]
