"""Langkah 03 — tinjau: pilih field yang dianonimkan (Tab Field) dan tinjau temuan satu per satu (Tab Temuan)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QSplitter,
    QStyledItemDelegate,
    QTableView,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...engine import FileResult, Session
from ...models import TEKNIK, Finding
from ...plan import FieldRule, Plan, PlanError, ValuePattern, save_template
from ..app import Page
from ..theme import C
from ..widgets import button, heading, icon, label, note
from .profil import TECH_LABEL

_ROOT = QModelIndex()

SOURCE_LABEL = {"header": "header kolom", "rencana": "rencana", "manual": "manual", "pengguna": "pengguna",
                "otomatis": "otomatis", "—": "—", "field-manual": "manual", "pola-manual": "pola nilai"}


def cat_badge_colors(settings, cid: str | None) -> tuple[str, str]:
    if not cid:
        return C["n50"], C["muted"]
    c = settings.categories().get(cid)
    if c is None:
        return C["n50"], C["muted"]
    if c.spesifik:
        return C["red50"], C["red700"]
    if c.klasifikasi == "iso":
        return C["n100"], C["charcoal"]
    return C["gold50"], C["warn_ink"]


# ── Tab Field ────────────────────────────────────────────────────────────────
class FieldModel(QAbstractTableModel):
    HEAD = ["", "FIELD", "KATEGORI", "TEKNIK", "SUMBER", "TERISI", "UNIK", "CONTOH (TERSAMAR)"]

    def __init__(self, page: "TinjauPage"):
        super().__init__()
        self.page = page
        self.rows: list[str] = []
        self.res: FileResult | None = None

    @property
    def sess(self) -> Session:
        return self.page.state.session

    def reload(self):
        self.beginResetModel()
        self.res: FileResult | None = self.page.res
        self.rows = list(self.res.fields) if self.res else []
        self.endResetModel()

    def rowCount(self, parent=_ROOT):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=_ROOT):
        return len(self.HEAD)

    def headerData(self, s, o, role=Qt.DisplayRole):
        if o == Qt.Horizontal and role == Qt.DisplayRole:
            return self.HEAD[s]
        return None

    def flags(self, idx):
        f = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if idx.column() == 0:
            f |= Qt.ItemIsUserCheckable
        if idx.column() in (2, 3):
            f |= Qt.ItemIsEditable
        return f

    def data(self, idx, role=Qt.DisplayRole):
        if self.res is None or idx.row() >= len(self.rows) or self.rows[idx.row()] not in self.res.fields:
            return None
        name = self.rows[idx.row()]
        st = self.res.fields[name]
        action, cid, tech, source = self.sess.field_action(self.res, name)
        cats = self.sess.settings.categories()
        col = idx.column()
        if role == Qt.CheckStateRole and col == 0:
            return Qt.Checked if action == "anonimkan" else Qt.Unchecked
        if role == Qt.DisplayRole:
            if col == 1:
                return name
            if col == 2:
                return cats[cid].nama if cid in cats else "—"
            if col == 3:
                return TECH_LABEL.get(tech, "—") if action == "anonimkan" else "Biarkan"
            if col == 4:
                return SOURCE_LABEL.get(source, source)
            if col == 5:
                return f"{st.cells:,}".replace(",", ".")
            if col == 6:
                return f"{st.unique_ratio * 100:.0f}%"
            if col == 7:
                return "  ·  ".join(st.samples[:2])
        if role == Qt.DecorationRole and col == 1 and st.potential_identifier:
            return icon("warn", C["gold700"], 16)
        if role == Qt.ToolTipRole and col == 1 and st.potential_identifier:
            return "Terlihat seperti ID unik karena hampir semua nilainya berbeda, tetapi belum disamarkan."
        if role == Qt.BackgroundRole:
            if st.potential_identifier:
                return QBrush(QColor(C["gold50"]))
            if col == 2 and action == "anonimkan":
                return QBrush(QColor(cat_badge_colors(self.sess.settings, cid)[0]))
        if role == Qt.ForegroundRole:
            if action != "anonimkan" and col in (2, 3):
                return QBrush(QColor(C["n400"]))
            if col == 2 and action == "anonimkan":
                return QBrush(QColor(cat_badge_colors(self.sess.settings, cid)[1]))
        if role == Qt.FontRole and col == 7:
            from PySide6.QtGui import QFont

            from ..theme import MONO
            return QFont(MONO, 10)
        return None

    def setData(self, idx, value, role=Qt.EditRole):
        if self.res is None:
            return False
        name = self.rows[idx.row()]
        action, cid, tech, _ = self.sess.field_action(self.res, name)
        plan = self.res.plan
        if idx.column() == 0 and role == Qt.CheckStateRole:
            on = Qt.CheckState(value) == Qt.Checked
            if on:
                cid = cid or "pengenal_lain"
                plan.fields[name] = FieldRule(category=cid, technique=tech)
            else:
                plan.fields[name] = FieldRule(action="biarkan")
        elif idx.column() == 2 and role == Qt.EditRole:
            if value == "__biarkan__":
                plan.fields[name] = FieldRule(action="biarkan")
            else:
                plan.fields[name] = FieldRule(category=value, technique=None)
        elif idx.column() == 3 and role == Qt.EditRole:
            if value == "biarkan":
                plan.fields[name] = FieldRule(action="biarkan")
            else:
                plan.fields[name] = FieldRule(category=cid or "pengenal_lain", technique=value)
        else:
            return False
        self.page.reevaluate()
        return True


class ComboDelegate(QStyledItemDelegate):
    def __init__(self, page: "TinjauPage", kind: str):
        super().__init__(page)
        self.page = page
        self.kind = kind

    def createEditor(self, parent, option, idx):
        cb = QComboBox(parent)
        if self.kind == "cat":
            cb.addItem("Biarkan (tidak disamarkan)", "__biarkan__")
            s = self.page.state.settings
            for cid, c in s.active_categories().items():
                cb.addItem(f"{c.kelompok} › {c.nama}", cid)
        else:
            for t in TEKNIK:
                cb.addItem(TECH_LABEL[t], t)
        cb.activated.connect(lambda _i: self.commitData.emit(cb))
        return cb

    def setEditorData(self, cb, idx):
        name = self.page.field_model.rows[idx.row()]
        action, cid, tech, _ = self.page.state.session.field_action(self.page.field_model.res, name)
        key = (cid if action == "anonimkan" else "__biarkan__") if self.kind == "cat" else (tech if action == "anonimkan" else "biarkan")
        i = cb.findData(key)
        cb.setCurrentIndex(max(i, 0))
        QTimer.singleShot(0, cb.showPopup)

    def setModelData(self, cb, model, idx):
        model.setData(idx, cb.currentData(), Qt.EditRole)


# ── Tab Temuan ───────────────────────────────────────────────────────────────
class FindingModel(QAbstractTableModel):
    HEAD = ["", "LOKASI", "KATEGORI", "NILAI (TERSAMAR)", "SINYAL", "CONF.", "KEPUTUSAN"]

    def __init__(self, page: "TinjauPage"):
        super().__init__()
        self.page = page
        self.rows: list[Finding] = []

    def reload(self, flt: str = "semua"):
        res, sess = self.page.res, self.page.state.session
        self.beginResetModel()
        rows = []
        if res:
            th = sess.settings.threshold
            cats = sess.settings.categories()
            for fs in res.effective.values():
                for f in fs:
                    acc = sess.pipeline.auto_accept(f)
                    if flt == "tinjau" and not (f.decision is None and f.confidence < th):
                        continue
                    if flt == "spesifik" and not cats[f.category_id].spesifik:
                        continue
                    if flt == "dibiarkan" and acc:
                        continue
                    if flt == "bebas" and f.field:
                        continue
                    rows.append(f)
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=_ROOT):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=_ROOT):
        return len(self.HEAD)

    def headerData(self, s, o, role=Qt.DisplayRole):
        if o == Qt.Horizontal and role == Qt.DisplayRole:
            return self.HEAD[s]
        return None

    def flags(self, idx):
        f = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if idx.column() == 0:
            f |= Qt.ItemIsUserCheckable
        return f

    def data(self, idx, role=Qt.DisplayRole):
        f = self.rows[idx.row()]
        sess = self.page.state.session
        acc = sess.pipeline.auto_accept(f)
        col = idx.column()
        if role == Qt.CheckStateRole and col == 0:
            return Qt.Checked if acc else Qt.Unchecked
        if role == Qt.DisplayRole:
            cats = sess.settings.categories()
            if col == 1:
                return f.location or f.field or ""
            if col == 2:
                return cats[f.category_id].nama
            if col == 3:
                return f.masked_preview()
            if col == 4:
                return {"header": "header kolom", "field-manual": "field manual", "pola-manual": "pola nilai",
                        "manual": "ditandai manual"}.get(f.detector, ", ".join(s for s in f.signals if s) or f.detector)
            if col == 5:
                return f"{f.confidence:.2f}".replace(".", ",")
            if col == 6:
                if acc:
                    return "diproses"
                if f.decision is None:
                    return "perlu ditinjau"
                return "dibiarkan"
        if role == Qt.BackgroundRole:
            if f.decision is None and f.confidence < sess.settings.threshold:
                return QBrush(QColor(C["gold50"]))
        if role == Qt.ForegroundRole and col == 2:
            return QBrush(QColor(cat_badge_colors(sess.settings, f.category_id)[1]))
        if role == Qt.ForegroundRole and col == 6:
            return QBrush(QColor(C["ok_ink"] if acc else C["warn_ink"] if f.decision is None else C["muted"]))
        return None

    def setData(self, idx, value, role=Qt.EditRole):
        if idx.column() == 0 and role == Qt.CheckStateRole:
            f = self.rows[idx.row()]
            on = Qt.CheckState(value) == Qt.Checked
            self.page.state.session.set_decision(f.id, on)
            f.decision, f.source = on, "pengguna"
            self.dataChanged.emit(self.index(idx.row(), 0), self.index(idx.row(), self.columnCount() - 1))
            self.page.update_kpis()
            return True
        return False


# ── dialog ───────────────────────────────────────────────────────────────────
class FieldDialog(QDialog):
    """Field manual: pilih kolom (atau regex nama kolom), kategori, teknik."""

    def __init__(self, page: "TinjauPage", preset_field: str | None = None):
        super().__init__(page)
        self.setWindowTitle("Tambah field manual")
        self.setMinimumWidth(480)
        s = page.state.settings
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 20, 22, 18)
        v.addWidget(label("Tambah field manual", "H2"))
        v.addWidget(label("Seluruh isi kolom ini akan disamarkan sesuai kategori yang dipilih dan menggantikan deteksi otomatis.",
                          "Muted", wrap=True))
        form = QFormLayout()
        self.field = QComboBox()
        self.field.setEditable(True)
        self.field.addItems(list(page.res.fields))
        if preset_field:
            self.field.setCurrentText(preset_field)
        form.addRow("Kolom", self.field)
        form.addRow("", label("Awali dengan “re:” untuk pola regex, misalnya re:^Catatan", "Muted"))
        self.cat = QComboBox()
        for cid, c in s.active_categories().items():
            self.cat.addItem(f"{c.kelompok} › {c.nama}", cid)
        i = self.cat.findData("pengenal_lain")
        self.cat.setCurrentIndex(max(i, 0))
        form.addRow("Kategori", self.cat)
        self.tech = QComboBox()
        self.tech.addItem("Default kategori", None)
        for t in TEKNIK:
            if t != "biarkan":
                self.tech.addItem(TECH_LABEL[t], t)
        form.addRow("Teknik", self.tech)
        self.rev = QCheckBox("Simpan di vault agar bisa dipulihkan")
        form.addRow("", self.rev)
        v.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Tambahkan")
        bb.button(QDialogButtonBox.Ok).setObjectName("Primary")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def result_rule(self) -> tuple[str, FieldRule]:
        return self.field.currentText().strip(), FieldRule(category=self.cat.currentData(), technique=self.tech.currentData(),
                                                           reversible=True if self.rev.isChecked() else None)


class PatternDialog(QDialog):
    def __init__(self, page: "TinjauPage"):
        super().__init__(page)
        self.setWindowTitle("Pola nilai manual")
        self.setMinimumWidth(480)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 20, 22, 18)
        v.addWidget(label("Pola nilai manual", "H2"))
        v.addWidget(label("Cocok untuk nilai yang belum terdeteksi otomatis di teks bebas maupun kolom, misalnya format SID "
                          "atau kode internal.", "Muted", wrap=True))
        form = QFormLayout()
        self.rx = QLineEdit()
        self.rx.setPlaceholderText(r"Misalnya: IDD\w{10,}")
        form.addRow("Regex", self.rx)
        self.cat = QComboBox()
        for cid, c in page.state.settings.active_categories().items():
            self.cat.addItem(f"{c.kelompok} › {c.nama}", cid)
        self.cat.setCurrentIndex(max(self.cat.findData("pengenal_lain"), 0))
        form.addRow("Kategori", self.cat)
        v.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)


# ── halaman ──────────────────────────────────────────────────────────────────
class TinjauPage(Page):
    key = "tinjau"

    def __init__(self, win):
        super().__init__(win)
        top = QHBoxLayout()
        top.addWidget(heading("Langkah 03 dari 05", "Tinjau deteksi"), 1)
        self.kpi_box = QHBoxLayout()
        self.kpi_box.setSpacing(22)
        self.kpis = {}
        for key, text, color in (("total", "TEMUAN", C["strong"]), ("ok", "DIPROSES", C["ok_ink"]),
                                 ("review", "PERLU DITINJAU", C["warn_ink"]), ("kept", "DIBIARKAN", C["red700"])):
            box = QVBoxLayout()
            box.setSpacing(0)
            box.addWidget(label(text, "MonoLabel"))
            val = label("0", "Kpi")
            val.setStyleSheet(f"font-size:22px; color:{color};")
            box.addWidget(val)
            self.kpis[key] = val
            self.kpi_box.addLayout(box)
        top.addLayout(self.kpi_box)
        self.body.addLayout(top)

        filebar = QHBoxLayout()
        filebar.addWidget(label("Berkas"))
        self.file_combo = QComboBox()
        self.file_combo.setMinimumWidth(380)
        self.file_combo.currentIndexChanged.connect(self._file_changed)
        filebar.addWidget(self.file_combo)
        self.template_note = label("", "Muted")
        filebar.addWidget(self.template_note, 1)
        self.body.addLayout(filebar)

        self.warn_box = note("", "warn")
        self.warn_box.hide()
        self.body.addWidget(self.warn_box)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._field_tab(), "Field")
        self.tabs.addTab(self._finding_tab(), "Temuan")
        self.tabs.currentChanged.connect(lambda _: self._tab_changed())
        self.body.addWidget(self.tabs, 1)

        bottom = QHBoxLayout()
        back = button("Kembali", icon_name="back")
        back.clicked.connect(lambda: self.win.go("profil"))
        bottom.addWidget(back)
        bottom.addStretch(1)
        self.hint = label("", "Muted")
        bottom.addWidget(self.hint)
        nxt = button("Lanjut ke Simpan", primary=True, icon_name="arrow")
        nxt.setLayoutDirection(Qt.RightToLeft)
        nxt.clicked.connect(lambda: self.win.go("simpan"))
        bottom.addWidget(nxt)
        self.body.addLayout(bottom)

    # ── tab field ───────────────────────────────────────────────────────────
    def _field_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 12, 0, 0)
        v.setSpacing(10)
        bar = QHBoxLayout()
        bar.addWidget(label("Centang kolom yang ingin disamarkan. Klik kategori atau teknik untuk mengubahnya.", "Muted"), 1)
        add = button("Field manual", icon_name="plus")
        add.clicked.connect(lambda: self.add_field())
        pat = button("Pola nilai…")
        pat.clicked.connect(self.add_pattern)
        tpl = button("Simpan sebagai templat…", icon_name="save")
        tpl.clicked.connect(self.save_template)
        more = button("Rencana ▾")
        menu = QMenu(more)
        menu.addAction("Ekspor rencana (YAML)…", self.export_plan)
        menu.addAction("Muat rencana (YAML)…", self.load_plan)
        menu.addAction("Reset ke deteksi otomatis", self.reset_plan)
        more.setMenu(menu)
        for b in (add, pat, tpl, more):
            bar.addWidget(b)
        v.addLayout(bar)
        self.field_model = FieldModel(self)
        self.field_view = QTableView()
        self.field_view.setModel(self.field_model)
        self.field_view.setItemDelegateForColumn(2, ComboDelegate(self, "cat"))
        self.field_view.setItemDelegateForColumn(3, ComboDelegate(self, "tech"))
        self.field_view.setEditTriggers(QAbstractItemView.SelectedClicked | QAbstractItemView.DoubleClicked |
                                        QAbstractItemView.CurrentChanged)
        self.field_view.verticalHeader().hide()
        self.field_view.setShowGrid(False)
        self.field_view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.field_view.setSelectionMode(QAbstractItemView.SingleSelection)
        hh = self.field_view.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(7, QHeaderView.Stretch)
        self.field_view.verticalHeader().setDefaultSectionSize(34)
        self.field_view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.field_view.customContextMenuRequested.connect(self._field_menu)
        self.field_view.setMinimumHeight(380)
        v.addWidget(self.field_view, 1)
        self.free_label = label("", "Muted", wrap=True)
        v.addWidget(self.free_label)
        return w

    def _field_menu(self, pos):
        idx = self.field_view.indexAt(pos)
        if not idx.isValid():
            return
        name = self.field_model.rows[idx.row()]
        m = QMenu(self)
        m.addAction("Tandai seluruh kolom sebagai…", lambda: self.add_field(name))
        m.addAction("Biarkan kolom ini", lambda: self._set_rule(name, FieldRule(action="biarkan")))
        m.addAction("Reset ke deteksi otomatis", lambda: self._clear_rule(name))
        m.exec(self.field_view.viewport().mapToGlobal(pos))

    # ── tab temuan ──────────────────────────────────────────────────────────
    def _finding_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 12, 0, 0)
        bar = QHBoxLayout()
        bar.addWidget(label("Tampilkan"))
        self.filter = QComboBox()
        for text, key in (("Semua", "semua"), ("Perlu ditinjau", "tinjau"), ("Spesifik", "spesifik"),
                          ("Dibiarkan", "dibiarkan"), ("Teks bebas (di luar kolom)", "bebas")):
            self.filter.addItem(text, key)
        self.filter.currentIndexChanged.connect(lambda _: self.finding_model.reload(self.filter.currentData()))
        bar.addWidget(self.filter)
        bar.addStretch(1)
        acc = button("Terima semua ≥ 0,90")
        acc.clicked.connect(self.accept_high)
        bar.addWidget(acc)
        v.addLayout(bar)
        split = QSplitter(Qt.Horizontal)
        self.finding_model = FindingModel(self)
        self.finding_view = QTableView()
        self.finding_view.setModel(self.finding_model)
        self.finding_view.verticalHeader().hide()
        self.finding_view.setShowGrid(False)
        self.finding_view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.finding_view.setSelectionMode(QAbstractItemView.SingleSelection)
        hh = self.finding_view.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        self.finding_view.verticalHeader().setDefaultSectionSize(30)
        self.finding_view.selectionModel().currentRowChanged.connect(self._show_preview)
        split.addWidget(self.finding_view)

        pv = QWidget()
        pl = QVBoxLayout(pv)
        pl.setContentsMargins(10, 0, 0, 0)
        ph = QHBoxLayout()
        ph.addWidget(label("Pratinjau teks", "H2"))
        ph.addStretch(1)
        self.show_result = QCheckBox("Lihat hasil samar")
        self.show_result.toggled.connect(lambda _: self._show_preview(self.finding_view.currentIndex()))
        ph.addWidget(self.show_result)
        pl.addLayout(ph)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setStyleSheet(f"font-family: Georgia, 'Times New Roman', serif; font-size:14px; background:{C['white']};")
        pl.addWidget(self.preview, 1)
        mh = QHBoxLayout()
        mh.addWidget(label("Sorot teks di pratinjau, lalu tandai sebagai:", "Muted"))
        self.manual_cat = QComboBox()
        mh.addWidget(self.manual_cat, 1)
        mark = button("Tandai")
        mark.clicked.connect(self.mark_selection)
        mh.addWidget(mark)
        pl.addLayout(mh)
        legend = label(f"<span style='background:{C['gold200']}'>&nbsp;umum&nbsp;</span> &nbsp; "
                       f"<span style='background:{C['red100']}'>&nbsp;spesifik&nbsp;</span> &nbsp; "
                       f"<span style='background:{C['n200']}'>&nbsp;ISO&nbsp;</span> &nbsp; "
                       f"<span style='text-decoration:underline'>dibiarkan</span>", "Muted")
        legend.setTextFormat(Qt.RichText)
        pl.addWidget(legend)
        split.addWidget(pv)
        split.setSizes([620, 440])
        v.addWidget(split, 1)
        return w

    # ── data ────────────────────────────────────────────────────────────────
    @property
    def res(self) -> FileResult | None:
        ok = self.state.ok_results
        if not ok:
            return None
        return ok[min(self.state.current_file, len(ok) - 1)]

    def refresh(self) -> None:
        sess = self.state.session
        self.file_combo.blockSignals(True)
        self.file_combo.clear()
        if not sess:
            self.file_combo.blockSignals(False)
            self.field_model.reload()
            self.finding_model.reload()
            self.hint.setText("Belum ada hasil pemindaian. Kembali ke langkah Profil & kategori, lalu klik Pindai.")
            return
        for r in sess.results:
            self.file_combo.addItem(r.source.name + (" (gagal: " + r.error + ")" if r.error else ""))
        ok = self.state.ok_results
        self.file_combo.setCurrentIndex(sess.results.index(ok[min(self.state.current_file, len(ok) - 1)]) if ok else 0)
        self.file_combo.blockSignals(False)
        self.manual_cat.clear()
        for cid, c in self.state.settings.active_categories().items():
            self.manual_cat.addItem(c.nama, cid)
        self._load_file(default_tab=True)

    def _file_changed(self, i: int):
        sess = self.state.session
        if not sess or i < 0:
            return
        r = sess.results[i]
        if r in self.state.ok_results:
            self.state.current_file = self.state.ok_results.index(r)
            self._load_file(default_tab=True)
        elif r.error:
            QMessageBox.warning(self, "sadasanonim", f"{r.source.name} gagal diproses: {r.error}")

    def _load_file(self, default_tab: bool = False):
        res = self.res
        if res is None:
            return
        if default_tab:
            self.tabs.setCurrentIndex(0 if res.is_tabular else 1)
        self.template_note.setText(f"Templat “{res.template_applied}” dipakai otomatis karena susunan kolomnya sama persis."
                                   if res.template_applied else "")
        self.field_model.reload()
        self.finding_model.reload(self.filter.currentData() or "semua")
        self.update_kpis()

    def _tab_changed(self):
        if self.res and self.tabs.currentIndex() == 0:
            self.state.session.evaluate(self.res)
            self.field_model.reload()
        elif self.res:
            self.finding_model.reload(self.filter.currentData())
        self.update_kpis()

    def update_kpis(self):
        res, sess = self.res, self.state.session
        if not res:
            return
        total = ok = review = kept = 0
        th = sess.settings.threshold
        for fs in res.effective.values():
            for f in fs:
                total += 1
                if sess.pipeline.auto_accept(f):
                    ok += 1
                elif f.decision is None and f.confidence < th:
                    review += 1
                else:
                    kept += 1
        for k, n in (("total", total), ("ok", ok), ("review", review), ("kept", kept)):
            self.kpis[k].setText(f"{n:,}".replace(",", "."))
        warn = [n for n, st in res.fields.items() if st.potential_identifier]
        if warn:
            self.warn_box.text_label.setText(
                "<b>Kolom ini terlihat seperti ID unik, tetapi belum disamarkan:</b> " + ", ".join(warn) +
                ". Hampir semua nilainya unik dan berbentuk kode. Jika termasuk data pribadi, klik kanan kolom di tabel "
                "lalu pilih <i>Tandai seluruh kolom sebagai…</i>.")
            self.warn_box.show()
        else:
            self.warn_box.hide()
        if res.free_detected:
            cats = sess.settings.categories()
            parts = [f"{cats[c].nama} {n}" for c, n in res.free_detected.most_common(6)]
            self.free_label.setText("Teks di luar kolom: " + " · ".join(parts) + ". Periksa di tab Temuan.")
        else:
            self.free_label.setText("")
        self.hint.setText(f"{review} temuan perlu ditinjau (belum diproses otomatis)" if review else "")

    # ── aksi rencana ────────────────────────────────────────────────────────
    def reevaluate(self):
        res, sess = self.res, self.state.session
        if res is None:
            return
        big = res.segments_total > 60000 and res.plan.needs_text_pass()
        if big:
            def job(progress):
                progress("Menerapkan pilihan field…", 0.3)
                sess.evaluate(res)
            self.win.run_job("Menerapkan pilihan", job, lambda _: self._after_eval())
        else:
            try:
                sess.evaluate(res)
            except PlanError as exc:
                QMessageBox.warning(self, "sadasanonim", str(exc))
            self._after_eval()

    def _after_eval(self):
        self.field_model.reload()
        self.finding_model.reload(self.filter.currentData())
        self.update_kpis()

    def _set_rule(self, name: str, rule: FieldRule):
        self.res.plan.fields[name] = rule
        self.reevaluate()

    def _clear_rule(self, name: str):
        self.res.plan.fields.pop(name, None)
        self.reevaluate()

    def add_field(self, name: str | None = None):
        if not self.res:
            return
        d = FieldDialog(self, name)
        if d.exec() == QDialog.Accepted:
            key, rule = d.result_rule()
            if not key:
                return
            self.res.plan.fields[key] = rule
            try:
                self.res.plan.validate(self.state.settings)
            except PlanError as exc:
                self.res.plan.fields.pop(key, None)
                QMessageBox.warning(self, "sadasanonim", str(exc))
                return
            self.reevaluate()

    def add_pattern(self):
        if not self.res:
            return
        d = PatternDialog(self)
        if d.exec() == QDialog.Accepted and d.rx.text().strip():
            p = ValuePattern(d.rx.text().strip(), d.cat.currentData())
            try:
                p.rx  # noqa: B018
            except PlanError as exc:
                QMessageBox.warning(self, "sadasanonim", str(exc))
                return
            self.res.plan.patterns.append(p)
            self.reevaluate()

    def save_template(self):
        res, sess = self.res, self.state.session
        if not res:
            return
        if not res.signature:
            QMessageBox.information(self, "sadasanonim", "Templat hanya berlaku untuk berkas tabel yang punya header kolom jelas.")
            return
        name, ok = QInputDialog.getText(self, "Simpan sebagai templat",
                                        "Nama templat (misalnya: KSEI - Daftar Pemegang Rekening):",
                                        text=res.template_applied or "")
        if ok and name.strip():
            path = save_template(sess.effective_plan(res), name.strip())
            QMessageBox.information(self, "sadasanonim", f"Templat disimpan ({path.name}). Berkas berikutnya dengan susunan "
                                                         "kolom yang sama akan otomatis memakai aturan ini.")

    def export_plan(self):
        res = self.res
        if not res:
            return
        f, _ = QFileDialog.getSaveFileName(self, "Ekspor rencana", "rencana.yaml", "Rencana YAML (*.yaml)")
        if f:
            self.state.session.effective_plan(res).save(Path(f))

    def load_plan(self):
        res = self.res
        if not res:
            return
        f, _ = QFileDialog.getOpenFileName(self, "Muat rencana", "", "Rencana YAML (*.yaml *.yml)")
        if not f:
            return
        try:
            plan = Plan.load(Path(f))
            plan.validate(self.state.settings)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "sadasanonim", f"Rencana tidak bisa dimuat: {exc}")
            return
        res.plan = plan
        self.reevaluate()

    def reset_plan(self):
        if self.res:
            self.res.plan = Plan()
            self.reevaluate()

    # ── aksi temuan ─────────────────────────────────────────────────────────
    def accept_high(self):
        sess = self.state.session
        for f in self.finding_model.rows:
            if f.confidence >= 0.9 and not sess.pipeline.auto_accept(f):
                sess.set_decision(f.id, True)
                f.decision, f.source = True, "pengguna"
        self.finding_model.reload(self.filter.currentData())
        self.update_kpis()

    def _show_preview(self, idx):
        if not idx.isValid() or idx.row() >= len(self.finding_model.rows):
            self.preview.setPlainText("")
            return
        f = self.finding_model.rows[idx.row()]
        got = self.state.session.segment_preview(self.res, f.segment_id)
        if not got:
            return
        text, fs = got
        self._preview_seg = f.segment_id
        sess = self.state.session
        cats = sess.settings.categories()
        if self.show_result.isChecked():
            out = text
            spans = []
            for x in sorted(fs, key=lambda y: y.start, reverse=True):
                if sess.pipeline.auto_accept(x):
                    tok = f"[{cats[x.category_id].label_token}]"
                    out = out[:x.start] + tok + out[x.end:]
            self.preview.setPlainText(out)
            self.preview.setExtraSelections([])
            del spans
            return
        self.preview.setPlainText(text)
        sels = []
        for x in fs:
            sel = QTextEdit.ExtraSelection()
            fmt = QTextCharFormat()
            c = cats[x.category_id]
            bg = C["red100"] if c.spesifik else C["n200"] if c.klasifikasi == "iso" else C["gold200"]
            if sess.pipeline.auto_accept(x):
                fmt.setBackground(QColor(bg))
            else:
                fmt.setUnderlineStyle(QTextCharFormat.DashUnderline)
                fmt.setUnderlineColor(QColor(C["gold700"]))
            if x.id == f.id:
                fmt.setFontWeight(700)
            sel.format = fmt
            cur = self.preview.textCursor()
            cur.setPosition(x.start)
            cur.setPosition(x.end, QTextCursor.KeepAnchor)
            sel.cursor = cur
            sels.append(sel)
        self.preview.setExtraSelections(sels)

    def mark_selection(self):
        cur = self.preview.textCursor()
        if not cur.hasSelection() or self.show_result.isChecked() or not getattr(self, "_preview_seg", None):
            QMessageBox.information(self, "sadasanonim", "Sorot dulu teks di pratinjau (pastikan mode Lihat hasil samar tidak aktif).")
            return
        s, e = sorted((cur.selectionStart(), cur.selectionEnd()))
        self.state.session.add_manual(self.res, self._preview_seg, s, e, self.manual_cat.currentData())
        row = self.finding_view.currentIndex().row()
        self.finding_model.reload(self.filter.currentData())
        self.update_kpis()
        if 0 <= row < self.finding_model.rowCount():
            self.finding_view.selectRow(row)
