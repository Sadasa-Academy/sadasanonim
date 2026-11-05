"""Tema SADASA Academy untuk Qt: token warna (dikonversi dari OKLCH design system) dan QSS.

Aturan brand yang dijaga: merah sebagai sinyal (≤ 10–15% layar), latar "kertas" bukan putih
murni, garis tipis alih-alih bayangan, sudut 4/8 px, sidebar tinta merah, emas sebagai aksen kedua.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QColor, QFontDatabase, QPalette

ASSETS = Path(__file__).resolve().parent / "assets"

C = {
    "red": "#C40000", "red_hover": "#A20000", "red_press": "#8C1A10", "maroon": "#8C1A10",
    "red50": "#FFF3F1", "red100": "#FFE6E1", "red200": "#FFCFC6", "red700": "#A20000", "ink": "#350908",
    "ink_card": "#45120F", "ink_text": "#ECE7E3", "ink_muted": "#BEB5B1",
    "gold": "#F1B91A", "gold50": "#FEF9EC", "gold100": "#FDF2D4", "gold200": "#FAE5AF", "gold400": "#F6C55C",
    "gold600": "#DD9B1A", "gold700": "#BA7A15",
    "paper": "#FDFAF8", "n50": "#F9F5F3", "n100": "#F2EDEB", "n200": "#E4DFDC", "n300": "#D1CBC8",
    "n400": "#A49E9B", "muted": "#58595B", "n600": "#625C5A", "body": "#4B4543", "charcoal": "#313132",
    "strong": "#231C1B", "white": "#FFFFFF",
    "ok_soft": "#E2F6E6", "ok": "#26844A", "ok_ink": "#0A562B", "warn_soft": "#FDF2D4", "warn_ink": "#6D4204",
    "info_soft": "#E6F4FF", "info_ink": "#19517B",
}

BADGE = {
    "spes": (C["red50"], C["red700"]), "umum": (C["n100"], C["body"]), "iso": (C["charcoal"], C["white"]),
    "ok": (C["ok_soft"], C["ok_ink"]), "warn": (C["warn_soft"], C["warn_ink"]), "info": (C["info_soft"], C["info_ink"]),
    "gold": (C["gold"], C["ink"]),
}

SANS = "Montserrat"
MONO = "IBM Plex Mono"


def load_fonts() -> tuple[str, str]:
    """Muat font OFL yang dibundel. Font brand berlisensi (Gotham Narrow) dipakai bila terpasang di sistem."""
    global SANS
    for f in (ASSETS / "fonts").glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(f))
    families = set(QFontDatabase.families())
    if "Gotham Narrow" in families:
        SANS = "Gotham Narrow"
    return SANS, MONO


def palette() -> QPalette:
    """Palet terang tetap. Tanpa ini, mode gelap macOS membuat dialog sistem (QMessageBox) berlatar gelap
    sementara teks memakai warna tema terang — hasilnya teks abu-abu di atas abu-abu yang sulit dibaca."""
    c = C
    pal = QPalette()
    roles = {
        QPalette.Window: c["paper"], QPalette.WindowText: c["strong"], QPalette.Base: c["white"],
        QPalette.AlternateBase: c["n50"], QPalette.Text: c["strong"], QPalette.Button: c["white"],
        QPalette.ButtonText: c["strong"], QPalette.ToolTipBase: c["strong"], QPalette.ToolTipText: c["white"],
        QPalette.PlaceholderText: c["n400"], QPalette.Highlight: c["red"], QPalette.HighlightedText: c["white"],
        QPalette.BrightText: c["white"], QPalette.Link: c["red700"],
    }
    for role, col in roles.items():
        pal.setColor(role, QColor(col))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor(c["n400"]))
    return pal


def qss() -> str:
    c = C
    return f"""
* {{ font-family: "{SANS}"; color: {c['body']}; }}
QMainWindow, QWidget#Page, QStackedWidget {{ background: {c['paper']}; }}
QDialog, QMessageBox {{ background: {c['paper']}; }}
QMessageBox QLabel {{ color: {c['strong']}; font-size: 13px; background: transparent; }}
QToolTip {{ background: {c['strong']}; color: {c['white']}; border: 0; padding: 6px 8px; }}

/* ── sidebar tinta ── */
QFrame#Sidebar {{ background: {c['ink']}; }}
QFrame#Sidebar QLabel {{ color: {c['ink_text']}; background: transparent; }}
QLabel#AppName {{ color: {c['white']}; font-size: 16px; font-weight: 700; }}
QLabel#AppBy {{ font-family: "{MONO}"; font-size: 10px; color: {c['ink_muted']}; }}
QLabel#NavLabel {{ font-family: "{MONO}"; font-size: 10px; letter-spacing: 2px; color: {c['ink_muted']};
                   padding: 0 10px; }}
QPushButton#Nav {{ text-align: left; padding: 9px 10px; border: 0; border-radius: 4px; background: transparent;
                   color: {c['ink_text']}; font-size: 13px; }}
QPushButton#Nav:hover {{ background: rgba(249,245,243,0.08); }}
QPushButton#Nav:checked {{ background: rgba(249,245,243,0.12); color: {c['white']}; font-weight: 700; }}
QFrame#SideStatus {{ border: 1px solid rgba(249,245,243,0.18); border-radius: 8px; }}

/* ── tipografi ── */
QLabel#Eyebrow {{ color: {c['red700']}; font-size: 10px; font-weight: 700; letter-spacing: 2px; }}
QLabel#Title {{ color: {c['strong']}; font-size: 26px; font-weight: 700; }}
QFrame#Rule {{ background: {c['red']}; min-height: 3px; max-height: 3px; min-width: 32px; max-width: 32px; }}
QLabel#Lead {{ color: {c['muted']}; font-size: 13px; }}
QLabel#H2 {{ color: {c['strong']}; font-size: 15px; font-weight: 700; }}
QLabel#Muted {{ color: {c['muted']}; font-size: 12px; }}
QLabel#Mono {{ font-family: "{MONO}"; font-size: 12px; }}
QLabel#MonoLabel {{ font-family: "{MONO}"; font-size: 10px; letter-spacing: 1px; color: {c['muted']}; }}
QLabel#Kpi {{ font-family: "{MONO}"; font-size: 28px; color: {c['strong']}; }}

/* ── permukaan ── */
QFrame#Card {{ background: {c['white']}; border: 1px solid {c['n200']}; border-radius: 8px; }}
QFrame#Card QLabel {{ background: transparent; }}
QFrame#Drop {{ background: {c['white']}; border: 2px dashed {c['n300']}; border-radius: 8px; }}
QFrame#Drop[hover="true"] {{ border-color: {c['red']}; background: {c['red50']}; }}
QFrame#InkBanner {{ background: {c['ink']}; border-radius: 8px; }}
QFrame#InkBanner QLabel {{ color: {c['ink_text']}; background: transparent; }}
QFrame#NoteWarn {{ background: {c['warn_soft']}; border-radius: 8px; }}
QFrame#NoteWarn QLabel {{ color: {c['warn_ink']}; background: transparent; }}
QFrame#NoteDanger {{ background: {c['red50']}; border-radius: 8px; }}
QFrame#NoteDanger QLabel {{ color: {c['maroon']}; background: transparent; }}
QFrame#NoteOk {{ background: {c['ok_soft']}; border-radius: 8px; }}
QFrame#NoteOk QLabel {{ color: {c['ok_ink']}; background: transparent; }}
QFrame#TitleBarStatus {{ background: {c['ok_soft']}; border-radius: 10px; }}

/* ── kontrol ── */
QPushButton {{ min-height: 34px; padding: 0 14px; border: 1px solid {c['n300']}; border-radius: 4px;
               background: {c['white']}; color: {c['strong']}; font-size: 13px; font-weight: 500; }}
QPushButton:hover {{ background: {c['red50']}; border-color: {c['red200']}; }}
QPushButton:pressed {{ background: {c['red100']}; }}
QPushButton:disabled {{ background: {c['n100']}; color: {c['n400']}; border-color: {c['n200']}; }}
QPushButton#Primary {{ background: {c['red']}; border-color: {c['red']}; color: {c['white']}; }}
QPushButton#Primary:hover {{ background: {c['red_hover']}; border-color: {c['red_hover']}; }}
QPushButton#Primary:pressed {{ background: {c['red_press']}; }}
QPushButton#Primary:disabled {{ background: {c['n200']}; border-color: {c['n200']}; color: {c['n400']}; }}
QPushButton#Ghost {{ background: transparent; color: {c['white']}; border-color: rgba(249,245,243,0.3); }}
QPushButton#Link {{ border: 0; background: transparent; color: {c['red700']}; padding: 0; min-height: 0;
                    text-decoration: underline; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit {{
    min-height: 32px; padding: 0 10px; border: 1px solid {c['n300']}; border-radius: 4px; background: {c['white']};
    color: {c['strong']}; selection-background-color: {c['red200']}; selection-color: {c['ink']}; }}
QPlainTextEdit {{ padding: 6px 10px; }}
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{ border: 2px solid {c['red']}; }}
QLineEdit[readOnly="true"] {{ background: {c['n50']}; font-family: "{MONO}"; font-size: 12px; }}
QComboBox::drop-down {{ border: 0; width: 22px; }}
QComboBox QAbstractItemView {{ background: {c['white']}; selection-background-color: {c['red50']};
                               selection-color: {c['strong']}; border: 1px solid {c['n200']}; }}
QCheckBox {{ spacing: 8px; font-size: 13px; color: {c['strong']}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1.5px solid {c['n400']}; border-radius: 3px; background: {c['white']}; }}
QCheckBox::indicator:checked {{ background: {c['red']}; border-color: {c['red']}; image: url({(ASSETS / 'check.svg').as_posix()}); }}
QCheckBox::indicator:disabled {{ background: {c['n100']}; border-color: {c['n200']}; }}
QSlider::groove:horizontal {{ height: 4px; background: {c['n200']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {c['red']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; background: {c['white']};
                              border: 2px solid {c['red']}; }}
QProgressBar {{ border: 0; background: {c['n100']}; border-radius: 3px; max-height: 6px; text-align: center; }}
QProgressBar::chunk {{ background: {c['red']}; border-radius: 3px; }}

/* ── tab ── */
QTabWidget::pane {{ border: 0; }}
QTabBar::tab {{ padding: 9px 14px; border: 0; border-bottom: 3px solid transparent; background: transparent;
                color: {c['muted']}; font-size: 13px; }}
QTabBar::tab:selected {{ color: {c['strong']}; font-weight: 700; border-bottom-color: {c['red']}; }}
QTabBar::tab:hover {{ color: {c['strong']}; }}

/* ── tabel ── */
QTableView, QTreeWidget, QListWidget {{ background: {c['white']}; border: 1px solid {c['n200']}; border-radius: 8px;
    gridline-color: {c['n100']}; selection-background-color: {c['red50']}; selection-color: {c['strong']};
    alternate-background-color: {c['n25'] if 'n25' in c else c['paper']}; font-size: 12px; }}
QHeaderView::section {{ background: {c['white']}; border: 0; border-bottom: 1px solid {c['n200']}; padding: 8px 10px;
    font-family: "{MONO}"; font-size: 10px; letter-spacing: 1px; color: {c['muted']}; }}
QTableView::item {{ padding: 4px 8px; border-bottom: 1px solid {c['n100']}; }}
QTreeWidget::item {{ padding: 4px 2px; }}
QScrollBar:vertical {{ width: 10px; background: transparent; }}
QScrollBar::handle:vertical {{ background: {c['n300']}; border-radius: 4px; min-height: 30px; margin: 2px; }}
QScrollBar:horizontal {{ height: 10px; background: transparent; }}
QScrollBar::handle:horizontal {{ background: {c['n300']}; border-radius: 4px; min-width: 30px; margin: 2px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollArea {{ border: 0; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
"""
