"""Validator untuk pengenal Indonesia dan internasional.

Validator menaikkan confidence dan menyaring angka acak yang kebetulan berpola sama.
"""

from __future__ import annotations

import ipaddress
import re
from datetime import date

# Kode provinsi Dukcapil (2 digit pertama NIK/KK), termasuk provinsi pemekaran Papua.
PROVINCE_CODES = {
    "11", "12", "13", "14", "15", "16", "17", "18", "19", "21",
    "31", "32", "33", "34", "35", "36",
    "51", "52", "53",
    "61", "62", "63", "64", "65",
    "71", "72", "73", "74", "75", "76",
    "81", "82",
    "91", "92", "93", "94", "95", "96", "97",
}

_DIGITS = re.compile(r"\D")


def digits(s: str) -> str:
    return _DIGITS.sub("", s)


def nik_parts(value: str) -> dict | None:
    """Bedah NIK 16 digit. Mengembalikan None bila struktur tidak valid.

    Struktur: PP KK CC DD MM YY NNNN — provinsi, kab/kota, kecamatan, tanggal lahir (perempuan +40),
    bulan, tahun 2 digit, nomor urut.
    """
    d = digits(value)
    if len(d) != 16 or d[:2] not in PROVINCE_CODES:
        return None
    if d[2:4] == "00" or d[4:6] == "00":
        return None
    day, month, yy = int(d[6:8]), int(d[8:10]), int(d[10:12])
    female = day > 40
    if female:
        day -= 40
    if not (1 <= day <= 31 and 1 <= month <= 12):
        return None
    if d[12:] == "0000":
        return None
    return {"day": day, "month": month, "yy": yy, "female": female}


def is_nik(value: str) -> bool:
    return nik_parts(value) is not None


def luhn_ok(value: str) -> bool:
    d = digits(value)
    if not d:
        return False
    total, alt = 0, False
    for ch in reversed(d):
        n = int(ch)
        if alt:
            n *= 2
            if n > 9:
                n -= 9
        total += n
        alt = not alt
    return total % 10 == 0


def is_card_number(value: str) -> bool:
    d = digits(value)
    if not 13 <= len(d) <= 19 or len(set(d)) < 2:
        return False
    if d[0] not in "23456":  # Mastercard/Visa/Amex/Discover/JCB/UnionPay/GPN
        return False
    return luhn_ok(d)


def is_imei(value: str) -> bool:
    d = digits(value)
    return len(d) == 15 and luhn_ok(d) and len(set(d)) > 2


def is_npwp(value: str) -> bool:
    d = digits(value)
    if len(d) == 15:
        return len(set(d)) > 2
    if len(d) == 16:  # NPWP 16 digit = NIK untuk WP orang pribadi
        return is_nik(d) or len(set(d)) > 2
    return False


def ip_kind(value: str) -> str | None:
    """'publik' | 'privat' | None (bukan IP valid atau alamat khusus yang tidak sensitif)."""
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return None
    if ip.is_loopback or ip.is_unspecified or ip.is_multicast or ip.is_reserved or ip.is_link_local:
        return None
    if ip.version == 4 and str(ip).startswith(("192.0.2.", "198.51.100.", "203.0.113.")):
        return None  # blok dokumentasi (RFC 5737)
    return "privat" if ip.is_private else "publik"


def parse_date(text: str) -> date | None:
    """Tanggal Indonesia umum: 25-01-1985, 25/01/1985, 1985-01-25, 25 Januari 1985."""
    t = text.strip()
    m = re.fullmatch(r"(\d{1,2})[-/. ](\d{1,2})[-/. ](\d{4})", t)
    if m:
        d, mo, y = map(int, m.groups())
        return _mk(y, mo, d)
    m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", t)
    if m:
        y, mo, d = map(int, m.groups())
        return _mk(y, mo, d)
    m = re.fullmatch(r"(\d{1,2})\s+([A-Za-z]+)\.?\s+(\d{4})", t)
    if m:
        mo = MONTHS.get(m.group(2).lower()[:3])
        if mo:
            return _mk(int(m.group(3)), mo, int(m.group(1)))
    return None


MONTHS = {
    "jan": 1, "feb": 2, "peb": 2, "mar": 3, "apr": 4, "mei": 5, "may": 5, "jun": 6, "jul": 7,
    "agu": 8, "agt": 8, "aug": 8, "sep": 9, "okt": 10, "oct": 10, "nov": 11, "nop": 11, "des": 12, "dec": 12,
}


def _mk(y: int, m: int, d: int) -> date | None:
    try:
        dt = date(y, m, d)
    except ValueError:
        return None
    if not 1900 <= y <= date.today().year:
        return None
    return dt


def age_on(born: date, today: date | None = None) -> int:
    today = today or date.today()
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))
