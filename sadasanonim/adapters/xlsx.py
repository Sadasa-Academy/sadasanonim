"""Adapter Excel (.xlsx/.xlsm) — diolah langsung di level XML agar format, rumus, grafik, pivot,
validasi data, dan pemformatan bersyarat tetap utuh.

Cakupan: shared strings (termasuk rich text), inline strings, angka panjang (NIK/rekening yang
tersimpan sebagai angka), tanggal lahir dalam kolom bertanggal, komentar & threaded comments,
header/footer cetak, teks shape, cache pivot, label cache grafik, target hyperlink, dan semua
sheet termasuk yang tersembunyi.

Konteks header kolom diambil dari definisi Tabel Excel bila ada, atau dari baris header pertama.
"""

from __future__ import annotations

import posixpath
import re
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

from lxml import etree

from ..models import TextRun
from .base import Adapter, Document
from .ooxml import (
    NS,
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
            doc.note("Workbook berisi makro (VBA). Kode makro tidak dipindai — tinjau manual sebelum dibagikan.")
        return doc

    def open_bytes(self, data: bytes, name: str, prefix: str) -> Document:
        pkg = Package(data, name)
        doc = Document(path=Path(name), format="xlsx")
        self._init(doc, pkg)
        self._load(pkg, doc, prefix=prefix)
        return doc

    @staticmethod
    def _init(doc: Document, pkg: Package) -> None:
        doc._pkg = pkg  # type: ignore[attr-defined]
        doc._nested = []  # type: ignore[attr-defined]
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
        sst_usage: dict[int, list] = defaultdict(list)  # idx → [(lokasi, header)]

        for sheet_name, part, _state in sheets:
            if not pkg.has(part):
                continue
            self._sheet(pkg, doc, part, sheet_name, prefix, sst_items, sst_usage)

        for idx, uses in sorted(sst_usage.items()):
            si = sst_items[idx]
            ts = [t for t in si.iter(q("s", "t")) if t.getparent().tag != q("s", "rPh")]
            if not ts:
                continue
            headers = tuple(sorted({h for _, h in uses if h}))
            loc = uses[0][0] + (f" (+{len(uses) - 1} sel lain)" if len(uses) > 1 else "")
            doc.add([element_text_run(pkg, sst_part, t) for t in ts], prefix + loc, headers, kind="sel")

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
                doc.note(f"{skipped} gambar berformat vektor tidak diganti — tinjau manual.")
        self._embeddings(pkg, doc, prefix)
        if pkg.match(r"xl/externalLinks/.+"):
            doc.note("Workbook memiliki tautan eksternal ke berkas lain; path tautan tidak diubah.")

    def _sheet(self, pkg, doc, part, sheet_name, prefix, sst_items, sst_usage) -> None:
        root = pkg.xml(part)
        table_headers = self._table_headers(pkg, part)
        rows = root.find(q("s", "sheetData"))
        if rows is None:
            return
        header_row, headers = self._detect_header_row(rows, sst_items)
        for row in rows.iter(q("s", "row")):
            for c in row.iter(q("s", "c")):
                ref = c.get("r", "")
                m = _CELL_RE.fullmatch(ref)
                if not m:
                    continue
                col, rnum = m.group(1), int(m.group(2))
                header = table_headers(col, rnum) or (headers.get(col) if header_row and rnum > header_row else None)
                loc = f"{sheet_name}!{ref}"
                t = c.get("t", "n")
                f = c.find(q("s", "f"))
                if f is not None:
                    doc._formula_cells.append((part, c))  # type: ignore[attr-defined]
                    continue
                if t == "s":
                    v = c.find(q("s", "v"))
                    if v is not None and v.text and v.text.isdigit():
                        idx = int(v.text)
                        if idx < len(sst_items):
                            sst_usage[idx].append((loc, header))
                elif t == "inlineStr":
                    ts = [t_ for t_ in c.iter(q("s", "t")) if t_.getparent().tag != q("s", "rPh")]
                    if ts:
                        doc.add([element_text_run(pkg, part, t_) for t_ in ts], prefix + loc, (header,) if header else (), kind="sel")
                elif t == "n":
                    v = c.find(q("s", "v"))
                    if v is None or not v.text:
                        continue
                    text = _number_text(v.text, header)
                    if text is None:
                        continue
                    doc.add([_numeric_cell_run(pkg, part, c, text)], prefix + loc, (header,) if header else (), kind="sel")
        hf = root.find(q("s", "headerFooter"))
        if hf is not None:
            for el in hf:
                if el.text:
                    doc.add([element_text_run(pkg, part, el)], f"{prefix}{sheet_name} · header/footer cetak", kind="metadata")
        for _rid, (typ, target, el) in pkg.rels(part).items():
            if typ == "hyperlink" and target.lower().startswith(("mailto:", "http", "tel:")):
                doc.add([attribute_run(pkg, pkg.rels_name(part), el, "Target")], f"{prefix}{sheet_name} · tautan", kind="tautan")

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
        for name in pkg.match(r"xl/embeddings/.+\.(?:xlsx|xlsm|docx)"):
            ad = XlsxAdapter(self.options) if name.endswith((".xlsx", ".xlsm")) else DocxAdapter(self.options)
            try:
                nested = ad.open_bytes(pkg.read(name), posixpath.basename(name), prefix=f"{prefix}Objek tertanam {posixpath.basename(name)} › ")
            except Exception:
                doc.note("Objek tertanam tidak dapat dibuka dan tidak dipindai — tinjau manual.")
                continue
            doc.segments.extend(nested.segments)
            doc.images_replaced += nested.images_replaced
            doc._nested.append((name, ad, nested))  # type: ignore[attr-defined]

    # ── simpan ──────────────────────────────────────────────────────────────
    def to_bytes(self, doc: Document) -> bytes:
        pkg: Package = doc._pkg  # type: ignore[attr-defined]
        for name, ad, nested in doc._nested:  # type: ignore[attr-defined]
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
            doc.note(f"Nilai cache {n} sel rumus dihapus; Excel menghitung ulang saat berkas dibuka.")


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
