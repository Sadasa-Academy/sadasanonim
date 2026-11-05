"""Orkestrasi satu sesi: pindai → (tinjau) → anonimkan → verifikasi → vault → laporan.

Dipakai oleh CLI dan GUI. Antara `scan()` dan `apply()` GUI boleh mengubah `Finding.decision`
(terima/tolak) atau menambah temuan manual lewat `add_manual()`.
"""

from __future__ import annotations

import hashlib
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from . import __version__
from .adapters import LEGACY as LEGACY_EXT
from .adapters import AdapterOptions, Document, adapter_for, apply_replacements, convert_legacy
from .detectors import DetectionPipeline
from .models import Finding, Replacement
from .settings import Settings
from .transform import TOKEN_RE, Transformer
from .vault import Vault

Progress = Callable[[str, float], None]


@dataclass
class FileResult:
    source: Path
    output: Optional[Path] = None
    doc: Optional[Document] = None
    error: Optional[str] = None
    applied: dict[str, int] = field(default_factory=dict)       # kategori → jumlah diproses
    rejected: int = 0                                           # ditolak manual / di bawah ambang
    residual: list[dict] = field(default_factory=list)          # sisa temuan setelah verifikasi (tanpa nilai)
    sha_in: str = ""
    sha_out: str = ""
    converted_from: Optional[str] = None

    @property
    def findings(self) -> list[Finding]:
        if not self.doc:
            return []
        return [f for s in self.doc.segments for f in s.findings]


class Session:
    def __init__(self, settings: Settings, progress: Progress | None = None):
        self.settings = settings
        self.pipeline = DetectionPipeline(settings)
        self.transformer = Transformer(settings)
        self.results: list[FileResult] = []
        self.progress = progress or (lambda msg, frac: None)
        self.started = datetime.now(timezone.utc)
        self._tmp = Path(tempfile.mkdtemp(prefix="sadasanonim-"))
        self.vault_path: Optional[Path] = None

    @property
    def options(self) -> AdapterOptions:
        s = self.settings
        return AdapterOptions(scrub_metadata=s.scrub_metadata, remove_images=s.remove_images,
                              accept_tracked_changes=s.accept_tracked_changes)

    # ── 1. pindai ───────────────────────────────────────────────────────────
    def scan(self, paths: list[Path]) -> list[FileResult]:
        files = expand_paths(paths)
        for i, p in enumerate(files):
            self.progress(f"Memindai {p.name}", i / max(len(files), 1))
            res = FileResult(source=p, sha_in=sha256(p))
            try:
                src = p
                if p.suffix.lower() in LEGACY_EXT:
                    src = convert_legacy(p, self._tmp)
                    res.converted_from = p.suffix.lower()
                doc = adapter_for(src, self.options).open(src)
                total = len(doc.segments)
                for k, seg in enumerate(doc.segments):
                    if k and k % 20000 == 0:
                        self.progress(f"Memindai {p.name} ({k:,}/{total:,} sel)".replace(",", "."),
                                      (i + k / total) / max(len(files), 1))
                    seg.findings = self.pipeline.detect(seg.text, seg.headers)
                    for f in seg.findings:
                        f.segment_id = seg.id
                        f.id = f"{len(self.results)}:{seg.id}:{f.start}"
                res.doc = doc
            except Exception as exc:  # noqa: BLE001 — satu berkas gagal tidak menghentikan sesi
                res.error = _safe_error(exc)
            self.results.append(res)
        self.progress("Pemindaian selesai", 1.0)
        return self.results

    def add_manual(self, res: FileResult, segment_id: str, start: int, end: int, category_id: str) -> Finding:
        seg = next(s for s in res.doc.segments if s.id == segment_id)
        f = Finding(start, end, seg.text[start:end], category_id, 1.0, "manual", ("ditandai-pengguna",),
                    id=f"{self.results.index(res)}:{segment_id}:{start}:m", segment_id=segment_id, decision=True)
        seg.findings = [x for x in seg.findings if not x.overlaps(f)] + [f]
        seg.findings.sort(key=lambda x: x.start)
        return f

    # ── 2. anonimkan ────────────────────────────────────────────────────────
    def apply(self, out_dir: Path, vault_path: Path | None = None, vault_password: str | None = None,
              verify: bool = True) -> list[FileResult]:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        todo = [r for r in self.results if r.doc and not r.error]
        for i, res in enumerate(todo):
            self.progress(f"Menganonimkan {res.source.name}", i / max(len(todo), 1))
            try:
                self._apply_one(res, out_dir)
                if verify:
                    self.progress(f"Memverifikasi {res.source.name}", (i + 0.5) / max(len(todo), 1))
                    res.residual = self._verify(res)
            except Exception as exc:  # noqa: BLE001
                res.error = _safe_error(exc)
                if res.output and res.output.exists():
                    res.output.unlink()
                res.output = None
        if vault_path and self.transformer.vault_entries:
            if not vault_password:
                raise ValueError("Password vault diperlukan.")
            v = Vault(entries=dict(self.transformer.vault_entries),
                      files={r.output.name: r.sha_out for r in self.results if r.output},
                      hmac_key=self.transformer.hmac_key)
            v.save(Path(vault_path), vault_password)
            self.vault_path = Path(vault_path)
        self.progress("Selesai", 1.0)
        shutil.rmtree(self._tmp, ignore_errors=True)
        return self.results

    def _apply_one(self, res: FileResult, out_dir: Path) -> None:
        doc = res.doc
        adapter = adapter_for(doc.path, self.options)
        total = len(doc.segments)
        for k, seg in enumerate(doc.segments):
            if k and k % 20000 == 0:
                self.progress(f"Menganonimkan {res.source.name} ({k:,}/{total:,} sel)".replace(",", "."), k / total)
            if not seg.findings:
                continue
            text = seg.text
            repls = []
            for f in seg.findings:
                if not self.pipeline.auto_accept(f):
                    res.rejected += 1
                    continue
                value = self.transformer.replacement_for(f, text)
                if value is None or value == f.text:
                    continue
                repls.append(Replacement(f.start, f.end, value))
                res.applied[f.category_id] = res.applied.get(f.category_id, 0) + 1
            apply_replacements(seg.runs, repls)
        ext = doc.path.suffix if not res.converted_from else doc.path.suffix
        out = unique_path(out_dir / f"{res.source.stem}{self.settings.suffix}{ext}")
        adapter.save(doc, out)
        res.output = out
        res.sha_out = sha256(out)

    # ── 3. verifikasi ───────────────────────────────────────────────────────
    def _verify(self, res: FileResult) -> list[dict]:
        """Pindai ulang hasil. Temuan yang tersisa — selain yang sengaja ditolak/dibiarkan — dilaporkan."""
        kept = {(f.category_id, f.text) for f in res.findings if not self.pipeline.auto_accept(f)}
        # token "[NAMA_001]" sudah dikenali TOKEN_RE; yang perlu dicek manual hanya nilai sintetis/HMAC
        produced = {v for v in self.transformer._used if not TOKEN_RE.fullmatch(v)}
        check = adapter_for(res.output, AdapterOptions.passthrough()).open(res.output)
        out = []
        for seg in check.segments:
            text = seg.text
            for f in self.pipeline.detect(text, seg.headers):
                if f.confidence < self.settings.threshold or self.settings.technique_for(f.category_id) == "biarkan":
                    continue
                if (f.category_id, f.text) in kept or "*" in f.text or TOKEN_RE.search(f.text):
                    continue
                if _inside_generated(text, f, produced):
                    continue
                out.append({"kategori": f.category_id, "lokasi": seg.location, "confidence": f.confidence})
        return out

    # ── ringkasan ───────────────────────────────────────────────────────────
    def summary(self) -> dict:
        cats = self.settings.categories()
        per_cat: dict[str, int] = {}
        for r in self.results:
            for cid, n in r.applied.items():
                per_cat[cid] = per_cat.get(cid, 0) + n
        spesifik = sum(n for cid, n in per_cat.items() if cats[cid].spesifik)
        return {
            "aplikasi": f"sadasanonim {__version__}",
            "mulai": self.started.isoformat(timespec="seconds"),
            "selesai": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "profil": list(self.settings.profiles),
            "ambang": self.settings.threshold,
            "berkas": len(self.results),
            "berhasil": sum(1 for r in self.results if r.output),
            "gagal": sum(1 for r in self.results if r.error),
            "temuan_diproses": sum(per_cat.values()),
            "data_spesifik": spesifik,
            "data_umum": sum(per_cat.values()) - spesifik,
            "per_kategori": dict(sorted(per_cat.items(), key=lambda x: -x[1])),
            "sisa_setelah_verifikasi": sum(len(r.residual) for r in self.results),
            "vault": bool(self.vault_path),
            "status_hukum": ("pseudonim — hasil tetap Data Pribadi selama vault ada" if self.vault_path
                             else "anonimisasi satu arah (tanpa vault)"),
            "spesifik_dibuka_kuncinya": self.settings.unlocked_specific(),
        }


# ── pemulihan ────────────────────────────────────────────────────────────────
@dataclass
class RestoreResult:
    output: Path
    restored: dict[str, int]
    hash_match: Optional[bool]


def restore(path: Path, vault: Vault, out_dir: Path, categories: set[str] | None = None,
            suffix: str = "_pulih") -> RestoreResult:
    """Ganti pengganti (token/nilai sintetis) dengan nilai asli dari vault ke berkas baru."""
    path = Path(path)
    expected = vault.files.get(path.name)
    hash_match = None if expected is None else (sha256(path) == expected)
    entries = [e for e in vault.entries.values() if categories is None or e.category_id in categories]
    entries.sort(key=lambda e: len(e.replacement), reverse=True)
    adapter = adapter_for(path, AdapterOptions.passthrough())
    doc = adapter.open(path)
    counts: dict[str, int] = {}
    for seg in doc.segments:
        text = seg.text
        if not text:
            continue
        taken: list[tuple[int, int]] = []
        repls = []
        for e in entries:
            start = text.find(e.replacement)
            while start != -1:
                end = start + len(e.replacement)
                if all(end <= a or start >= b for a, b in taken):
                    taken.append((start, end))
                    repls.append(Replacement(start, end, e.original))
                    counts[e.category_id] = counts.get(e.category_id, 0) + 1
                start = text.find(e.replacement, end)
        apply_replacements(seg.runs, repls)
    stem = path.stem
    for suf in ("_anon",):
        if stem.endswith(suf):
            stem = stem[: -len(suf)]
    out = unique_path(Path(out_dir) / f"{stem}{suffix}{path.suffix}")
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    adapter.save(doc, out)
    return RestoreResult(out, counts, hash_match)


# ── utilitas ─────────────────────────────────────────────────────────────────
def expand_paths(paths: list[Path]) -> list[Path]:
    from .adapters import supported_extensions
    exts = set(supported_extensions())
    out: list[Path] = []
    for p in map(Path, paths):
        if p.is_dir():
            out += sorted(x for x in p.rglob("*") if x.is_file() and x.suffix.lower() in exts and not x.name.startswith(("~$", ".")))
        elif p.is_file():
            out.append(p)
    return out


def unique_path(p: Path) -> Path:
    if not p.exists():
        return p
    i = 2
    while True:
        cand = p.with_name(f"{p.stem}_{i}{p.suffix}")
        if not cand.exists():
            return cand
        i += 1


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _inside_generated(text: str, f: Finding, produced: set[str]) -> bool:
    if f.text.startswith(("kelahiran ", "Rp ", "< Rp", "> Rp")) or f.text in produced:
        return True
    for v in produced:
        if len(v) < 3:
            continue
        i = text.find(v)
        while i != -1:
            if i < f.end and f.start < i + len(v):
                return True
            i = text.find(v, i + 1)
    # token redaksi/pseudonim bawaan yang tumpang tindih dengan temuan
    for m in TOKEN_RE.finditer(text):
        if m.start() < f.end and f.start < m.end():
            return True
    # nilai hasil generalisasi
    return f.text.startswith(("kelahiran ", "Rp ", "< Rp", "> Rp"))


def _safe_error(exc: Exception) -> str:
    """Pesan galat tanpa isi dokumen (pesan parser bisa mengutip teks)."""
    name = exc.__class__.__name__
    msg = str(exc)
    if isinstance(exc, (ValueError, OSError)) and len(msg) < 200 and "\n" not in msg:
        return msg
    return f"Berkas tidak dapat diproses ({name})."
