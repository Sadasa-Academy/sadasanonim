"""Rencana anonimisasi per field, inventaris field, dan templat untuk berkas berulang.

Rencana (`rencana.yaml`) menjawab pertanyaan "kolom mana yang dianonimkan, sebagai apa, dengan
teknik apa". Prioritas keputusan, dari yang paling kuat:

    1. keputusan pengguna per temuan (GUI)
    2. aturan field di rencana / field manual (nama kolom persis, nama header, atau regex)
    3. aturan teks bebas per kategori di rencana
    4. deteksi otomatis + ambang confidence
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import yaml

from .models import TEKNIK, mask_preview
from .settings import Settings


class PlanError(ValueError):
    pass


@dataclass
class FieldRule:
    action: str = "anonimkan"            # "anonimkan" | "biarkan"
    category: Optional[str] = None       # None = pakai kategori hasil deteksi
    technique: Optional[str] = None      # None = teknik default kategori
    reversible: Optional[bool] = None

    @classmethod
    def parse(cls, raw) -> "FieldRule":
        if isinstance(raw, str):
            if raw.strip().lower() in ("biarkan", "abaikan", "skip"):
                return cls(action="biarkan")
            return cls(category=raw.strip())
        if not isinstance(raw, dict):
            raise PlanError(f"Aturan field tidak dikenal: {raw!r}")
        if str(raw.get("aksi", "")).lower() in ("biarkan", "abaikan"):
            return cls(action="biarkan")
        return cls(category=raw.get("kategori"), technique=raw.get("teknik"),
                   reversible=raw.get("dapat_dipulihkan"))

    def to_yaml(self):
        if self.action == "biarkan":
            return "biarkan"
        out = {}
        if self.category:
            out["kategori"] = self.category
        if self.technique:
            out["teknik"] = self.technique
        if self.reversible is not None:
            out["dapat_dipulihkan"] = self.reversible
        return out or {"aksi": "anonimkan"}

    def validate(self, settings: Settings, key: str) -> None:
        cats = settings.categories()
        if self.category and self.category not in cats:
            raise PlanError(f"Kolom '{key}': kategori '{self.category}' tidak ada di profil yang aktif.")
        if self.technique and self.technique not in TEKNIK:
            raise PlanError(f"Kolom '{key}': teknik '{self.technique}' tidak dikenal.")


@dataclass
class ValuePattern:
    regex: str
    category: str
    technique: Optional[str] = None
    _rx: Optional[re.Pattern] = field(default=None, repr=False, compare=False)

    @property
    def rx(self) -> re.Pattern:
        if self._rx is None:
            try:
                self._rx = re.compile(self.regex)
            except re.error as exc:
                raise PlanError(f"Regex pola nilai tidak valid: {self.regex} ({exc})") from exc
        return self._rx


@dataclass
class Plan:
    name: str = ""
    fields: dict[str, FieldRule] = field(default_factory=dict)
    free_text: dict[str, str] = field(default_factory=dict)      # kategori → teknik | "biarkan"
    patterns: list[ValuePattern] = field(default_factory=list)
    signature: Optional[str] = None
    source_file: Optional[str] = None

    # ── pencocokan ──────────────────────────────────────────────────────────
    def rule_for(self, field_name: Optional[str], header: Optional[str] = None) -> Optional[FieldRule]:
        if not self.fields or not field_name:
            return None
        if field_name in self.fields:
            return self.fields[field_name]
        low = {k.casefold(): v for k, v in self.fields.items() if not k.startswith("re:")}
        for cand in (field_name, header, field_name.split(" › ")[-1]):
            if cand and cand.casefold() in low:
                return low[cand.casefold()]
        for k, v in self.fields.items():
            if k.startswith("re:"):
                try:
                    rx = re.compile(k[3:], re.I)
                except re.error:
                    continue
                if rx.search(field_name) or (header and rx.search(header)):
                    return v
        return None

    def is_empty(self) -> bool:
        return not (self.fields or self.free_text or self.patterns)

    def needs_text_pass(self) -> bool:
        """True bila evaluasi ulang perlu membaca semua sel (aturan berkategori atau pola nilai)."""
        return bool(self.patterns) or any(r.action == "anonimkan" and r.category for r in self.fields.values())

    def validate(self, settings: Settings) -> None:
        for k, r in self.fields.items():
            r.validate(settings, k)
            if k.startswith("re:"):
                try:
                    re.compile(k[3:])
                except re.error as exc:
                    raise PlanError(f"Regex nama kolom tidak valid: {k} ({exc})") from exc
        cats = settings.categories()
        for cid, t in self.free_text.items():
            if cid not in cats:
                raise PlanError(f"Teks bebas: kategori '{cid}' tidak ada di profil yang aktif.")
            if t not in TEKNIK:
                raise PlanError(f"Teks bebas: teknik '{t}' tidak dikenal.")
        for p in self.patterns:
            p.rx  # noqa: B018 — kompilasi untuk validasi
            if p.category not in cats:
                raise PlanError(f"Pola nilai: kategori '{p.category}' tidak ada di profil yang aktif.")

    def copy(self) -> "Plan":
        return Plan(self.name, {k: FieldRule(**v.__dict__) for k, v in self.fields.items()}, dict(self.free_text),
                    [ValuePattern(p.regex, p.category, p.technique) for p in self.patterns], self.signature,
                    self.source_file)

    # ── YAML ────────────────────────────────────────────────────────────────
    def to_dict(self) -> dict:
        d: dict = {}
        if self.name:
            d["nama"] = self.name
        if self.source_file:
            d["berkas"] = self.source_file
        if self.signature:
            d["sidik_header"] = self.signature
        d["field"] = {k: v.to_yaml() for k, v in self.fields.items()}
        if self.free_text:
            d["teks_bebas"] = dict(self.free_text)
        if self.patterns:
            d["pola_nilai"] = [{"regex": p.regex, "kategori": p.category, **({"teknik": p.technique} if p.technique else {})}
                               for p in self.patterns]
        d["dibuat"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Plan":
        d = d or {}
        return cls(
            name=str(d.get("nama") or ""),
            fields={str(k): FieldRule.parse(v) for k, v in (d.get("field") or {}).items()},
            free_text={str(k): str(v) for k, v in (d.get("teks_bebas") or {}).items()},
            patterns=[ValuePattern(str(p["regex"]), str(p["kategori"]), p.get("teknik")) for p in (d.get("pola_nilai") or [])],
            signature=d.get("sidik_header"),
            source_file=d.get("berkas"),
        )

    def save(self, path: Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        header = ("# Rencana anonimisasi sadasanonim\n"
                  "# field: <nama kolom> → biarkan | {kategori: <id>, teknik: <teknik>}\n"
                  "#        awali dengan 're:' untuk pola regex nama kolom\n"
                  "# teks_bebas: <kategori> → teknik | biarkan (untuk teks di luar kolom)\n"
                  "# pola_nilai: [{regex: ..., kategori: ...}] untuk nilai yang tidak dikenali otomatis\n")
        Path(path).write_text(header + yaml.safe_dump(self.to_dict(), allow_unicode=True, sort_keys=False), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "Plan":
        with Path(path).open(encoding="utf-8") as fh:
            return cls.from_dict(yaml.safe_load(fh))


def parse_cli_field(spec: str) -> tuple[str, FieldRule]:
    """'Nomor SID=pengenal_investor' atau 'Kode Broker=pengenal_lain:masking'."""
    name, sep, rest = spec.rpartition("=")
    if not sep or not name.strip():
        raise PlanError(f"Format --kolom harus 'Nama Kolom=kategori[:teknik]', bukan: {spec}")
    cat, _, tech = rest.partition(":")
    return name.strip(), FieldRule(category=cat.strip() or None, technique=tech.strip() or None)


# ── sidik header & templat ───────────────────────────────────────────────────
def header_signature(field_names: list[str]) -> Optional[str]:
    names = [re.sub(r"\s+", " ", n.strip().casefold()) for n in field_names if n and n.strip()]
    if len(names) < 2:
        return None
    return hashlib.sha256("\x1f".join(names).encode()).hexdigest()[:16]


def templates_dir() -> Path:
    from .report import app_home
    d = app_home() / "templat"
    d.mkdir(parents=True, exist_ok=True)
    return d


def list_templates() -> list[tuple[Path, Plan]]:
    out = []
    for p in sorted(templates_dir().glob("*.yaml")):
        try:
            out.append((p, Plan.load(p)))
        except Exception:  # noqa: BLE001 — templat rusak dilewati
            continue
    return out


def find_template(signature: Optional[str]) -> Optional[Plan]:
    if not signature:
        return None
    for _p, plan in list_templates():
        if plan.signature == signature:
            return plan
    return None


def save_template(plan: Plan, name: str) -> Path:
    if not plan.signature:
        raise PlanError("Templat hanya berlaku untuk berkas tabel yang punya header kolom jelas.")
    plan = plan.copy()
    plan.name = name
    slug = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-") or "templat"
    path = templates_dir() / f"{slug}.yaml"
    plan.save(path)
    return path


# ── inventaris field ─────────────────────────────────────────────────────────
_CODE_RE = re.compile(r"^(?=.*\d)[A-Za-z0-9][A-Za-z0-9\-/._]{5,}$")
MAX_HASHES = 2_000_000


@dataclass
class FieldStats:
    """Statistik satu kolom/field. Tidak menyimpan nilai asli — hanya hash, jumlah, dan contoh tersamar."""

    name: str
    header: Optional[str] = None
    cells: int = 0
    _hashes: set = field(default_factory=set, repr=False)
    code_like: int = 0
    samples: list[str] = field(default_factory=list)
    detected: Counter = field(default_factory=Counter)      # kategori → jumlah sel (deteksi otomatis)
    detectors: Counter = field(default_factory=Counter)     # sumber deteksi
    processed: Counter = field(default_factory=Counter)     # kategori → jumlah temuan yang diproses
    kept: int = 0                                           # temuan dibiarkan / di bawah ambang

    def add_value(self, text: str) -> None:
        self.cells += 1
        if len(self._hashes) < MAX_HASHES:
            self._hashes.add(hash(text))
        if _CODE_RE.match(text.strip()):
            self.code_like += 1
        if len(self.samples) < 3 and text.strip():
            self.samples.append(mask_preview(text.strip()))

    @property
    def unique_ratio(self) -> float:
        return len(self._hashes) / self.cells if self.cells else 0.0

    @property
    def top_category(self) -> Optional[str]:
        return self.detected.most_common(1)[0][0] if self.detected else None

    @property
    def top_source(self) -> Optional[str]:
        return self.detectors.most_common(1)[0][0] if self.detectors else None

    @property
    def potential_identifier(self) -> bool:
        """Kolom yang tampak seperti pengenal unik tetapi tidak dianonimkan."""
        return (not self.processed and self.cells >= 5 and self.unique_ratio >= 0.9
                and self.code_like / max(self.cells, 1) >= 0.8)

    def reset_effective(self) -> None:
        self.processed = Counter()
        self.kept = 0
