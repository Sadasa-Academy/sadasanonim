"""Langkah 04 — lokasi hasil, opsi pembersihan, vault pemulihan, lalu proses."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from ... import access, report
from ...vault import MIN_PASSWORD, VaultError, check_password, password_strength
from ..app import Page
from ..theme import C
from ..widgets import Switch, button, card, clear_layout, heading, label, note
from .profil import TECH_LABEL


class FolderDrop(QLineEdit):
    """Kolom folder yang juga menerima folder diseret dari Finder (jalur izin kedua di App Sandbox)."""

    def __init__(self, on_folder):
        super().__init__()
        self.on_folder = on_folder
        self.setReadOnly(True)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, e):
        urls = e.mimeData().urls() if e.mimeData().hasUrls() else []
        if len(urls) == 1 and urls[0].isLocalFile() and Path(urls[0].toLocalFile()).is_dir():
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        self.dragEnterEvent(e)

    def dropEvent(self, e):
        self.on_folder(Path(e.mimeData().urls()[0].toLocalFile()))
        e.acceptProposedAction()


class SimpanPage(Page):
    key = "simpan"

    def __init__(self, win):
        super().__init__(win)
        self.body.addWidget(heading("Langkah 04 dari 05", "Simpan hasil"))
        cols = QHBoxLayout()
        cols.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(16)

        out, ov = card(12, 20)
        ov.addWidget(label("Berkas output", "H2"))
        ov.addWidget(label("Folder output"))
        row = QHBoxLayout()
        self.out_path = FolderDrop(self._set_out)
        self.out_path.setToolTip("Klik Ganti… atau seret folder dari Finder ke sini")
        row.addWidget(self.out_path, 1)
        pick = button("Ganti…")
        pick.clicked.connect(self._pick_out)
        row.addWidget(pick)
        ov.addLayout(row)
        grid = QGridLayout()
        grid.addWidget(label("Akhiran nama berkas"), 0, 0)
        self.suffix = QLineEdit(self.state.settings.suffix)
        self.suffix.textChanged.connect(lambda t: setattr(self.state.settings, "suffix", t or "_anon"))
        grid.addWidget(self.suffix, 1, 0)
        ov.addLayout(grid)
        self.opt_meta = QCheckBox("Bersihkan metadata (penulis, perusahaan, komentar, revisi, properti kustom, thumbnail)")
        self.opt_img = QCheckBox("Ganti gambar di dalam dokumen dengan placeholder “GAMBAR DIHAPUS”")
        self.opt_tc = QCheckBox("Terapkan tracked changes agar teks yang sudah dihapus tidak ikut terbawa")
        verify = QCheckBox("Verifikasi otomatis: pindai ulang berkas hasil setelah diproses (selalu aktif)")
        verify.setChecked(True)
        verify.setEnabled(False)
        for cb, attr in ((self.opt_meta, "scrub_metadata"), (self.opt_img, "remove_images"),
                         (self.opt_tc, "accept_tracked_changes")):
            cb.toggled.connect(lambda on, a=attr: self._opt(a, on))
            ov.addWidget(cb)
        ov.addWidget(verify)
        ov.addWidget(label("Jika opsi pembersihan diubah, berkas akan dipindai ulang otomatis saat diproses.", "Muted"))
        left.addWidget(out)

        vault, vv = card(14, 20)
        vh = QHBoxLayout()
        vt = QVBoxLayout()
        vt.addWidget(label("Vault pemulihan (.snvault)", "H2"))
        vt.addWidget(label("Menyimpan pemetaan nilai asli dan nilai samaran dengan enkripsi AES-256-GCM dan kunci Argon2id.",
                           "Muted", wrap=True))
        vh.addLayout(vt, 1)
        self.vault_switch = Switch(self.state.vault_enabled)
        self.vault_switch.toggled.connect(self._vault_toggled)
        vh.addWidget(self.vault_switch, 0, Qt.AlignTop)
        vv.addLayout(vh)
        self.vault_box = QWidget()
        vb = QVBoxLayout(self.vault_box)
        vb.setContentsMargins(0, 0, 0, 0)
        vb.setSpacing(10)
        self.rev_label = label("", "Muted", wrap=True)
        vb.addWidget(self.rev_label)
        vb.addWidget(label("Lokasi vault"))
        vr = QHBoxLayout()
        self.vault_path = QLineEdit()
        self.vault_path.setReadOnly(True)
        vr.addWidget(self.vault_path, 1)
        vpick = button("Ganti…")
        vpick.clicked.connect(self._pick_vault)
        vr.addWidget(vpick)
        vb.addLayout(vr)
        self.sep_label = label("", "Muted")
        vb.addWidget(self.sep_label)
        pg = QGridLayout()
        pg.addWidget(label("Password vault"), 0, 0)
        pg.addWidget(label("Ulangi password"), 0, 1)
        self.pw1, self.pw2 = QLineEdit(), QLineEdit()
        for i, w in enumerate((self.pw1, self.pw2)):
            w.setEchoMode(QLineEdit.Password)
            w.textChanged.connect(self._strength)
            pg.addWidget(w, 1, i)
        vb.addLayout(pg)
        sh = QHBoxLayout()
        self.bars = []
        for _ in range(4):
            b = QFrame()
            b.setFixedSize(46, 6)
            self.bars.append(b)
            sh.addWidget(b)
        self.strength_label = label("", "Muted")
        sh.addWidget(self.strength_label)
        sh.addStretch(1)
        vb.addLayout(sh)
        vb.addWidget(note("<b>Status hukum: pseudonim.</b> Selama vault masih ada, berkas hasil tetap tergolong Data Pribadi "
                          "menurut UU PDP. Karena vault berisi data asli, simpan di tempat terpisah dari berkas hasil dan jaga "
                          "seketat data pribadi spesifik. Password tidak disimpan di mana pun; jika lupa, vault tidak bisa dibuka kembali.", "warn"))
        vv.addWidget(self.vault_box)
        self.oneway = note("<b>Anonimisasi permanen (satu arah).</b> Tidak ada pemetaan nilai yang disimpan, sehingga data asli "
                           "tidak bisa dikembalikan lagi.", "ok")
        vv.addWidget(self.oneway)
        left.addWidget(vault)
        left.addStretch(1)
        lw = QWidget()
        lw.setLayout(left)
        cols.addWidget(lw, 3)

        summ, sv = card(10, 20)
        sv.addWidget(label("Ringkasan", "H2"))
        self.summary_grid = QGridLayout()
        self.summary_grid.setVerticalSpacing(8)
        sv.addLayout(self.summary_grid)
        sv.addSpacing(6)
        sv.addWidget(label("TEKNIK", "MonoLabel"))
        self.tech_grid = QGridLayout()
        sv.addLayout(self.tech_grid)
        sv.addStretch(1)
        self.go_btn = button("Anonimkan", primary=True)
        self.go_btn.clicked.connect(self.process)
        sv.addWidget(self.go_btn)
        back = button("Kembali ke tinjauan")
        back.clicked.connect(lambda: self.win.go("tinjau"))
        sv.addWidget(back)
        summ.setMaximumWidth(340)
        cols.addWidget(summ, 2, Qt.AlignTop)
        self.body.addLayout(cols)

    # ── isi ─────────────────────────────────────────────────────────────────
    def refresh(self):
        from .. import platform_mac
        s = self.state.settings
        st = self.state
        if platform_mac.sandboxed():
            # Di App Sandbox, aplikasi hanya boleh menulis ke lokasi yang dipilih pengguna lewat dialog.
            if not getattr(st, "_picked_out", False):
                st.output_dir = None
            if not getattr(st, "_picked_vault", False):
                st.vault_path = None
        else:
            if not st.output_dir and st.files:
                st.output_dir = st.files[0].parent / "hasil_anonim"
            if not st.vault_path:
                st.vault_path = Path.home() / "sadasanonim-vault" / "sesi.snvault"
        self.out_path.setText(str(st.output_dir or ""))
        self.out_path.setPlaceholderText("Pilih folder output…")
        self.vault_path.setText(str(st.vault_path or ""))
        self.vault_path.setPlaceholderText("Pilih lokasi vault (disarankan di luar folder output)…")
        for cb, v in ((self.opt_meta, s.scrub_metadata), (self.opt_img, s.remove_images), (self.opt_tc, s.accept_tracked_changes)):
            cb.blockSignals(True)
            cb.setChecked(v)
            cb.blockSignals(False)
        self._vault_toggled(self.vault_switch.isChecked())
        self._separation()
        cats = s.categories()
        rev = [c.nama for cid, c in cats.items() if cid not in s.disabled and s.is_reversible(cid)]
        self.rev_label.setText("Kategori yang bisa dipulihkan: " + (", ".join(rev) if rev else "tidak ada"))
        self._summary()
        self._strength()

    def _summary(self):
        for grid in (self.summary_grid, self.tech_grid):
            clear_layout(grid)
        sess = self.state.session
        ok = self.state.ok_results
        cats = self.state.settings.categories()
        total = spes = 0
        tech: dict[str, int] = {}
        if sess:
            for r in ok:
                for fs in r.effective.values():
                    for f in fs:
                        if sess.pipeline.auto_accept(f):
                            total += 1
                            spes += cats[f.category_id].spesifik
                            t = f.technique or sess.settings.technique_for(f.category_id)
                            tech[t] = tech.get(t, 0) + 1
        rows = [("Berkas", str(len(ok))), ("Temuan yang diproses", f"{total:,}".replace(",", ".")),
                ("Data spesifik", f"{spes:,}".replace(",", ".")),
                ("Profil", " + ".join({"uu_pdp": "UU PDP", "iso27001": "ISO"}.get(p, p) for p in self.state.settings.profiles)),
                ("Vault", "Aktif (bisa dipulihkan)" if self.vault_switch.isChecked() else "Tidak aktif")]
        for i, (k, v) in enumerate(rows):
            self.summary_grid.addWidget(label(k, "Muted"), i, 0)
            val = label(v)
            val.setAlignment(Qt.AlignRight)
            val.setStyleSheet(f"color:{C['strong']}; font-weight:500;")
            self.summary_grid.addWidget(val, i, 1)
        for i, (t, n) in enumerate(sorted(tech.items(), key=lambda x: -x[1])):
            self.tech_grid.addWidget(label(TECH_LABEL[t]), i, 0)
            val = label(f"{n:,}".replace(",", "."), "Mono")
            val.setAlignment(Qt.AlignRight)
            self.tech_grid.addWidget(val, i, 1)
        self.go_btn.setText(f"Anonimkan {len(ok)} berkas")
        self.go_btn.setEnabled(bool(ok))

    def _opt(self, attr, on):
        setattr(self.state.settings, attr, on)
        self._rescan_needed = True

    def _vault_toggled(self, on: bool):
        self.state.vault_enabled = on
        self.vault_box.setVisible(on)
        self.oneway.setVisible(not on)
        self._summary()

    def _pick_out(self):
        d = QFileDialog.getExistingDirectory(self, "Folder output", str(self.state.output_dir or ""))
        if d:
            self._set_out(Path(d))

    def _set_out(self, d: Path) -> None:
        if not access.can_write_dir(d):
            QMessageBox.warning(
                self, "sadasanonim",
                f"Sistem tidak mengizinkan sadasanonim menulis ke folder “{d.name}”.\n\n"
                "Biasanya ini terjadi karena jendela pemilih tidak memakai dialog Finder bawaan macOS. "
                "Coba seret folder tujuan langsung dari Finder ke kolom folder output, atau pilih folder lain. "
                "Jika masalahnya berlanjut, tutup aplikasi lalu restart Mac.")
            return
        self.state.output_dir = d
        self.state._picked_out = True
        self.out_path.setText(str(d))
        self._separation()

    def _pick_vault(self):
        f, _ = QFileDialog.getSaveFileName(self, "Lokasi vault", str(self.state.vault_path or "sesi.snvault"),
                                           "Vault sadasanonim (*.snvault)")
        if f:
            if not f.endswith(".snvault"):
                f += ".snvault"
            if not access.can_write_file(Path(f)):
                QMessageBox.warning(self, "sadasanonim", access.permission_message(f, writing=True))
                return
            self.state.vault_path = Path(f)
            self.state._picked_vault = True
            self.vault_path.setText(f)
            self._separation()

    def _separation(self) -> bool:
        vp, od = self.state.vault_path, self.state.output_dir
        if not (vp and od):
            self.sep_label.setText("")
            return True
        same = bool(vp and od and (od.resolve() == vp.parent.resolve() or od.resolve() in vp.resolve().parents))
        self.sep_label.setText("⚠ Vault berada di dalam folder output. Sebaiknya simpan di lokasi terpisah (misalnya USB terenkripsi)."
                               if same else "✓ Terpisah dari folder output")
        self.sep_label.setStyleSheet(f"color:{C['warn_ink'] if same else C['ok_ink']}; font-size:12px;")
        return not same

    def _strength(self):
        pw = self.pw1.text()
        score = password_strength(pw) if pw else 0
        colors = [C["red"], C["gold600"], C["ok"], C["ok"]]
        for i, b in enumerate(self.bars):
            b.setStyleSheet(f"background:{colors[min(score, 4) - 1] if i < score else C['n200']}; border-radius:3px;")
        text = {0: f"minimal {MIN_PASSWORD} karakter", 1: "Lemah", 2: "Cukup", 3: "Kuat", 4: "Sangat kuat"}[score]
        if pw and self.pw2.text() and self.pw2.text() != pw:
            text += " · konfirmasi password belum cocok"
        self.strength_label.setText(text)

    # ── proses ──────────────────────────────────────────────────────────────
    def process(self):
        st = self.state
        sess = st.session
        if not sess:
            QMessageBox.information(self, "sadasanonim", "Pindai berkas dulu sebelum memproses.")
            return
        if not st.output_dir:
            QMessageBox.information(self, "sadasanonim", "Pilih folder output dulu.")
            return
        pw = None
        if self.vault_switch.isChecked():
            if not st.vault_path:
                QMessageBox.information(self, "sadasanonim", "Pilih lokasi penyimpanan vault dulu.")
                return
            pw = self.pw1.text()
            if pw != self.pw2.text():
                QMessageBox.warning(self, "sadasanonim", "Konfirmasi password vault tidak cocok. Periksa kembali kedua kolom password.")
                return
            try:
                check_password(pw)
            except VaultError as exc:
                QMessageBox.warning(self, "sadasanonim", str(exc))
                return
            if not self._separation():
                if QMessageBox.question(self, "sadasanonim", "Vault berada di dalam folder output, padahal sebaiknya dipisah. Tetap lanjutkan?") \
                        != QMessageBox.Yes:
                    return
        out_dir, vault = st.output_dir, (st.vault_path if pw else None)
        # cek izin sebelum memulai — pemrosesan berkas besar bisa makan beberapa menit
        if not access.can_write_dir(out_dir):
            QMessageBox.warning(self, "sadasanonim", access.permission_message(out_dir, writing=True)
                                + " Anda juga bisa menyeret folder output langsung dari Finder ke kolomnya.")
            return
        if vault and not access.can_write_file(vault):
            QMessageBox.warning(self, "sadasanonim", access.permission_message(vault, writing=True))
            return
        # opsi pembersihan berubah setelah pindai → pindai ulang dengan rencana & keputusan yang sama
        needs_rescan = getattr(self, "_rescan_needed", False) or sess.applied
        if needs_rescan:
            unreadable = [r.source for r in sess.results if r.doc and not access.can_read(r.source)]
            if unreadable:
                QMessageBox.warning(self, "sadasanonim", access.permission_message(unreadable[0]))
                return

        def job(progress):
            nonlocal sess
            sess.progress = progress
            if needs_rescan:
                from ...engine import Session
                old = sess
                new = Session(st.settings, progress=progress)
                new.transformer = old.transformer if not old.applied else new.transformer
                new.overrides = dict(old.overrides)
                plans = {r.source: (r.plan, r.manual) for r in old.results}
                new.scan([r.source for r in old.results])
                for r in new.results:
                    if r.source in plans and r.doc:
                        r.plan, r.manual = plans[r.source]
                        new.evaluate(r)
                st.session = sess = new
            sess.apply(out_dir, vault, pw)
            rep = report.build(sess)
            report.write_html(rep, out_dir / "laporan_audit.html")
            report.write_json(rep, out_dir / "laporan_audit.json")
            summ = sess.summary()
            report.audit("anonimisasi", berkas=summ["berkas"], berhasil=summ["berhasil"], temuan=summ["temuan_diproses"],
                         spesifik=summ["data_spesifik"], vault=summ["vault"], profil=summ["profil"], antarmuka="gui")
            return rep

        def done(rep):
            self.pw1.clear()
            self.pw2.clear()
            self._rescan_needed = False
            st.report = rep
            st.save_prefs()
            st.report_changed.emit()
            self.win.go("laporan")
        self.win.run_job("Menganonimkan berkas", job, done, on_cancel=lambda: st.session.cancel())
