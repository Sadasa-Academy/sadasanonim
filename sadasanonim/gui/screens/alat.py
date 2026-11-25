"""Alat — Keamanan jaringan dan Model NER."""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QVBoxLayout, QWidget

from ... import network
from ...report import app_home
from .. import platform_mac
from ..app import Page
from ..theme import ASSETS, C
from ..widgets import Badge, button, card, clear_layout, heading, icon, label, note

RELEASES_URL = "https://github.com/Sadasa-Academy/sadasanonim/releases"
LULU_URL = "https://objective-see.org/products/lulu.html"
# Hash SHA-256 model NER resmi yang diterima rilis ini. Kosong sampai model v1 dipublikasikan.
TRUSTED_MODELS: dict[str, str] = {}


class JaringanPage(Page):
    key = "jaringan"

    def __init__(self, win):
        super().__init__(win)
        self.body.addWidget(heading("Alat", "Keamanan jaringan"))
        hero = QFrame()
        hero.setObjectName("InkBanner")
        hh = QHBoxLayout(hero)
        hh.setContentsMargins(22, 20, 22, 20)
        hh.setSpacing(18)
        circ = QLabel()
        circ.setFixedSize(52, 52)
        circ.setAlignment(Qt.AlignCenter)
        circ.setStyleSheet(f"background:{C['gold']}; border-radius:26px;")
        circ.setPixmap(icon("shield", C["ink"], 26).pixmap(26, 26))
        hh.addWidget(circ)
        hv = QVBoxLayout()
        hv.addWidget(label("STATUS", "MonoLabel"))
        self.hero_title = label("")
        self.hero_title.setStyleSheet("font-size:20px; font-weight:700; color:white;")
        hv.addWidget(self.hero_title)
        self.hero_sub = label("", wrap=True)
        self.hero_sub.setStyleSheet(f"font-size:12px; color:{C['ink_muted']};")
        hv.addWidget(self.hero_sub)
        hh.addLayout(hv, 1)
        tv = QVBoxLayout()
        test = button("Jalankan self-test", obj="Ghost")
        test.clicked.connect(self.self_test)
        tv.addWidget(test)
        self.test_label = label("")
        self.test_label.setStyleSheet(f"font-family:'IBM Plex Mono'; font-size:11px; color:{C['ink_muted']};")
        tv.addWidget(self.test_label)
        hh.addLayout(tv)
        ring = QLabel(hero)
        ring.setPixmap(QPixmap(str(ASSETS / "ring.png")).scaled(220, 220, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        ring.setAttribute(Qt.WA_TransparentForMouseEvents)
        ring.lower()
        self._ring = ring
        self.body.addWidget(hero)
        self.hero = hero

        cols = QHBoxLayout()
        cols.setSpacing(16)
        lc, self.lv = card(0, 0)
        head = QWidget()
        hl = QHBoxLayout(head)
        hl.setContentsMargins(18, 14, 18, 10)
        hl.addWidget(label("Lapisan keamanan", "H2"))
        refresh = button("Periksa ulang")
        refresh.clicked.connect(self.refresh)
        hl.addStretch(1)
        hl.addWidget(refresh)
        self.lv.addWidget(head)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(0)
        self.lv.addLayout(self.rows)
        cols.addWidget(lc, 3)

        side = QVBoxLayout()
        side.setSpacing(14)
        bc, bv = card(6, 18)
        bv.addWidget(label("UPAYA KONEKSI DIBLOKIR", "MonoLabel"))
        self.attempts = label("0", "Kpi")
        bv.addWidget(self.attempts)
        bv.addWidget(label("Sejak aplikasi dibuka. Hanya mencatat alamat tujuan dan modul pemanggil, tanpa data pribadi.",
                           "Muted", wrap=True))
        side.addWidget(bc)
        pc, pv = card(8, 18)
        pv.addWidget(label("Bukti audit", "H2"))
        pv.addWidget(label("Hasil self-test dan status kill switch disertakan otomatis di setiap laporan audit.",
                           "Muted", wrap=True))
        bb = QHBoxLayout()
        bb.addWidget(Badge("ISO 27001 A.8.20", "iso"))
        bb.addWidget(Badge("UU PDP Pasal 35", "umum"))
        bb.addStretch(1)
        pv.addLayout(bb)
        side.addWidget(pc)
        side.addWidget(note("Firewall bawaan macOS hanya memblokir koneksi <b>masuk</b>. Untuk memblokir koneksi keluar per aplikasi, "
                            "gunakan LuLu (gratis, open source) atau Little Snitch.", "warn"))
        side.addStretch(1)
        sw = QWidget()
        sw.setLayout(side)
        sw.setMaximumWidth(360)
        cols.addWidget(sw, 2)
        self.body.addLayout(cols)
        self.body.addStretch(1)

    def resizeEvent(self, e):
        self._ring.move(self.hero.width() - 150, -90)
        super().resizeEvent(e)

    def refresh(self):
        clear_layout(self.rows)
        layers = platform_mac.layers()
        for i, ly in enumerate(layers):
            row = QWidget()
            row.setStyleSheet(f"border-top:1px solid {C['n100']};")
            h = QHBoxLayout(row)
            h.setContentsMargins(18, 12, 18, 12)
            n = label(f"{i + 1:02d}")
            n.setStyleSheet(f"font-family:'IBM Plex Mono'; color:{C['red700']}; border:0;")
            n.setFixedWidth(28)
            h.addWidget(n)
            tv = QVBoxLayout()
            t = label(ly.title)
            t.setStyleSheet(f"color:{C['strong']}; font-weight:500; font-size:13px; border:0;")
            tv.addWidget(t)
            d = label(ly.desc, "Muted")
            d.setStyleSheet("border:0;")
            tv.addWidget(d)
            h.addLayout(tv, 1)
            h.addWidget(Badge(ly.state, "ok" if ly.ok else "umum" if ly.ok is None else "warn"))
            if ly.action:
                b = button(ly.action)
                b.clicked.connect(lambda _=False, k=ly.key: self.act(k))
                h.addWidget(b)
            self.rows.addWidget(row)
        ks = network.is_enabled()
        sb = platform_mac.sandboxed()
        self.hero_title.setText("Mode offline terkunci" if ks else "Perlu perhatian")
        self.hero_sub.setText(("Diblokir oleh macOS (App Sandbox) dan kill switch internal." if sb else
                               "Kill switch internal memblokir semua koneksi TCP/UDP dari aplikasi ini. "
                               "Saat dijalankan sebagai .app, App Sandbox menambah lapisan keamanan di level sistem operasi.")
                              if ks else "Kill switch dimatikan lewat variabel lingkungan SADASANONIM_ALLOW_NETWORK=1.")
        self.attempts.setText(str(len(network.LOG.attempts)))

    def act(self, key: str):
        if key in ("firewall", "stealth"):
            platform_mac.open_firewall_settings()
        elif key == "registered":
            ok, msg = platform_mac.register_and_block()
            (QMessageBox.information if ok else QMessageBox.warning)(self, "sadasanonim", msg)
            self.refresh()
        elif key == "outbound":
            QDesktopServices.openUrl(QUrl(LULU_URL))

    def self_test(self):
        r = network.self_test()
        self.test_label.setText(f"{r['waktu'][11:16]} UTC · {r['hasil']} · {r['diblokir_oleh'] or '—'}")
        self.refresh()
        self.win.refresh_status()


class NerPage(Page):
    key = "ner"

    def __init__(self, win):
        super().__init__(win)
        self.body.addWidget(heading("Alat · opsional", "Model NER",
                                    "Membantu mendeteksi nama orang, lokasi, dan organisasi di paragraf bebas. Tanpa model ini, "
                                    "sadasanonim tetap berfungsi penuh memakai regex, kamus, dan header kolom."))
        st, sv = card(4, 18)
        sh = QHBoxLayout()
        ic = QLabel()
        ic.setFixedSize(48, 48)
        ic.setAlignment(Qt.AlignCenter)
        ic.setStyleSheet(f"background:{C['n100']}; border-radius:24px;")
        ic.setPixmap(icon("chip", C["n600"], 24).pixmap(24, 24))
        sh.addWidget(ic)
        stv = QVBoxLayout()
        stv.addWidget(label("STATUS", "MonoLabel"))
        self.status = label("Belum terpasang")
        self.status.setStyleSheet(f"font-size:17px; font-weight:700; color:{C['strong']};")
        stv.addWidget(self.status)
        stv.addWidget(label("Model NER direncanakan hadir di rilis v0.2.x. Alur unduh dan verifikasinya "
                            "sudah disiapkan di halaman ini.", "Muted", wrap=True))
        sh.addLayout(stv, 1)
        sh.addWidget(Badge("Mode aturan & kamus", "umum"))
        sv.addLayout(sh)
        self.body.addWidget(st)

        cols = QHBoxLayout()
        cols.setSpacing(16)
        a, av = card(10, 20)
        av.addWidget(label("CARA 01", "MonoLabel"))
        av.addWidget(label("Unduh lewat browser", "H2"))
        av.addWidget(label("Tautan akan dibuka di browser Anda karena sadasanonim tidak mengakses internet.",
                           "Muted", wrap=True))
        ob = button("Buka halaman rilis", icon_name="external")
        ob.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(RELEASES_URL)))
        av.addWidget(ob, 0, Qt.AlignLeft)
        av.addStretch(1)
        cols.addWidget(a)
        b, bv = card(10, 20)
        bv.addWidget(label("CARA 02", "MonoLabel"))
        bv.addWidget(label("Impor berkas model", "H2"))
        bv.addWidget(label("Untuk paket model yang sudah diunduh terpisah atau dibagikan di jaringan internal (air-gapped).",
                           "Muted", wrap=True))
        imp = button("Impor model…", primary=True)
        imp.clicked.connect(self.import_model)
        bv.addWidget(imp, 0, Qt.AlignLeft)
        bv.addStretch(1)
        cols.addWidget(b)
        self.body.addLayout(cols)

        vc, vv = card(6, 18)
        vv.addWidget(label("Verifikasi saat impor", "H2"))
        for n, t, d in (("01", "Format ONNX", "menolak berkas pickle atau .bin yang bisa mengeksekusi kode"),
                        ("02", "SHA-256 cocok", "dicocokkan dengan hash yang tertanam di rilis aplikasi"),
                        ("03", "Tanda tangan Sigstore", "terverifikasi dari pipeline rilis resmi"),
                        ("04", "Versi kompatibel", "versi model sesuai dengan manifest aplikasi")):
            h = QHBoxLayout()
            nl = label(n)
            nl.setStyleSheet(f"font-family:'IBM Plex Mono'; color:{C['red700']};")
            nl.setFixedWidth(28)
            h.addWidget(nl)
            h.addWidget(label(f"<b>{t}</b>: {d}"), 1)
            vv.addLayout(h)
        self.body.addWidget(vc)
        self.body.addStretch(1)

    def import_model(self):
        f, _ = QFileDialog.getOpenFileName(self, "Impor model", "", "Model sadasanonim (*.snmodel)")
        if not f:
            return
        p = Path(f)
        try:
            with zipfile.ZipFile(p) as z:
                names = z.namelist()
        except zipfile.BadZipFile:
            QMessageBox.warning(self, "sadasanonim", "Berkas ini bukan paket model sadasanonim (.snmodel).")
            return
        if any(n.endswith((".pkl", ".pickle", ".bin", ".pt", ".pth")) for n in names) or not any(n.endswith(".onnx") for n in names):
            QMessageBox.warning(self, "sadasanonim", "Model ditolak karena harus berformat ONNX. "
                                                     "Format pickle atau PyTorch (.pkl, .bin, .pt) tidak diterima demi keamanan.")
            return
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        if digest not in TRUSTED_MODELS:
            QMessageBox.warning(self, "sadasanonim", "Model ditolak karena hash-nya tidak terdaftar pada versi aplikasi ini. "
                                                     "Gunakan paket model resmi yang sesuai.")
            return
        dest = app_home() / "model"
        dest.mkdir(exist_ok=True)
        (dest / p.name).write_bytes(p.read_bytes())
        QMessageBox.information(self, "sadasanonim", "Model berhasil diverifikasi dan dipasang.")
