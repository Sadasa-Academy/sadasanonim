"""Struktur data inti yang dipakai bersama oleh detektor, transformer, dan adapter."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

TEKNIK = ("redaksi", "masking", "generalisasi", "pseudonim", "sintetis", "hmac", "biarkan")
KLASIFIKASI = ("umum", "spesifik", "iso")


@dataclass(frozen=True)
class Category:
    """Satu jenis data yang bisa dideteksi, dimuat dari profil YAML."""

    id: str
    nama: str
    kelompok: str
    klasifikasi: str
    label_token: str
    teknik: str
    dapat_dipulihkan: bool
    detektor: tuple[str, ...] = ()
    header: tuple[str, ...] = ()
    nomor: Optional[int] = None
    catatan: str = ""
    profil: tuple[str, ...] = ()

    @property
    def spesifik(self) -> bool:
        return self.klasifikasi == "spesifik"


@dataclass
class Finding:
    """Satu temuan data pribadi/sensitif di dalam sebuah segmen teks.

    `start`/`end` adalah offset karakter di `Segment.text`. `text` adalah nilai aslinya — objek ini
    tidak boleh ditulis ke log atau laporan; gunakan `masked_preview()` untuk tampilan.
    """

    start: int
    end: int
    text: str
    category_id: str
    confidence: float
    detector: str
    signals: tuple[str, ...] = ()
    id: str = ""
    segment_id: str = ""
    # None = belum diputuskan (ikuti ambang), True = diterima, False = ditolak
    decision: Optional[bool] = None

    def overlaps(self, other: "Finding") -> bool:
        return self.start < other.end and other.start < self.end

    def masked_preview(self) -> str:
        """Pratinjau tersamar untuk GUI — tidak pernah memperlihatkan nilai utuh."""
        t = self.text
        if len(t) <= 4:
            return "•" * len(t)
        keep = 1 if len(t) < 10 else 2
        out = []
        for i, ch in enumerate(t):
            if i < keep or i >= len(t) - keep or ch in " -/@":
                out.append(ch)
            else:
                out.append("•")
        return "".join(out)


class TextRun:
    """Satu potong teks di dokumen yang bisa dibaca dan ditulis ulang.

    Satu segmen (paragraf, sel, string) bisa terdiri dari beberapa run — misalnya teks Word yang
    sebagian tebal. Penulisan ulang menjaga run pertama dari setiap rentang sehingga format ikut.
    """

    __slots__ = ("_get", "_set")

    def __init__(self, getter: Callable[[], str], setter: Callable[[str], None]):
        self._get = getter
        self._set = setter

    def get(self) -> str:
        return self._get() or ""

    def set(self, value: str) -> None:
        self._set(value)


@dataclass
class Segment:
    """Unit teks yang dipindai: paragraf, sel, item JSON, atau baris teks."""

    id: str
    runs: list[TextRun]
    location: str
    headers: tuple[str, ...] = ()
    kind: str = "teks"
    findings: list[Finding] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "".join(r.get() for r in self.runs)


@dataclass
class Replacement:
    start: int
    end: int
    value: str
