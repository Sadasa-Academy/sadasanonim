"""Langkah 02 — profil regulasi, kategori, teknik, dan opsi deteksi."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QMessageBox,
    QPlainTextEdit,
    QSlider,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...models import TEKNIK
from ...settings import Settings
from ..app import Page
from ..theme import C
from ..widgets import Badge, Switch, button, card, heading, label, note

TECH_LABEL = {"redaksi": "Redaksi", "masking": "Masking parsial", "generalisasi": "Generalisasi",
              "pseudonim": "Pseudonim konsisten", "sintetis": "Data sintetis", "hmac": "HMAC-SHA256", "biarkan": "Biarkan"}
KLAS = {"spesifik": ("Spesifik", "spes"), "umum": ("Umum", "umum"), "iso": ("ISO", "iso")}


def tech_combo(current: str) -> QComboBox:
    cb = QComboBox()
    for t in TEKNIK:
        cb.addItem(TECH_LABEL[t], t)
    cb.setCurrentIndex(TEKNIK.index(current))
    cb.setMinimumWidth(170)
    return cb


class ProfileCard(QFrame):
    def __init__(self, title: str, sub: str, checked: bool, on_change):
        super().__init__()
        self.setObjectName("Card")
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 14, 16, 14)
        self.cb = QCheckBox()
        self.cb.setChecked(checked)
        self.cb.toggled.connect(on_change)
        self.cb.toggled.connect(self._style)
        h.addWidget(self.cb, 0, Qt.AlignTop)
        v = QVBoxLayout()
        v.setSpacing(2)
        t = label(title)
        t.setStyleSheet(f"font-size:15px; font-weight:700; color:{C['strong']};")
        v.addWidget(t)
        v.addWidget(label(sub, "Muted", wrap=True))
        h.addLayout(v, 1)
        self._style(checked)

    def _style(self, on: bool):
        self.setStyleSheet(f"QFrame#Card {{ border: 2px solid {C['red'] if on else C['n200']}; }}")

    def mousePressEvent(self, e):
        self.cb.toggle()


class ProfilPage(Page):
    key = "profil"

    def __init__(self, win):
        super().__init__(win)
        top = QHBoxLayout()
        top.addWidget(heading("Langkah 02 dari 05", "Profil & kategori"), 1)
        load = button("Muat preset…")
        load.clicked.connect(self._load_preset)
        save = button("Simpan preset…", icon_name="save")
        save.clicked.connect(self._save_preset)
        top.addWidget(load, 0, Qt.AlignBottom)
        top.addWidget(save, 0, Qt.AlignBottom)
        self.body.addLayout(top)

        prof = QHBoxLayout()
        prof.setSpacing(14)
        s = self.state.settings
        self.pdp = ProfileCard("UU PDP (UU No. 27/2022)",
                               "48 jenis data pribadi + tanggal lahir, NPWP, SID · 18 jenis spesifik (Pasal 4 ayat 2)",
                               "uu_pdp" in s.profiles, self._profiles_changed)
        self.iso = ProfileCard("ISO/IEC 27001:2022",
                               "Data pribadi inti, kredensial, infrastruktur internal, label klasifikasi, dan metadata · A.5.12, A.5.34, A.8.10, A.8.11",
                               "iso27001" in s.profiles, self._profiles_changed)
        prof.addWidget(self.pdp)
        prof.addWidget(self.iso)
        self.body.addLayout(prof)

        cols = QHBoxLayout()
        cols.setSpacing(16)
        left, lv = card(8, 14)
        hh = QHBoxLayout()
        self.cat_title = label("Kategori aktif", "H2")
        hh.addWidget(self.cat_title)
        hh.addStretch(1)
        for text, kind in (("Spesifik", "spes"), ("Umum", "umum"), ("ISO 27001", "iso")):
            hh.addWidget(Badge(text, kind))
        lv.addLayout(hh)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels(["JENIS DATA", "KLASIFIKASI", "TEKNIK", "BISA DIPULIHKAN"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        for i in (1, 2, 3):
            self.tree.header().setSectionResizeMode(i, QHeaderView.ResizeToContents)
        self.tree.setMinimumHeight(430)
        self.tree.itemChanged.connect(self._item_changed)
        lv.addWidget(self.tree)
        cols.addWidget(left, 3)

        right = QVBoxLayout()
        right.setSpacing(14)
        det, dv = card(10, 16)
        dv.addWidget(label("Deteksi", "H2"))
        dv.addWidget(label("Regex, validator, kamus (nama, wilayah, istilah), dan header kolom selalu aktif. "
                           "Model NER bersifat opsional dan bisa diatur di menu Model NER.", "Muted", wrap=True))
        th = QHBoxLayout()
        th.addWidget(label("Ambang confidence"))
        th.addStretch(1)
        self.th_val = label("", "Mono")
        th.addWidget(self.th_val)
        dv.addLayout(th)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(40, 95)
        self.slider.valueChanged.connect(self._threshold)
        dv.addWidget(self.slider)
        dv.addWidget(label("Temuan di bawah ambang tidak diubah otomatis dan masuk daftar “perlu ditinjau”.", "Muted", wrap=True))
        right.addWidget(det)

        wl, wv = card(8, 16)
        wv.addWidget(label("Pengecualian & kata kunci", "H2"))
        wv.addWidget(label("TIDAK DIANONIMKAN (SATU PER BARIS)", "MonoLabel"))
        self.whitelist = QPlainTextEdit()
        self.whitelist.setPlaceholderText("Misalnya: nama perusahaan Anda, nama regulator")
        self.whitelist.setFixedHeight(70)
        self.whitelist.textChanged.connect(self._lists)
        wv.addWidget(self.whitelist)
        wv.addWidget(label("KATA KUNCI RAHASIA (ISO 27001)", "MonoLabel"))
        self.keywords = QPlainTextEdit()
        self.keywords.setPlaceholderText("Misalnya: nama proyek, codename, nama klien")
        self.keywords.setFixedHeight(70)
        self.keywords.textChanged.connect(self._lists)
        wv.addWidget(self.keywords)
        right.addWidget(wl)

        lock, lkv = card(8, 16)
        self.unlock = QCheckBox("Izinkan data spesifik bisa dipulihkan")
        self.unlock.toggled.connect(self._unlock)
        lkv.addWidget(self.unlock)
        lkv.addWidget(note("Data spesifik (kesehatan, biometrik, genetika, hukum, anak, dan keuangan) secara bawaan dikunci "
                           "agar tidak bisa dipulihkan. Jika kunci dibuka, perubahannya tercatat di laporan audit.", "danger"))
        right.addWidget(lock)
        right.addStretch(1)
        rw = QWidget()
        rw.setLayout(right)
        rw.setMaximumWidth(360)
        cols.addWidget(rw, 2)
        self.body.addLayout(cols)

        bottom = QHBoxLayout()
        back = button("Kembali", icon_name="back")
        back.clicked.connect(lambda: self.win.go("berkas"))
        bottom.addWidget(back)
        bottom.addStretch(1)
        self.scan_btn = button("Pindai", primary=True, icon_name="arrow")
        self.scan_btn.setLayoutDirection(Qt.RightToLeft)
        self.scan_btn.clicked.connect(self.scan)
        bottom.addWidget(self.scan_btn)
        self.body.addLayout(bottom)
        self._building = False

    # ── isi ─────────────────────────────────────────────────────────────────
    def refresh(self) -> None:
        s = self.state.settings
        self._building = True
        self.pdp.cb.setChecked("uu_pdp" in s.profiles)
        self.iso.cb.setChecked("iso27001" in s.profiles)
        self.slider.setValue(int(round(s.threshold * 100)))
        self.th_val.setText(f"{s.threshold:.2f}".replace(".", ","))
        if self.whitelist.toPlainText().splitlines() != s.whitelist:
            self.whitelist.setPlainText("\n".join(s.whitelist))
        if self.keywords.toPlainText().splitlines() != s.keywords:
            self.keywords.setPlainText("\n".join(s.keywords))
        self.unlock.setChecked(s.allow_reversible_specific)
        self._build_tree()
        self._building = False
        n = len(self.state.files)
        self.scan_btn.setText(f"Pindai {n} berkas")
        self.scan_btn.setEnabled(n > 0)

    def _build_tree(self) -> None:
        s = self.state.settings
        self.tree.blockSignals(True)
        self.tree.clear()
        groups: dict[str, QTreeWidgetItem] = {}
        cats = s.categories()
        for cid, c in cats.items():
            g = groups.get(c.kelompok)
            if g is None:
                g = QTreeWidgetItem([c.kelompok])
                g.setFlags(g.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
                f = g.font(0)
                f.setBold(True)
                g.setFont(0, f)
                g.setBackground(0, Qt.transparent)
                self.tree.addTopLevelItem(g)
                groups[c.kelompok] = g
            it = QTreeWidgetItem(g, [c.nama])
            it.setData(0, Qt.UserRole, cid)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(0, Qt.Unchecked if cid in s.disabled else Qt.Checked)
            tip = c.catatan or ""
            if c.nomor:
                tip = f"No. {c.nomor} dari 48 jenis data pribadi. " + tip
            it.setToolTip(0, tip.strip())
            text, kind = KLAS[c.klasifikasi]
            self.tree.setItemWidget(it, 1, _wrap(Badge(text, kind)))
            cb = tech_combo(s.technique_for(cid))
            cb.currentIndexChanged.connect(lambda _i, cid=cid, cb=cb: self._tech(cid, cb.currentData()))
            self.tree.setItemWidget(it, 2, cb)
            sw = Switch(s.is_reversible(cid))
            locked = cid == "kredensial_secret" or (c.spesifik and not s.allow_reversible_specific)
            sw.setEnabled(not locked and s.technique_for(cid) in ("pseudonim", "sintetis", "hmac"))
            sw.setToolTip("Dikunci untuk data spesifik dan kredensial" if locked else
                          "Simpan nilai asli di vault agar bisa dipulihkan (khusus pseudonim, sintetis, atau HMAC)")
            sw.toggled.connect(lambda on, cid=cid: self._rev(cid, on))
            self.tree.setItemWidget(it, 3, _wrap(sw))
        for g in groups.values():
            g.setExpanded(g.text(0) in ("Identitas", "Keuangan", "Kesehatan", "ISO 27001"))
        self.tree.blockSignals(False)
        active = len(s.active_categories())
        self.cat_title.setText(f"Kategori aktif · {active} dari {len(cats)}")

    # ── perubahan ───────────────────────────────────────────────────────────
    def _profiles_changed(self, _=None):
        if self._building:
            return
        profs = tuple(p for p, cb in (("uu_pdp", self.pdp.cb), ("iso27001", self.iso.cb)) if cb.isChecked())
        if not profs:
            QMessageBox.information(self, "sadasanonim", "Pilih minimal satu profil.")
            self.pdp.cb.setChecked(True)
            return
        s = self.state.settings.with_profiles(profs)
        valid = set(s.categories())
        s.disabled = {c for c in s.disabled if c in valid}
        s.technique = {k: v for k, v in s.technique.items() if k in valid}
        s.reversible = {k: v for k, v in s.reversible.items() if k in valid}
        self.state.settings = s
        self.state.session = None
        self.win.refresh_status()
        self.refresh()

    def _item_changed(self, item, col):
        if col != 0 or self._building:
            return
        cid = item.data(0, Qt.UserRole)
        if not cid:
            return
        s = self.state.settings
        if item.checkState(0) == Qt.Checked:
            s.disabled.discard(cid)
        else:
            s.disabled.add(cid)
        s._categories = s._categories  # tetap
        self.state.session = None
        self.cat_title.setText(f"Kategori aktif · {len(s.active_categories())} dari {len(s.categories())}")

    def _tech(self, cid: str, tech: str):
        self.state.settings.technique[cid] = tech
        self.state.session = None
        self._build_tree()

    def _rev(self, cid: str, on: bool):
        self.state.settings.reversible[cid] = on
        self.state.session = None

    def _threshold(self, v: int):
        self.state.settings.threshold = v / 100
        self.th_val.setText(f"{v / 100:.2f}".replace(".", ","))
        if not self._building:
            self.state.session = None

    def _lists(self):
        if self._building:
            return
        s = self.state.settings
        s.whitelist = [x.strip() for x in self.whitelist.toPlainText().splitlines() if x.strip()]
        s.keywords = [x.strip() for x in self.keywords.toPlainText().splitlines() if x.strip()]
        self.state.session = None

    def _unlock(self, on: bool):
        if self._building:
            return
        if on:
            ok = QMessageBox.question(
                self, "Buka kunci data spesifik",
                "Data spesifik (Pasal 4 ayat 2 UU PDP) akan bisa dipulihkan kembali lewat vault. "
                "Keputusan ini tercatat di laporan audit. Tetap buka kunci?") == QMessageBox.Yes
            if not ok:
                self.unlock.setChecked(False)
                return
        self.state.settings.allow_reversible_specific = on
        self.state.session = None
        self._build_tree()

    # ── preset ──────────────────────────────────────────────────────────────
    def _load_preset(self):
        f, _ = QFileDialog.getOpenFileName(self, "Muat preset", "", "Preset YAML (*.yaml *.yml)")
        if not f:
            return
        try:
            self.state.settings = Settings.load(Path(f))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "sadasanonim", f"Preset tidak bisa dimuat: {exc}")
            return
        self.state.session = None
        self.win.refresh_status()
        self.refresh()

    def _save_preset(self):
        f, _ = QFileDialog.getSaveFileName(self, "Simpan preset", "preset.yaml", "Preset YAML (*.yaml)")
        if f:
            self.state.settings.save(Path(f))

    # ── pindai ──────────────────────────────────────────────────────────────
    def scan(self):
        if not self.state.files:
            return
        sess = self.state.new_session()
        files = list(self.state.files)

        def job(progress):
            sess.progress = progress
            sess.scan(files)
            return sess

        def done(_):
            self.state.session_changed.emit()
            self.win.go("tinjau")
        self.win.run_job("Memindai berkas", job, done, on_cancel=sess.cancel)


def _wrap(w) -> QWidget:
    box = QWidget()
    h = QHBoxLayout(box)
    h.setContentsMargins(4, 2, 4, 2)
    h.addWidget(w)
    h.addStretch(1)
    return box
