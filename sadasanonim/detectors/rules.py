"""Detektor berbasis aturan: regex + validator + label + kamus.

Setiap detektor menerima teks satu segmen dan `Ctx`, lalu memanggil `ctx.emit(...)` untuk setiap
temuan. Confidence dihitung dari gabungan sinyal:

    label eksplisit ("NIK: …")         → 0,90–0,98
    pola + validator (Luhn, kode NIK)   → 0,80–0,90
    kamus + kapitalisasi                → 0,45–0,75
    pola saja tanpa konteks             → ≤ 0,50  (muncul sebagai "perlu ditinjau")

Nama fungsi didaftarkan di REGISTRY dengan nama yang dipakai di kolom `detektor` profil YAML.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Callable, Iterable

from .. import dictionaries
from ..models import Finding
from . import validators as v


@dataclass
class Ctx:
    text: str
    active: set[str]
    keywords: tuple[str, ...] = ()
    today: date = field(default_factory=date.today)
    out: list[Finding] = field(default_factory=list)

    def emit(self, cid: str, start: int, end: int, conf: float, detector: str, *signals: str) -> None:
        if cid not in self.active or end <= start:
            return
        # rapikan spasi & tanda baca di tepi rentang
        while start < end and self.text[start] in " \t\r\n:;,.-(\"'":
            start += 1
        while end > start and self.text[end - 1] in " \t\r\n:;,(\"'":
            end -= 1
        if end <= start:
            return
        self.out.append(Finding(start, end, self.text[start:end], cid, round(min(conf, 0.99), 2), detector, signals))

    def before(self, pos: int, width: int = 40) -> str:
        return self.text[max(0, pos - width):pos].lower()


DetectorFn = Callable[[Ctx], None]
REGISTRY: dict[str, DetectorFn] = {}


def register(*names: str):
    def deco(fn: DetectorFn) -> DetectorFn:
        for n in names:
            REGISTRY[n] = fn
        return fn
    return deco


def _words(*alts: str) -> str:
    return "(?:" + "|".join(alts) + ")"


SEP = r"\s*[:=\-–]?\s*"
LABEL_SEP = r"\s*[:=]\s*"

# ── Nomor 16 digit: NIK, KK, kartu pembayaran ────────────────────────────────
RE_16 = re.compile(r"(?<!\d)(?<!\d[.,])(\d{4}[ .-]?\d{4}[ .-]?\d{4}[ .-]?\d{4})(?!\d|[.,]\d)")
RE_CARD_ANY = re.compile(r"(?<!\d)(?<!\d[.,])(\d{4}[ -]\d{4}[ -]\d{4}[ -]\d{1,7}|\d{13,19})(?!\d|[.,]\d)")


@register("nik", "nomor_kk", "kartu_pembayaran")
def detect_16(ctx: Ctx) -> None:
    seen = set()
    for m in RE_16.finditer(ctx.text):
        s, e = m.span(1)
        seen.add((s, e))
        raw = m.group(1)
        lbl = ctx.before(s, 32)
        nik_ok = v.is_nik(raw)
        card_ok = v.is_card_number(raw)
        if re.search(r"\b(?:kk|kartu keluarga|no\.? ?kk)\b", lbl):
            ctx.emit("nomor_kk", s, e, 0.97 if nik_ok else 0.85, "nik", "label:KK", "struktur" if nik_ok else "")
        elif re.search(r"\b(?:nik|ktp|nomor induk|kependudukan|identitas)\b", lbl):
            ctx.emit("nik", s, e, 0.98 if nik_ok else 0.85, "nik", "label:NIK", "struktur" if nik_ok else "")
        elif re.search(r"\b(?:kartu|card|kredit|debit|cc|visa|mastercard)\b", lbl) and card_ok:
            ctx.emit("nomor_rekening", s, e, 0.95, "kartu_pembayaran", "label:kartu", "luhn")
        elif nik_ok:
            ctx.emit("nik", s, e, 0.85 if not card_ok else 0.7, "nik", "struktur-nik")
        elif card_ok:
            ctx.emit("nomor_rekening", s, e, 0.85, "kartu_pembayaran", "luhn")
    for m in RE_CARD_ANY.finditer(ctx.text):
        s, e = m.span(1)
        if (s, e) in seen or len(v.digits(m.group(1))) == 16 and any(a <= s < b for a, b in seen):
            continue
        if v.is_card_number(m.group(1)) and len(v.digits(m.group(1))) != 15:
            ctx.emit("nomor_rekening", s, e, 0.8, "kartu_pembayaran", "luhn")


# ── NPWP ─────────────────────────────────────────────────────────────────────
RE_NPWP_FMT = re.compile(r"(?<!\d)(\d{2}\.\d{3}\.\d{3}\.\d-\d{3}\.\d{3})(?!\d)")
RE_NPWP_LBL = re.compile(r"\bnpwp" + SEP + r"(\d[\d .\-]{13,22}\d)", re.I)


@register("npwp")
def detect_npwp(ctx: Ctx) -> None:
    for m in RE_NPWP_FMT.finditer(ctx.text):
        ctx.emit("npwp", *m.span(1), 0.95, "npwp", "format")
    for m in RE_NPWP_LBL.finditer(ctx.text):
        if v.is_npwp(m.group(1)):
            ctx.emit("npwp", *m.span(1), 0.95, "npwp", "label:NPWP")


# ── Paspor ───────────────────────────────────────────────────────────────────
RE_PASPOR = re.compile(r"\b(?:paspor|passport)(?:\s+(?:no\.?|nomor|number))?" + SEP + r"([A-Z]{1,2}\s?\d{6,8})\b", re.I)


@register("paspor")
def detect_paspor(ctx: Ctx) -> None:
    for m in RE_PASPOR.finditer(ctx.text):
        ctx.emit("nomor_paspor", *m.span(1), 0.92, "paspor", "label:paspor")


# ── Telepon ──────────────────────────────────────────────────────────────────
RE_HP = re.compile(r"(?<![\w+])((?:\+62|62|0)[\s\-.]?8\d{1,3}(?:[\s\-.]?\d{2,5}){2,4})(?!\d)")
RE_FIXED = re.compile(r"(?<![\w])(\(0\d{1,3}\)\s?\d{3,4}[\s\-]?\d{3,5}|\+62[\s\-]?\(?[1-79]\d{1,2}\)?[\s\-]?\d{3,4}[\s\-]?\d{3,5})(?!\d)")


@register("telepon")
def detect_telepon(ctx: Ctx) -> None:
    for m in RE_HP.finditer(ctx.text):
        d = v.digits(m.group(1))
        local = d[2:] if d.startswith("62") else d[1:]
        if 9 <= len(local) <= 13:
            lbl = ctx.before(m.start(1), 24)
            conf = 0.97 if re.search(r"\b(?:hp|telp|telepon|wa|whatsapp|ponsel|phone|kontak|hubungi)\b", lbl) else 0.9
            ctx.emit("nomor_telepon", *m.span(1), conf, "telepon", "pola-ponsel")
    for m in RE_FIXED.finditer(ctx.text):
        if 9 <= len(v.digits(m.group(1))) <= 14:
            ctx.emit("nomor_telepon", *m.span(1), 0.85, "telepon", "pola-telepon-tetap")


# ── Email ────────────────────────────────────────────────────────────────────
RE_EMAIL = re.compile(r"(?<![\w.+-])([A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,24})(?![\w-])")


@register("email")
def detect_email(ctx: Ctx) -> None:
    for m in RE_EMAIL.finditer(ctx.text):
        local = m.group(1).split("@")[0].lower()
        role = local in {"info", "admin", "cs", "support", "noreply", "no-reply", "humas", "halo", "hello", "contact",
                         "kontak", "pengaduan", "sekretariat", "redaksi"}
        # alamat peran tetap dicatat, tapi dengan confidence rendah agar ditinjau
        ctx.emit("alamat_email", *m.span(1), 0.55 if role else 0.97, "email", "pola-email", "alamat-peran" if role else "")


# ── IP, MAC, hostname, URL internal ──────────────────────────────────────────
RE_IPV4 = re.compile(r"(?<![\d.])((?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3})(?![\d.]|\.\d)")
RE_IPV6 = re.compile(r"(?<![\w:])((?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4})(?![\w:])")
RE_MAC = re.compile(r"(?<![\w:-])((?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2})(?![\w:-])")
RE_HOST_INTERNAL = re.compile(
    r"(?<![\w.-])([a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.(?:local|internal|intra|intranet|corp|lan|localdomain|int|priv))(?![\w-])",
    re.I)
RE_HOST_ENV = re.compile(
    r"(?<![\w./-])([a-z][a-z0-9]*(?:-[a-z0-9]+)*-(?:prod|prd|dev|uat|stg|staging|sit|dr|db|srv|app|api)\d*)(?![\w./-])")
RE_URL = re.compile(r"\b((?:https?|ftp|jdbc:[a-z]+|ldap|smb)://[^\s<>\"']+)", re.I)


@register("ip_publik", "ip_privat")
def detect_ip(ctx: Ctx) -> None:
    for rx in (RE_IPV4, RE_IPV6):
        for m in rx.finditer(ctx.text):
            kind = v.ip_kind(m.group(1))
            if kind == "publik":
                ctx.emit("ip_address", *m.span(1), 0.9, "ip_publik", "ip-valid")
            elif kind == "privat":
                ctx.emit("infrastruktur_internal", *m.span(1), 0.88, "ip_privat", "ip-privat")


@register("mac_address")
def detect_mac(ctx: Ctx) -> None:
    for m in RE_MAC.finditer(ctx.text):
        ctx.emit("infrastruktur_internal", *m.span(1), 0.9, "mac_address", "pola-mac")


@register("hostname_internal")
def detect_host(ctx: Ctx) -> None:
    for m in RE_HOST_INTERNAL.finditer(ctx.text):
        ctx.emit("infrastruktur_internal", *m.span(1), 0.88, "hostname_internal", "domain-internal")
    for m in RE_HOST_ENV.finditer(ctx.text):
        ctx.emit("infrastruktur_internal", *m.span(1), 0.62, "hostname_internal", "akhiran-lingkungan")


@register("url_internal")
def detect_url(ctx: Ctx) -> None:
    for m in RE_URL.finditer(ctx.text):
        url = m.group(1).rstrip(".,;)")
        host = re.sub(r"^[a-z:]+//", "", url, flags=re.I).split("/")[0].split("@")[-1].split(":")[0]
        internal = (RE_HOST_INTERNAL.fullmatch(host) is not None or v.ip_kind(host) == "privat"
                    or url.lower().startswith(("jdbc:", "ldap", "smb")))
        if internal:
            ctx.emit("url_internal", m.start(1), m.start(1) + len(url), 0.9, "url_internal", "host-internal")


# ── Kredensial ───────────────────────────────────────────────────────────────
RE_PEM = re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----[\s\S]+?-----END (?:[A-Z]+ )*PRIVATE KEY-----")
RE_TOKENS = [
    (re.compile(r"\b((?:AKIA|ASIA)[0-9A-Z]{16})\b"), 0.96, "aws-access-key"),
    (re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{36,})\b"), 0.97, "github-token"),
    (re.compile(r"\b(github_pat_[A-Za-z0-9_]{60,})\b"), 0.97, "github-token"),
    (re.compile(r"\b(xox[abposr]-[A-Za-z0-9-]{10,})\b"), 0.96, "slack-token"),
    (re.compile(r"\b(AIza[0-9A-Za-z_\-]{35})\b"), 0.95, "google-api-key"),
    (re.compile(r"\b((?:sk|rk)_live_[0-9A-Za-z]{20,})\b"), 0.97, "stripe-key"),
    (re.compile(r"\b(sk-[A-Za-z0-9_\-]{32,})\b"), 0.9, "api-secret-key"),
    (re.compile(r"\b(eyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,})\b"), 0.9, "jwt"),
]
RE_SECRET_KV = re.compile(
    r"\b(?:password|passwd|pwd|kata\s?sandi|sandi|secret|client[_\- ]?secret|api[_\- ]?key|apikey|access[_\- ]?key|"
    r"auth[_\- ]?token|access[_\- ]?token|token|pin)\b\s*(?:[:=]|adalah|=>)\s*[\"']?([^\s\"',;\[][^\s\"',;]{3,})",
    re.I)
RE_CONN_PASS = re.compile(r"[a-z][a-z0-9+.\-]*://[^\s:/@]+:([^\s@/]{3,})@", re.I)


@register("kredensial")
def detect_secret(ctx: Ctx) -> None:
    for m in RE_PEM.finditer(ctx.text):
        ctx.emit("kredensial_secret", *m.span(0), 0.99, "kredensial", "pem-private-key")
    for rx, conf, sig in RE_TOKENS:
        for m in rx.finditer(ctx.text):
            ctx.emit("kredensial_secret", *m.span(1), conf, "kredensial", sig)
    for m in RE_SECRET_KV.finditer(ctx.text):
        val = m.group(1)
        if val.lower() in {"anda", "baru", "lama", "yang", "harus", "wajib", "kuat", "minimal", "required", "none", "null"}:
            continue
        ctx.emit("kredensial_secret", *m.span(1), 0.9, "kredensial", "label:secret")
    for m in RE_CONN_PASS.finditer(ctx.text):
        ctx.emit("kredensial_secret", *m.span(1), 0.92, "kredensial", "password-di-url")


# ── ID organisasi (ISO) ──────────────────────────────────────────────────────
RE_ORG_ID = re.compile(
    r"\b(?:NIP|ID\s?Karyawan|Employee\s?ID|No\.?\s?Pegawai|Nomor\s?Pegawai|CIF|No\.?\s?CIF|ID\s?Nasabah|No\.?\s?Nasabah|"
    r"Nomor\s?Nasabah|Customer\s?ID|No\.?\s?Kontrak|Nomor\s?Kontrak|No\.?\s?Perjanjian(?:\s?Kredit)?|Nomor\s?Perjanjian(?:\s?Kredit)?|"
    r"No\.?\s?PK|Nomor\s?PK|No\.?\s?Polis|Nomor\s?Polis|No\.?\s?Aplikasi|Nomor\s?Aplikasi)\b"
    r"\s*[:#]?\s*([A-Z0-9][A-Z0-9/.\-]{3,40}[A-Z0-9])", re.I)


@register("id_organisasi")
def detect_org_id(ctx: Ctx) -> None:
    for m in RE_ORG_ID.finditer(ctx.text):
        if any(ch.isdigit() for ch in m.group(1)):
            ctx.emit("identitas_organisasi", *m.span(1), 0.9, "id_organisasi", "label:id-organisasi")


# ── Label klasifikasi & kata kunci ───────────────────────────────────────────
RE_KLAS = re.compile(r"\b(SANGAT RAHASIA|RAHASIA|TERBATAS|STRICTLY CONFIDENTIAL|CONFIDENTIAL|INTERNAL USE ONLY|"
                     r"HANYA UNTUK INTERNAL|RESTRICTED|TOP SECRET)\b")


@register("label_klasifikasi")
def detect_klasifikasi(ctx: Ctx) -> None:
    for m in RE_KLAS.finditer(ctx.text):
        ctx.emit("label_klasifikasi", *m.span(1), 0.9, "label_klasifikasi", "label-klasifikasi")


@register("kata_kunci")
def detect_keywords(ctx: Ctx) -> None:
    for kw in ctx.keywords:
        kw = kw.strip()
        if len(kw) < 2:
            continue
        for m in re.finditer(r"(?<!\w)" + re.escape(kw) + r"(?!\w)", ctx.text, re.I):
            ctx.emit("kata_kunci_kustom", *m.span(0), 0.95, "kata_kunci", "kata-kunci-pengguna")


# ── Nama ─────────────────────────────────────────────────────────────────────
_PREFIX = r"(?:(?:H|Hj|Dr|Drs|Dra|Ir|Prof|dr|drg|K\.?H)\.\s?)"
_WORD = r"(?:[A-Z][a-z'’]+|[A-Z]{2,}|[A-Z]\.)"
_SUFFIX = r"(?:,?\s?(?:S|M|D|A)\.[A-Za-z]{1,6}\.?(?:\s?[A-Z][a-z]{0,4}\.?)?|,\s?(?:Ph\.D|MBA|CFA|FRM|CPA))*"
NAME_CORE = rf"{_PREFIX}*{_WORD}(?:[ \-]{_WORD}){{0,4}}{_SUFFIX}"
RE_NAME_LABEL = re.compile(
    r"\b(?:Nama(?:\s(?:Lengkap|Nasabah|Debitur|Pemohon|Pegawai|Karyawan|Peserta|Pelanggan|Pasien|Ibu Kandung|Ayah|Ibu|"
    r"Pasangan|Suami|Istri|Ahli Waris|Penjamin|Kontak|Investor|Pemegang(?: Rekening)?))?|NAMA(?:\s[A-Z ]{3,20})?)"
    # label "Nama …" wajib diikuti titik dua/tanda hubung, agar header kolom "Nama Investor" tidak terbaca sebagai nama
    r"\s*[:\-–]\s*(" + NAME_CORE + ")"
    r"|\b(?:Atas Nama|atas nama|a\.n\.?)\s*[:\-]?\s*(" + NAME_CORE + ")")
RE_NAME_HONOR = re.compile(r"\b(?:Bapak|Bpk\.?|Ibu|Sdr\.?|Sdri\.?|Saudara|Saudari|Tn\.?|Ny\.?|Nn\.?|Mr\.?|Mrs\.?|Ms\.?)\s+("
                           + NAME_CORE + ")")
RE_CAP_SEQ = re.compile(r"(?<![\w@.])([A-Z][a-z'’]{1,}(?:[ \-][A-Z][a-z'’]{1,}){0,3})(?![\w@])")
_NOT_NAME = {"jalan", "jl", "kota", "kabupaten", "provinsi", "bank", "pt", "cv", "tbk", "rumah", "sakit", "universitas",
             "kecamatan", "kelurahan", "desa", "nomor", "januari", "februari", "maret", "april", "mei", "juni", "juli",
             "agustus", "september", "oktober", "november", "desember", "senin", "selasa", "rabu", "kamis", "jumat",
             "sabtu", "minggu", "dengan", "dan", "yang", "untuk", "dari", "pada", "kepada", "di", "ke", "rekening",
             "catatan", "laporan", "berdasarkan", "debitur", "nasabah", "kunjungan", "hasil"}


@register("nama")
def detect_nama(ctx: Ctx) -> None:
    names = dictionaries.load("nama_depan")
    labelled: list[tuple[int, int]] = []
    for rx, conf, sig in ((RE_NAME_LABEL, 0.95, "label:nama"), (RE_NAME_HONOR, 0.86, "sapaan")):
        for m in rx.finditer(ctx.text):
            g = 1 if m.group(1) else 2
            s, e = m.span(g)
            tokens = [t.strip(".,").lower() for t in re.split(r"[ \-]", m.group(g)) if t.strip(".,")]
            if tokens and tokens[0] in _NOT_NAME:
                continue
            bonus = 0.03 if any(t in names for t in tokens) else 0.0
            ctx.emit("nama_lengkap", s, e, conf + bonus, "nama", sig, "kamus" if bonus else "")
            labelled.append((s, e))
    for m in RE_CAP_SEQ.finditer(ctx.text):
        s, e = m.span(1)
        if any(a <= s < b or a < e <= b for a, b in labelled):
            continue
        tokens = [t.lower() for t in re.split(r"[ \-]", m.group(1))]
        if any(t in _NOT_NAME for t in tokens):
            continue
        hits = sum(t in names for t in tokens)
        if not hits:
            continue
        sentence_start = s == 0 or ctx.text[max(0, s - 2):s].strip() in {".", "!", "?", ""} and s < 3
        if len(tokens) >= 2:
            conf = 0.75 if hits == len(tokens) else 0.62
        else:
            conf = 0.45  # satu kata: selalu ditinjau
        if sentence_start and len(tokens) == 1:
            continue
        ctx.emit("nama_lengkap", s, e, conf, "nama", "kamus-nama", "kapitalisasi")


# ── Alamat ───────────────────────────────────────────────────────────────────
_ADDR_HEAD = r"(?:Jl\.?|Jln\.?|Jalan|Gg\.?|Gang|Komp(?:leks)?\.?|Perum(?:ahan)?\.?|Dusun|Dsn\.?|Blok)"
_ADDR_NAME = r"\s+[A-Z0-9][\w.'’/-]*(?:\s+(?!RT\b|RW\b|No\b|Kel\b|Kec\b|Kab\b|Kota\b)[A-Z0-9][\w.'’/-]*){0,5}"
_ADDR_NO = r"(?:,?\s*(?:No\.?|Nomor|Blok)\s*[A-Z0-9][\w/-]*)?"
_ADDR_RTRW = r"(?:,?\s*RT\.?\s*\d{1,3}\s*/\s*RW\.?\s*\d{1,3})?"
_ADDR_ADMIN = (r"(?:,?\s*(?:Kel(?:urahan)?\.?|Desa|Ds\.|Kec(?:amatan)?\.?|Kab(?:upaten)?\.?|Kota|Prov(?:insi)?\.?)"
               r"\s+[A-Z][\w-]*(?:\s+[A-Z][\w-]*){0,3})*")
_ADDR_TAIL = r"(?:,?\s*(?:" + "|".join(["DKI Jakarta", "Jakarta(?: (?:Pusat|Utara|Barat|Selatan|Timur))?", "[A-Z][a-z]+"]) + r"))?(?:,?\s*\d{5})?"
RE_ADDR = re.compile("(" + _ADDR_HEAD + _ADDR_NAME + _ADDR_NO + _ADDR_RTRW + _ADDR_ADMIN + r"(?:,?\s*\d{5})?)")
RE_ADDR_LABEL = re.compile(r"\b(?:Alamat(?:\s(?:Rumah|Tinggal|Domisili|KTP|Lengkap|Korespondensi))?|Domisili)\s*[:\-]\s*([^\n;]{8,160})")
RE_RTRW = re.compile(r"\b(RT\.?\s*\d{1,3}\s*/\s*RW\.?\s*\d{1,3})\b")


@register("alamat")
def detect_alamat(ctx: Ctx) -> None:
    taken = []
    for m in RE_ADDR_LABEL.finditer(ctx.text):
        ctx.emit("alamat_rumah", *m.span(1), 0.93, "alamat", "label:alamat")
        taken.append(m.span(1))
    for m in RE_ADDR.finditer(ctx.text):
        s, e = m.span(1)
        if any(a <= s < b for a, b in taken):
            continue
        val = m.group(1)
        strong = bool(re.search(r"\b(?:No\.?|Nomor|RT|RW|Kel|Kec|\d{5})", val))
        ctx.emit("alamat_rumah", s, e, 0.9 if strong else 0.6, "alamat", "pola-jalan", "detail" if strong else "")
        taken.append((s, e))
    for m in RE_RTRW.finditer(ctx.text):
        if not any(a <= m.start(1) < b for a, b in taken):
            ctx.emit("alamat_rumah", *m.span(1), 0.8, "alamat", "pola-rt-rw")


# ── Tanggal lahir & data anak ────────────────────────────────────────────────
_DATE = r"(\d{1,2}[-/. ]\d{1,2}[-/. ]\d{4}|\d{4}-\d{1,2}-\d{1,2}|\d{1,2}\s+[A-Za-z]+\.?\s+\d{4})"
RE_TTL = re.compile(
    r"\b(?:Tempat\s*(?:,|/|dan)?\s*(?:Tanggal|Tgl\.?)\s*Lahir|TTL|Tanggal\s+Lahir|Tgl\.?\s*Lahir|Date\s+of\s+Birth|DOB|"
    r"[Ll]ahir(?:\s(?:di|pada|tanggal|tgl\.?))?)\s*[:\-]?\s*((?:[A-Z][A-Za-z]+(?:\s[A-Z][A-Za-z]+)?,\s*)?" + _DATE + ")",
    re.I)


@register("tanggal_lahir", "usia_anak")
def detect_ttl(ctx: Ctx) -> None:
    for m in RE_TTL.finditer(ctx.text):
        born = v.parse_date(m.group(2))
        if not born:
            continue
        s, e = m.span(1)
        if v.age_on(born, ctx.today) < 18 and "identitas_anak" in ctx.active:
            ctx.emit("identitas_anak", s, e, 0.93, "usia_anak", "label:lahir", "usia<18")
        else:
            ctx.emit("tanggal_lahir", s, e, 0.93, "tanggal_lahir", "label:lahir")


# ── Atribut berlabel (agama, jenis kelamin, status, kewarganegaraan, jabatan …) ─
def _labelled(label: str, value: str, flags=re.I) -> re.Pattern:
    return re.compile(r"\b(?:" + label + r")" + LABEL_SEP + r"(" + value + r")", flags)


RE_AGAMA = _labelled(r"agama|religion",
                     r"islam|kristen(?:\sprotestan)?|protestan|katolik|katholik|hindu|buddha|budha|konghucu|khonghucu|"
                     r"kepercayaan(?:\s[\w ]{2,40})?|\w+(?=\s*(?:$|[\n,;]))")
RE_AGAMA_FREE = re.compile(r"\b(?:beragama|penganut(?:\sagama)?)\s+(islam|kristen|protestan|katolik|hindu|buddha|budha|konghucu)\b", re.I)
RE_JK = _labelled(r"jenis\s?kelamin|kelamin|gender|sex|l/p",
                  r"laki[\s-]?laki|pria|perempuan|wanita|male|female|lk|pr|l|p")
RE_KAWIN = _labelled(r"status(?:\s(?:perkawinan|kawin|pernikahan|nikah))?|marital\sstatus",
                     r"belum\s(?:kawin|menikah)|kawin|menikah|cerai\s(?:hidup|mati)|cerai|janda|duda|lajang|single|married|"
                     r"divorced|widowed")
RE_WN = _labelled(r"kewarganegaraan|warga\snegara|nationality|citizenship",
                  r"WNI|WNA|Indonesia|[A-Z][a-z]+(?:\s[A-Z][a-z]+)?")
RE_JABATAN = re.compile(r"\b(?:Jabatan|Posisi|Job\sTitle|Pangkat(?:/Golongan)?)" + LABEL_SEP + r"([^\n;,]{2,60})", re.I)
RE_IJAZAH = re.compile(r"\b(?:No\.?|Nomor)\s*(?:Seri\s*)?Ijazah\s*[:\-]?\s*([A-Z0-9][A-Z0-9/.\-]{4,30})", re.I)
RE_IPK = re.compile(r"\b(?:IPK|GPA|Nilai\sAkhir|Indeks\sPrestasi(?:\sKumulatif)?)\s*[:\-]?\s*(\d[.,]\d{1,2})", re.I)


@register("agama")
def detect_agama(ctx: Ctx) -> None:
    for rx, conf in ((RE_AGAMA, 0.95), (RE_AGAMA_FREE, 0.85)):
        for m in rx.finditer(ctx.text):
            ctx.emit("agama", *m.span(1), conf, "agama", "label:agama")


@register("jenis_kelamin")
def detect_jk(ctx: Ctx) -> None:
    for m in RE_JK.finditer(ctx.text):
        ctx.emit("jenis_kelamin", *m.span(1), 0.95, "jenis_kelamin", "label:jenis-kelamin")


@register("status_perkawinan")
def detect_kawin(ctx: Ctx) -> None:
    for m in RE_KAWIN.finditer(ctx.text):
        ctx.emit("status_perkawinan", *m.span(1), 0.93, "status_perkawinan", "label:status")


@register("kewarganegaraan")
def detect_wn(ctx: Ctx) -> None:
    for m in RE_WN.finditer(ctx.text):
        ctx.emit("kewarganegaraan", *m.span(1), 0.93, "kewarganegaraan", "label:kewarganegaraan")


@register("jabatan")
def detect_jabatan(ctx: Ctx) -> None:
    for m in RE_JABATAN.finditer(ctx.text):
        ctx.emit("jabatan", *m.span(1), 0.85, "jabatan", "label:jabatan")


@register("ijazah")
def detect_ijazah(ctx: Ctx) -> None:
    for m in RE_IJAZAH.finditer(ctx.text):
        ctx.emit("ijazah", *m.span(1), 0.92, "ijazah", "label:ijazah")


@register("nilai_akademik")
def detect_ipk(ctx: Ctx) -> None:
    for m in RE_IPK.finditer(ctx.text):
        ctx.emit("nilai_akademik", *m.span(1), 0.85, "nilai_akademik", "label:ipk")


# ── Lokasi ───────────────────────────────────────────────────────────────────
RE_COORD = re.compile(r"(?<![\d.])(-?\d{1,2}\.\d{4,})\s*,\s*(-?\d{1,3}\.\d{4,})(?![\d.])")


@register("koordinat")
def detect_koordinat(ctx: Ctx) -> None:
    for m in RE_COORD.finditer(ctx.text):
        lat, lon = float(m.group(1)), float(m.group(2))
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            ctx.emit("data_gps", m.start(1), m.end(2), 0.88, "koordinat", "pola-koordinat")


# ── Perangkat & akun ─────────────────────────────────────────────────────────
RE_IMEI_LBL = re.compile(r"\bIMEI\s*(?:\d)?\s*[:\-]?\s*(\d{15})\b", re.I)
RE_15 = re.compile(r"(?<!\d)(?<!\d[.,])(\d{15})(?!\d|[.,]\d)")
RE_DEVICE = re.compile(r"\b(?:device[\s_]?id|advertising[\s_]?id|IDFA|GAID|AAID|android[\s_]?id|UDID)\s*[:=\-]?\s*"
                       r"([0-9A-Fa-f]{8}-?[0-9A-Fa-f]{4}-?[0-9A-Fa-f]{4}-?[0-9A-Fa-f]{4}-?[0-9A-Fa-f]{12}|[0-9A-Fa-f]{16,40})", re.I)
RE_USERNAME = re.compile(r"\b(?:username|user\s?name|nama\spengguna|user\s?id|akun|login)\s*[:=]\s*(@?[A-Za-z0-9._\-]{3,40})", re.I)
RE_HANDLE = re.compile(r"(?<![\w@./])(@[A-Za-z0-9_](?:[A-Za-z0-9_.]{1,28}[A-Za-z0-9_]))(?![\w@])")


@register("imei")
def detect_imei(ctx: Ctx) -> None:
    seen = set()
    for m in RE_IMEI_LBL.finditer(ctx.text):
        ctx.emit("device_id", *m.span(1), 0.97, "imei", "label:imei")
        seen.add(m.span(1))
    for m in RE_15.finditer(ctx.text):
        if m.span(1) not in seen and v.is_imei(m.group(1)):
            ctx.emit("device_id", *m.span(1), 0.5, "imei", "luhn")


@register("device_id")
def detect_device(ctx: Ctx) -> None:
    for m in RE_DEVICE.finditer(ctx.text):
        ctx.emit("device_id", *m.span(1), 0.92, "device_id", "label:device-id")


@register("username")
def detect_username(ctx: Ctx) -> None:
    for m in RE_USERNAME.finditer(ctx.text):
        ctx.emit("username", *m.span(1), 0.9, "username", "label:username")
    for m in RE_HANDLE.finditer(ctx.text):
        ctx.emit("username", *m.span(1), 0.6, "username", "pola-@handle")


# ── Keuangan ─────────────────────────────────────────────────────────────────
_AMOUNT = (r"((?:Rp\.?|IDR|USD|\$)\s?\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?(?:\s?(?:juta|jt|miliar|M|ribu|rb))?|"
           r"(?:Rp\.?|IDR)\s?\d+(?:[.,]\d+)?\s?(?:juta|jt|miliar|milyar|M|ribu|rb)?)")
RE_REK = re.compile(
    r"\b(?:no\.?\s?rek(?:ening)?|nomor\srekening|rekening(?:\sbank)?(?:\s[A-Z]{2,10})?|norek|account(?:\s(?:number|no\.?))?|"
    r"a/c|virtual\saccount|VA)\s*(?:bank\s\w+\s*)?[:#]?\s*(\d[\d \-.]{6,22}\d)", re.I)
RE_SALDO = re.compile(r"\b(?:saldo(?:\s(?:akhir|rata[\s-]rata|tabungan|giro|deposito))?|balance|baki\sdebet|outstanding)\b"
                      r"[^\n\d]{0,30}?" + _AMOUNT, re.I)
RE_NOMINAL_PRIBADI = re.compile(
    r"\b(?:gaji|penghasilan|pendapatan(?:\sbersih)?|income|salary|cicilan|angsuran|utang|hutang|tunggakan|aset|harta|"
    r"plafon|plafond|limit\skredit|take\shome\spay|THP)\b[^\n\d]{0,30}?" + _AMOUNT, re.I)
RE_KOL = re.compile(r"\b(?:kolektibilitas|kol\.?)\s*[:\-]?\s*([1-5](?:\s?\((?:lancar|dpk|dalam perhatian khusus|kurang lancar|"
                    r"diragukan|macet)\))?)", re.I)
RE_SKOR = re.compile(r"\b(?:skor\skredit|credit\sscore|skor\sslik|skor\spefindo|DPD)\s*[:\-]?\s*(\d{1,4})", re.I)


@register("rekening")
def detect_rekening(ctx: Ctx) -> None:
    for m in RE_REK.finditer(ctx.text):
        d = v.digits(m.group(1))
        if 8 <= len(d) <= 18:
            ctx.emit("nomor_rekening", *m.span(1), 0.93, "rekening", "label:rekening")


@register("saldo")
def detect_saldo(ctx: Ctx) -> None:
    for m in RE_SALDO.finditer(ctx.text):
        ctx.emit("saldo_rekening", *m.span(1), 0.86, "saldo", "label:saldo", "nominal")


@register("nominal_pribadi")
def detect_nominal(ctx: Ctx) -> None:
    for m in RE_NOMINAL_PRIBADI.finditer(ctx.text):
        ctx.emit("informasi_finansial_lainnya", *m.span(1), 0.8, "nominal_pribadi", "label:keuangan", "nominal")


@register("informasi_kredit")
def detect_kredit(ctx: Ctx) -> None:
    for m in RE_KOL.finditer(ctx.text):
        ctx.emit("informasi_kredit", *m.span(1), 0.88, "informasi_kredit", "label:kolektibilitas")
    for m in RE_SKOR.finditer(ctx.text):
        ctx.emit("informasi_kredit", *m.span(1), 0.85, "informasi_kredit", "label:skor")


# ── Kesehatan ────────────────────────────────────────────────────────────────
_MED_AMBIGUOUS = {"operasi", "hamil", "cacat", "insulin", "rehabilitasi", "rawat jalan", "kehamilan", "rawat inap"}
_PERSONAL_CTX = re.compile(r"\b(?:menderita|mengidap|didiagnosis|didiagnosa|diagnosa|riwayat|sakit|menjalani|dirawat|"
                           r"pasien|kondisi|terkena|positif|mengalami|penderita|berobat|terapi)\b", re.I)
RE_RM = re.compile(r"\b(?:No\.?\s?RM|Nomor\sRekam\sMedis|No\.?\sRekam\sMedis|MRN)\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-./]{3,20})", re.I)
RE_ICD = re.compile(r"\b(?:ICD(?:-?10)?|diagnosa|diagnosis|dx)\s*[:\-]?\s*([A-TV-Z]\d{2}(?:\.\d{1,2})?)\b", re.I)
RE_LAB = re.compile(
    r"\b((?:HbA1c|gula\sdarah(?:\s(?:puasa|sewaktu|2\sjam\spp))?|GDS|GDP|kolesterol(?:\stotal)?|LDL|HDL|trigliserida|"
    r"hemoglobin|asam\surat|kreatinin|ureum|SGOT|SGPT|tekanan\sdarah|leukosit|trombosit|HIV|HBsAg)\s*[:=]?\s*"
    r"(?:\d+(?:[.,]\d+)?(?:\s?/\s?\d+)?\s*(?:%|mg/dl|mg/dL|g/dl|g/dL|mmHg|mmol/L|/µL|/uL)?|reaktif|non[\s-]?reaktif|positif|negatif))",
    re.I)


def _phrase_regex(words: Iterable[str]) -> re.Pattern:
    alts = sorted({re.escape(w) for w in words}, key=len, reverse=True)
    return re.compile(r"(?<![\w-])(" + "|".join(alts) + r")(?![\w-])", re.I)


_RX_CACHE: dict[str, re.Pattern] = {}


def _dict_rx(name: str) -> re.Pattern:
    if name not in _RX_CACHE:
        _RX_CACHE[name] = _phrase_regex(dictionaries.load(name))
    return _RX_CACHE[name]


@register("istilah_medis")
def detect_medis(ctx: Ctx) -> None:
    for m in _dict_rx("istilah_medis").finditer(ctx.text):
        term = m.group(1).lower()
        near = _PERSONAL_CTX.search(ctx.text[max(0, m.start() - 50):m.end() + 30])
        base = 0.45 if term in _MED_AMBIGUOUS else 0.62
        ctx.emit("riwayat_penyakit", *m.span(1), base + (0.2 if near else 0.0), "istilah_medis", "kamus-medis",
                 "konteks-pribadi" if near else "")


@register("rekam_medis")
def detect_rm(ctx: Ctx) -> None:
    for m in RE_RM.finditer(ctx.text):
        if any(ch.isdigit() for ch in m.group(1)):
            ctx.emit("rekam_medis", *m.span(1), 0.92, "rekam_medis", "label:rekam-medis")
    for m in RE_ICD.finditer(ctx.text):
        ctx.emit("rekam_medis", *m.span(1), 0.82, "rekam_medis", "kode-icd")


@register("hasil_lab")
def detect_lab(ctx: Ctx) -> None:
    for m in RE_LAB.finditer(ctx.text):
        if re.search(r"\d|reaktif|positif|negatif", m.group(1), re.I):
            ctx.emit("hasil_laboratorium", *m.span(1), 0.85, "hasil_lab", "pola-hasil-lab")


# ── Biometrik, genetika, hukum ───────────────────────────────────────────────
RE_BIO = re.compile(r"\b(?:fingerprint|sidik\sjari|finger\stemplate|face\s(?:template|embedding)|template)\s*[:=]\s*([A-Za-z0-9+/=]{40,})", re.I)
RE_DNA = re.compile(r"(?<![A-Za-z])([ACGT]{24,})(?![A-Za-z])")
RE_PERKARA = re.compile(r"\b(\d{1,5}/Pid\.[A-Za-z.\-]+/\d{4}/(?:PN|PT)\.?\s?[A-Za-z.]+)", re.I)


@register("template_biometrik")
def detect_bio(ctx: Ctx) -> None:
    for m in RE_BIO.finditer(ctx.text):
        ctx.emit("sidik_jari", *m.span(1), 0.85, "template_biometrik", "label:biometrik")


@register("sekuens_dna")
def detect_dna(ctx: Ctx) -> None:
    for m in RE_DNA.finditer(ctx.text):
        ctx.emit("dna", *m.span(1), 0.8, "sekuens_dna", "pola-sekuens")


@register("istilah_hukum")
def detect_hukum(ctx: Ctx) -> None:
    for m in _dict_rx("istilah_hukum").finditer(ctx.text):
        ctx.emit("catatan_kejahatan", *m.span(1), 0.7, "istilah_hukum", "kamus-hukum")


@register("nomor_perkara")
def detect_perkara(ctx: Ctx) -> None:
    for m in RE_PERKARA.finditer(ctx.text):
        ctx.emit("riwayat_pemidanaan", *m.span(1), 0.93, "nomor_perkara", "pola-nomor-perkara")


# Detektor yang mustahil cocok pada teks tanpa angka — dilewati untuk mempercepat data tabular besar.
NEEDS_DIGIT = {detect_16, detect_npwp, detect_paspor, detect_telepon, detect_ip, detect_koordinat, detect_imei,
               detect_rekening, detect_saldo, detect_nominal, detect_kredit, detect_rm, detect_lab, detect_ttl,
               detect_ijazah, detect_ipk, detect_perkara, detect_org_id}
