"""Teknik anonimisasi: redaksi, masking, generalisasi, pseudonim, sintetis, HMAC.

Satu `Transformer` dipakai untuk seluruh sesi (semua berkas) agar nilai yang sama selalu
mendapat pengganti yang sama — relasi antarbaris dan antarberkas tetap bisa dianalisis.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass

from . import dictionaries
from .detectors import validators as v
from .models import Finding
from .settings import Settings

# Pola token yang dihasilkan sadasanonim — dipakai verifier & pemulihan untuk mengenali hasil sendiri.
TOKEN_RE = re.compile(r"\[[A-Z_]+_\d{3,}\]|\[[A-Z_ ]+ DIHAPUS\]")

_SYN_FIRST = ["Andra", "Bening", "Cakra", "Dara", "Elang", "Faras", "Gendis", "Harsa", "Indurasmi", "Janitra", "Kirana",
              "Laksmi", "Mahesa", "Nawang", "Oktara", "Pramesti", "Rakai", "Sekar", "Tirta", "Utari", "Wirasena", "Yudhistira",
              "Arunika", "Baskara", "Candramaya", "Dyah", "Ganendra", "Hastungkara", "Ilalang", "Jagatnata"]
_SYN_LAST = ["Anantawirya", "Bhaskarani", "Cahyaningrat", "Dewantoro", "Gandawasa", "Hadiwinata", "Kusumadilaga",
             "Mangkuprawira", "Nirwasita", "Pancawala", "Sasmitapura", "Tanuwijaya", "Wiraguna", "Yudhanegara"]


@dataclass
class VaultEntry:
    replacement: str
    original: str
    category_id: str


class Transformer:
    def __init__(self, settings: Settings, hmac_key: bytes | None = None):
        self.settings = settings
        self.hmac_key = hmac_key or secrets.token_bytes(32)
        self._map: dict[tuple[str, str], str] = {}
        self._used: set[str] = set()
        self._counters: dict[str, int] = {}
        self.vault_entries: dict[str, VaultEntry] = {}
        self.stats: dict[str, int] = {}

    # ── API ─────────────────────────────────────────────────────────────────
    def replacement_for(self, f: Finding, context: str = "") -> str | None:
        """Nilai pengganti untuk sebuah temuan, atau None bila teknik = 'biarkan'."""
        cid = f.category_id
        tech = f.technique or self.settings.technique_for(cid)
        if tech == "biarkan":
            return None
        cat = self.settings.categories()[cid]
        key = (cid, tech, _norm(cid, f.text))
        stable = tech in ("pseudonim", "sintetis", "hmac")
        if stable and key in self._map:
            out = self._map[key]
        else:
            out = self._make(tech, f, cat.label_token, context)
            if stable:
                self._map[key] = out
                self._used.add(out)
        if stable and self.settings.is_reversible(cid, tech, f.reversible):
            self.vault_entries.setdefault(out, VaultEntry(out, f.text, cid))
        self.stats[cid] = self.stats.get(cid, 0) + 1
        return out

    # ── teknik ──────────────────────────────────────────────────────────────
    def _make(self, tech: str, f: Finding, label: str, context: str) -> str:
        if tech == "redaksi":
            return f"[{label.replace('_', ' ')} DIHAPUS]"
        if tech == "masking":
            return mask(f.text, f.category_id)
        if tech == "generalisasi":
            g = generalize(f, context)
            return g if g is not None else f"[{label.replace('_', ' ')} DIHAPUS]"
        if tech == "pseudonim":
            return self._next_token(label)
        if tech == "sintetis":
            return self._synthetic(f, label)
        if tech == "hmac":
            digest = hmac.new(self.hmac_key, _norm(f.category_id, f.text).encode(), hashlib.sha256).hexdigest()[:12]
            return f"{label}-{digest}"
        raise ValueError(tech)

    def _next_token(self, label: str) -> str:
        n = self._counters.get(label, 0) + 1
        self._counters[label] = n
        return f"[{label}_{n:03d}]"

    def _synthetic(self, f: Finding, label: str) -> str:
        cid = f.category_id
        for _ in range(500):
            n = self._counters.get("syn:" + cid, 0) + 1
            self._counters["syn:" + cid] = n
            if cid == "nama_lengkap":
                cand = f"{_SYN_FIRST[(n - 1) % len(_SYN_FIRST)]} {_SYN_LAST[((n - 1) // len(_SYN_FIRST)) % len(_SYN_LAST)]}"
                if n > len(_SYN_FIRST) * len(_SYN_LAST):
                    cand += f" {n}"
            elif cid == "alamat_email":
                cand = f"pengguna{n:04d}@contoh.invalid"
            elif cid == "nomor_telepon":
                cand = f"0800-0000-{n:04d}"
            elif cid in ("ip_address", "infrastruktur_internal") and v.ip_kind(f.text):
                cand = f"192.0.2.{n % 254 + 1}" if n < 254 else f"198.51.100.{n % 254 + 1}"
            else:
                return self._next_token(label)
            if cand not in self._used:
                return cand
        return self._next_token(label)


def _norm(cid: str, text: str) -> str:
    t = text.strip()
    if cid in ("nik", "nomor_kk", "npwp", "nomor_telepon", "nomor_rekening", "device_id"):
        d = v.digits(t)
        if cid == "nomor_telepon" and d.startswith("62"):
            d = "0" + d[2:]
        return d or t.casefold()
    return re.sub(r"\s+", " ", t).casefold()


def mask(text: str, cid: str = "") -> str:
    """Masking parsial: semua huruf & angka disamarkan kecuali 4 karakter terakhir.

    Pemisah (spasi, titik, tanda hubung) dipertahankan agar bentuk nilai tetap terbaca. Untuk NIK/KK,
    4 digit pertama (kode wilayah provinsi+kabupaten — bukan pengenal individu) ikut dipertahankan.
    Email: huruf pertama + domain.
    """
    if "@" in text and cid in ("alamat_email", ""):
        local, _, domain = text.partition("@")
        return (local[:1] + "*" * max(3, len(local) - 1)) + "@" + domain
    total = sum(ch.isalnum() for ch in text)
    if total >= 6:
        keep_head = 4 if cid in ("nik", "nomor_kk") else 0
        keep_tail = 4
        out, seen = [], 0
        for ch in text:
            if ch.isalnum():
                seen += 1
                out.append(ch if seen <= keep_head or seen > total - keep_tail else "*")
            else:
                out.append(ch)
        return "".join(out)
    return "".join(ch if i == 0 or not ch.isalnum() else "*" for i, ch in enumerate(text))


_AMOUNT_NUM = re.compile(r"(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)\s*(juta|jt|miliar|milyar|M|ribu|rb)?", re.I)
_BUCKETS = [
    (1e6, "< Rp 1 juta"), (1e7, "Rp 1–10 juta"), (2.5e7, "Rp 10–25 juta"), (5e7, "Rp 25–50 juta"),
    (1e8, "Rp 50–100 juta"), (5e8, "Rp 100–500 juta"), (1e9, "Rp 500 juta–1 miliar"), (1e10, "Rp 1–10 miliar"),
]


def parse_amount(text: str) -> float | None:
    m = _AMOUNT_NUM.search(text)
    if not m:
        return None
    num, unit = m.group(1), (m.group(2) or "").lower()
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", num):
        value = float(re.sub(r"[.,]", "", num))
    else:
        value = float(num.replace(",", "."))
    mult = {"juta": 1e6, "jt": 1e6, "miliar": 1e9, "milyar": 1e9, "m": 1e9, "ribu": 1e3, "rb": 1e3}.get(unit, 1)
    return value * mult


def bucket_amount(value: float) -> str:
    for limit, label in _BUCKETS:
        if value < limit:
            return label
    return "> Rp 10 miliar"


def generalize(f: Finding, context: str = "") -> str | None:
    cid, text = f.category_id, f.text
    if cid in ("tanggal_lahir", "identitas_anak"):
        m = re.search(r"(19|20)\d{2}", text)
        if m:
            return f"kelahiran {m.group(0)[:3]}0-an"
        return None
    if cid == "alamat_rumah":
        place = _find_place(text)
        if place:
            return place
        # kota sudah tertulis tepat setelah alamat → cukup hapus bagian rincinya agar tidak terduplikasi
        if _find_place(context[f.end:f.end + 40]):
            return "[ALAMAT DIHAPUS]"
        return None
    if cid in ("saldo_rekening", "informasi_finansial_lainnya"):
        amt = parse_amount(text)
        return bucket_amount(amt) if amt is not None else None
    if cid == "data_gps":
        nums = re.findall(r"-?\d+\.\d+", text)
        if len(nums) == 2:
            return f"{float(nums[0]):.1f}, {float(nums[1]):.1f}"
        return None
    if cid == "nilai_akademik":
        try:
            x = float(text.replace(",", "."))
        except ValueError:
            return None
        return "≥ 3,00" if x >= 3 else "< 3,00"
    return None


def _find_place(text: str) -> str | None:
    places = dictionaries.load("wilayah")
    low = text.lower()
    best = None
    for p in places:
        for m in re.finditer(r"(?<![\w])" + re.escape(p) + r"(?![\w])", low):
            if best is None or len(p) > len(best[0]) or (len(p) == len(best[0]) and m.start() > best[1]):
                best = (p, m.start())
    if not best:
        return None
    s = best[1]
    return text[s:s + len(best[0])].title().replace("Dki", "DKI").replace("Di ", "DI ")
