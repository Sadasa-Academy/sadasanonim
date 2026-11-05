"""Pemuat kamus teks (satu entri per baris, '#' untuk komentar)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

DICT_DIR = Path(__file__).resolve().parent


@lru_cache(maxsize=None)
def load(name: str) -> frozenset[str]:
    path = DICT_DIR / f"{name}.txt"
    out = set()
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#"):
                out.add(line.lower())
    return frozenset(out)
