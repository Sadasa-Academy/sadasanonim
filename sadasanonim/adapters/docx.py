"""Adapter Word (.docx/.dotx/.docm).

Cakupan: isi dokumen, tabel (termasuk header kolom tabel sebagai konteks), kotak teks, header &
footer, catatan kaki & akhir, komentar, kode field (mis. HYPERLINK "mailto:…"), target hyperlink,
judul/subjek dokumen, data cache grafik, dan dokumen/worksheet tertanam (diproses rekursif).
"""

from __future__ import annotations

import io
import posixpath
import re
from pathlib import Path

from lxml import etree

from .base import Adapter, Document
from .ooxml import (
    NS,
    Package,
    anonymize_authors,
    attribute_run,
    element_text_run,
    q,
    replace_images,
    replace_thumbnail,
    scrub_doc_props,
)

W = NS["w"]
TEXT_PARTS = r"word/(?:document|header\d*|footer\d*|footnotes|endnotes|comments|glossary/document)\.xml"
_PART_LABEL = [
    (r"word/document\.xml", "Isi"), (r"word/header(\d*)\.xml", "Header {0}"), (r"word/footer(\d*)\.xml", "Footer {0}"),
    (r"word/footnotes\.xml", "Catatan kaki"), (r"word/endnotes\.xml", "Catatan akhir"), (r"word/comments\.xml", "Komentar"),
    (r"word/glossary/document\.xml", "Glosarium"),
]
_REVISION_REMOVE = ("del", "moveFrom")
_REVISION_UNWRAP = ("ins", "moveTo")
_REVISION_PROPS = ("rPrChange", "pPrChange", "sectPrChange", "tblPrChange", "tcPrChange", "trPrChange",
                   "tblGridChange", "numberingChange")


def _label(part: str) -> str:
    for rx, lab in _PART_LABEL:
        m = re.fullmatch(rx, part)
        if m:
            return lab.format(*m.groups()).strip()
    return part


class DocxAdapter(Adapter):
    extensions = (".docx", ".dotx", ".docm")
    label = "Word"

    def open(self, path: Path) -> Document:
        pkg = Package.open(path)
        doc = Document(path=Path(path), format="docx")
        doc._pkg = pkg  # type: ignore[attr-defined]
        self._load(pkg, doc, prefix="")
        if Path(path).suffix.lower() == ".docm" or pkg.has("word/vbaProject.bin"):
            doc.note("Dokumen ini berisi makro VBA. Kode makro tidak dipindai, jadi periksa manual sebelum dibagikan.")
        return doc

    def open_bytes(self, data: bytes, name: str, prefix: str, id_prefix: str = "") -> Document:
        pkg = Package(data, name)
        doc = Document(path=Path(name), format="docx", id_prefix=id_prefix)
        doc._pkg = pkg  # type: ignore[attr-defined]
        self._load(pkg, doc, prefix=prefix)
        return doc

    # ── muat ────────────────────────────────────────────────────────────────
    def _load(self, pkg: Package, doc: Document, prefix: str) -> None:
        opt = self.options
        parts = pkg.match(TEXT_PARTS)
        for part in parts:
            root = pkg.xml(part)
            if opt.accept_tracked_changes:
                doc.tracked_changes_accepted += _accept_revisions(root)
                pkg.mark(part)
            if opt.scrub_metadata:
                anonymize_authors(pkg, part, (q("w", "author"), q("w", "initials")))
        if opt.scrub_metadata:
            for part in pkg.match(r"word/people\.xml"):
                anonymize_authors(pkg, part, (q("w15", "author"),))
                for pi in pkg.xml(part).iter(q("w15", "presenceInfo")):
                    pi.set(q("w15", "userId"), "")
                    pkg.mark(part)
            doc.scrubbed += scrub_doc_props(pkg)
            if replace_thumbnail(pkg):
                doc.scrubbed.append("thumbnail")
            self._scrub_template_path(pkg, doc)

        for part in parts:
            self._paragraphs(pkg, part, doc, prefix)
            self._hyperlinks(pkg, part, doc, prefix)
        self._doc_titles(pkg, doc, prefix)
        self._charts(pkg, doc, prefix)
        if opt.remove_images:
            done, skipped = replace_images(pkg, r"word/media/.+")
            doc.images_replaced += done
            if skipped:
                doc.note(f"{skipped} gambar vektor (EMF/WMF/SVG) tidak diganti otomatis; periksa manual.")
        self._embeddings(pkg, doc, prefix)

    def _paragraphs(self, pkg: Package, part: str, doc: Document, prefix: str) -> None:
        root = pkg.xml(part)
        label = prefix + _label(part)
        # Simpan referensi elemen agar proxy lxml stabil selama iterasi (dipakai sebagai kunci dict).
        tables = {tbl: (i + 1, _table_headers(tbl)) for i, tbl in enumerate(root.iter(q("w", "tbl")))}
        pnum = 0
        for p in root.iter(q("w", "p")):
            pnum += 1
            ts, dels, instr = [], [], []
            for el in p.iter(q("w", "t"), q("w", "delText"), q("w", "instrText")):
                if _nearest(el, q("w", "p")) is not p:
                    continue
                (ts if el.tag == q("w", "t") else dels if el.tag == q("w", "delText") else instr).append(el)
            if not (ts or dels or instr):
                continue
            loc, headers, fname = self._where(p, label, pnum, tables)
            if ts:
                doc.add([element_text_run(pkg, part, t) for t in ts], loc, headers, field_name=fname)
            if dels:
                doc.add([element_text_run(pkg, part, t) for t in dels], loc + " · teks terhapus (revisi)", headers,
                        field_name=fname)
            for el in instr:
                doc.add([element_text_run(pkg, part, el)], loc + " · kode field", kind="field")

    def _where(self, p, label: str, pnum: int, tables: dict) -> tuple[str, tuple[str, ...], str | None]:
        tc = _nearest(p, q("w", "tc"))
        if tc is None:
            return f"{label} · paragraf {pnum}", (), None
        tbl = _nearest(tc, q("w", "tbl"))
        tr = tc.getparent()
        if tbl is None or tr is None or tbl not in tables:
            return f"{label} · paragraf {pnum}", (), None
        tnum, headers = tables[tbl]
        rows = [r for r in tbl if r.tag == q("w", "tr")]
        rnum = rows.index(tr) + 1 if tr in rows else 0
        cells = [c for c in tr if c.tag == q("w", "tc")]
        cnum = cells.index(tc) if tc in cells else 0
        h = (headers[cnum],) if rnum > 1 and cnum < len(headers) and headers[cnum] else ()
        fname = f"Tabel {tnum} › {headers[cnum]}" if h else None
        return f"{label} · tabel {tnum}, baris {rnum}, kolom {cnum + 1}", h, fname

    def _hyperlinks(self, pkg: Package, part: str, doc: Document, prefix: str) -> None:
        for _rid, (typ, target, el) in pkg.rels(part).items():
            if typ == "hyperlink" and el.get("TargetMode") == "External" and target.lower().startswith(("mailto:", "http", "tel:")):
                doc.add([attribute_run(pkg, pkg.rels_name(part), el, "Target")], f"{prefix}{_label(part)} · tautan", kind="tautan")

    def _doc_titles(self, pkg: Package, doc: Document, prefix: str) -> None:
        if not pkg.has("docProps/core.xml"):
            return
        root = pkg.xml("docProps/core.xml")
        for tag, lab in ((q("dc", "title"), "judul"), (q("dc", "subject"), "subjek")):
            for el in root.iter(tag):
                if el.text:
                    doc.add([element_text_run(pkg, "docProps/core.xml", el)], f"{prefix}Properti dokumen · {lab}", kind="metadata")

    def _charts(self, pkg: Package, doc: Document, prefix: str) -> None:
        for part in pkg.match(r"word/charts/chart\d*\.xml"):
            root = pkg.xml(part)
            for v in root.iter(q("c", "v")):
                if v.getparent() is not None and v.getparent().tag == q("c", "pt") and v.text and not _is_number(v.text):
                    doc.add([element_text_run(pkg, part, v)], f"{prefix}Grafik {posixpath.basename(part)} · label", kind="grafik")

    def _embeddings(self, pkg: Package, doc: Document, prefix: str) -> None:
        from .xlsx import XlsxAdapter
        for i, name in enumerate(pkg.match(r"word/embeddings/.+\.(?:xlsx|xlsm|docx)")):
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

    def _scrub_template_path(self, pkg: Package, doc: Document) -> None:
        if not pkg.has("word/settings.xml"):
            return
        for _rid, (typ, target, el) in pkg.rels("word/settings.xml").items():
            if typ == "attachedTemplate" and ("/" in target or "\\" in target):
                el.set("Target", re.split(r"[\\/]", target)[-1])
                pkg.mark(pkg.rels_name("word/settings.xml"))
                doc.scrubbed.append("path templat")

    # ── simpan ──────────────────────────────────────────────────────────────
    def to_bytes(self, doc: Document) -> bytes:
        pkg: Package = doc._pkg  # type: ignore[attr-defined]
        for name, ad, nested in doc.nested:
            pkg.replace_bytes(name, ad.to_bytes(nested))
        return pkg.to_bytes()

    def save(self, doc: Document, out_path: Path) -> None:
        Path(out_path).write_bytes(self.to_bytes(doc))


def _nearest(el, tag):
    p = el.getparent()
    while p is not None and p.tag != tag:
        p = p.getparent()
    return p


def _cell_text(tc) -> str:
    return "".join(t.text or "" for t in tc.iter(q("w", "t"))).strip()


def _table_headers(tbl) -> list[str]:
    rows = [r for r in tbl if r.tag == q("w", "tr")]
    if len(rows) < 2:
        return []
    first = [c for c in rows[0] if c.tag == q("w", "tc")]
    texts = [_cell_text(c) for c in first]
    # baris pertama dianggap header bila pendek dan sebagian besar bukan angka
    if not texts or any(len(t) > 50 for t in texts) or sum(_is_number(t) for t in texts if t) > len(texts) / 2:
        return []
    return texts


def _is_number(s: str) -> bool:
    return bool(re.fullmatch(r"[-+]?[\d.,]+%?", s.strip()))


def _accept_revisions(root) -> int:
    """Terima semua tracked changes: hapus teks terhapus, pertahankan teks sisipan."""
    n = 0
    for name in _REVISION_REMOVE:
        for el in list(root.iter(q("w", name))):
            parent = el.getparent()
            if parent is not None:
                _remove_keep_tail(el)
                n += 1
    for name in _REVISION_UNWRAP:
        for el in list(root.iter(q("w", name))):
            parent = el.getparent()
            if parent is None:
                continue
            idx = parent.index(el)
            for child in list(el):
                parent.insert(idx, child)
                idx += 1
            _remove_keep_tail(el)
            n += 1
    for name in _REVISION_PROPS:
        for el in list(root.iter(q("w", name))):
            _remove_keep_tail(el)
            n += 1
    # penanda rentang pemindahan
    for name in ("moveFromRangeStart", "moveFromRangeEnd", "moveToRangeStart", "moveToRangeEnd"):
        for el in list(root.iter(q("w", name))):
            _remove_keep_tail(el)
    return n


def _remove_keep_tail(el) -> None:
    parent = el.getparent()
    if parent is None:
        return
    if el.tail:
        prev = el.getprevious()
        if prev is not None:
            prev.tail = (prev.tail or "") + el.tail
        else:
            parent.text = (parent.text or "") + el.tail
    parent.remove(el)


# untuk dipakai adapter lain tanpa impor melingkar
__all__ = ["DocxAdapter", "io", "etree"]
