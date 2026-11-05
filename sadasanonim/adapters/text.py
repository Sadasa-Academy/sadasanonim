"""Adapter teks: TXT/MD, CSV/TSV, JSON/JSONL.

Encoding (termasuk BOM), akhir baris, dan pemisah kolom dipertahankan seperti aslinya.
"""

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path

from ..models import TextRun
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
class CsvAdapter(Adapter):
    extensions = (".csv", ".tsv")
    label = "CSV"

    def open(self, path: Path) -> Document:
        text, enc, bom = read_text(path)
        doc = Document(path=Path(path), format="csv")
        newline = _detect_newline(text)
        sample = text[:64 * 1024]
        if Path(path).suffix.lower() == ".tsv":
            dialect = csv.excel_tab
        else:
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
            except csv.Error:
                dialect = csv.excel
        rows = list(csv.reader(io.StringIO(text, newline=""), dialect))
        trailing_newline = text.endswith(("\n", "\r"))
        headers: list[str] = []
        if rows and _looks_like_header(rows):
            headers = rows[0]
        for r, row in enumerate(rows):
            for c, cell in enumerate(row):
                if not cell.strip():
                    continue
                h = headers[c] if headers and r > 0 and c < len(headers) else None
                doc.add([_list_run(row, c)], f"Baris {r + 1}, kolom {c + 1}" + (f" ({h})" if h else ""), (h,) if h else (),
                        kind="sel")
        doc._csv = (rows, dialect, newline, enc, bom, trailing_newline)  # type: ignore[attr-defined]
        if "," in getattr(dialect, "delimiter", ",") and len(rows) > 1 and len(set(map(len, rows))) > 2:
            doc.note("Jumlah kolom per baris tidak seragam; periksa hasil CSV.")
        return doc

    def save(self, doc: Document, out_path: Path) -> None:
        rows, dialect, newline, enc, bom, trailing = doc._csv  # type: ignore[attr-defined]
        buf = io.StringIO(newline="")
        w = csv.writer(buf, delimiter=dialect.delimiter, quotechar=dialect.quotechar or '"',
                       doublequote=getattr(dialect, "doublequote", True), escapechar=getattr(dialect, "escapechar", None),
                       lineterminator=newline, quoting=csv.QUOTE_MINIMAL)
        w.writerows(rows)
        out = buf.getvalue()
        if not trailing and out.endswith(newline):
            out = out[: -len(newline)]
        write_text(out_path, out, enc, bom)


def _looks_like_header(rows: list[list[str]]) -> bool:
    first = [c.strip() for c in rows[0]]
    if len(first) < 2 or any(not c for c in first) and sum(bool(c) for c in first) < 2:
        return False
    numeric = sum(bool(re.fullmatch(r"[-+]?[\d.,]+", c)) for c in first)
    if numeric:
        return False
    if len(rows) > 1:
        try:
            return csv.Sniffer().has_header("\n".join(",".join(r) for r in rows[:20])) or all(len(c) <= 40 for c in first)
        except csv.Error:
            return all(len(c) <= 40 for c in first)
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
                    self._walk(doc, objs, i, f"Baris {i + 1}", None)
        else:
            obj = json.loads(text)
            holder = {"root": obj}
            self._walk(doc, holder, "root", "$", None)
        indent = None
        m = re.search(r"\n([ \t]+)\S", text)
        if m and not lines_mode:
            indent = m.group(1) if "\t" in m.group(1) else len(m.group(1))
        compact = not lines_mode and indent is None and not re.search(r'":\s', text)
        doc._json = (holder, lines_mode, indent, compact, "\\u" in text, enc, bom,  # type: ignore[attr-defined]
                     _detect_newline(text), text.endswith(("\n", "\r")))
        return doc

    def _walk(self, doc: Document, container, key, path: str, header: str | None) -> None:
        val = container[key]
        if isinstance(val, dict):
            for k in list(val):
                self._walk(doc, val, k, f"{path}.{k}", str(k))
        elif isinstance(val, list):
            for i in range(len(val)):
                self._walk(doc, val, i, f"{path}[{i}]", header)
        elif isinstance(val, str):
            if val.strip():
                doc.add([_list_run(container, key)], path, (header,) if header else (), kind="nilai")
        elif isinstance(val, (int, float)) and not isinstance(val, bool):
            s = str(val)
            if header or len(s.lstrip("-")) >= 8:
                doc.add([_json_number_run(container, key)], path, (header,) if header else (), kind="nilai")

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
