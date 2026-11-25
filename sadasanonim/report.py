"""Laporan audit (JSON & HTML) dan log audit lokal.

Laporan TIDAK PERNAH memuat nilai data pribadi: hanya jenis, jumlah, lokasi struktural
(mis. "Sheet1!B5"), hash berkas, pengaturan, dan hasil kontrol keamanan.
"""

from __future__ import annotations

import html
import json
import os
import platform
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, network
from .engine import Session


def build(session: Session) -> dict:
    cats = session.settings.categories()
    files = []
    for r in session.results:
        files.append({
            "berkas_asli": r.source.name,
            "berkas_hasil": r.output.name if r.output else None,
            "sha256_asli": r.sha_in,
            "sha256_hasil": r.sha_out or None,
            "dikonversi_dari": r.converted_from,
            "galat": r.error,
            "temuan_diproses": sum(r.applied.values()),
            "per_kategori": r.applied,
            "ditolak_atau_di_bawah_ambang": r.rejected,
            "sisa_setelah_verifikasi": r.residual,
            "metadata_dibersihkan": r.doc.scrubbed if r.doc else [],
            "gambar_diganti": r.doc.images_replaced if r.doc else 0,
            "tracked_changes_diterima": r.doc.tracked_changes_accepted if r.doc else 0,
            "catatan": r.doc.notes if r.doc else [],
            "templat_diterapkan": r.template_applied,
            "inventaris_field": _inventory(session, r),
            "teks_bebas": {cid: {"terdeteksi": n, "diproses": r.free_processed.get(cid, 0)}
                           for cid, n in r.free_detected.items()},
        })
    s = session.settings
    return {
        "ringkasan": session.summary(),
        "pengaturan": {
            "profil": list(s.profiles),
            "ambang_confidence": s.threshold,
            "kategori_nonaktif": sorted(s.disabled),
            "teknik_diubah": s.technique,
            "bersihkan_metadata": s.scrub_metadata,
            "hapus_gambar": s.remove_images,
            "terima_tracked_changes": s.accept_tracked_changes,
            "jumlah_whitelist": len(s.whitelist),
            "jumlah_kata_kunci": len(s.keywords),
        },
        "kategori": {cid: {"nama": c.nama, "kelompok": c.kelompok, "klasifikasi": c.klasifikasi,
                           "teknik": s.technique_for(cid), "dapat_dipulihkan": s.is_reversible(cid)}
                     for cid, c in cats.items() if cid not in s.disabled},
        "berkas": files,
        "keamanan": {
            "kill_switch_jaringan": network.is_enabled(),
            "self_test_jaringan": network.self_test(),
            "upaya_koneksi_diblokir": network.LOG.attempts,
            "kontrol": ["ISO/IEC 27001:2022 A.8.11 Data masking", "A.8.10 Information deletion (metadata)",
                        "A.8.20 Networks security (kill switch & sandbox)", "UU PDP Pasal 35 (keamanan pemrosesan)"],
        },
        "lingkungan": {"aplikasi": f"sadasanonim {__version__}", "python": platform.python_version(),
                       "os": f"{platform.system()} {platform.release()}", "mesin": platform.machine()},
        "dibuat": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def _inventory(session: Session, r) -> list[dict]:
    """Inventaris field tanpa nilai: nama kolom, kategori, aksi, jumlah, keunikan."""
    out = []
    for name, st in r.fields.items():
        action, cid, tech, source = session.field_action(r, name)
        out.append({
            "field": name, "aksi": action, "kategori": cid, "teknik": tech, "sumber_keputusan": source,
            "sel_terisi": st.cells, "persen_unik": round(st.unique_ratio * 100, 1),
            "diproses": sum(st.processed.values()), "dibiarkan": st.kept,
            "berpotensi_pengenal": st.potential_identifier,
        })
    return out


def write_json(report: dict, path: Path) -> None:
    Path(path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def write_html(report: dict, path: Path) -> None:
    Path(path).write_text(render_html(report), encoding="utf-8")


def _e(x) -> str:
    return html.escape(str(x))


def render_html(r: dict) -> str:
    s = r["ringkasan"]
    cats = r["kategori"]
    rows_cat = "".join(
        f"<tr><td>{_e(cats.get(cid, {}).get('nama', cid))}</td><td>{_e(cats.get(cid, {}).get('kelompok', ''))}</td>"
        f"<td><span class='b {('spes' if cats.get(cid, {}).get('klasifikasi') == 'spesifik' else 'umum')}'>"
        f"{_e(cats.get(cid, {}).get('klasifikasi', ''))}</span></td><td>{_e(cats.get(cid, {}).get('teknik', ''))}</td>"
        f"<td class='n'>{n}</td></tr>"
        for cid, n in s["per_kategori"].items())
    rows_file = "".join(
        f"<tr><td>{_e(f['berkas_asli'])}</td><td>{_e(f['berkas_hasil'] or '—')}</td><td class='n'>{f['temuan_diproses']}</td>"
        f"<td class='n'>{len(f['sisa_setelah_verifikasi'])}</td><td class='m'>{_e((f['sha256_asli'] or '')[:12])}…</td>"
        f"<td class='m'>{_e((f['sha256_hasil'] or '')[:12])}{'…' if f['sha256_hasil'] else '—'}</td>"
        f"<td>{_e(f['galat'] or '')}</td></tr>"
        for f in r["berkas"])
    notes = "".join(f"<li><b>{_e(f['berkas_asli'])}</b>: {_e(n)}</li>" for f in r["berkas"] for n in f["catatan"])
    residual = "".join(f"<li><b>{_e(f['berkas_asli'])}</b> · {_e(x['lokasi'])} · {_e(cats.get(x['kategori'], {}).get('nama', x['kategori']))}</li>"
                       for f in r["berkas"] for x in f["sisa_setelah_verifikasi"])
    inv_rows = ""
    for f in r["berkas"]:
        for x in f.get("inventaris_field") or []:
            warn = " <span class='b spes'>mirip ID unik</span>" if x["berpotensi_pengenal"] else ""
            kat = cats.get(x["kategori"], {}).get("nama", x["kategori"] or "—") if x["kategori"] else "—"
            inv_rows += (f"<tr><td>{_e(f['berkas_asli'])}</td><td>{_e(x['field'])}{warn}</td><td>{_e(kat)}</td>"
                         f"<td>{_e(x['aksi'])}{(' · ' + _e(x['teknik'])) if x['teknik'] else ''}</td>"
                         f"<td>{_e(x['sumber_keputusan'])}</td><td class='n'>{x['diproses']}</td><td class='n'>{x['persen_unik']}%</td></tr>")
    st = r["keamanan"]["self_test_jaringan"]
    return f"""<!doctype html>
<html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Laporan Audit sadasanonim</title>
<style>
:root{{--red:#C40000;--ink:#3a1410;--paper:#fcfbfa;--line:#e6e2df;--muted:#58595B;--ok:#1f6b45;--warn:#7a4a00}}
body{{margin:0;background:var(--paper);color:#2b2b2c;font:15px/1.55 'Gotham Narrow',Montserrat,system-ui,sans-serif}}
main{{max-width:1040px;margin:0 auto;padding:40px 20px}}
.eyebrow{{font-size:11px;font-weight:700;letter-spacing:.18em;text-transform:uppercase;color:#8a1d12;margin:0}}
h1{{font-size:30px;margin:6px 0 0;letter-spacing:-.02em}} .rule{{width:32px;height:3px;background:var(--red);margin:12px 0 24px}}
h2{{font-size:17px;margin:32px 0 10px}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}}
.kpi{{background:#fff;border:1px solid var(--line);border-radius:8px;padding:14px 16px}}
.kpi span{{display:block;font:500 11px/1.2 'IBM Plex Mono',ui-monospace,monospace;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}}
.kpi b{{font:500 28px/1.2 'IBM Plex Mono',ui-monospace,monospace}}
table{{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line);border-radius:8px;overflow:hidden}}
th{{text-align:left;font:500 11px 'IBM Plex Mono',ui-monospace,monospace;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);padding:9px 12px;border-bottom:1px solid var(--line)}}
td{{padding:9px 12px;border-bottom:1px solid #f1eeec;font-size:14px}} td.n{{text-align:right;font-family:'IBM Plex Mono',monospace}}
td.m{{font-family:'IBM Plex Mono',monospace;font-size:12px;color:var(--muted)}}
.b{{display:inline-block;padding:1px 9px;border-radius:999px;font-size:12px}} .spes{{background:#fbeceb;color:#8a1d12}} .umum{{background:#f1efed;color:#4a4a4c}}
.status{{padding:14px 16px;border-radius:8px;background:#3a1410;color:#f6f2f0}}
.status b{{color:#F1B91A}} .note{{padding:12px 14px;border-radius:8px;background:#fdf3d9;color:var(--warn);font-size:14px}}
ul{{padding-left:20px}} footer{{margin-top:40px;color:var(--muted);font-size:12px}}
@media print{{body{{background:#fff}} main{{padding:0}}}}
</style></head><body><main>
<p class="eyebrow">Laporan audit</p><h1>Anonimisasi dokumen</h1><div class="rule"></div>
<div class="status">Status hukum hasil: <b>{_e(s['status_hukum'])}</b> · Profil: {_e(', '.join(s['profil']))} · Ambang {s['ambang']}</div>
<h2>Ringkasan</h2>
<div class="kpis">
<div class="kpi"><span>Berkas berhasil</span><b>{s['berhasil']}/{s['berkas']}</b></div>
<div class="kpi"><span>Temuan diproses</span><b>{s['temuan_diproses']}</b></div>
<div class="kpi"><span>Data spesifik</span><b style="color:#8a1d12">{s['data_spesifik']}</b></div>
<div class="kpi"><span>Sisa setelah verifikasi</span><b style="color:{'#1f6b45' if not s['sisa_setelah_verifikasi'] else '#8a1d12'}">{s['sisa_setelah_verifikasi']}</b></div>
</div>
<h2>Temuan per kategori</h2>
<table><thead><tr><th>Kategori</th><th>Kelompok</th><th>Klasifikasi</th><th>Teknik</th><th>Jumlah</th></tr></thead><tbody>{rows_cat or '<tr><td colspan=5>Tidak ada temuan.</td></tr>'}</tbody></table>
<h2>Berkas & integritas</h2>
<table><thead><tr><th>Asli</th><th>Hasil</th><th>Temuan</th><th>Sisa</th><th>SHA-256 asli</th><th>SHA-256 hasil</th><th>Kendala</th></tr></thead><tbody>{rows_file}</tbody></table>
{('<h2>Inventaris kolom</h2><table><thead><tr><th>Berkas</th><th>Kolom</th><th>Kategori</th><th>Aksi</th><th>Sumber</th><th>Diproses</th><th>Unik</th></tr></thead><tbody>' + inv_rows + '</tbody></table>') if inv_rows else ''}
{('<h2>Sisa temuan (perlu ditinjau)</h2><ul>' + residual + '</ul>') if residual else ''}
{('<h2>Catatan</h2><div class="note"><ul>' + notes + '</ul></div>') if notes else ''}
<h2>Pemeriksaan keamanan</h2>
<table><tbody>
<tr><td>Uji isolasi jaringan</td><td><b>{_e(st['hasil'])}</b> (diblokir oleh {_e(st['diblokir_oleh'] or '-')})</td></tr>
<tr><td>Kill switch jaringan</td><td>{'Aktif' if r['keamanan']['kill_switch_jaringan'] else 'Tidak aktif'}</td></tr>
<tr><td>Upaya koneksi diblokir</td><td>{len(r['keamanan']['upaya_koneksi_diblokir'])}</td></tr>
<tr><td>Data spesifik yang dibuka kuncinya</td><td>{_e(', '.join(s['spesifik_dibuka_kuncinya']) or 'Tidak ada')}</td></tr>
</tbody></table>
<footer>Dibuat {_e(r['dibuat'])} dengan {_e(r['lingkungan']['aplikasi'])} di {_e(r['lingkungan']['os'])}. Laporan ini tidak memuat isi data pribadi.</footer>
</main></body></html>"""


# ── log audit lokal ──────────────────────────────────────────────────────────
def app_home() -> Path:
    """Folder data aplikasi: log audit, templat rencana, pengaturan."""
    base = os.environ.get("SADASANONIM_HOME")
    if base:
        root = Path(base)
    elif platform.system() == "Darwin":
        root = Path.home() / "Library" / "Application Support" / "sadasanonim"
    elif platform.system() == "Windows":
        root = Path(os.environ.get("APPDATA", Path.home())) / "sadasanonim"
    else:
        root = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state")) / "sadasanonim"
    root.mkdir(parents=True, exist_ok=True)
    return root


def audit_log_path() -> Path:
    return app_home() / "audit.log"


def audit(event: str, **fields) -> None:
    """Tambahkan satu baris JSON ke log audit. Jangan pernah mengirim nilai data pribadi ke sini."""
    rec = {"waktu": datetime.now(timezone.utc).isoformat(timespec="seconds"), "peristiwa": event, **fields}
    with audit_log_path().open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
