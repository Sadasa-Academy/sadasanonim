"""Jendela utama sadasanonim."""

from __future__ import annotations

import os
import sys
from typing import Any, Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__, network
from . import theme
from .state import AppState
from .widgets import Badge, Sidebar, button, label
from .worker import Runner


class Page(QWidget):
    """Dasar setiap layar: area gulir berisi kolom konten dengan lebar maksimum."""

    key = ""

    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        self.state: AppState = win.state
        self.setObjectName("Page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        inner.setObjectName("Page")
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(32, 26, 32, 26)
        self.body.setSpacing(16)
        scroll.setWidget(inner)
        outer.addWidget(scroll)

    def refresh(self) -> None:
        """Dipanggil setiap kali layar ditampilkan."""


class ProgressDialog(QDialog):
    def __init__(self, parent, title: str, on_cancel: Callable[[], None] | None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(460)
        self.setWindowFlag(Qt.WindowCloseButtonHint, False)
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 22, 24, 20)
        v.setSpacing(12)
        v.addWidget(label(title, "H2"))
        self.msg = label("Menyiapkan…", "Muted", wrap=True)
        v.addWidget(self.msg)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        v.addWidget(self.bar)
        h = QHBoxLayout()
        h.addStretch(1)
        self.cancel_btn = QPushButton("Batal")
        self.cancel_btn.setEnabled(on_cancel is not None)
        if on_cancel:
            self.cancel_btn.clicked.connect(lambda: (self.cancel_btn.setEnabled(False), self.msg.setText("Membatalkan…"),
                                                     on_cancel()))
        h.addWidget(self.cancel_btn)
        v.addLayout(h)

    def update_progress(self, msg: str, frac: float) -> None:
        self.msg.setText(msg)
        self.bar.setValue(int(max(0.0, min(1.0, frac)) * 1000))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.state = AppState()
        self.setWindowTitle("sadasanonim")
        self.setWindowIcon(QIcon(str(theme.ASSETS / "sadasa-mark-red.png")))
        self.resize(1320, 860)
        self.setMinimumSize(1080, 680)
        root = QWidget()
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.sidebar = Sidebar()
        self.sidebar.navigate.connect(self.go)
        h.addWidget(self.sidebar)
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        right.addWidget(self._topbar())
        self.stack = QStackedWidget()
        right.addWidget(self.stack, 1)
        h.addLayout(right, 1)
        self.setCentralWidget(root)

        from .screens import build_pages
        self.pages: dict[str, Page] = {}
        for page in build_pages(self):
            self.pages[page.key] = page
            self.stack.addWidget(page)
        self._runner: Runner | None = None
        from PySide6.QtWidgets import QHeaderView
        for hv in self.findChildren(QHeaderView):
            if hv.orientation() == Qt.Horizontal:
                hv.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.refresh_status()
        self.go("berkas")

    def _topbar(self) -> QWidget:
        bar = QFrame()
        bar.setStyleSheet(f"background:{theme.C['n50']}; border-bottom:1px solid {theme.C['n200']};")
        bar.setFixedHeight(40)
        h = QHBoxLayout(bar)
        h.setContentsMargins(20, 0, 16, 0)
        self.crumb = QLabel("")
        self.crumb.setStyleSheet(f"color:{theme.C['muted']}; font-size:12px; border:0;")
        h.addWidget(self.crumb)
        h.addStretch(1)
        self.net_badge = Badge("● Jaringan terkunci", "ok")
        h.addWidget(self.net_badge)
        ver = QLabel(f"v{__version__}")
        ver.setStyleSheet(f"color:{theme.C['n400']}; font-size:11px; border:0; margin-left:10px;")
        h.addWidget(ver)
        return bar

    def refresh_status(self) -> None:
        ok = network.is_enabled()
        self.net_badge.setText("● Jaringan terkunci" if ok else "● Jaringan tidak dikunci")
        self.net_badge.set_kind("ok" if ok else "warn")
        names = {"uu_pdp": "UU PDP", "iso27001": "ISO 27001"}
        self.sidebar.set_status(ok, " + ".join(names.get(p, p) for p in self.state.settings.profiles))

    # ── navigasi ────────────────────────────────────────────────────────────
    TITLES = {"berkas": "Langkah 01 · Berkas", "profil": "Langkah 02 · Profil & kategori", "tinjau": "Langkah 03 · Tinjau",
              "simpan": "Langkah 04 · Simpan & vault", "laporan": "Langkah 05 · Laporan audit", "pulihkan": "Alat · Pulihkan",
              "ner": "Alat · Model NER", "jaringan": "Alat · Keamanan jaringan"}

    def go(self, key: str) -> None:
        page = self.pages[key]
        self.sidebar.set_current(key)
        self.crumb.setText(self.TITLES.get(key, ""))
        page.refresh()
        self.stack.setCurrentWidget(page)

    # ── pekerjaan latar belakang ────────────────────────────────────────────
    def run_job(self, title: str, fn: Callable[[Callable[[str, float], None]], Any], on_done: Callable[[Any], None],
                on_cancel: Callable[[], None] | None = None) -> None:
        dlg = ProgressDialog(self, title, on_cancel)
        runner = Runner(fn, self)
        runner.progress.connect(dlg.update_progress)

        def finish(result):
            dlg.accept()
            on_done(result)

        def fail(msg):
            dlg.reject()
            QMessageBox.warning(self, "sadasanonim", msg)

        def cancelled():
            dlg.reject()
            QMessageBox.information(self, "sadasanonim", "Proses dibatalkan. Tidak ada berkas hasil yang disimpan.")
        runner.done.connect(finish)
        runner.failed.connect(fail)
        runner.cancelled.connect(cancelled)
        self._runner = runner
        runner.start()
        dlg.exec()

    def closeEvent(self, e):
        self.state.save_prefs()
        if self._runner and self._runner.thread.isRunning():
            if self.state.session:
                self.state.session.cancel()
            self._runner.wait(5000)
        super().closeEvent(e)


def main(argv: list[str] | None = None) -> int:
    if os.environ.get("SADASANONIM_ALLOW_NETWORK") != "1":
        network.enable()
    app = QApplication.instance() or QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName("sadasanonim")
    app.setOrganizationName("SADASA Academy")
    theme.load_fonts()
    app.setStyle("Fusion")
    try:  # Qt ≥ 6.8: paksa skema terang agar dialog sistem tidak ikut mode gelap
        app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    except AttributeError:
        pass
    app.setPalette(theme.palette())
    app.setStyleSheet(theme.qss())
    from ..engine import cleanup_stale_tmp
    cleanup_stale_tmp()
    win = MainWindow()
    win.show()
    return app.exec()


__all__ = ["main", "MainWindow", "Page", "button"]
