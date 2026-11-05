"""Orkestrasi satu sesi: pindai → (tinjau & pilih field) → anonimkan → verifikasi → vault → laporan.

Dipakai oleh CLI dan GUI.

Alur data per berkas:
    scan()      : deteksi otomatis → `auto` (per segmen) + inventaris field
    evaluate()  : `auto` + rencana (field/teks bebas/pola nilai) + temuan manual + keputusan pengguna
                  → `effective` (temuan yang akan/ tidak akan diproses)
    apply()     : tulis pengganti untuk temuan efektif yang diterima, simpan, verifikasi
GUI cukup mengubah rencana (`FileResult.plan`) atau `Session.overrides`, lalu memanggil `evaluate()`.
"""

from __future__ import annotations

import errno
import hashlib
import shutil
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterator, Optional

from . import __version__, access
from .adapters import LEGACY as LEGACY_EXT
from .adapters import AdapterOptions, Document, adapter_for, apply_replacements, convert_legacy
from .detectors import DetectionPipeline
from .models import Finding, Replacement, Segment
from .plan import FieldRule, FieldStats, Plan, find_template, header_signature
from .settings import Settings
from .transform import TOKEN_RE, Transformer
from .vault import Vault

Progress = Callable[[str, float], None]
STEP = 20000
TMP_PREFIX = "sadasanonim-"


class Cancelled(Exception):
    """Dilempar saat pengguna menekan Batal."""


@dataclass
class FileResult:
    source: Path
    output: Optional[Path] = None
    doc: Optional[Document] = None
    error: Optional[str] = None
    plan: Plan = field(default_factory=Plan)
    template_applied: Optional[str] = None                      # nama templat yang diterapkan otomatis
    auto: dict[str, list[Finding]] = field(default_factory=dict)        # deteksi otomatis per segmen
    manual: dict[str, list[Finding]] = field(default_factory=dict)      # temuan yang ditandai pengguna
    effective: dict[str, list[Finding]] = field(default_factory=dict)   # hasil evaluasi rencana
    fields: dict[str, FieldStats] = field(default_factory=dict)         # inventaris field (urut kemunculan)
    free_detected: Counter = field(default_factory=Counter)             # teks bebas: kategori → jumlah
    free_processed: Counter = field(default_factory=Counter)
    segments_total: int = 0
    applied: dict[str, int] = field(default_factory=dict)
    rejected: int = 0
    residual: list[dict] = field(default_factory=list)
    sha_in: str = ""
    sha_out: str = ""
    converted_from: Optional[str] = None
    unchanged: set = field(default_factory=set)

    @property
    def findings(self) -> list[Finding]:
        return [f for fs in self.effective.values() for f in fs]

    @property
    def is_tabular(self) -> bool:
        return bool(self.fields) and sum(s.cells for s in self.fields.values()) >= max(1, self.segments_total) * 0.5

    @property
    def signature(self) -> Optional[str]:
        return header_signature([s.header or n for n, s in self.fields.items()])


class Session:
    def __init__(self, settings: Settings, progress: Progress | None = None, plan: Plan | None = None,
                 use_templates: bool = True):
        self.settings = settings
        self.pipeline = DetectionPipeline(settings)
        self.transformer = Transformer(settings)
        self.results: list[FileResult] = []
        self.progress = progress or (lambda msg, frac: None)
        self.started = datetime.now(timezone.utc)
        self._tmp_dir: Optional[Path] = None
        self.vault_path: Optional[Path] = None
        self.base_plan = plan
        if plan:
            plan.validate(settings)
        self.use_templates = use_templates
        self.overrides: dict[str, bool] = {}        # id temuan → keputusan pengguna
        self.cancelled = False
        self.applied = False

    @property
    def options(self) -> AdapterOptions:
        s = self.settings
        return AdapterOptions(scrub_metadata=s.scrub_metadata, remove_images=s.remove_images,
                              accept_tracked_changes=s.accept_tracked_changes)

    def cancel(self) -> None:
        self.cancelled = True

    def _check(self) -> None:
        if self.cancelled:
            raise Cancelled()

    # ── 1. pindai ───────────────────────────────────────────────────────────
    @property
    def _tmp(self) -> Path:
        """Folder kerja sementara; dibuat hanya bila perlu (konversi .doc/.xls) dan dihapus oleh `close()`."""
        if self._tmp_dir is None:
            self._tmp_dir = Path(tempfile.mkdtemp(prefix=TMP_PREFIX))
        return self._tmp_dir

    def close(self) -> None:
        if self._tmp_dir is not None:
            shutil.rmtree(self._tmp_dir, ignore_errors=True)
            self._tmp_dir = None

    def __del__(self):  # pragma: no cover - jaring pengaman
        try:
            self.close()
        except Exception:  # noqa: BLE001
            pass

    def scan(self, paths: list[Path]) -> list[FileResult]:
        files = expand_paths(paths)
        for i, p in enumerate(files):
            self._check()
            self.progress(f"Memindai {p.name}", i / max(len(files), 1))
            res = FileResult(source=p, sha_in=sha256(p))
            try:
                src = p
                if p.suffix.lower() in LEGACY_EXT:
                    src = convert_legacy(p, self._tmp)
                    res.converted_from = p.suffix.lower()
                res.doc = adapter_for(src, self.options).open(src)
                self._detect_file(res, i, len(files))
                self._choose_plan(res)
                self.evaluate(res)
            except Cancelled:
                raise
            except Exception as exc:  # noqa: BLE001 — satu berkas gagal tidak menghentikan sesi
                res.error = _safe_error(exc)
            self.results.append(res)
        self.progress("Pemindaian selesai", 1.0)
        return self.results

    def _detect_file(self, res: FileResult, fi: int, nfiles: int) -> None:
        detect = self.pipeline.detect
        fields = res.fields
        n = 0
        for seg in res.doc.iter_segments():
            n += 1
            if n % STEP == 0:
                self._check()
                self.progress(f"Memindai {res.source.name} ({n:,} sel)".replace(",", "."), fi / max(nfiles, 1))
            text = seg.text
            found = detect(text, seg.headers)
            if seg.field:
                st = fields.get(seg.field)
                if st is None:
                    st = fields[seg.field] = FieldStats(seg.field, seg.headers[0] if seg.headers else None)
                st.add_value(text)
                for f in found:
                    st.detected[f.category_id] += 1
                    st.detectors[f.detector] += 1
            else:
                for f in found:
                    res.free_detected[f.category_id] += 1
            if found:
                for f in found:
                    f.segment_id = seg.id
                    f.field = seg.field
                    f.location = seg.location
                res.auto[seg.id] = found
        res.segments_total = n

    def _choose_plan(self, res: FileResult) -> None:
        if self.base_plan is not None:
            res.plan = self.base_plan.copy()
            return
        if self.use_templates:
            tpl = find_template(res.signature)
            if tpl:
                res.plan = tpl.copy()
                res.template_applied = tpl.name or "tanpa nama"
                res.doc.note(f"Rencana dari templat '{res.template_applied}' diterapkan otomatis "
                             "(struktur kolom sama persis).")
                return
        res.plan = Plan()

    # ── 2. evaluasi rencana ─────────────────────────────────────────────────
    def evaluate(self, res: FileResult) -> None:
        """Hitung ulang temuan efektif dari deteksi otomatis + rencana + manual + keputusan pengguna."""
        if not res.doc:
            return
        res.plan.validate(self.settings)
        for st in res.fields.values():
            st.reset_effective()
        res.free_processed = Counter()
        eff: dict[str, list[Finding]] = {}
        fi = self.results.index(res) if res in self.results else len(self.results)
        if res.plan.needs_text_pass():
            for k, seg in enumerate(res.doc.iter_segments()):
                if k % STEP == 0:
                    self._check()
                out = self._effective(res, fi, seg.id, seg.field, seg.headers[0] if seg.headers else None, seg.text,
                                      seg.location)
                if out:
                    eff[seg.id] = out
        else:
            ids = list(res.auto) + [s for s in res.manual if s not in res.auto]
            for sid in ids:
                fs = res.auto.get(sid) or res.manual.get(sid)
                fname = fs[0].field
                header = res.fields[fname].header if fname in res.fields else None
                out = self._effective(res, fi, sid, fname, header, None, fs[0].location)
                if out:
                    eff[sid] = out
        res.effective = eff
        for fs in eff.values():
            for f in fs:
                ok = self.pipeline.auto_accept(f)
                if f.field and f.field in res.fields:
                    if ok:
                        res.fields[f.field].processed[f.category_id] += 1
                    else:
                        res.fields[f.field].kept += 1
                elif ok:
                    res.free_processed[f.category_id] += 1

    def evaluate_all(self) -> None:
        for r in self.results:
            if r.doc and not r.error:
                self.evaluate(r)

    def _effective(self, res: FileResult, fi: int, sid: str, fname: Optional[str], header: Optional[str],
                   text: Optional[str], location: str = "") -> list[Finding]:
        plan = res.plan
        out = [f.copy() for f in res.auto.get(sid, ())]
        # pola nilai manual
        if plan.patterns and text:
            for p in plan.patterns:
                for m in p.rx.finditer(text):
                    if m.end() > m.start():
                        mf = Finding(m.start(), m.end(), m.group(0), p.category, 0.99, "pola-manual", ("pola-nilai",),
                                     decision=True, technique=p.technique, source="manual")
                        out = [f for f in out if not f.overlaps(mf)] + [mf]
        rule: Optional[FieldRule] = plan.rule_for(fname, header) if fname else None
        if rule is not None:
            if rule.action == "biarkan":
                for f in out:
                    f.decision, f.source = False, "rencana"
            elif rule.category:
                if text is None:
                    text = "".join(f.text for f in out)  # tidak terjadi: needs_text_pass menjamin teks ada
                whole = _whole_cell(text, rule.category)
                if whole:
                    whole.technique, whole.reversible, whole.source = rule.technique, rule.reversible, "rencana"
                    out = [whole]
            else:
                for f in out:
                    if rule.technique:
                        f.technique = rule.technique
                    if rule.reversible is not None:
                        f.reversible = rule.reversible
                    if f.decision is None and f.confidence >= self.settings.threshold:
                        f.decision = True
                    f.source = "rencana"
        elif not fname and plan.free_text:
            for f in out:
                t = plan.free_text.get(f.category_id)
                if t == "biarkan":
                    f.decision, f.source = False, "rencana"
                elif t:
                    f.technique, f.source = t, "rencana"
        for mf in res.manual.get(sid, ()):
            out = [f for f in out if not f.overlaps(mf)] + [mf.copy()]
        out.sort(key=lambda f: f.start)
        for f in out:
            f.segment_id, f.field = sid, fname
            if location:
                f.location = location
            f.id = f"{fi}:{sid}:{f.start}:{f.end}:{f.category_id}"
            if f.id in self.overrides:
                f.decision, f.source = self.overrides[f.id], "pengguna"
        return out

    # ── API untuk GUI ───────────────────────────────────────────────────────
    def set_decision(self, finding_id: str, accept: Optional[bool]) -> None:
        if accept is None:
            self.overrides.pop(finding_id, None)
        else:
            self.overrides[finding_id] = accept

    def add_manual(self, res: FileResult, segment_id: str, start: int, end: int, category_id: str,
                   technique: Optional[str] = None) -> Finding:
        seg = res.doc.get_segment(segment_id)
        if seg is None:
            raise ValueError("Segmen tidak ditemukan.")
        text = seg.text
        f = Finding(start, end, text[start:end], category_id, 1.0, "manual", ("ditandai-pengguna",),
                    decision=True, technique=technique, field=seg.field, source="manual", segment_id=segment_id,
                    location=seg.location)
        res.manual.setdefault(segment_id, []).append(f)
        self.evaluate(res)
        return f

    def segment_preview(self, res: FileResult, segment_id: str) -> tuple[str, list[Finding]] | None:
        seg = res.doc.get_segment(segment_id) if res.doc else None
        if seg is None:
            return None
        return seg.text, res.effective.get(segment_id, [])

    # ── 3. anonimkan ────────────────────────────────────────────────────────
    def apply(self, out_dir: Path, vault_path: Path | None = None, vault_password: str | None = None,
              verify: bool = True) -> list[FileResult]:
        if self.applied:
            raise RuntimeError("Sesi ini sudah diproses. Pindai ulang untuk memproses lagi.")
        # cek izin SEBELUM memproses: jangan sampai berkas besar selesai diproses lalu gagal disimpan
        if not access.can_write_dir(Path(out_dir)):
            raise PermissionError(errno.EPERM, access.permission_message(out_dir, writing=True))
        if vault_path and not access.can_write_file(Path(vault_path)):
            raise PermissionError(errno.EPERM, access.permission_message(vault_path, writing=True))
        self.applied = True  # dokumen di memori berubah sejak titik ini
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        todo = [r for r in self.results if r.doc and not r.error]
        for i, res in enumerate(todo):
            self._check()
            self.progress(f"Menganonimkan {res.source.name}", i / max(len(todo), 1))
            try:
                self._apply_one(res, out_dir, i, len(todo))
                if verify:
                    self.progress(f"Memverifikasi {res.source.name}", (i + 0.6) / max(len(todo), 1))
                    res.residual = self._verify(res)
            except Cancelled:
                if res.output and res.output.exists():
                    res.output.unlink()
                raise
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
        self.close()
        return self.results

    def _apply_one(self, res: FileResult, out_dir: Path, i: int, n: int) -> None:
        doc = res.doc
        adapter = adapter_for(doc.path, self.options)
        eff = res.effective
        res.applied, res.rejected, res.unchanged = {}, 0, set()
        done = 0
        for seg in doc.iter_segments():
            fs = eff.get(seg.id)
            if not fs:
                continue
            done += 1
            if done % STEP == 0:
                self._check()
                self.progress(f"Menganonimkan {res.source.name} ({done:,} sel)".replace(",", "."), i / max(n, 1))
            text = seg.text
            repls = []
            for f in fs:
                if not self.pipeline.auto_accept(f):
                    res.rejected += 1
                    continue
                value = self.transformer.replacement_for(f, text)
                if value is None or value == f.text:
                    # mis. generalisasi alamat yang hanya berisi nama kota → hasilnya sama dengan aslinya
                    res.unchanged.add((f.category_id, f.text))
                    continue
                repls.append(Replacement(f.start, f.end, value))
                res.applied[f.category_id] = res.applied.get(f.category_id, 0) + 1
            apply_replacements(seg.runs, repls)
        out = unique_path(out_dir / f"{res.source.stem}{self.settings.suffix}{doc.path.suffix}")
        adapter.save(doc, out)
        res.output = out
        res.sha_out = sha256(out)

    # ── 4. verifikasi ───────────────────────────────────────────────────────
    def _verify(self, res: FileResult) -> list[dict]:
        """Pindai ulang hasil. Temuan yang tersisa — selain yang sengaja dibiarkan — dilaporkan."""
        kept = {(f.category_id, f.text) for f in res.findings if not self.pipeline.auto_accept(f)} | res.unchanged
        produced = {v for v in self.transformer._used if not TOKEN_RE.fullmatch(v)}
        check = adapter_for(res.output, AdapterOptions.passthrough()).open(res.output)
        out = []
        for seg in check.iter_segments():
            if seg.field:
                rule = res.plan.rule_for(seg.field, seg.headers[0] if seg.headers else None)
                if rule is not None and rule.action == "biarkan":
                    continue
            text = seg.text
            for f in self.pipeline.detect(text, seg.headers):
                tech = self.settings.technique_for(f.category_id)
                if f.confidence < self.settings.threshold or tech == "biarkan":
                    continue
                if not seg.field and res.plan.free_text.get(f.category_id) == "biarkan":
                    continue
                if (f.category_id, f.text) in kept or "*" in f.text or TOKEN_RE.search(f.text):
                    continue
                if _inside_generated(text, f, produced):
                    continue
                out.append({"kategori": f.category_id, "lokasi": seg.location, "confidence": f.confidence})
                if len(out) >= 500:
                    return out
        return out

    # ── rencana efektif (untuk ekspor & laporan) ────────────────────────────
    def effective_plan(self, res: FileResult) -> Plan:
        """Rencana lengkap berkas ini: aturan eksplisit + keputusan otomatis per field."""
        plan = res.plan.copy()
        plan.source_file = res.source.name
        plan.signature = res.signature
        rules: dict[str, FieldRule] = {}
        for name, st in res.fields.items():
            r = res.plan.rule_for(name, st.header)
            if r is not None:
                rules[name] = r
            elif st.processed:
                cid = st.processed.most_common(1)[0][0]
                rules[name] = FieldRule(category=cid, technique=self.settings.technique_for(cid))
            else:
                rules[name] = FieldRule(action="biarkan")
        # aturan regex yang tidak terpakai tetap disimpan
        for k, v in res.plan.fields.items():
            if k.startswith("re:"):
                rules[k] = v
        plan.fields = rules
        for cid in res.free_detected:
            plan.free_text.setdefault(cid, self.settings.technique_for(cid))
        return plan

    def field_action(self, res: FileResult, name: str) -> tuple[str, Optional[str], Optional[str], str]:
        """(aksi, kategori, teknik, sumber) untuk ditampilkan di inventaris."""
        st = res.fields[name]
        r = res.plan.rule_for(name, st.header)
        if r is not None:
            if r.action == "biarkan":
                return "biarkan", st.top_category, None, "rencana"
            cid = r.category or st.top_category
            tech = r.technique or (self.settings.technique_for(cid) if cid else None)
            return "anonimkan", cid, tech, "rencana"
        if st.processed:
            cid = st.processed.most_common(1)[0][0]
            return "anonimkan", cid, self.settings.technique_for(cid), st.top_source or "otomatis"
        return "biarkan", st.top_category, None, "—"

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
            "kolom_berpotensi_pengenal": sum(1 for r in self.results for s in r.fields.values() if s.potential_identifier),
            "vault": bool(self.vault_path),
            "status_hukum": ("pseudonim — hasil tetap Data Pribadi selama vault ada" if self.vault_path
                             else "anonimisasi satu arah (tanpa vault)"),
            "spesifik_dibuka_kuncinya": self.settings.unlocked_specific(),
        }


def _whole_cell(text: str, cid: str) -> Optional[Finding]:
    s, e = 0, len(text)
    while s < e and text[s].isspace():
        s += 1
    while e > s and text[e - 1].isspace():
        e -= 1
    if text[s:s + 2] == '="' and text[e - 1:e] == '"' and e - s > 3:
        s, e = s + 2, e - 1
    if e <= s or text[s:e].strip() in ("-", "–"):
        return None
    return Finding(s, e, text[s:e], cid, 1.0, "field-manual", ("aturan-field",), decision=True)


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
    for seg in doc.iter_segments():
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
    if stem.endswith("_anon"):
        stem = stem[:-5]
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    out = unique_path(Path(out_dir) / f"{stem}{suffix}{path.suffix}")
    adapter.save(doc, out)
    return RestoreResult(out, counts, hash_match)


# ── utilitas ─────────────────────────────────────────────────────────────────
def iter_findings(res: FileResult) -> Iterator[Finding]:
    for fs in res.effective.values():
        yield from fs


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
    for m in TOKEN_RE.finditer(text):
        if m.start() < f.end and f.start < m.end():
            return True
    return False


def cleanup_stale_tmp(max_age_hours: float = 12.0) -> int:
    """Hapus folder kerja sementara sisa sesi lama (mis. setelah aplikasi dipaksa keluar)."""
    import time
    n = 0
    cutoff = time.time() - max_age_hours * 3600
    for d in Path(tempfile.gettempdir()).glob(TMP_PREFIX + "*"):
        try:
            if d.is_dir() and d.stat().st_mtime < cutoff:
                shutil.rmtree(d, ignore_errors=True)
                n += 1
        except OSError:
            continue
    return n


def _safe_error(exc: Exception) -> str:
    """Pesan galat tanpa isi dokumen (pesan parser bisa mengutip teks)."""
    name = exc.__class__.__name__
    if access.is_permission_error(exc):
        if isinstance(exc, PermissionError) and exc.strerror and exc.strerror.startswith("Sistem operasi"):
            return exc.strerror
        return access.permission_message(getattr(exc, "filename", None))
    msg = str(exc)
    if isinstance(exc, (ValueError, OSError)) and len(msg) < 200 and "\n" not in msg:
        return msg
    return f"Berkas tidak dapat diproses ({name})."


__all__ = ["cleanup_stale_tmp", "Session", "FileResult", "Cancelled", "restore", "RestoreResult", "iter_findings", "Segment"]
