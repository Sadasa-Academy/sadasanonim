"""Antarmuka baris perintah sadasanonim.

Contoh:
    sadasanonim pindai laporan.docx data.xlsx
    sadasanonim anonimkan laporan.docx data.xlsx -o hasil/ --vault ~/aman/sesi.snvault --laporan html
    sadasanonim pulihkan hasil/data_anon.xlsx --vault ~/aman/sesi.snvault -o pulih/
    sadasanonim profil
    sadasanonim uji-jaringan
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

from . import __version__, network
from .profiles import available_profiles
from .settings import Settings


def _settings(args) -> Settings:
    s = Settings.load(Path(args.preset)) if getattr(args, "preset", None) else Settings()
    if getattr(args, "profil", None):
        s = s.with_profiles(tuple(p.strip() for p in args.profil.split(",") if p.strip()))
    if getattr(args, "ambang", None) is not None:
        s.threshold = args.ambang
    for kw in getattr(args, "kata_kunci", None) or []:
        s.keywords.append(kw)
    for w in getattr(args, "whitelist", None) or []:
        s.whitelist.append(w)
    for item in getattr(args, "teknik", None) or []:
        cid, _, tech = item.partition("=")
        if cid not in s.categories():
            raise SystemExit(f"Kategori tidak dikenal: {cid}")
        s.technique[cid] = tech
        s.technique_for(cid)
    for cid in (getattr(args, "nonaktif", None) or "").split(","):
        if cid.strip():
            s.disabled.add(cid.strip())
    if getattr(args, "tanpa_hapus_gambar", False):
        s.remove_images = False
    if getattr(args, "tanpa_bersihkan_metadata", False):
        s.scrub_metadata = False
    return s


def _password(confirm: bool) -> str:
    env = os.environ.get("SADASANONIM_VAULT_PASSWORD")
    if env:
        return env
    if not confirm:
        return getpass.getpass("Password vault: ")
    from .vault import MIN_PASSWORD, VaultError, check_password
    print(f"Password vault: minimal {MIN_PASSWORD} karakter, campuran huruf besar/kecil, angka, atau simbol "
          "(atau ≥ 20 karakter). Password tidak disimpan — jika lupa, vault tidak bisa dibuka.", file=sys.stderr)
    for _ in range(3):
        pw = getpass.getpass("Password vault: ")
        try:
            check_password(pw)
        except VaultError as exc:
            print(f"  {exc}", file=sys.stderr)
            continue
        if getpass.getpass("Ulangi password: ") != pw:
            print("  Password tidak sama.", file=sys.stderr)
            continue
        return pw
    raise SystemExit("Dibatalkan: password vault tidak memenuhi syarat.")


def cmd_pindai(args) -> int:
    from .engine import Session
    s = _settings(args)
    sess = Session(s)
    sess.scan([Path(p) for p in args.berkas])
    cats = s.categories()
    for r in sess.results:
        print(f"\n● {r.source.name}")
        if r.error:
            print(f"  galat: {r.error}")
            continue
        fs = r.findings
        if not fs:
            print("  tidak ada temuan")
            continue
        for seg in r.doc.segments:
            for f in seg.findings:
                if s.technique_for(f.category_id) == "biarkan":
                    status = "dibiarkan"
                else:
                    status = "otomatis" if sess.pipeline.auto_accept(f) else "tinjau"
                print(f"  {f.confidence:4.2f}  {status:9s}  {cats[f.category_id].nama:28s}  {f.masked_preview():24s}  {seg.location}")
        for n in r.doc.notes:
            print(f"  catatan: {n}")
    return 0


def cmd_anonimkan(args) -> int:
    from . import report
    from .engine import Session
    from .vault import check_password
    s = _settings(args)
    vault_pw = None
    if args.vault:
        vault_pw = _password(confirm=True)
        check_password(vault_pw)
        vp, od = Path(args.vault).resolve(), Path(args.output).resolve()
        if od == vp.parent or od in vp.parents:
            print("Peringatan: vault sebaiknya disimpan di lokasi terpisah dari folder output.", file=sys.stderr)

    def prog(msg, frac):
        if not args.diam:
            print(f"[{int(frac * 100):3d}%] {msg}", file=sys.stderr)
    sess = Session(s, progress=prog)
    sess.scan([Path(p) for p in args.berkas])
    sess.apply(Path(args.output), Path(args.vault) if args.vault else None, vault_pw, verify=not args.tanpa_verifikasi)
    summ = sess.summary()
    rep = report.build(sess)
    out = Path(args.output)
    if args.laporan in ("html", "keduanya"):
        report.write_html(rep, out / "laporan_audit.html")
    if args.laporan in ("json", "keduanya"):
        report.write_json(rep, out / "laporan_audit.json")
    report.audit("anonimisasi", berkas=summ["berkas"], berhasil=summ["berhasil"], temuan=summ["temuan_diproses"],
                 spesifik=summ["data_spesifik"], vault=summ["vault"], profil=summ["profil"])
    print(f"\n{summ['berhasil']}/{summ['berkas']} berkas dianonimkan · {summ['temuan_diproses']} temuan "
          f"({summ['data_spesifik']} spesifik) · sisa setelah verifikasi: {summ['sisa_setelah_verifikasi']}")
    print(f"Status hukum: {summ['status_hukum']}")
    for r in sess.results:
        if r.error:
            print(f"  gagal: {r.source.name} — {r.error}")
        elif r.residual:
            print(f"  perlu ditinjau: {r.output.name} — {len(r.residual)} sisa temuan")
    return 0 if summ["gagal"] == 0 else 2


def cmd_pulihkan(args) -> int:
    from . import report
    from .engine import restore
    from .vault import Vault
    v = Vault.open(Path(args.vault), _password(confirm=False))
    cats = set(c.strip() for c in args.kategori.split(",")) if args.kategori else None
    res = restore(Path(args.berkas), v, Path(args.output), cats)
    if res.hash_match is False:
        print("Peringatan: berkas telah berubah sejak dianonimkan (hash tidak cocok dengan vault).", file=sys.stderr)
    total = sum(res.restored.values())
    report.audit("pemulihan", berkas=Path(args.berkas).name, nilai_dipulihkan=total, kategori=sorted(res.restored),
                 hash_cocok=res.hash_match)
    print(f"{total} nilai dipulihkan → {res.output}")
    return 0


def cmd_profil(args) -> int:
    s = _settings(args)
    print(f"Profil: {', '.join(s.profiles)}  (tersedia: {', '.join(available_profiles())})\n")
    group = None
    for cid, c in s.categories().items():
        if c.kelompok != group:
            group = c.kelompok
            print(f"\n{group}")
        rev = "ya" if s.is_reversible(cid) else "—"
        no = f"{c.nomor:2d}" if c.nomor else " +"
        print(f"  {no}  {c.nama:32s} {c.klasifikasi:9s} {s.technique_for(cid):13s} pulih:{rev:3s} id={cid}")
    return 0


def cmd_uji_jaringan(args) -> int:
    r = network.self_test()
    print(f"Self-test jaringan: {r['hasil']} (diblokir oleh: {r['diblokir_oleh']}; kill switch aktif: {r['kill_switch_aktif']})")
    return 0 if r["hasil"] == "LULUS" else 1


def cmd_format(args) -> int:
    from .adapters import find_soffice, supported_extensions
    print("Format didukung: " + " ".join(supported_extensions()))
    print("LibreOffice (untuk .doc/.xls/.rtf/.odt/.ods): " + ("terpasang" if find_soffice() else "tidak ditemukan"))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="sadasanonim", description="Anonimisasi dokumen berbasis UU PDP & ISO/IEC 27001 (offline).")
    p.add_argument("--versi", action="version", version=f"sadasanonim {__version__}")
    sub = p.add_subparsers(dest="perintah", required=True)

    def common(sp):
        sp.add_argument("--profil", help="Daftar profil dipisah koma, mis. uu_pdp,iso27001 (default keduanya)")
        sp.add_argument("--preset", help="Berkas preset YAML")
        sp.add_argument("--ambang", type=float, help="Ambang confidence 0–1 (default 0,60)")
        sp.add_argument("--kata-kunci", action="append", dest="kata_kunci", help="Kata kunci rahasia (boleh berulang)")
        sp.add_argument("--whitelist", action="append", help="Teks yang tidak dianonimkan (boleh berulang)")
        sp.add_argument("--nonaktif", help="id kategori yang dimatikan, dipisah koma")

    sp = sub.add_parser("pindai", help="Pindai berkas dan tampilkan temuan (tersamar)")
    sp.add_argument("berkas", nargs="+")
    common(sp)
    sp.set_defaults(fn=cmd_pindai)

    sp = sub.add_parser("anonimkan", help="Anonimkan berkas ke folder output")
    sp.add_argument("berkas", nargs="+")
    sp.add_argument("-o", "--output", required=True, help="Folder output")
    sp.add_argument("--vault", help="Simpan vault pemulihan (.snvault) di path ini")
    sp.add_argument("--laporan", choices=["html", "json", "keduanya", "tidak"], default="html")
    sp.add_argument("--teknik", action="append", help="Ubah teknik: kategori=teknik (mis. nama_lengkap=sintetis)")
    sp.add_argument("--tanpa-hapus-gambar", action="store_true")
    sp.add_argument("--tanpa-bersihkan-metadata", action="store_true")
    sp.add_argument("--tanpa-verifikasi", action="store_true")
    sp.add_argument("--diam", action="store_true", help="Tanpa progres")
    common(sp)
    sp.set_defaults(fn=cmd_anonimkan)

    sp = sub.add_parser("pulihkan", help="Pulihkan nilai asli dari vault ke berkas baru")
    sp.add_argument("berkas")
    sp.add_argument("--vault", required=True)
    sp.add_argument("-o", "--output", required=True)
    sp.add_argument("--kategori", help="Hanya kategori ini (dipisah koma)")
    sp.set_defaults(fn=cmd_pulihkan)

    sp = sub.add_parser("profil", help="Tampilkan kategori profil")
    common(sp)
    sp.set_defaults(fn=cmd_profil)

    sub.add_parser("uji-jaringan", help="Self-test: pastikan koneksi jaringan diblokir").set_defaults(fn=cmd_uji_jaringan)
    sub.add_parser("format", help="Daftar format yang didukung").set_defaults(fn=cmd_format)
    return p


def main(argv: list[str] | None = None) -> int:
    if os.environ.get("SADASANONIM_ALLOW_NETWORK") != "1":
        network.enable()
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # noqa: BLE001
        from .engine import _safe_error
        print(f"Galat: {_safe_error(exc)}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
