"""Langkah 05 — laporan audit (tanpa nilai data pribadi)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPixmap, QTextDocument
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ... import report
from ..app import Page
from ..theme import ASSETS, MONO, C
from ..widgets import Badge, button, card, clear_layout, heading, icon, label


class Bars(QWidget):
    """Batang horizontal sederhana: emas = umum, merah = spesifik, arang = ISO (urutan warna grafik SADASA)."""

    def __init__(self):
        super().__init__()
        self.rows: list[tuple[str, int, str]] = []
        self.setMinimumHeight(60)

    def set_rows(self, rows):
        self.rows = rows
        self.setMinimumHeight(max(60, 26 * len(rows) + 8))
        self.update()

    def paintEvent(self, _):
        if not self.rows:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        mx = max(n for _, n, _ in self.rows) or 1
        w = self.width()
        lw, nw = 190, 54
        for i, (name, n, kind) in enumerate(self.rows):
            y = 4 + i * 26
            p.setPen(QColor(C["strong"]))
            p.drawText(QRectF(0, y, lw - 8, 20), Qt.AlignVCenter | Qt.AlignLeft, name)
            bw = (w - lw - nw - 8) * n / mx
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(C["n100"]))
            p.drawRect(QRectF(lw, y + 6, w - lw - nw - 8, 9))
            p.setBrush(QColor({"spes": C["red"], "iso": C["charcoal"]}.get(kind, C["gold"])))
            p.drawRect(QRectF(lw, y + 6, max(bw, 2), 9))
            p.setPen(QColor(C["strong"]))
            f = p.font()
            f.setFamily(MONO)
            p.setFont(f)
            p.drawText(QRectF(w - nw, y, nw, 20), Qt.AlignVCenter | Qt.AlignRight, f"{n:,}".replace(",", "."))
            f.setFamily(self.font().family())
            p.setFont(f)
        p.end()


class LaporanPage(Page):
    key = "laporan"

    def __init__(self, win):
        super().__init__(win)
        top = QHBoxLayout()
        top.addWidget(heading("Langkah 05 dari 05", "Laporan audit"), 1)
        self.html_btn = button("Buka laporan HTML")
        self.html_btn.clicked.connect(self.open_html)
        self.pdf_btn = button("Ekspor PDF", primary=True)
        self.pdf_btn.clicked.connect(self.export_pdf)
        top.addWidget(self.html_btn, 0, Qt.AlignBottom)
        top.addWidget(self.pdf_btn, 0, Qt.AlignBottom)
        self.body.addLayout(top)

        self.banner = QFrame()
        self.banner.setObjectName("InkBanner")
        bh = QHBoxLayout(self.banner)
        bh.setContentsMargins(20, 16, 20, 16)
        circ = QLabel()
        circ.setFixedSize(40, 40)
        circ.setAlignment(Qt.AlignCenter)
        circ.setStyleSheet(f"background:{C['gold']}; border-radius:20px;")
        circ.setPixmap(icon("check", C["ink"], 20).pixmap(20, 20))
        bh.addWidget(circ)
        bt = QVBoxLayout()
        self.banner_title = label("")
        self.banner_title.setStyleSheet("font-size:16px; font-weight:700; color:white;")
        self.banner_sub = label("")
        self.banner_sub.setStyleSheet(f"font-size:12px; color:{C['ink_muted']};")
        bt.addWidget(self.banner_title)
        bt.addWidget(self.banner_sub)
        bh.addLayout(bt, 1)
        ring = QLabel()
        ring.setPixmap(QPixmap(str(ASSETS / "ring.png")).scaled(120, 120, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        ring.setStyleSheet("opacity:0.4;")
        self.folder_btn = button("Buka folder hasil", obj="Ghost")
        self.folder_btn.clicked.connect(self.open_folder)
        bh.addWidget(self.folder_btn)
        self.body.addWidget(self.banner)

        kp = QHBoxLayout()
        kp.setSpacing(12)
        self.kpi = {}
        for key, text, color in (("temuan_diproses", "TEMUAN DIPROSES", C["strong"]), ("data_spesifik", "DATA SPESIFIK", C["red700"]),
                                 ("data_umum", "DATA UMUM", C["strong"]), ("sisa_setelah_verifikasi", "SISA SETELAH VERIFIKASI", C["ok_ink"])):
            f, v = card(4, 16)
            v.addWidget(label(text, "MonoLabel"))
            val = label("0", "Kpi")
            val.setStyleSheet(f"color:{color};")
            v.addWidget(val)
            self.kpi[key] = val
            kp.addWidget(f)
        self.body.addLayout(kp)

        mid = QHBoxLayout()
        mid.setSpacing(16)
        bc, bv = card(10, 18)
        bv.addWidget(label("Temuan per kategori", "H2"))
        self.bars = Bars()
        bv.addWidget(self.bars)
        leg = label(f"<span style='color:{C['gold']}'>■</span> Umum &nbsp; <span style='color:{C['red']}'>■</span> Spesifik "
                    f"&nbsp; <span style='color:{C['charcoal']}'>■</span> ISO 27001", "Muted")
        leg.setTextFormat(Qt.RichText)
        bv.addWidget(leg)
        bv.addStretch(1)
        mid.addWidget(bc, 3)
        cc, cv = card(8, 18)
        cv.addWidget(label("Pemeriksaan keamanan", "H2"))
        self.controls = QGridLayout()
        self.controls.setVerticalSpacing(8)
        cv.addLayout(self.controls)
        cv.addStretch(1)
        mid.addWidget(cc, 2)
        self.body.addLayout(mid)

        ic, iv = card(8, 18)
        ih = QHBoxLayout()
        ih.addWidget(label("Berkas & integritas", "H2"))
        ih.addStretch(1)
        ih.addWidget(label("Laporan ini tidak memuat data pribadi, hanya kategori, jumlah, dan hash berkas.", "Muted"))
        iv.addLayout(ih)
        self.files = QTableWidget(0, 5)
        self.files.setHorizontalHeaderLabels(["HASIL", "TEMUAN", "SISA", "SHA-256 ASLI", "SHA-256 HASIL"])
        self.files.verticalHeader().hide()
        self.files.setShowGrid(False)
        self.files.setEditTriggers(QTableWidget.NoEditTriggers)
        self.files.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.files.setMinimumHeight(140)
        iv.addWidget(self.files)
        self.notes = label("", "Muted", wrap=True)
        iv.addWidget(self.notes)
        self.body.addWidget(ic)
        self.empty = label("Belum ada laporan. Selesaikan dulu langkah 04 (Simpan & vault).", "Lead")
        self.body.addWidget(self.empty)

    def refresh(self):
        rep = self.state.report
        has = rep is not None
        for w in (self.banner, self.html_btn, self.pdf_btn):
            w.setVisible(has)
        self.empty.setVisible(not has)
        if not has:
            return
        s = rep["ringkasan"]
        self.banner_title.setText(f"{s['berhasil']} dari {s['berkas']} berkas selesai disamarkan")
        self.banner_sub.setText(("Verifikasi ulang tidak menemukan sisa data pribadi." if not s["sisa_setelah_verifikasi"] else
                                 f"Ada {s['sisa_setelah_verifikasi']} sisa temuan yang perlu diperiksa di tabel bawah.")
                                + f" · Status hukum: {s['status_hukum']}")
        for k, w in self.kpi.items():
            w.setText(f"{s[k]:,}".replace(",", "."))
        cats = rep["kategori"]
        rows = []
        for cid, n in list(s["per_kategori"].items())[:10]:
            c = cats.get(cid, {})
            kind = "spes" if c.get("klasifikasi") == "spesifik" else "iso" if c.get("klasifikasi") == "iso" else "umum"
            rows.append((c.get("nama", cid), n, kind))
        self.bars.set_rows(rows)
        clear_layout(self.controls)
        st = rep["keamanan"]["self_test_jaringan"]
        items = [
            ("ok" if st["hasil"] == "LULUS" else "warn", st["hasil"].title(), "Uji isolasi jaringan",
             f"Diblokir oleh {st['diblokir_oleh'] or '-'} · ISO 27001 A.8.20"),
            ("ok" if not s["sisa_setelah_verifikasi"] else "warn", "Lulus" if not s["sisa_setelah_verifikasi"] else "Tinjau",
             f"Verifikasi ulang: {s['sisa_setelah_verifikasi']} sisa temuan", "Pemindaian ulang dengan aturan yang sama"),
            ("ok", "Selesai", "Metadata dibersihkan",
             f"{sum(len(f['metadata_dibersihkan']) for f in rep['berkas'])} properti · ISO 27001 A.8.10"),
            ("warn" if s["vault"] else "ok", "Pseudonim" if s["vault"] else "Satu arah", "Status hukum hasil",
             "Tetap Data Pribadi selama vault masih ada" if s["vault"] else "Anonim permanen, tanpa vault pemulihan"),
            ("warn" if s["kolom_berpotensi_pengenal"] else "ok", str(s["kolom_berpotensi_pengenal"]),
             "Kolom mirip ID unik belum disamarkan", "Lihat inventaris kolom di laporan HTML"),
        ]
        for i, (kind, state, title, sub) in enumerate(items):
            self.controls.addWidget(Badge(state, kind), i, 0, Qt.AlignTop)
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.setSpacing(0)
            t = label(title)
            t.setStyleSheet(f"color:{C['strong']}; font-weight:500; font-size:13px;")
            bl.addWidget(t)
            bl.addWidget(label(sub, "Muted"))
            self.controls.addWidget(box, i, 1)
        self.files.setRowCount(len(rep["berkas"]))
        notes = []
        for r, f in enumerate(rep["berkas"]):
            vals = [f["berkas_hasil"] or f"Gagal: {f['galat'] or 'tidak bisa diproses'}", str(f["temuan_diproses"]),
                    str(len(f["sisa_setelah_verifikasi"])), (f["sha256_asli"] or "")[:16] + "…",
                    ((f["sha256_hasil"] or "")[:16] + "…") if f["sha256_hasil"] else "—"]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c >= 1:
                    it.setFont(self._mono())
                self.files.setItem(r, c, it)
            notes += [f"{f['berkas_asli']}: {n}" for n in f["catatan"]]
        self.files.resizeColumnsToContents()
        self.files.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.notes.setText("Catatan: " + " · ".join(notes) if notes else "")

    def _mono(self):
        from PySide6.QtGui import QFont
        return QFont(MONO, 10)

    def open_folder(self):
        if self.state.output_dir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.state.output_dir)))

    def open_html(self):
        if self.state.output_dir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.state.output_dir / "laporan_audit.html")))

    def export_pdf(self):
        from PySide6.QtGui import QPageLayout, QPageSize
        from PySide6.QtPrintSupport import QPrinter
        rep = self.state.report
        if not rep:
            return
        default = str((self.state.output_dir or Path.home()) / "laporan_audit.pdf")
        f, _ = QFileDialog.getSaveFileName(self, "Ekspor laporan PDF", default, "PDF (*.pdf)")
        if not f:
            return
        doc = QTextDocument()
        doc.setHtml(report.render_html(rep))
        pr = QPrinter(QPrinter.HighResolution)
        pr.setOutputFormat(QPrinter.PdfFormat)
        pr.setOutputFileName(f)
        pr.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, pr.pageLayout().margins()))
        doc.print_(pr)
        QMessageBox.information(self, "sadasanonim", "Laporan PDF berhasil disimpan.")
