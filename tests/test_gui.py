"""Uji GUI tanpa layar (offscreen): alur lengkap & kesetaraan hasil dengan CLI."""

import os

import pytest

pytest.importorskip("PySide6", reason="PySide6 diperlukan untuk uji GUI: pip install -e \".[gui]\"")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from test_plan import ROWS  # noqa: E402

PW = "Uji-Password-2026"


@pytest.fixture
def win(tmp_path):
    from PySide6.QtWidgets import QApplication

    from sadasanonim.gui import theme
    from sadasanonim.gui.app import MainWindow
    app = QApplication.instance() or QApplication([])
    theme.load_fonts()
    app.setStyleSheet(theme.qss())
    w = MainWindow()

    def run_job(title, fn, on_done, on_cancel=None):
        on_done(fn(lambda m, f: None))
    w.run_job = run_job
    yield w
    w.close()


def test_alur_gui_setara_cli(win, tmp_path):
    from PySide6.QtCore import Qt

    from sadasanonim.cli import main as cli
    from sadasanonim.plan import FieldRule
    src = tmp_path / "efek.csv"
    src.write_text("\n".join(ROWS) + "\n", encoding="utf-8")
    win.state.add_files([src])
    win.go("profil")
    win.pages["profil"].scan()
    tinjau = win.pages["tinjau"]
    win.go("tinjau")
    assert tinjau.tabs.currentIndex() == 0, "berkas tabular dibuka di Tab Field"
    m = tinjau.field_model
    row = m.rows.index("Kewarganegaraan")
    assert m.setData(m.index(row, 0), Qt.Unchecked.value, Qt.CheckStateRole)
    tinjau.res.plan.fields["Kode Partisipan"] = FieldRule(category="pengenal_lain", technique="masking")
    tinjau.reevaluate()
    assert not tinjau.res.fields["Kode Partisipan"].potential_identifier

    plan_path = tmp_path / "rencana.yaml"
    win.state.session.effective_plan(tinjau.res).save(plan_path)
    simpan = win.pages["simpan"]
    win.state.output_dir = tmp_path / "gui"
    win.state.vault_path = tmp_path / "vault" / "gui.snvault"
    win.go("simpan")
    simpan.pw1.setText(PW)
    simpan.pw2.setText(PW)
    simpan.process()
    assert win.state.report["ringkasan"]["berhasil"] == 1
    gui_out = (tmp_path / "gui" / "efek_anon.csv").read_text()
    assert "INDONESIA" in gui_out and "Budi" not in gui_out
    assert (tmp_path / "gui" / "laporan_audit.html").exists()

    assert cli(["anonimkan", str(src), "-o", str(tmp_path / "cli"), "--rencana", str(plan_path), "--diam",
                "--laporan", "tidak"]) == 0
    assert (tmp_path / "cli" / "efek_anon.csv").read_text() == gui_out, "GUI dan CLI menghasilkan berkas yang sama"
    from sadasanonim import network
    network.disable()


def test_semua_layar_terbuka(win):
    for key in ("berkas", "profil", "tinjau", "simpan", "laporan", "pulihkan", "ner", "jaringan"):
        win.go(key)
        assert win.stack.currentWidget() is win.pages[key]


def test_gui_berkas_tanpa_izin_ditandai(win, tmp_path, monkeypatch):
    from sadasanonim import access
    from sadasanonim.gui.screens import berkas
    src = tmp_path / "data.csv"
    src.write_text("Nama,Kota\nBudi,Bandung\n", encoding="utf-8")
    monkeypatch.setattr(access, "can_read", lambda p: False)
    monkeypatch.setattr(berkas.QMessageBox, "warning", lambda *a, **k: None)
    page = win.pages["berkas"]
    win.state.add_files([src])
    assert not page.next_btn.isEnabled(), "berkas yang ditolak sistem tidak dihitung siap"
    from sadasanonim.gui.widgets import Badge
    assert page.table.cellWidget(0, 3).findChildren(Badge)[0].text() == "Tidak ada izin"


def test_gui_folder_output_ditolak(win, tmp_path, monkeypatch):
    from sadasanonim import access
    from sadasanonim.gui.screens import simpan as sp
    shown = []
    monkeypatch.setattr(access, "can_write_dir", lambda p: False)
    monkeypatch.setattr(sp.QMessageBox, "warning", lambda *a, **k: shown.append(a[2]))
    page = win.pages["simpan"]
    win.state.output_dir = None
    page._set_out(tmp_path)
    assert win.state.output_dir is None and shown and "Finder" in shown[0]


def test_dialog_terbaca_di_mode_gelap(win):
    from PySide6.QtGui import QPalette

    from sadasanonim.gui import theme
    pal = theme.palette()
    assert pal.color(QPalette.Window).lightness() > 200 and pal.color(QPalette.WindowText).lightness() < 80
    assert "QMessageBox QLabel" in theme.qss()
