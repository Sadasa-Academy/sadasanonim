"""Adapter teks: TXT/MD, CSV/TSV, JSON/JSONL.

Encoding (termasuk BOM), akhir baris, dan pemisah kolom dipertahankan seperti aslinya.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from ..models import Segment, TextRun
from .base import Adapter, Document


# ── encoding ─────────────────────────────────────────────────────────────────
def read_text(path: Path) -> tuple[str, str, bool]:
    """(teks, encoding, bom) — mencoba UTF-8 lalu deteksi otomatis."""
    data = Path(path).read_bytes()
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8"), "utf-8", True
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16"), "utf-16", True
    try:
        return data.decode("utf-8"), "utf-8", False
    except UnicodeDecodeError:
        pass
    try:
        from charset_normalizer import from_bytes
        best = from_bytes(data).best()
        if best is not None and best.encoding:
            return str(best), best.encoding, False
    except Exception:
        pass
    return data.decode("cp1252", errors="replace"), "cp1252", False


def write_text(path: Path, text: str, encoding: str, bom: bool) -> None:
    if encoding == "utf-16":
        Path(path).write_bytes(text.encode("utf-16"))  # menyertakan BOM
        return
    data = text.encode(encoding, errors="replace")
    if bom and encoding == "utf-8":
        data = b"\xef\xbb\xbf" + data
    Path(path).write_bytes(data)


def _detect_newline(text: str) -> str:
    if "\r\n" in text:
        return "\r\n"
    if "\r" in text and "\n" not in text:
        return "\r"
    return "\n"


# ── TXT / MD ─────────────────────────────────────────────────────────────────
class TextAdapter(Adapter):
    extensions = (".txt", ".md", ".markdown", ".log", ".text")
    label = "Teks"

    def open(self, path: Path) -> Document:
        text, enc, bom = read_text(path)
        doc = Document(path=Path(path), format="txt")
        # paragraf dipisahkan baris kosong; pemisah disimpan apa adanya
        parts = re.split(r"(\r?\n[ \t]*\r?\n)", text)
        doc._parts, doc._enc, doc._bom = parts, enc, bom  # type: ignore[attr-defined]
        line = 1
        for i, chunk in enumerate(parts):
            if i % 2 == 0 and chunk.strip():
                doc.add([_list_run(parts, i)], f"Baris {line}")
            line += chunk.count("\n")
        return doc

    def save(self, doc: Document, out_path: Path) -> None:
        write_text(out_path, "".join(doc._parts), doc._enc, doc._bom)  # type: ignore[attr-defined]


def _list_run(container: list, index) -> TextRun:
    def get() -> str:
        return container[index]

    def set_(value: str) -> None:
        container[index] = value
    return TextRun(get, set_)


# ── CSV / TSV ────────────────────────────────────────────────────────────────
class _Field:
    """Satu sel CSV: teks mentah di berkas, nilai hasil parsing, dan apakah aslinya berkutip."""

    __slots__ = ("raw", "value", "original", "quoted")

    def __init__(self, raw: str, value: str, quoted: bool):
        self.raw, self.value, self.original, self.quoted = raw, value, value, quoted

    # _Field sekaligus berperan sebagai TextRun (hemat memori untuk jutaan sel)
    def get(self) -> str:
        return self.value

    def set(self, value: str) -> None:
        self.value = value


def tokenize_csv(text: str, delim: str, quote: str = '"') -> tuple[list[list[_Field]], list[str]]:
    """Parser CSV yang mencatat teks mentah tiap sel dan pemisah baris aslinya.

    Sel yang tidak diubah ditulis kembali byte demi byte — termasuk gaya Excel ="0812…" dan
    kutipan yang tidak standar.
    """
    rows: list[list[_Field]] = []
    seps: list[str] = []
    row: list[_Field] = []
    i, n = 0, len(text)
    if n == 0:
        return rows, seps
    while True:
        if i < n and text[i] == quote:
            j, buf = i + 1, []
            while j < n:
                ch = text[j]
                if ch == quote:
                    if j + 1 < n and text[j + 1] == quote:
                        buf.append(quote)
                        j += 2
                        continue
                    j += 1
                    break
                buf.append(ch)
                j += 1
            k = j
            while k < n and text[k] not in (delim, "\r", "\n"):
                buf.append(text[k])
                k += 1
            row.append(_Field(text[i:k], "".join(buf), True))
        else:
            k = i
            while k < n and text[k] not in (delim, "\r", "\n"):
                k += 1
            row.append(_Field(text[i:k], text[i:k], False))
        i = k
        if i >= n:
            rows.append(row)
            seps.append("")
            break
        if text[i] == delim:
            i += 1
            if i >= n:
                row.append(_Field("", "", False))
                rows.append(row)
                seps.append("")
                break
            continue
        nl = "\r\n" if text.startswith("\r\n", i) else text[i]
        rows.append(row)
        seps.append(nl)
        row = []
        i += len(nl)
        if i >= n:
            break
    return rows, seps


def _sniff_delimiter(sample: str) -> str:
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        first = sample.splitlines()[0] if sample else ""
        return max(",;\t|", key=first.count) if first else ","


class CsvAdapter(Adapter):
    extensions = (".csv", ".tsv")
    label = "CSV"

    def open(self, path: Path) -> Document:
        text, enc, bom = read_text(path)
        doc = Document(path=Path(path), format="csv")
        delim = "\t" if Path(path).suffix.lower() == ".tsv" else _sniff_delimiter(text[:64 * 1024])
        rows, seps = tokenize_csv(text, delim)
        values = [[f.value for f in r] for r in rows[:21]]
        headers: list[str] = []
        if rows and _looks_like_header(values):
            headers = [f.value.strip() for f in rows[0]]
        doc._csv = (rows, seps, delim, enc, bom)  # type: ignore[attr-defined]
        doc.lazy_sources.append(lambda: _csv_segments(rows, headers))
        widths = {len(r) for r in rows if any(f.value for f in r)}
        if len(widths) > 2:
            doc.note("Jumlah kolom per baris tidak seragam; periksa hasil CSV.")
        return doc

    def save(self, doc: Document, out_path: Path) -> None:
        rows, seps, delim, enc, bom = doc._csv  # type: ignore[attr-defined]
        out = []
        for row, sep in zip(rows, seps, strict=True):
            out.append(delim.join(_serialize(f, delim) for f in row))
            out.append(sep)
        write_text(out_path, "".join(out), enc, bom)


def _csv_segments(rows: list[list[_Field]], headers: list[str]):
    """Segmen dibuat saat diiterasi — tidak disimpan — agar berkas ratusan ribu baris tetap ringan."""
    nh = len(headers)
    for r, row in enumerate(rows):
        if r == 0 and headers:
            # baris header tetap dipindai (bisa berisi data), tanpa konteks kolom
            for c, f in enumerate(row):
                if f.value.strip():
                    yield Segment(f"r{r}c{c}", [f], f"Baris 1, kolom {c + 1}", (), "header")
            continue
        for c, f in enumerate(row):
            v = f.value
            if not v or v.isspace():
                continue
            if c < nh and headers[c]:
                h = headers[c]
                yield Segment(f"r{r}c{c}", [f], f"Baris {r + 1}, kolom {c + 1}", (h,), "sel", h)
            else:
                yield Segment(f"r{r}c{c}", [f], f"Baris {r + 1}, kolom {c + 1}", (), "sel", f"Kolom {c + 1}")


def _serialize(f: _Field, delim: str, quote: str = '"') -> str:
    if f.value == f.original:
        return f.raw
    v = f.value
    if f.quoted or delim in v or "\n" in v or "\r" in v or v.startswith(quote):
        return quote + v.replace(quote, quote * 2) + quote
    return v


def _looks_like_header(rows: list[list[str]]) -> bool:
    first = [c.strip() for c in rows[0]]
    if len(first) < 2 or any(not c for c in first) and sum(bool(c) for c in first) < 2:
        return False
    numeric = sum(bool(re.fullmatch(r"[-+]?[\d.,]+", c)) for c in first)
    if numeric:
        return False
    if len(rows) > 1:
        return all(len(c) <= 60 for c in first)
    return True


# ── JSON / JSONL ─────────────────────────────────────────────────────────────
class JsonAdapter(Adapter):
    extensions = (".json", ".jsonl", ".ndjson")
    label = "JSON"

    def open(self, path: Path) -> Document:
        text, enc, bom = read_text(path)
        doc = Document(path=Path(path), format="json")
        lines_mode = Path(path).suffix.lower() in (".jsonl", ".ndjson")
        if lines_mode:
            objs = []
            for line in text.splitlines():
                objs.append(json.loads(line) if line.strip() else None)
            holder = {"lines": objs}
            for i, o in enumerate(objs):
                if o is not None:
                    self._walk(doc, objs, i, f"Baris {i + 1}", None, "")
        else:
            obj = json.loads(text)
            holder = {"root": obj}
            self._walk(doc, holder, "root", "$", None, "")
        indent = None
        m = re.search(r"\n([ \t]+)\S", text)
        if m and not lines_mode:
            indent = m.group(1) if "\t" in m.group(1) else len(m.group(1))
        compact = not lines_mode and indent is None and not re.search(r'":\s', text)
        doc._json = (holder, lines_mode, indent, compact, "\\u" in text, enc, bom,  # type: ignore[attr-defined]
                     _detect_newline(text), text.endswith(("\n", "\r")))
        return doc

    def _walk(self, doc: Document, container, key, path: str, header: str | None, gpath: str) -> None:
        """`gpath` = jalur tanpa indeks (mis. nasabah[].kontak.email) — menjadi nama field."""
        val = container[key]
        if isinstance(val, dict):
            for k in list(val):
                self._walk(doc, val, k, f"{path}.{k}", str(k), f"{gpath}.{k}" if gpath else str(k))
        elif isinstance(val, list):
            for i in range(len(val)):
                self._walk(doc, val, i, f"{path}[{i}]", header, f"{gpath}[]")
        elif isinstance(val, str):
            if val.strip():
                doc.add([_list_run(container, key)], path, (header,) if header else (), kind="nilai",
                        field_name=gpath or None)
        elif isinstance(val, (int, float)) and not isinstance(val, bool):
            s = str(val)
            if header or len(s.lstrip("-")) >= 8:
                doc.add([_json_number_run(container, key)], path, (header,) if header else (), kind="nilai",
                        field_name=gpath or None)

    def save(self, doc: Document, out_path: Path) -> None:
        holder, lines_mode, indent, compact, ascii_, enc, bom, newline, trailing = doc._json  # type: ignore[attr-defined]
        if lines_mode:
            out = newline.join("" if o is None else json.dumps(o, ensure_ascii=ascii_) for o in holder["lines"])
            if trailing:
                out += newline
        else:
            seps = (",", ":") if compact else None
            out = json.dumps(holder["root"], ensure_ascii=ascii_, indent=indent, separators=seps)
            if newline != "\n":
                out = out.replace("\n", newline)
            if trailing:
                out += newline
        write_text(out_path, out, enc, bom)


def _json_number_run(container, key) -> TextRun:
    def get() -> str:
        v = container[key]
        return v if isinstance(v, str) else str(v)

    def set_(value: str) -> None:
        container[key] = value  # angka yang dianonimkan menjadi string
    return TextRun(get, set_)
