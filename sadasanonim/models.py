"""Struktur data inti yang dipakai bersama oleh detektor, transformer, dan adapter."""

from __future__ import annotations

from dataclasses import dataclass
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


def mask_preview(t: str) -> str:
    """Pratinjau tersamar untuk GUI/CLI — tidak pernah memperlihatkan nilai utuh."""
    if len(t) <= 4:
        return "•" * len(t)
    keep = 1 if len(t) < 10 else 2
    return "".join(ch if i < keep or i >= len(t) - keep or ch in " -/@" else "•" for i, ch in enumerate(t))


@dataclass(slots=True)
class Finding:
    """Satu temuan data pribadi/sensitif di dalam sebuah segmen teks.

    `start`/`end` adalah offset karakter di teks segmen. `text` adalah nilai aslinya — objek ini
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
    # None = ikuti ambang, True = diproses, False = dibiarkan
    decision: Optional[bool] = None
    # Diisi oleh rencana/field manual: teknik & reversibilitas khusus untuk temuan ini
    technique: Optional[str] = None
    reversible: Optional[bool] = None
    field: Optional[str] = None
    # Asal keputusan: "otomatis" | "rencana" | "manual" | "pengguna"
    source: str = "otomatis"
    location: str = ""

    def overlaps(self, other: "Finding") -> bool:
        return self.start < other.end and other.start < self.end

    def masked_preview(self) -> str:
        return mask_preview(self.text)

    def copy(self) -> "Finding":
        return Finding(self.start, self.end, self.text, self.category_id, self.confidence, self.detector,
                       self.signals, self.id, self.segment_id, self.decision, self.technique, self.reversible,
                       self.field, self.source, self.location)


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


@dataclass(slots=True)
class Segment:
    """Unit teks yang dipindai: paragraf, sel, item JSON, atau baris teks.

    `field` adalah nama kolom/field untuk data tabular (CSV, Excel, tabel Word, kunci JSON), atau
    None untuk teks bebas. Inventaris field dan rencana anonimisasi dikelompokkan berdasarkan ini.
    """

    id: str
    runs: list
    location: str
    headers: tuple[str, ...] = ()
    kind: str = "teks"
    field: Optional[str] = None

    @property
    def text(self) -> str:
        runs = self.runs
        if len(runs) == 1:
            return runs[0].get()
        return "".join(r.get() for r in runs)


@dataclass
class Replacement:
    start: int
    end: int
    value: str
