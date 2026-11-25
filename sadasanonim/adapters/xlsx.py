"""Adapter Excel (.xlsx/.xlsm) — diolah langsung di level XML agar format, rumus, grafik, pivot,
validasi data, dan pemformatan bersyarat tetap utuh.

Cakupan: shared strings (termasuk rich text), inline strings, angka panjang (NIK/rekening yang
tersimpan sebagai angka), tanggal lahir dalam kolom bertanggal, komentar & threaded comments,
header/footer cetak, teks shape, cache pivot, label cache grafik, target hyperlink, dan semua
sheet termasuk yang tersembunyi.

Konteks header kolom diambil dari definisi Tabel Excel bila ada, atau dari baris header pertama.
"""

from __future__ import annotations

import copy
import posixpath
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

from lxml import etree

from ..models import Segment, TextRun
from .base import Adapter, Document
from .ooxml import (
    NS,
    XML_SPACE,
    Package,
    attribute_run,
    element_text_run,
    q,
    replace_images,
    replace_thumbnail,
    scrub_doc_props,
)

S = NS["s"]
_CELL_RE = re.compile(r"([A-Z]+)(\d+)")
DATE_CATEGORIES_HINT = re.compile(r"lahir|birth|dob|ttl", re.I)


def col_index(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n


class XlsxAdapter(Adapter):
    extensions = (".xlsx", ".xlsm", ".xltx")
    label = "Excel"

    def open(self, path: Path) -> Document:
        pkg = Package.open(path)
        doc = Document(path=Path(path), format="xlsx")
        self._init(doc, pkg)
        self._load(pkg, doc, prefix="")
        if Path(path).suffix.lower() == ".xlsm" or pkg.has("xl/vbaProject.bin"):
            doc.note("Workbook ini berisi makro VBA. Kode makro tidak dipindai, jadi periksa manual sebelum dibagikan.")
        return doc

    def open_bytes(self, data: bytes, name: str, prefix: str, id_prefix: str = "") -> Document:
        pkg = Package(data, name)
        doc = Document(path=Path(name), format="xlsx", id_prefix=id_prefix)
        self._init(doc, pkg)
        self._load(pkg, doc, prefix=prefix)
        return doc

    @staticmethod
    def _init(doc: Document, pkg: Package) -> None:
        doc._pkg = pkg  # type: ignore[attr-defined]
        doc._formula_cells = []  # type: ignore[attr-defined]

    # ── muat ────────────────────────────────────────────────────────────────
    def _load(self, pkg: Package, doc: Document, prefix: str) -> None:
        if not pkg.has("xl/workbook.xml"):
            raise ValueError("Bukan workbook Excel yang valid.")
        wb = pkg.xml("xl/workbook.xml")
        wb_rels = pkg.rels("xl/workbook.xml")
        sheets = []
        for sh in wb.iter(q("s", "sheet")):
            rid = sh.get(q("r", "id"))
            if rid in wb_rels and wb_rels[rid][0] == "worksheet":
                sheets.append((sh.get("name", "Sheet"), wb_rels[rid][1], sh.get("state", "visible")))
        hidden = [n for n, _, st in sheets if st != "visible"]
        if hidden:
            doc.note(f"{len(hidden)} sheet tersembunyi ikut dipindai.")

        sst_part = next((t for _, (typ, t, _) in wb_rels.items() if typ == "sharedStrings"), None)
        sst_items = pkg.xml(sst_part).findall(q("s", "si")) if sst_part and pkg.has(sst_part) else []
        sheet_meta = []
        for si_, (sheet_name, part, _state) in enumerate(sheets):
            if not pkg.has(part):
                continue
            meta = self._sheet(pkg, doc, part, sheet_name, prefix, sst_items)
            if meta:
                sheet_meta.append((si_ + 1, *meta))
        multi = len(sheet_meta) > 1
        doc.lazy_sources.append(lambda: self._cell_segments(pkg, doc, sheet_meta, sst_part, sst_items, prefix, multi))

        if self.options.scrub_metadata:
            doc.scrubbed += scrub_doc_props(pkg)
            if replace_thumbnail(pkg):
                doc.scrubbed.append("thumbnail")
            for part in pkg.match(r"xl/persons/person\d*\.xml"):
                root = pkg.xml(part)
                for p in root:
                    if p.get("displayName"):
                        p.set("displayName", "Anonim")
                    if p.get("userId"):
                        p.set("userId", "")
                pkg.mark(part)
                doc.scrubbed.append("nama penulis komentar")
            # nama pengguna terakhir yang menyimpan berkas (fileSharing/fileVersion)
            for el in wb.iter(q("s", "fileSharing")):
                if el.get("userName"):
                    el.set("userName", "Anonim")
                    pkg.mark("xl/workbook.xml")
                    doc.scrubbed.append("fileSharing.userName")
        self._comments(pkg, doc, prefix)
        self._pivots(pkg, doc, prefix)
        self._charts_and_drawings(pkg, doc, prefix)
        if self.options.remove_images:
            done, skipped = replace_images(pkg, r"xl/media/.+")
            doc.images_replaced += done
            if skipped:
                doc.note(f"{skipped} gambar vektor tidak diganti otomatis; periksa manual.")
        self._embeddings(pkg, doc, prefix)
        if pkg.match(r"xl/externalLinks/.+"):
            doc.note("Workbook ini punya tautan eksternal ke berkas lain; path tautan tidak diubah.")

    def _sheet(self, pkg, doc, part, sheet_name, prefix, sst_items):
        """Siapkan metadata sheet (header kolom, rumus). Sel dibuat sebagai segmen secara malas."""
        root = pkg.xml(part)
        table_headers = self._table_headers(pkg, part)
        rows = root.find(q("s", "sheetData"))
        meta = None
        if rows is not None:
            header_row, headers = self._detect_header_row(rows, sst_items)
            for c in rows.iter(q("s", "c")):
                if c.find(q("s", "f")) is not None:
                    doc._formula_cells.append((part, c))  # type: ignore[attr-defined]
            meta = (sheet_name, part, rows, header_row, headers, table_headers)
        hf = root.find(q("s", "headerFooter"))
        if hf is not None:
            for el in hf:
                if el.text:
                    doc.add([element_text_run(pkg, part, el)], f"{prefix}{sheet_name} · header/footer cetak", kind="metadata")
        for _rid, (typ, target, el) in pkg.rels(part).items():
            if typ == "hyperlink" and target.lower().startswith(("mailto:", "http", "tel:")):
                doc.add([attribute_run(pkg, pkg.rels_name(part), el, "Target")], f"{prefix}{sheet_name} · tautan", kind="tautan")
        return meta

    def _cell_segments(self, pkg, doc, sheet_meta, sst_part, sst_items, prefix, multi):
        """Satu segmen per sel. Sel shared-string yang diubah disalin menjadi inline string
        (copy-on-write) sehingga nilai yang sama di kolom lain — mis. "Jakarta Barat" di kolom
        Alamat 2 yang dibiarkan — tidak ikut berubah."""
        idp = doc.id_prefix
        for snum, sheet_name, part, rows, header_row, headers, table_headers in sheet_meta:
            for row in rows.iter(q("s", "row")):
                for c in row.iter(q("s", "c")):
                    ref = c.get("r", "")
                    m = _CELL_RE.fullmatch(ref)
                    if not m or c.find(q("s", "f")) is not None:
                        continue
                    col, rnum = m.group(1), int(m.group(2))
                    header = table_headers(col, rnum) or (headers.get(col) if header_row and rnum > header_row else None)
                    hdrs = (header,) if header else ()
                    fname = (f"{sheet_name} › {header}" if multi else header) if header else None
                    sid = f"{idp}{snum}!{ref}"
                    loc = f"{prefix}{sheet_name}!{ref}"
                    t = c.get("t", "n")
                    if t == "s":
                        v = c.find(q("s", "v"))
                        if v is None or not v.text or not v.text.isdigit() or int(v.text) >= len(sst_items):
                            continue
                        cell = _SharedCell(pkg, part, c, sst_items[int(v.text)])
                        if cell.ts:
                            yield Segment(sid, cell.runs(), loc, hdrs, "sel", fname)
                    elif t == "inlineStr":
                        ts = [t_ for t_ in c.iter(q("s", "t")) if t_.getparent().tag != q("s", "rPh")]
                        if ts:
                            yield Segment(sid, [element_text_run(pkg, part, t_) for t_ in ts], loc, hdrs, "sel", fname)
                    elif t == "n":
                        v = c.find(q("s", "v"))
                        if v is None or not v.text:
                            continue
                        text = _number_text(v.text, header)
                        if text is not None:
                            yield Segment(sid, [_numeric_cell_run(pkg, part, c, text)], loc, hdrs, "sel", fname)

    def _detect_header_row(self, rows, sst_items) -> tuple[int | None, dict[str, str]]:
        """Baris pertama yang memiliki ≥ 2 sel teks dan tidak didominasi angka dianggap header."""
        for row in rows.iter(q("s", "row")):
            texts: dict[str, str] = {}
            numbers = 0
            for c in row.iter(q("s", "c")):
                m = _CELL_RE.fullmatch(c.get("r", ""))
                if not m:
                    continue
                txt = _cell_plain_text(c, sst_items)
                if txt is None:
                    if c.find(q("s", "v")) is not None:
                        numbers += 1
                    continue
                if txt.strip():
                    texts[m.group(1)] = txt.strip()
            if len(texts) >= 2 and numbers <= len(texts) / 2 and all(len(t) <= 60 for t in texts.values()):
                return int(row.get("r") or 0) or None, texts
            if texts or numbers:
                # baris berisi data sebelum header ditemukan → tidak ada header jelas
                if numbers > 0:
                    return None, {}
        return None, {}

    def _table_headers(self, pkg, sheet_part):
        """Fungsi (kolom, baris) → nama kolom Tabel Excel, bila sel berada di dalam sebuah Tabel."""
        tables = []
        for _rid, (typ, target, _) in pkg.rels(sheet_part).items():
            if typ != "table" or not pkg.has(target):
                continue
            t = pkg.xml(target)
            ref = t.get("ref", "")
            m = re.fullmatch(r"([A-Z]+)(\d+):([A-Z]+)(\d+)", ref)
            if not m:
                continue
            c1, r1, c2, r2 = col_index(m.group(1)), int(m.group(2)), col_index(m.group(3)), int(m.group(4))
            names = [tc.get("name", "") for tc in t.iter(q("s", "tableColumn"))]
            tables.append((c1, r1, c2, r2, names, int(t.get("headerRowCount", "1"))))

        def lookup(col: str, row: int):
            ci = col_index(col)
            for c1, r1, c2, r2, names, hrc in tables:
                if c1 <= ci <= c2 and r1 + hrc <= row <= r2 and 0 <= ci - c1 < len(names):
                    return names[ci - c1]
            return None
        return lookup

    def _comments(self, pkg, doc, prefix) -> None:
        for part in pkg.match(r"xl/(?:comments\d*|comments/comment\d*)\.xml"):
            if self.options.scrub_metadata:
                root = pkg.xml(part)
                authors = root.find(q("s", "authors"))
                if authors is not None:
                    for a in authors:
                        if a.text:
                            a.text = "Anonim"
                    pkg.mark(part)
            for cm in pkg.xml(part).iter(q("s", "comment")):
                ts = [t for t in cm.iter(q("s", "t")) if t.getparent().tag != q("s", "rPh")]
                if ts:
                    doc.add([element_text_run(pkg, part, t) for t in ts], f"{prefix}Komentar sel {cm.get('ref', '')}", kind="komentar")
        for part in pkg.match(r"xl/threadedComments/threadedComment\d*\.xml"):
            for tc in pkg.xml(part).iter(q("tc", "threadedComment")):
                text = tc.find(q("tc", "text"))
                if text is not None and text.text:
                    doc.add([element_text_run(pkg, part, text)], f"{prefix}Komentar berutas {tc.get('ref', '')}", kind="komentar")

    def _pivots(self, pkg, doc, prefix) -> None:
        for part in pkg.match(r"xl/pivotCache/pivotCacheDefinition\d*\.xml"):
            root = pkg.xml(part)
            fields = []
            for cf in root.iter(q("s", "cacheField")):
                name = cf.get("name", "")
                fields.append(name)
                si = cf.find(q("s", "sharedItems"))
                if si is None:
                    continue
                for s in si.iter(q("s", "s")):
                    if s.get("v"):
                        doc.add([attribute_run(pkg, part, s, "v")], f"{prefix}Cache pivot · {name}", (name,), kind="pivot")
            for _rid, (typ, target, _) in pkg.rels(part).items():
                if typ == "pivotCacheRecords" and pkg.has(target):
                    for r in pkg.xml(target).iter(q("s", "r")):
                        for i, item in enumerate(r):
                            if item.tag == q("s", "s") and item.get("v"):
                                h = fields[i] if i < len(fields) else ""
                                doc.add([attribute_run(pkg, target, item, "v")], f"{prefix}Data cache pivot · {h}", (h,), kind="pivot")

    def _charts_and_drawings(self, pkg, doc, prefix) -> None:
        for part in pkg.match(r"xl/charts/chart\d*\.xml"):
            for v in pkg.xml(part).iter(q("c", "v")):
                par = v.getparent()
                if par is not None and par.tag == q("c", "pt") and v.text and not re.fullmatch(r"[-+]?[\d.,E]+", v.text):
                    doc.add([element_text_run(pkg, part, v)], f"{prefix}Grafik {posixpath.basename(part)} · label", kind="grafik")
        for part in pkg.match(r"xl/drawings/drawing\d*\.xml"):
            for p in pkg.xml(part).iter(q("a", "p")):
                ts = list(p.iter(q("a", "t")))
                if ts:
                    doc.add([element_text_run(pkg, part, t) for t in ts], f"{prefix}Teks shape {posixpath.basename(part)}", kind="shape")

    def _embeddings(self, pkg, doc, prefix) -> None:
        from .docx import DocxAdapter
        for i, name in enumerate(pkg.match(r"xl/embeddings/.+\.(?:xlsx|xlsm|docx)")):
            ad = XlsxAdapter(self.options) if name.endswith((".xlsx", ".xlsm")) else DocxAdapter(self.options)
            try:
                nested = ad.open_bytes(pkg.read(name), posixpath.basename(name),
                                       prefix=f"{prefix}Objek tertanam {posixpath.basename(name)} › ",
                                       id_prefix=f"{doc.id_prefix}e{i + 1}/")
            except Exception:
                doc.note("Objek tertanam gagal dibuka sehingga tidak dipindai; periksa manual.")
                continue
            doc.images_replaced += nested.images_replaced
            doc.nested.append((name, ad, nested))

    # ── simpan ──────────────────────────────────────────────────────────────
    def to_bytes(self, doc: Document) -> bytes:
        pkg: Package = doc._pkg  # type: ignore[attr-defined]
        for name, ad, nested in doc.nested:
            pkg.replace_bytes(name, ad.to_bytes(nested))
        if pkg.dirty - {"docProps/core.xml", "docProps/app.xml", "docProps/custom.xml"}:
            self._invalidate_formula_cache(pkg, doc)
        return pkg.to_bytes()

    def save(self, doc: Document, out_path: Path) -> None:
        Path(out_path).write_bytes(self.to_bytes(doc))

    def _invalidate_formula_cache(self, pkg: Package, doc: Document) -> None:
        """Hapus nilai cache rumus agar tidak membocorkan data lama; Excel menghitung ulang saat dibuka."""
        n = 0
        for part, c in doc._formula_cells:  # type: ignore[attr-defined]
            v = c.find(q("s", "v"))
            if v is not None:
                c.remove(v)
                if c.get("t") in ("str", "e", "b"):
                    del c.attrib["t"]
                pkg.mark(part)
                n += 1
        if n:
            wb = pkg.xml("xl/workbook.xml")
            calc = wb.find(q("s", "calcPr"))
            if calc is None:
                calc = etree.SubElement(wb, q("s", "calcPr"))
            calc.set("fullCalcOnLoad", "1")
            pkg.mark("xl/workbook.xml")
            doc.note(f"Cache hasil hitung pada {n} sel rumus dihapus agar tidak menyisakan data lama; Excel akan menghitung ulang saat berkas dibuka.")


def _cell_plain_text(c, sst_items) -> str | None:
    t = c.get("t", "n")
    if t == "s":
        v = c.find(q("s", "v"))
        if v is not None and v.text and v.text.isdigit() and int(v.text) < len(sst_items):
            si = sst_items[int(v.text)]
            return "".join(x.text or "" for x in si.iter(q("s", "t")) if x.getparent().tag != q("s", "rPh"))
        return ""
    if t == "inlineStr":
        return "".join(x.text or "" for x in c.iter(q("s", "t")))
    if t == "str":
        return None
    return None


def _number_text(raw: str, header: str | None) -> str | None:
    """Teks yang dipindai untuk sel angka, atau None bila sel tidak relevan."""
    try:
        d = Decimal(raw)
    except InvalidOperation:
        return None
    if header and DATE_CATEGORIES_HINT.search(header) and 1 <= d < 80000 and d == d.to_integral_value():
        dt = date(1899, 12, 30) + timedelta(days=int(d))
        return dt.strftime("%d-%m-%Y")
    if d == d.to_integral_value():
        s = format(d.to_integral_value(), "f")
        if len(s.lstrip("-")) >= 8 or header:
            return s
        return None
    return format(d.normalize(), "f") if header else None


class _SharedCell:
    """Sel yang menunjuk shared string. Menulis = menyalin rich text ke inline string sel ini saja."""

    __slots__ = ("pkg", "part", "c", "si", "ts", "cloned")

    def __init__(self, pkg, part, c, si):
        self.pkg, self.part, self.c, self.si = pkg, part, c, si
        self.ts = [t for t in si.iter(q("s", "t")) if t.getparent().tag != q("s", "rPh")]
        self.cloned = False

    def runs(self) -> list:
        return [TextRun((lambda i=i: self.ts[i].text or ""), (lambda value, i=i: self._set(i, value)))
                for i in range(len(self.ts))]

    def _set(self, i: int, value: str) -> None:
        if not self.cloned:
            c = self.c
            for child in list(c):
                if child.tag in (q("s", "v"), q("s", "is")):
                    c.remove(child)
            is_ = etree.SubElement(c, q("s", "is"))
            for child in self.si:
                if child.tag != q("s", "rPh") and child.tag != q("s", "phoneticPr"):
                    is_.append(copy.deepcopy(child))
            c.set("t", "inlineStr")
            self.ts = [t for t in is_.iter(q("s", "t")) if t.getparent().tag != q("s", "rPh")]
            self.cloned = True
            self.pkg.mark(self.part)
        t = self.ts[i]
        t.text = value
        if value != value.strip():
            t.set(XML_SPACE, "preserve")


def _numeric_cell_run(pkg: Package, part: str, c, text: str) -> TextRun:
    state = {"text": text}

    def get() -> str:
        return state["text"]

    def set_(value: str) -> None:
        state["text"] = value
        for child in list(c):
            if child.tag in (q("s", "v"), q("s", "is")):
                c.remove(child)
        c.set("t", "inlineStr")
        is_ = etree.SubElement(c, q("s", "is"))
        t = etree.SubElement(is_, q("s", "t"))
        t.text = value
        pkg.mark(part)
    return TextRun(get, set_)
