"""Langkah 01 — memilih berkas (tarik & lepas, berkas, atau folder)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ... import access
from ...adapters import LEGACY, find_soffice, supported_extensions
from ..app import Page
from ..theme import C
from ..widgets import Badge, button, heading, icon, label

KIND = {".docx": "Word", ".dotx": "Word", ".docm": "Word (makro)", ".xlsx": "Excel", ".xlsm": "Excel (makro)",
        ".xltx": "Excel", ".csv": "CSV", ".tsv": "TSV", ".txt": "Teks", ".md": "Markdown", ".json": "JSON",
        ".jsonl": "JSON Lines", ".ndjson": "JSON Lines", ".doc": "Word lama", ".xls": "Excel lama", ".rtf": "RTF",
        ".odt": "OpenDocument", ".ods": "OpenDocument"}


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{int(n)} B" if unit == "B" else f"{n:.1f} {unit}".replace(".", ",")
        n /= 1024
    return ""


class DropZone(QFrame):
    def __init__(self, on_drop):
        super().__init__()
        self.setObjectName("Drop")
        self.setAcceptDrops(True)
        self.on_drop = on_drop
        self.setMinimumHeight(220)
        v = QVBoxLayout(self)
        v.setAlignment(Qt.AlignCenter)
        v.setSpacing(10)
        circle = QLabel()
        circle.setFixedSize(56, 56)
        circle.setAlignment(Qt.AlignCenter)
        circle.setStyleSheet(f"background:{C['red']}; border-radius:28px;")
        circle.setPixmap(icon("upload", C["white"], 26).pixmap(26, 26))
        v.addWidget(circle, 0, Qt.AlignHCenter)
        t = label("Seret dan lepas berkas atau folder ke sini")
        t.setStyleSheet(f"font-size:17px; font-weight:700; color:{C['strong']};")
        v.addWidget(t, 0, Qt.AlignHCenter)
        v.addWidget(label("DOCX · XLSX · CSV · TSV · TXT · MD · JSON", "MonoLabel"), 0, Qt.AlignHCenter)
        sub = label("Format lama (.doc, .xls, .rtf, .odt, .ods) dikonversi otomatis lewat LibreOffice jika terpasang", "Muted")
        v.addWidget(sub, 0, Qt.AlignHCenter)
        h = QHBoxLayout()
        h.setAlignment(Qt.AlignCenter)
        self.pick_files = button("Pilih berkas…", primary=True)
        self.pick_folder = button("Pilih folder…")
        h.addWidget(self.pick_files)
        h.addWidget(self.pick_folder)
        v.addLayout(h)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            self.setProperty("hover", True)
            self.style().polish(self)
            e.acceptProposedAction()

    def dragLeaveEvent(self, e):
        self.setProperty("hover", False)
        self.style().polish(self)

    def dropEvent(self, e):
        self.setProperty("hover", False)
        self.style().polish(self)
        paths = [Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()]
        self.on_drop(paths)


class BerkasPage(Page):
    key = "berkas"

    def __init__(self, win):
        super().__init__(win)
        top = QHBoxLayout()
        top.addWidget(heading("Langkah 01 dari 05", "Pilih berkas",
                              "Sugeng rawuh. Berkas asli tidak pernah ditimpa; hasil selalu disimpan sebagai salinan baru "
                              "berakhiran _anon. Semua diproses lokal di perangkat ini."), 1)
        clear = button("Kosongkan antrean")
        clear.clicked.connect(self.state.clear_files)
        top.addWidget(clear, 0, Qt.AlignBottom)
        self.body.addLayout(top)

        self.drop = DropZone(self.state.add_files)
        self.drop.pick_files.clicked.connect(self._pick_files)
        self.drop.pick_folder.clicked.connect(self._pick_folder)
        self.body.addWidget(self.drop)

        self.count = label("", "H2")
        self.body.addWidget(self.count)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["BERKAS", "JENIS", "UKURAN", "STATUS", ""])
        self.table.verticalHeader().hide()
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setShowGrid(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        for i in (1, 2, 3):
            hh.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(4, QHeaderView.Fixed)
        self.table.setColumnWidth(4, 48)
        self.table.setMinimumHeight(220)
        self.body.addWidget(self.table, 1)

        bottom = QHBoxLayout()
        self.summary = label("", "Muted")
        bottom.addWidget(self.summary)
        bottom.addStretch(1)
        self.next_btn = button("Lanjut ke Profil", primary=True, icon_name="arrow")
        self.next_btn.setLayoutDirection(Qt.RightToLeft)
        self.next_btn.clicked.connect(lambda: self.win.go("profil"))
        bottom.addWidget(self.next_btn)
        self.body.addLayout(bottom)
        self.state.files_changed.connect(self.refresh)

    def _pick_files(self):
        exts = " ".join(f"*{e}" for e in supported_extensions())
        files, _ = QFileDialog.getOpenFileNames(self, "Pilih berkas", "", f"Dokumen didukung ({exts})")
        paths = [Path(f) for f in files]
        self.state.add_files(paths)
        self._warn_unreadable(paths)

    def _pick_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Pilih folder")
        if d:
            self.state.add_files([Path(d)])
            self._warn_unreadable([Path(d)])

    def _warn_unreadable(self, paths: list[Path]) -> None:
        """Dipilih lewat dialog tetapi isinya tetap ditolak → dialog yang muncul bukan dialog sistem macOS."""
        bad = [p for p in paths if not access.can_read(p)]
        if not bad:
            return
        QMessageBox.warning(
            self, "sadasanonim",
            f"{len(bad)} berkas atau folder tidak bisa dibaca karena aksesnya ditolak sistem "
            f"(mis. “{bad[0].name}”).\n\n"
            "Biasanya ini terjadi karena jendela pemilih berkas tidak memakai dialog Finder bawaan macOS. "
            "Sebagai solusi cepat, seret berkas langsung dari Finder ke kotak di atas. "
            "Jika jendela pemilih masih bermasalah, tutup aplikasi lalu restart Mac.")

    def refresh(self) -> None:
        files = self.state.files
        soffice = find_soffice()
        self.table.setRowCount(len(files))
        ready = 0
        total = 0
        for r, p in enumerate(files):
            ext = p.suffix.lower()
            try:
                size = p.stat().st_size
            except OSError:
                size = 0
            total += size
            name = QTableWidgetItem(p.name)
            name.setToolTip(str(p))
            name.setIcon(icon("file", C["muted"], 16))
            self.table.setItem(r, 0, name)
            self.table.setItem(r, 1, QTableWidgetItem(KIND.get(ext, ext)))
            self.table.setItem(r, 2, QTableWidgetItem(human_size(size)))
            if not access.can_read(p):
                badge = Badge("Tidak ada izin", "spes")
                name.setToolTip(f"{p}\nAkses baca ditolak sistem. Seret berkas ini langsung dari Finder untuk memberi izin.")
            elif ext in LEGACY and not soffice:
                badge = Badge("Perlu LibreOffice", "warn")
            else:
                badge = Badge("Siap", "ok")
                ready += 1
            cell = QWidget()
            hl = QHBoxLayout(cell)
            hl.setContentsMargins(6, 0, 6, 0)
            hl.addWidget(badge)
            hl.addStretch(1)
            self.table.setCellWidget(r, 3, cell)
            rm = button("")
            rm.setIcon(icon("x", C["strong"], 14))
            rm.setFixedSize(32, 30)
            rm.setToolTip("Hapus dari antrean")
            rm.clicked.connect(lambda _=False, path=p: self.state.remove_file(path))
            self.table.setCellWidget(r, 4, rm)
            self.table.setRowHeight(r, 40)
        self.count.setText(f"Antrean ({len(files)})")
        self.summary.setText(f"{ready} berkas siap diproses · {human_size(total)} · semua diproses lokal di perangkat ini"
                             if files else "Belum ada berkas dipilih.")
        self.next_btn.setEnabled(ready > 0)
