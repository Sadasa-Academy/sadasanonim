"""Utilitas Office Open XML (DOCX/XLSX/PPTX) di level ZIP + XML.

Berkas diolah langsung sebagai paket ZIP: hanya part yang berubah yang ditulis ulang; part lain
(gaya, tema, grafik, makro, objek yang tidak dikenal) disalin byte demi byte. Inilah yang menjaga
format tetap utuh — tidak ada round-trip lewat library yang membuang fitur yang tidak dikenalnya.
"""

from __future__ import annotations

import io
import posixpath
import re
import zipfile
from pathlib import Path

from lxml import etree

from ..models import TextRun

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
    "cp": "http://schemas.openxmlformats.org/package/2006/metadata/core-properties",
    "dc": "http://purl.org/dc/elements/1.1/",
    "dcterms": "http://purl.org/dc/terms/",
    "ep": "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties",
    "cust": "http://schemas.openxmlformats.org/officeDocument/2006/custom-properties",
    "vt": "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes",
    "c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "w15": "http://schemas.microsoft.com/office/word/2012/wordml",
    "tc": "http://schemas.microsoft.com/office/spreadsheetml/2018/threadedcomments",
    "xml": "http://www.w3.org/XML/1998/namespace",
}
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"

# Batas keamanan terhadap zip bomb.
MAX_TOTAL_UNCOMPRESSED = 2 * 1024 ** 3
MAX_RATIO = 200

_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True, remove_blank_text=False,
                          load_dtd=False)


def q(prefix: str, local: str) -> str:
    return f"{{{NS[prefix]}}}{local}"


class PackageError(ValueError):
    pass


class Package:
    """Paket ZIP Office yang bisa dibaca, diubah per-part, dan disimpan ulang."""

    def __init__(self, data: bytes, name: str = ""):
        self.name = name
        try:
            self.zf = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as exc:
            raise PackageError("Berkas bukan dokumen Office yang valid (arsip ZIP rusak atau terenkripsi).") from exc
        total = 0
        for info in self.zf.infolist():
            total += info.file_size
            if info.compress_size and info.file_size / max(info.compress_size, 1) > MAX_RATIO and info.file_size > 50e6:
                raise PackageError("Berkas ditolak karena rasio kompresinya tidak wajar (terindikasi zip bomb).")
        if total > MAX_TOTAL_UNCOMPRESSED:
            raise PackageError("Berkas ditolak karena ukuran isinya melebihi 2 GB.")
        if "EncryptedPackage" in self.zf.namelist():
            raise PackageError("Berkas dilindungi password. Buka proteksinya dulu sebelum diproses.")
        self.names = self.zf.namelist()
        self._xml: dict[str, etree._Element] = {}
        self._bytes: dict[str, bytes] = {}
        self.dirty: set[str] = set()

    @classmethod
    def open(cls, path: Path) -> "Package":
        data = Path(path).read_bytes()
        if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
            raise PackageError("Berkas dilindungi password atau memakai format Office lama (OLE). Simpan ulang sebagai .docx atau .xlsx.")
        return cls(data, Path(path).name)

    # ── akses part ──────────────────────────────────────────────────────────
    def has(self, name: str) -> bool:
        return name in self.names

    def xml(self, name: str) -> etree._Element:
        if name not in self._xml:
            self._xml[name] = etree.fromstring(self.zf.read(name), _PARSER)
        return self._xml[name]

    def read(self, name: str) -> bytes:
        if name in self._bytes:
            return self._bytes[name]
        return self.zf.read(name)

    def mark(self, name: str) -> None:
        self.dirty.add(name)

    def replace_bytes(self, name: str, data: bytes) -> None:
        self._bytes[name] = data
        self.dirty.add(name)

    def match(self, pattern: str) -> list[str]:
        rx = re.compile(pattern)
        return [n for n in self.names if rx.fullmatch(n)]

    def rels(self, part: str) -> dict[str, tuple[str, str, etree._Element]]:
        """rId → (tipe, target absolut, elemen) untuk sebuah part."""
        d, base = posixpath.split(part)
        rel_name = posixpath.join(d, "_rels", base + ".rels")
        out = {}
        if not self.has(rel_name):
            return out
        for el in self.xml(rel_name).findall(q("rel", "Relationship")):
            target = el.get("Target", "")
            if el.get("TargetMode") == "External":
                full = target
            else:
                full = posixpath.normpath(posixpath.join(d, target)) if not target.startswith("/") else target.lstrip("/")
            out[el.get("Id")] = (el.get("Type", "").rsplit("/", 1)[-1], full, el)
        return out

    def rels_name(self, part: str) -> str:
        d, base = posixpath.split(part)
        return posixpath.join(d, "_rels", base + ".rels")

    # ── simpan ──────────────────────────────────────────────────────────────
    def to_bytes(self) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as out:
            for info in self.zf.infolist():
                name = info.filename
                if name in self.dirty:
                    if name in self._bytes:
                        data = self._bytes[name]
                    else:
                        data = etree.tostring(self._xml[name], xml_declaration=True, encoding="UTF-8", standalone=True)
                else:
                    data = self.zf.read(name)
                zi = zipfile.ZipInfo(name, date_time=info.date_time)
                zi.compress_type = info.compress_type
                zi.external_attr = info.external_attr
                zi.create_system = info.create_system
                out.writestr(zi, data)
        return buf.getvalue()


# ── TextRun untuk elemen XML ─────────────────────────────────────────────────
def element_text_run(pkg: Package, part: str, el: etree._Element) -> TextRun:
    def get() -> str:
        return el.text or ""

    def set_(value: str) -> None:
        el.text = value
        if value != value.strip() and el.tag in (q("w", "t"), q("s", "t"), q("w", "delText"), q("w", "instrText")):
            el.set(XML_SPACE, "preserve")
        pkg.mark(part)
    return TextRun(get, set_)


def attribute_run(pkg: Package, part: str, el: etree._Element, attr: str) -> TextRun:
    def get() -> str:
        return el.get(attr) or ""

    def set_(value: str) -> None:
        el.set(attr, value)
        pkg.mark(part)
    return TextRun(get, set_)


# ── Metadata ─────────────────────────────────────────────────────────────────
def scrub_doc_props(pkg: Package) -> list[str]:
    """Kosongkan metadata identitas penulis. Mengembalikan nama field yang dibersihkan."""
    scrubbed = []
    if pkg.has("docProps/core.xml"):
        root = pkg.xml("docProps/core.xml")
        for tag in (q("dc", "creator"), q("cp", "lastModifiedBy"), q("cp", "keywords"), q("dc", "description"),
                    q("cp", "category"), q("cp", "contentStatus"), q("cp", "lastPrinted")):
            for el in root.iter(tag):
                if el.text:
                    el.text = ""
                    scrubbed.append(etree.QName(tag).localname)
        pkg.mark("docProps/core.xml")
    if pkg.has("docProps/app.xml"):
        root = pkg.xml("docProps/app.xml")
        for tag in ("Company", "Manager", "HyperlinkBase"):
            for el in root.iter(q("ep", tag)):
                if el.text:
                    el.text = ""
                    scrubbed.append(tag)
        pkg.mark("docProps/app.xml")
    if pkg.has("docProps/custom.xml"):
        root = pkg.xml("docProps/custom.xml")
        n = 0
        for prop in list(root):
            root.remove(prop)
            n += 1
        if n:
            scrubbed.append(f"{n} properti kustom")
            pkg.mark("docProps/custom.xml")
    return scrubbed


def anonymize_authors(pkg: Package, part: str, attr_names: tuple[str, ...]) -> int:
    """Ganti atribut penulis (komentar, revisi) dengan 'Anonim'."""
    root = pkg.xml(part)
    n = 0
    for el in root.iter():
        for a in attr_names:
            if el.get(a):
                el.set(a, "Anonim" if "initials" not in a.lower() else "A")
                n += 1
    if n:
        pkg.mark(part)
    return n


# ── Gambar ───────────────────────────────────────────────────────────────────
IMAGE_EXT = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".gif": "GIF", ".bmp": "BMP", ".tif": "TIFF",
             ".tiff": "TIFF", ".webp": "WEBP"}


def placeholder_image(original: bytes, fmt: str) -> bytes:
    """Gambar abu-abu berukuran sama dengan tulisan 'GAMBAR DIHAPUS' — tata letak tetap, EXIF hilang."""
    from PIL import Image, ImageDraw

    try:
        with Image.open(io.BytesIO(original)) as im:
            w, h = im.size
    except Exception:
        w, h = 320, 200
    w, h = max(16, min(w, 2000)), max(16, min(h, 2000))
    img = Image.new("RGB", (w, h), (222, 224, 228))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w - 1, h - 1], outline=(150, 150, 155), width=max(1, min(w, h) // 80))
    d.line([0, 0, w, h], fill=(190, 190, 195), width=1)
    d.line([0, h, w, 0], fill=(190, 190, 195), width=1)
    text = "GAMBAR DIHAPUS"
    try:
        tw = d.textlength(text)
    except Exception:
        tw = len(text) * 6
    if w > tw + 8:
        d.rectangle([(w - tw) / 2 - 4, h / 2 - 9, (w + tw) / 2 + 4, h / 2 + 9], fill=(222, 224, 228))
        d.text(((w - tw) / 2, h / 2 - 6), text, fill=(60, 60, 64))
    out = io.BytesIO()
    if fmt == "GIF":
        img = img.convert("P")
    img.save(out, fmt)
    return out.getvalue()


def replace_images(pkg: Package, media_pattern: str) -> tuple[int, int]:
    """(diganti, dilewati) — format vektor (EMF/WMF/SVG) dilewati dan dilaporkan."""
    done = skipped = 0
    for name in pkg.match(media_pattern):
        ext = posixpath.splitext(name)[1].lower()
        fmt = IMAGE_EXT.get(ext)
        if fmt:
            pkg.replace_bytes(name, placeholder_image(pkg.read(name), fmt))
            done += 1
        else:
            skipped += 1
    return done, skipped


def replace_thumbnail(pkg: Package) -> bool:
    for name in pkg.match(r"docProps/thumbnail\.(?:jpeg|jpg|png|wmf|emf)"):
        ext = posixpath.splitext(name)[1].lower()
        fmt = IMAGE_EXT.get(ext)
        if fmt:
            pkg.replace_bytes(name, placeholder_image(pkg.read(name), fmt))
            return True
    return False
