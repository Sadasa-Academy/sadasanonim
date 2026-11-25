"""Alat — pulihkan nilai asli dari vault ke berkas baru."""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QCheckBox, QFileDialog, QHBoxLayout, QLineEdit, QMessageBox, QVBoxLayout, QWidget

from ... import report
from ...engine import restore, sha256
from ...vault import Vault, VaultError
from ..app import Page
from ..theme import C
from ..widgets import Badge, button, card, clear_layout, heading, label, note


class PulihkanPage(Page):
    key = "pulihkan"

    def __init__(self, win):
        super().__init__(win)
        self.body.addWidget(heading("Alat", "Pulihkan data dari vault",
                                    "Mengembalikan data asli pada berkas hasil pseudonimisasi. Hasilnya selalu "
                                    "disimpan sebagai berkas baru."))
        cols = QHBoxLayout()
        cols.setSpacing(16)
        steps, sv = card(0, 0)
        self.file_edit = self._step(sv, "01", "Berkas anonim", "Pilih…", self._pick_file)
        self.vault_edit = self._step(sv, "02", "Vault", "Pilih…", self._pick_vault)
        self.hash_badge = Badge("", "umum")
        self.hash_badge.hide()
        sv.itemAt(sv.count() - 1).widget().layout().itemAt(1).layout().addWidget(self.hash_badge)

        s3 = self._step_box(sv, "03", "Password vault")
        row = QHBoxLayout()
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        self.pw.setMaximumWidth(340)
        row.addWidget(self.pw)
        open_btn = button("Buka vault")
        open_btn.clicked.connect(self.open_vault)
        row.addWidget(open_btn)
        row.addStretch(1)
        s3.addLayout(row)

        s4 = self._step_box(sv, "04", "Kategori yang dipulihkan")
        self.cat_box = QVBoxLayout()
        s4.addLayout(self.cat_box)
        s4.addWidget(label("Kategori yang memakai redaksi, masking, atau generalisasi tidak bisa dipulihkan.", "Muted"))
        inner = QWidget()
        il = QVBoxLayout(inner)
        il.setContentsMargins(20, 0, 20, 20)
        il.addWidget(note("Proses ini mengembalikan Data Pribadi asli. Pastikan Anda punya dasar hukum yang sah "
                          "untuk memprosesnya. Aktivitas pemulihan tercatat di log audit tanpa menyimpan isi datanya.", "warn"))
        bh = QHBoxLayout()
        bh.addStretch(1)
        self.go_btn = button("Pulihkan ke berkas baru", primary=True)
        self.go_btn.setEnabled(False)
        self.go_btn.clicked.connect(self.run)
        bh.addWidget(self.go_btn)
        il.addLayout(bh)
        sv.addWidget(inner)
        cols.addWidget(steps, 3)

        log, lv = card(6, 18)
        lv.addWidget(label("Log pemulihan", "H2"))
        lv.addWidget(label("Tanpa nilai data pribadi", "Muted"))
        self.log_box = QVBoxLayout()
        lv.addLayout(self.log_box)
        lv.addStretch(1)
        log.setMaximumWidth(380)
        cols.addWidget(log, 2, Qt.AlignTop)
        self.body.addLayout(cols)
        self.body.addStretch(1)
        self.vault: Vault | None = None
        self.checks: dict[str, QCheckBox] = {}

    def _step_box(self, parent, num, title) -> QVBoxLayout:
        w = QWidget()
        w.setStyleSheet(f"QWidget#Step {{ border-top: 1px solid {C['n100']}; }}")
        w.setObjectName("Step")
        h = QHBoxLayout(w)
        h.setContentsMargins(20, 16, 20, 16)
        h.setSpacing(16)
        n = label(num)
        n.setFixedSize(34, 26)
        n.setAlignment(Qt.AlignCenter)
        n.setStyleSheet(f"background:{C['red']}; color:white; border-radius:13px; font-family:'IBM Plex Mono'; font-size:12px;")
        h.addWidget(n, 0, Qt.AlignTop)
        v = QVBoxLayout()
        v.setSpacing(8)
        t = label(title)
        t.setStyleSheet(f"font-size:14px; font-weight:700; color:{C['strong']};")
        v.addWidget(t)
        h.addLayout(v, 1)
        parent.addWidget(w)
        return v

    def _step(self, parent, num, title, btn_text, cb) -> QLineEdit:
        v = self._step_box(parent, num, title)
        row = QHBoxLayout()
        e = QLineEdit()
        e.setReadOnly(True)
        row.addWidget(e, 1)
        b = button(btn_text)
        b.clicked.connect(cb)
        row.addWidget(b)
        v.addLayout(row)
        extra = QHBoxLayout()
        v.addLayout(extra)
        return e

    def refresh(self):
        clear_layout(self.log_box)
        entries = []
        try:
            for line in report.audit_log_path().read_text(encoding="utf-8").splitlines():
                rec = json.loads(line)
                if rec.get("peristiwa") == "pemulihan":
                    entries.append(rec)
        except (OSError, ValueError):
            pass
        for rec in reversed(entries[-8:]):
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 8, 0, 8)
            bl.setSpacing(2)
            t = label(rec.get("berkas", ""))
            t.setStyleSheet(f"color:{C['strong']}; font-weight:500; font-size:12px;")
            bl.addWidget(t)
            ok = rec.get("hash_cocok") is not False
            bl.addWidget(label(f"{rec.get('waktu', '')[:16].replace('T', ' ')} · {rec.get('nilai_dipulihkan', 0)} nilai"
                               + ("" if ok else " · hash tidak cocok"), "Muted"))
            self.log_box.addWidget(box)
        if not entries:
            self.log_box.addWidget(label("Belum ada riwayat pemulihan.", "Muted"))

    def _pick_file(self):
        f, _ = QFileDialog.getOpenFileName(self, "Berkas anonim", "", "Dokumen (*.docx *.xlsx *.xlsm *.csv *.tsv *.txt *.md *.json *.jsonl)")
        if f:
            self.file_edit.setText(f)
            self._check_hash()

    def _pick_vault(self):
        f, _ = QFileDialog.getOpenFileName(self, "Vault", "", "Vault sadasanonim (*.snvault)")
        if f:
            self.vault_edit.setText(f)
            self.vault = None
            self._check_hash()

    def _check_hash(self):
        fp, vp = self.file_edit.text(), self.vault_edit.text()
        if not (fp and vp):
            return
        try:
            hdr = Vault.read_header(Path(vp))
        except (VaultError, OSError) as exc:
            self.hash_badge.setText(str(exc))
            self.hash_badge.set_kind("spes")
            self.hash_badge.show()
            return
        exp = (hdr.get("berkas") or {}).get(Path(fp).name)
        if exp is None:
            self.hash_badge.setText("Berkas tidak tercatat di vault ini")
            self.hash_badge.set_kind("warn")
        elif exp == sha256(Path(fp)):
            self.hash_badge.setText(f"Hash berkas cocok dengan vault · dibuat {hdr.get('dibuat', '')[:10]}")
            self.hash_badge.set_kind("ok")
        else:
            self.hash_badge.setText("Isi berkas sudah berubah sejak disamarkan (hash tidak cocok)")
            self.hash_badge.set_kind("warn")
        self.hash_badge.show()

    def open_vault(self):
        vp = self.vault_edit.text()
        if not vp:
            QMessageBox.information(self, "sadasanonim", "Pilih berkas vault dulu.")
            return
        try:
            self.vault = Vault.open(Path(vp), self.pw.text())
        except VaultError as exc:
            QMessageBox.warning(self, "sadasanonim", str(exc))
            return
        finally:
            self.pw.clear()
        clear_layout(self.cat_box)
        counts: dict[str, int] = {}
        for e in self.vault.entries.values():
            counts[e.category_id] = counts.get(e.category_id, 0) + 1
        cats = self.state.settings.categories()
        self.checks = {}
        for cid, n in sorted(counts.items(), key=lambda x: -x[1]):
            cb = QCheckBox(f"{cats[cid].nama if cid in cats else cid}  ·  {n} nilai")
            cb.setChecked(True)
            self.checks[cid] = cb
            self.cat_box.addWidget(cb)
        self.go_btn.setEnabled(bool(self.checks) and bool(self.file_edit.text()))

    def run(self):
        if not self.vault or not self.file_edit.text():
            return
        src = Path(self.file_edit.text())
        default = src.parent / "hasil_pulih"
        d = QFileDialog.getExistingDirectory(self, "Pilih folder tujuan hasil pemulihan", str(default.parent))
        if not d:
            return
        cats = {cid for cid, cb in self.checks.items() if cb.isChecked()}
        try:
            res = restore(src, self.vault, Path(d), cats)
        except Exception as exc:  # noqa: BLE001
            from ...engine import _safe_error
            QMessageBox.warning(self, "sadasanonim", _safe_error(exc))
            return
        total = sum(res.restored.values())
        report.audit("pemulihan", berkas=src.name, nilai_dipulihkan=total, kategori=sorted(res.restored),
                     hash_cocok=res.hash_match, antarmuka="gui")
        self.vault = None
        self.go_btn.setEnabled(False)
        self.refresh()
        if QMessageBox.information(self, "sadasanonim", f"{total} nilai berhasil dipulihkan ke {res.output.name}.",
                                   QMessageBox.Open | QMessageBox.Ok) == QMessageBox.Open:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(res.output.parent)))
