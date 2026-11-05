"""Komponen UI bersama: judul halaman, kartu, badge, switch, catatan, ikon, sidebar."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .theme import ASSETS, BADGE, C

# Ikon garis gaya Lucide (stroke 2, ujung bulat) — digambar sendiri agar tidak perlu jaringan/CDN.
ICONS = {
    "upload": "M12 16V4M7 9l5-5 5 5M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3",
    "x": "M6 6l12 12M18 6L6 18",
    "check": "M5 12l5 5 9-10",
    "arrow": "M5 12h14M13 6l6 6-6 6",
    "back": "M19 12H5M11 6l-6 6 6 6",
    "restore": "M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5",
    "chip": "M9 3v2M15 3v2M9 19v2M15 19v2M3 9h2M3 15h2M19 9h2M19 15h2M7 5h10a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2zM9 9h6v6H9z",
    "shield": "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3zM9 12l2 2 4-4",
    "lock": "M5 11h14v10H5zM8 11V8a4 4 0 0 1 8 0v3",
    "warn": "M12 3l10 18H2L12 3zM12 10v5M12 18h.01",
    "info": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 8v5M12 16h.01",
    "plus": "M12 5v14M5 12h14",
    "folder": "M3 6a1 1 0 0 1 1-1h5l2 2h8a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z",
    "file": "M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8zM14 3v5h5",
    "external": "M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5",
    "save": "M5 3h11l5 5v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zM7 3v6h8M7 21v-7h10v7",
}


def icon(name: str, color: str = C["strong"], size: int = 18) -> QIcon:
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="{size}" height="{size}">'
           f'<path d="{ICONS[name]}" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" '
           f'stroke-linejoin="round"/></svg>')
    r = QSvgRenderer(QByteArray(svg.encode()))
    pm = QPixmap(QSize(size * 2, size * 2))
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    r.render(p)
    p.end()
    pm.setDevicePixelRatio(2)
    return QIcon(pm)


def label(text: str = "", obj: str | None = None, wrap: bool = False) -> QLabel:
    lb = QLabel(text)
    if obj:
        lb.setObjectName(obj)
    if wrap:
        lb.setWordWrap(True)
    lb.setTextInteractionFlags(Qt.TextSelectableByMouse if obj in ("Mono",) else Qt.NoTextInteraction)
    return lb


def heading(eyebrow: str, title: str, lead: str | None = None) -> QWidget:
    w = QWidget()
    v = QVBoxLayout(w)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(4)
    v.addWidget(label(eyebrow.upper(), "Eyebrow"))
    v.addWidget(label(title, "Title"))
    rule = QFrame()
    rule.setObjectName("Rule")
    v.addSpacing(4)
    v.addWidget(rule)
    if lead:
        v.addSpacing(6)
        v.addWidget(label(lead, "Lead", wrap=True))
    return w


def card(spacing: int = 12, margins: int = 18) -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName("Card")
    v = QVBoxLayout(f)
    v.setContentsMargins(margins, margins, margins, margins)
    v.setSpacing(spacing)
    return f, v


class Badge(QLabel):
    def __init__(self, text: str = "", kind: str = "umum"):
        super().__init__(text)
        self.set_kind(kind)

    def set_kind(self, kind: str) -> None:
        bg, fg = BADGE.get(kind, BADGE["umum"])
        self.setStyleSheet(f"background:{bg}; color:{fg}; border-radius:10px; padding:2px 9px; font-size:11px; font-weight:500;")
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)


def note(text: str, kind: str = "warn") -> QFrame:
    f = QFrame()
    f.setObjectName({"warn": "NoteWarn", "danger": "NoteDanger", "ok": "NoteOk"}[kind])
    h = QHBoxLayout(f)
    h.setContentsMargins(14, 10, 14, 10)
    h.setSpacing(10)
    color = {"warn": C["warn_ink"], "danger": C["maroon"], "ok": C["ok_ink"]}[kind]
    ic = QLabel()
    ic.setPixmap(icon({"warn": "warn", "danger": "lock", "ok": "check"}[kind], color).pixmap(18, 18))
    ic.setAlignment(Qt.AlignTop)
    h.addWidget(ic)
    lb = label(text, wrap=True)
    lb.setTextFormat(Qt.RichText)
    lb.setStyleSheet("font-size:12px;")
    h.addWidget(lb, 1)
    f.text_label = lb  # type: ignore[attr-defined]
    return f


def button(text: str, primary: bool = False, icon_name: str | None = None, obj: str | None = None) -> QPushButton:
    b = QPushButton(text)
    if primary:
        b.setObjectName("Primary")
    elif obj:
        b.setObjectName(obj)
    if icon_name:
        b.setIcon(icon(icon_name, C["white"] if primary else C["strong"], 16))
    b.setCursor(Qt.PointingHandCursor)
    return b


class Switch(QAbstractButton):
    """Toggle bergaya iOS dengan warna brand."""

    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(40, 22)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked()
        track = QColor(C["red"] if on else C["n300"])
        if not self.isEnabled():
            track = QColor(C["n100"])
        p.setBrush(track)
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(0, 0, 40, 22), 11, 11)
        p.setBrush(QColor(C["white"]))
        x = 21 if on else 3
        p.drawEllipse(QRectF(x, 3, 16, 16))
        p.end()

    def sizeHint(self):
        return QSize(40, 22)


class Sidebar(QFrame):
    navigate = Signal(str)

    FLOW = [("berkas", "01", "Berkas"), ("profil", "02", "Profil & kategori"), ("tinjau", "03", "Tinjau deteksi"),
            ("simpan", "04", "Simpan & vault"), ("laporan", "05", "Laporan audit")]
    TOOLS = [("pulihkan", "restore", "Pulihkan"), ("ner", "chip", "Model NER"), ("jaringan", "shield", "Keamanan jaringan")]

    def __init__(self):
        super().__init__()
        self.setObjectName("Sidebar")
        self.setFixedWidth(236)
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 20, 14, 16)
        v.setSpacing(4)
        brand = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(QPixmap(str(ASSETS / "sadasa-mark-white.png")).scaled(36, 36, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        brand.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(label("sadasanonim", "AppName"))
        names.addWidget(label("by SADASA Academy", "AppBy"))
        brand.addLayout(names)
        brand.addStretch(1)
        v.addLayout(brand)
        v.addSpacing(18)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[str, QPushButton] = {}
        v.addWidget(label("ALUR KERJA", "NavLabel"))
        for key, num, text in self.FLOW:
            self._add(v, key, f"  {num}    {text}")
        v.addSpacing(14)
        v.addWidget(label("ALAT", "NavLabel"))
        for key, ic, text in self.TOOLS:
            b = self._add(v, key, f"  {text}")
            b.setIcon(icon(ic, C["ink_text"], 16))
        v.addStretch(1)
        status = QFrame()
        status.setObjectName("SideStatus")
        sv = QVBoxLayout(status)
        sv.setContentsMargins(12, 10, 12, 10)
        sv.setSpacing(6)
        self.net_label = label()
        self.ner_label = label()
        self.profile_label = label()
        for lb, col, text in ((self.net_label, "#7FD49B", "Jaringan diblokir"), (self.ner_label, C["n400"], "NER: belum terpasang"),
                              (self.profile_label, C["gold"], "Profil: UU PDP + ISO 27001")):
            lb.setStyleSheet(f"font-size:11px; color:{C['ink_text']};")
            lb.setTextFormat(Qt.RichText)
            lb.setProperty("dot", col)
            lb.setProperty("plain", text)
            sv.addWidget(lb)
        v.addWidget(status)
        self.set_dots()

    def _add(self, v, key: str, text: str) -> QPushButton:
        b = QPushButton(text.replace("&", "&&"))
        b.setObjectName("Nav")
        b.setCheckable(True)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda: self.navigate.emit(key))
        self.group.addButton(b)
        self.buttons[key] = b
        v.addWidget(b)
        return b

    def set_current(self, key: str) -> None:
        if key in self.buttons:
            self.buttons[key].setChecked(True)

    def set_dots(self) -> None:
        for lb in (self.net_label, self.ner_label, self.profile_label):
            lb.setText(f"<span style='color:{lb.property('dot')}'>●</span>&nbsp; {lb.property('plain')}")

    def set_status(self, net_ok: bool, profiles: str) -> None:
        self.net_label.setProperty("dot", "#7FD49B" if net_ok else C["gold"])
        self.net_label.setProperty("plain", "Jaringan diblokir" if net_ok else "Jaringan: perlu perhatian")
        self.profile_label.setProperty("plain", f"Profil: {profiles}")
        self.set_dots()


def clear_layout(layout) -> None:
    """Kosongkan layout seketika (tanpa sisa widget yang masih tergambar sebelum deleteLater)."""
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


def hline() -> QFrame:
    f = QFrame()
    f.setFixedHeight(1)
    f.setStyleSheet(f"background:{C['n200']};")
    return f
