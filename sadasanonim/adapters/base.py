"""Kerangka adapter format.

Setiap adapter membuka berkas menjadi `Document` berisi daftar `Segment`. Engine memindai segmen,
lalu menulis pengganti kembali lewat `apply_replacements`, dan adapter menyimpan berkas hasil
dengan struktur asli tetap utuh.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

from ..models import Replacement, Segment, TextRun


@dataclass
class AdapterOptions:
    scrub_metadata: bool = True
    remove_images: bool = True
    accept_tracked_changes: bool = True

    @classmethod
    def passthrough(cls) -> "AdapterOptions":
        """Untuk pemulihan: jangan mengubah apa pun selain teks yang dipulihkan."""
        return cls(scrub_metadata=False, remove_images=False, accept_tracked_changes=False)


@dataclass
class Document:
    """Hasil membuka satu berkas.

    Segmen disediakan lewat `iter_segments()`. Adapter untuk data besar (CSV, sel Excel) membuat
    segmen secara malas setiap kali diiterasi agar ratusan ribu sel tidak harus disimpan sebagai
    objek; adapter lain menyimpan daftar `segments`. ID segmen stabil antar-iterasi.
    """

    path: Path
    format: str
    segments: list[Segment] = field(default_factory=list)
    # Catatan untuk laporan — TIDAK boleh berisi nilai data pribadi.
    notes: list[str] = field(default_factory=list)
    scrubbed: list[str] = field(default_factory=list)
    images_replaced: int = 0
    tracked_changes_accepted: int = 0
    id_prefix: str = ""
    # Sumber segmen tambahan yang dibuat malas (generator factory) — diatur adapter
    lazy_sources: list = field(default_factory=list)
    # Dokumen tertanam (DOCX/XLSX di dalam DOCX/XLSX)
    nested: list = field(default_factory=list)

    def add(self, runs: list[TextRun], location: str, headers=(), kind: str = "teks", field_name: str | None = None) -> Segment:
        seg = Segment(id=f"{self.id_prefix}s{len(self.segments) + 1}", runs=runs, location=location,
                      headers=tuple(h for h in headers if h), kind=kind, field=field_name)
        self.segments.append(seg)
        return seg

    def iter_segments(self) -> Iterator[Segment]:
        for src in self.lazy_sources:
            yield from src()
        yield from self.segments
        for _name, _adapter, nested in self.nested:
            yield from nested.iter_segments()

    def get_segment(self, seg_id: str) -> Segment | None:
        for seg in self.iter_segments():
            if seg.id == seg_id:
                return seg
        return None

    def note(self, msg: str) -> None:
        if msg not in self.notes:
            self.notes.append(msg)


class Adapter(ABC):
    extensions: tuple[str, ...] = ()
    label: str = ""

    def __init__(self, options: AdapterOptions | None = None):
        self.options = options or AdapterOptions()

    @abstractmethod
    def open(self, path: Path) -> Document: ...

    @abstractmethod
    def save(self, doc: Document, out_path: Path) -> None: ...


def apply_replacements(runs: list[TextRun], repls: list[Replacement]) -> None:
    """Tulis pengganti ke run tanpa merusak format.

    Pengganti diproses dari kanan ke kiri sehingga offset di sebelah kiri tidak bergeser. Bila sebuah
    rentang melintasi beberapa run, teks pengganti diletakkan di run pertama (format run itu yang
    dipakai), run tengah dikosongkan, dan sisa teks run terakhir dipertahankan.
    """
    if not repls:
        return
    texts = [r.get() for r in runs]
    original = list(texts)
    for rp in sorted(repls, key=lambda r: r.start, reverse=True):
        bounds = []
        pos = 0
        for t in texts:
            bounds.append((pos, pos + len(t)))
            pos += len(t)
        sr = next((i for i, (a, b) in enumerate(bounds) if a <= rp.start < b), None)
        er = next((i for i, (a, b) in enumerate(bounds) if a < rp.end <= b), None)
        if sr is None or er is None:
            continue
        so = rp.start - bounds[sr][0]
        eo = rp.end - bounds[er][0]
        if sr == er:
            texts[sr] = texts[sr][:so] + rp.value + texts[sr][eo:]
        else:
            texts[sr] = texts[sr][:so] + rp.value
            for k in range(sr + 1, er):
                texts[k] = ""
            texts[er] = texts[er][eo:]
    for r, new, old in zip(runs, texts, original, strict=True):
        if new != old:
            r.set(new)
