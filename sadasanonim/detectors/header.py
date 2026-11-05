"""Deteksi berbasis nama kolom untuk data tabular (CSV, Excel, JSON).

Header kolom adalah sinyal terkuat di data tabular: jika kolom bernama "No. HP", seluruh isi sel
di kolom itu diperlakukan sebagai nomor telepon, meskipun formatnya tidak baku.
"""

from __future__ import annotations

import difflib
import re
from functools import lru_cache

from ..models import Category


def normalize(header: str) -> str:
    h = header.lower().replace("_", " ").replace(".", " ")
    h = re.sub(r"[^\w/ ]+", " ", h)
    return re.sub(r"\s+", " ", h).strip()


class HeaderMatcher:
    def __init__(self, categories: dict[str, Category]):
        self.aliases: list[tuple[str, str]] = []  # (alias ternormalisasi, category_id)
        for cid, c in categories.items():
            for a in c.header:
                na = normalize(a)
                if na:
                    self.aliases.append((na, cid))
        # alias terpanjang dicocokkan lebih dulu: "nama ibu kandung" sebelum "nama"
        self.aliases.sort(key=lambda x: len(x[0]), reverse=True)
        self._cache: dict[str, tuple[str, float] | None] = {}

    def match(self, header: str) -> tuple[str, float] | None:
        """(category_id, confidence) untuk sebuah header, atau None."""
        if header in self._cache:
            return self._cache[header]
        h = normalize(header)
        res = self._match(h)
        if res is None:
            # "Alamat 1", "No. Telp 2", "Email (utama)" → coba tanpa nomor urut / keterangan
            stripped = re.sub(r"\s*(?:\d+|ke \d+|utama|lama|baru|alternatif|kedua|ketiga)$", "", h).strip()
            if stripped and stripped != h:
                res = self._match(stripped)
        if res is None:
            res = _person_name_header(h)
        self._cache[header] = res
        return res

    def _match(self, h: str) -> tuple[str, float] | None:
        if not h:
            return None
        for alias, cid in self.aliases:
            if h == alias:
                return cid, 0.97
        words = h.split()
        for alias, cid in self.aliases:
            # alias multi-kata boleh menjadi bagian header ("alamat sesuai ktp lama");
            # alias satu kata hanya bila header persis sama, agar "nama produk" tidak dianggap nama orang
            if " " in alias and _contains_words(words, alias.split()):
                return cid, 0.9
        if len(h) >= 5:
            best = None
            for alias, cid in self.aliases:
                if len(alias) < 5:
                    continue
                r = difflib.SequenceMatcher(None, h, alias).ratio()
                if r >= 0.9 and (best is None or r > best[1]):
                    best = (cid, r)
            if best:
                return best[0], 0.85
        return None


# "Nama <peran orang>" → hampir pasti nama individu, mis. "Nama Investor", "Nama Pemegang Rekening".
PERSON_ROLES = {
    "investor", "pemegang", "pemilik", "nasabah", "debitur", "kreditur", "penerima", "pengirim", "pemohon",
    "pembeli", "penjual", "penjamin", "pasien", "siswa", "mahasiswa", "murid", "anggota", "pelapor", "saksi",
    "tersangka", "terdakwa", "korban", "wali", "ahli", "suami", "istri", "anak", "ayah", "ibu", "pasangan",
    "pegawai", "karyawan", "pekerja", "petugas", "penanggung", "kontak", "pelanggan", "konsumen", "peserta",
    "tertanggung", "pemegang polis", "holder", "owner", "customer", "client", "beneficiary",
    "account", "rekening", "lengkap", "depan", "belakang", "panggilan", "kecil", "alias", "pengguna",
    "investor name", "first", "last", "given", "family",
}


def _person_name_header(h: str) -> tuple[str, float] | None:
    words = h.split()
    if len(words) >= 2 and words[0] in ("nama", "name") and any(w in PERSON_ROLES for w in words[1:]):
        return "nama_lengkap", 0.93
    if len(words) >= 2 and words[-1] == "name" and any(w in PERSON_ROLES for w in words[:-1]):
        return "nama_lengkap", 0.93
    return None


def _contains_words(words: list[str], sub: list[str]) -> bool:
    n = len(sub)
    return any(words[i:i + n] == sub for i in range(len(words) - n + 1))


@lru_cache(maxsize=8)
def _empty_like(value: str) -> bool:
    return value.strip().lower() in {"", "-", "–", "n/a", "na", "null", "none", "0", "tidak ada", "kosong"}


def is_empty_value(value: str) -> bool:
    return _empty_like(value)
