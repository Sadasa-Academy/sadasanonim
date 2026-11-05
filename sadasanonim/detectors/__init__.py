"""Pipeline deteksi: menjalankan detektor sesuai kategori aktif, lalu merapikan hasilnya."""

from __future__ import annotations

from datetime import date
from typing import Iterable

from ..models import Finding
from ..settings import Settings
from .header import HeaderMatcher, is_empty_value
from .rules import NEEDS_DIGIT, REGISTRY, Ctx

# Temuan di bawah batas ini dibuang sama sekali (terlalu lemah untuk ditinjau).
FLOOR = 0.40


class DetectionPipeline:
    def __init__(self, settings: Settings, today: date | None = None):
        self.settings = settings
        self.today = today or date.today()
        self.active = set(settings.active_categories())
        fns = []
        for cid in self.active:
            for name in settings.categories()[cid].detektor:
                fn = REGISTRY.get(name)
                if fn is None:
                    raise ValueError(f"Detektor '{name}' (kategori {cid}) tidak terdaftar")
                if fn not in fns:
                    fns.append(fn)
        # identitas_anak dideteksi lewat detektor tanggal lahir
        self.fns = fns
        self.headers = HeaderMatcher(settings.active_categories())
        self.whitelist = [w.strip().lower() for w in settings.whitelist if w.strip()]

    # ── API utama ───────────────────────────────────────────────────────────
    def detect(self, text: str, headers: Iterable[str] = ()) -> list[Finding]:
        if not text or not text.strip():
            return []
        ctx = Ctx(text=text, active=self.active, keywords=tuple(self.settings.keywords), today=self.today)
        has_digit = any(ch.isdigit() for ch in text)
        for fn in self.fns:
            if has_digit or fn not in NEEDS_DIGIT:
                fn(ctx)
        found = ctx.out
        for h in headers:
            hit = self.header_hit(text, h)
            if hit:
                found.append(hit)
        found = [f for f in found if f.confidence >= FLOOR and not self._whitelisted(text, f)]
        return resolve_overlaps(found)

    def header_hit(self, text: str, header: str) -> Finding | None:
        if not header or is_empty_value(text):
            return None
        m = self.headers.match(header)
        if not m:
            return None
        cid, conf = m
        s, e = 0, len(text)
        while s < e and text[s].isspace():
            s += 1
        while e > s and text[e - 1].isspace():
            e -= 1
        # Ekspor CSV gaya Excel: ="0812..." menjaga nol di depan — pertahankan pembungkusnya
        if text[s:s + 2] == '="' and text[e - 1:e] == '"' and e - s > 3:
            s, e = s + 2, e - 1
        return Finding(s, e, text[s:e], cid, conf, "header", ("header-kolom",))

    def auto_accept(self, f: Finding) -> bool:
        """Apakah temuan diproses tanpa keputusan manual."""
        if f.decision is not None:
            return f.decision
        return f.confidence >= self.settings.threshold and self.settings.technique_for(f.category_id) != "biarkan"

    def _whitelisted(self, text: str, f: Finding) -> bool:
        if not self.whitelist:
            return False
        val = f.text.lower()
        for w in self.whitelist:
            if w in val or val in w:
                return True
            # temuan berada di dalam kemunculan frasa whitelist pada teks asli
            idx = text.lower().find(w)
            while idx != -1:
                if idx <= f.start and f.end <= idx + len(w):
                    return True
                idx = text.lower().find(w, idx + 1)
        return False


def resolve_overlaps(findings: list[Finding]) -> list[Finding]:
    """Pilih temuan terbaik bila rentang tumpang tindih.

    Skor = confidence, dengan bonus kecil untuk rentang lebih panjang; temuan header kolom (yang
    menutupi seluruh sel) menang atas temuan pola di dalam sel yang sama hanya bila confidence-nya lebih tinggi.
    """
    ordered = sorted(findings, key=lambda f: (f.confidence + 0.002 * min(f.end - f.start, 60)), reverse=True)
    chosen: list[Finding] = []
    for f in ordered:
        if all(not f.overlaps(c) for c in chosen):
            chosen.append(f)
    return sorted(chosen, key=lambda f: f.start)
