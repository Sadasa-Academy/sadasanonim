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
    print(f"Password vault minimal {MIN_PASSWORD} karakter dengan kombinasi huruf besar/kecil, angka, atau simbol "
          "(atau minimal 20 karakter). Password tidak disimpan; jika lupa, vault tidak bisa dibuka.", file=sys.stderr)
    for _ in range(3):
        pw = getpass.getpass("Password vault: ")
        try:
            check_password(pw)
        except VaultError as exc:
            print(f"  {exc}", file=sys.stderr)
            continue
        if getpass.getpass("Ulangi password: ") != pw:
            print("  Konfirmasi password tidak cocok.", file=sys.stderr)
            continue
        return pw
    raise SystemExit("Dibatalkan: password vault belum memenuhi syarat.")


def _plan(args, settings):
    """Rencana dari --rencana, ditambah --kolom / --abaikan-kolom. None bila tidak ada keduanya."""
    from .plan import FieldRule, Plan, parse_cli_field
    plan = Plan.load(Path(args.rencana)) if getattr(args, "rencana", None) else None
    extra = list(getattr(args, "kolom", None) or [])
    skip = list(getattr(args, "abaikan_kolom", None) or [])
    if extra or skip:
        plan = plan or Plan()
        for spec in extra:
            name, rule = parse_cli_field(spec)
            plan.fields[name] = rule
        for name in skip:
            plan.fields[name.strip()] = FieldRule(action="biarkan")
    if plan:
        plan.validate(settings)
    return plan


def print_inventory(sess, r, cats, detail: bool = False) -> None:
    print(f"\n● {r.source.name}")
    if r.error:
        print(f"  gagal: {r.error}")
        return
    if r.template_applied:
        print(f"  templat diterapkan: {r.template_applied}")
    if r.fields:
        print(f"  {'Field':28s} {'Kategori':30s} {'Aksi':22s} {'Sumber':10s} {'Terisi':>8s} {'Unik':>5s}  Contoh")
        for name, st in r.fields.items():
            action, cid, tech, source = sess.field_action(r, name)
            kat = cats[cid].nama if cid in cats else "—"
            act = f"{tech}" if action == "anonimkan" else "biarkan"
            flag = "⚠ " if st.potential_identifier else "  "
            print(f"{flag}{name[:28]:28s} {kat[:30]:30s} {act[:22]:22s} {source[:10]:10s} {st.cells:8d} "
                  f"{st.unique_ratio * 100:4.0f}%  {', '.join(st.samples[:2])}")
        warn = [n for n, st in r.fields.items() if st.potential_identifier]
        if warn:
            print("\n  ⚠ Kolom berikut terlihat seperti ID unik, tetapi belum disamarkan:")
            for n in warn:
                print(f'     {n}  →  tambahkan: --kolom "{n}=pengenal_lain"')
    if r.free_detected:
        print("\n  Teks bebas (di luar kolom):")
        for cid, n in r.free_detected.most_common():
            print(f"    {cats[cid].nama:32s} {n:6d} temuan · diproses {r.free_processed.get(cid, 0)}")
    if detail:
        print("\n  Rincian temuan:")
        for f in sorted(r.findings, key=lambda x: x.id):
            status = "diproses" if sess.pipeline.auto_accept(f) else "dibiarkan"
            print(f"    {f.confidence:4.2f}  {status:9s}  {cats[f.category_id].nama[:28]:28s}  {f.masked_preview()[:24]:24s}  "
                  f"{f.field or ''}")
    for n in r.doc.notes:
        print(f"  catatan: {n}")


def cmd_pindai(args) -> int:
    from .engine import Session
    s = _settings(args)
    sess = Session(s, plan=_plan(args, s), use_templates=not args.tanpa_templat)
    sess.scan([Path(p) for p in args.berkas])
    cats = s.categories()
    for r in sess.results:
        print_inventory(sess, r, cats, detail=args.detail)
    if args.tulis_rencana:
        ok = [r for r in sess.results if r.doc and not r.error]
        if len(ok) != 1:
            print("--tulis-rencana memerlukan tepat satu berkas.", file=sys.stderr)
            return 1
        sess.effective_plan(ok[0]).save(Path(args.tulis_rencana))
        print(f"\nRencana disimpan ke {args.tulis_rencana}. Edit seperlunya, lalu jalankan: sadasanonim anonimkan ... --rencana {args.tulis_rencana}")
    if args.simpan_templat:
        from .plan import save_template
        ok = [r for r in sess.results if r.doc and not r.error]
        path = save_template(sess.effective_plan(ok[0]), args.simpan_templat)
        print(f"Templat disimpan: {path}")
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
            print("Peringatan: sebaiknya simpan vault di folder terpisah dari folder output.", file=sys.stderr)

    def prog(msg, frac):
        if not args.diam:
            print(f"[{int(frac * 100):3d}%] {msg}", file=sys.stderr)
    sess = Session(s, progress=prog, plan=_plan(args, s), use_templates=not args.tanpa_templat)
    sess.scan([Path(p) for p in args.berkas])
    for r in sess.results:
        if r.template_applied:
            print(f"Templat '{r.template_applied}' diterapkan ke {r.source.name}.", file=sys.stderr)
        warn = [n for n, st in r.fields.items() if st.potential_identifier]
        if warn:
            print(f"Peringatan: {r.source.name} punya kolom mirip ID unik yang belum disamarkan: {', '.join(warn)}. "
                  "Tambahkan --kolom jika perlu.", file=sys.stderr)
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
    print(f"\n{summ['berhasil']}/{summ['berkas']} berkas selesai disamarkan · {summ['temuan_diproses']} temuan "
          f"({summ['data_spesifik']} spesifik) · sisa setelah verifikasi: {summ['sisa_setelah_verifikasi']}")
    print(f"Status hukum: {summ['status_hukum']}")
    for r in sess.results:
        if r.error:
            print(f"  gagal: {r.source.name} ({r.error})")
        elif r.residual:
            print(f"  perlu diperiksa: {r.output.name} ({len(r.residual)} sisa temuan)")
    return 0 if summ["gagal"] == 0 else 2


def cmd_pulihkan(args) -> int:
    from . import report
    from .engine import restore
    from .vault import Vault
    v = Vault.open(Path(args.vault), _password(confirm=False))
    cats = set(c.strip() for c in args.kategori.split(",")) if args.kategori else None
    res = restore(Path(args.berkas), v, Path(args.output), cats)
    if res.hash_match is False:
        print("Peringatan: isi berkas sudah berubah sejak disamarkan (hash tidak cocok dengan vault).", file=sys.stderr)
    total = sum(res.restored.values())
    report.audit("pemulihan", berkas=Path(args.berkas).name, nilai_dipulihkan=total, kategori=sorted(res.restored),
                 hash_cocok=res.hash_match)
    print(f"{total} nilai berhasil dipulihkan ke {res.output}")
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
    p = argparse.ArgumentParser(prog="sadasanonim", description="Menyamarkan data pribadi di dokumen kerja sesuai UU PDP dan ISO/IEC 27001 (offline).")
    p.add_argument("--versi", action="version", version=f"sadasanonim {__version__}")
    sub = p.add_subparsers(dest="perintah", required=True)

    def common(sp):
        sp.add_argument("--profil", help="Daftar profil dipisah koma, misalnya uu_pdp,iso27001 (bawaan: keduanya)")
        sp.add_argument("--preset", help="Berkas preset YAML")
        sp.add_argument("--ambang", type=float, help="Ambang confidence 0 sampai 1 (bawaan: 0,60)")
        sp.add_argument("--kata-kunci", action="append", dest="kata_kunci", help="Kata kunci rahasia yang ikut disamarkan (boleh diulang)")
        sp.add_argument("--whitelist", action="append", help="Teks yang dibiarkan tanpa disamarkan (boleh diulang)")
        sp.add_argument("--nonaktif", help="ID kategori yang dinonaktifkan, dipisah koma")

    def fields(sp):
        sp.add_argument("--rencana", help="Berkas rencana YAML berisi aturan per kolom")
        sp.add_argument("--kolom", action="append", help='Aturan kolom manual: "Nama Kolom=kategori[:teknik]" (boleh diulang)')
        sp.add_argument("--abaikan-kolom", action="append", dest="abaikan_kolom", help="Kolom yang dibiarkan tanpa disamarkan (boleh diulang)")
        sp.add_argument("--tanpa-templat", action="store_true", help="Jangan pakai templat tersimpan secara otomatis")

    sp = sub.add_parser("pindai", help="Pindai berkas dan tampilkan inventaris kolom serta temuan (nilai tersamar)")
    sp.add_argument("berkas", nargs="+")
    sp.add_argument("--detail", action="store_true", help="Tampilkan rincian setiap temuan")
    sp.add_argument("--tulis-rencana", dest="tulis_rencana", help="Simpan hasil pemindaian ke berkas rencana YAML")
    sp.add_argument("--simpan-templat", dest="simpan_templat", help="Simpan susunan kolom sebagai templat")
    common(sp)
    fields(sp)
    sp.set_defaults(fn=cmd_pindai)

    sp = sub.add_parser("anonimkan", help="Samarkan data pribadi dan simpan hasilnya ke folder output")
    sp.add_argument("berkas", nargs="+")
    sp.add_argument("-o", "--output", required=True, help="Folder output")
    sp.add_argument("--vault", help="Simpan vault pemulihan (.snvault) di lokasi ini")
    sp.add_argument("--laporan", choices=["html", "json", "keduanya", "tidak"], default="html")
    sp.add_argument("--teknik", action="append", help="Ubah teknik penyamaran: kategori=teknik (misalnya nama_lengkap=sintetis)")
    sp.add_argument("--tanpa-hapus-gambar", action="store_true")
    sp.add_argument("--tanpa-bersihkan-metadata", action="store_true")
    sp.add_argument("--tanpa-verifikasi", action="store_true")
    sp.add_argument("--diam", action="store_true", help="Jangan tampilkan progres")
    common(sp)
    fields(sp)
    sp.set_defaults(fn=cmd_anonimkan)

    sp = sub.add_parser("pulihkan", help="Pulihkan data asli dari vault ke berkas baru")
    sp.add_argument("berkas")
    sp.add_argument("--vault", required=True)
    sp.add_argument("-o", "--output", required=True)
    sp.add_argument("--kategori", help="Pulihkan hanya kategori tertentu (dipisah koma)")
    sp.set_defaults(fn=cmd_pulihkan)

    sp = sub.add_parser("profil", help="Tampilkan daftar kategori dari profil aktif")
    common(sp)
    sp.set_defaults(fn=cmd_profil)

    sub.add_parser("uji-jaringan", help="Uji isolasi jaringan untuk memastikan koneksi diblokir").set_defaults(fn=cmd_uji_jaringan)
    sub.add_parser("format", help="Tampilkan daftar format berkas yang didukung").set_defaults(fn=cmd_format)
    return p


def main(argv: list[str] | None = None) -> int:
    if os.environ.get("SADASANONIM_ALLOW_NETWORK") != "1":
        network.enable()
    args = build_parser().parse_args(argv)
    from .engine import cleanup_stale_tmp
    cleanup_stale_tmp()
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
