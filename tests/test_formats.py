"""Uji end-to-end: format terjaga, data hilang, verifier bersih — dibuka ulang dengan library independen."""

import json
import zipfile

import pytest
from conftest import EMAIL, NIK

from sadasanonim.engine import Session
from sadasanonim.settings import Settings


def run(files, tmp_path, **kw):
    s = Settings(whitelist=["PT Bank Contoh Tbk"], **kw)
    sess = Session(s)
    sess.scan(files)
    sess.apply(tmp_path / "out")
    for r in sess.results:
        assert r.error is None, r.error
    return sess


def all_text_of_zip(path) -> str:
    with zipfile.ZipFile(path) as z:
        return "\n".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.endswith((".xml", ".rels")))


def test_docx(docx_file, tmp_path):
    pytest.importorskip("docx", reason="python-docx diperlukan untuk uji Word: pip install -e \".[dev]\"")
    from docx import Document
    sess = run([docx_file], tmp_path)
    r = sess.results[0]
    assert r.residual == []
    raw = all_text_of_zip(r.output)
    for secret in ("Budi Santoso", "Santoso", NIK, "budi.santoso", "siti.aminah", "Rina Wulandari", "pascaoperasi",
                   "Penulis Asli", "Editor Asli", "1234567890"):
        assert secret not in raw, secret
    d = Document(r.output)
    p = d.paragraphs[1]
    assert "[NAMA_001]" in p.text
    bold = [run.text for run in p.runs if run.bold]
    assert "[NAMA_001]" in bold, "format run pertama harus ikut"
    assert d.tables[0].rows[0].cells[0].text == "Nama", "header tabel tetap"
    assert d.tables[0].rows[1].cells[1].text == "3174********0002"
    assert "RAHASIA" in d.sections[0].header.paragraphs[0].text, "label klasifikasi dibiarkan"
    assert "PT Bank Contoh Tbk" in p.text, "whitelist dihormati"
    assert r.doc.images_replaced == 1


def test_xlsx(xlsx_file, tmp_path):
    pytest.importorskip("openpyxl", reason="openpyxl diperlukan untuk uji Excel")
    import openpyxl
    sess = run([xlsx_file], tmp_path)
    r = sess.results[0]
    assert r.residual == []
    raw = all_text_of_zip(r.output)
    for secret in ("Budi Santoso", "Siti Aminah", NIK, "budi.santoso", "S3cr3t!pass", "Penulis Asli", "Analis Asli"):
        assert secret not in raw, secret
    wb = openpyxl.load_workbook(r.output)
    ws = wb["Nasabah"]
    assert ws["A2"].value == "Nama Nasabah" and ws["A2"].font.b and ws["A2"].fill.fgColor.rgb.endswith("C40000")
    assert ws["A3"].value == ws["A5"].value == "[NAMA_001]", "pseudonim konsisten"
    assert ws["B3"].value == "3174********0001"
    assert ws["C3"].value == "kelahiran 1980-an"
    assert ws["G3"].value == "=E3*2", "rumus dipertahankan"
    assert ws["F3"].value == "Jakarta", "kolom non-pribadi tidak diubah"
    assert ws.column_dimensions["A"].width == 28
    assert wb["Kontak"].sheet_state == "hidden"
    assert ws["A3"].comment.author == "Anonim"
    assert EMAIL not in ws["A3"].comment.text


def test_csv(csv_file, tmp_path):
    sess = run([csv_file], tmp_path)
    data = sess.results[0].output.read_bytes()
    assert data.startswith(b"\xef\xbb\xbf"), "BOM dipertahankan"
    text = data[3:].decode()
    assert "\r\n" in text and text.endswith("\r\n"), "CRLF dipertahankan"
    lines = text.split("\r\n")
    assert lines[0] == "Nama;NIK;Email;Kota"
    assert lines[1].split(";")[3] == "Jakarta"
    assert NIK not in text and EMAIL not in text


def test_txt(txt_file, tmp_path):
    sess = run([txt_file], tmp_path)
    out = sess.results[0].output.read_text()
    assert "Budi Santoso" not in out and "S3cr3t" not in out and "10.20.30.40" not in out
    assert out.count("\n") == txt_file.read_text().count("\n")


def test_json(json_file, tmp_path):
    sess = run([json_file], tmp_path)
    out = json.loads(sess.results[0].output.read_text())
    n = out["nasabah"][0]
    assert list(n) == list(json.loads(json_file.read_text())["nasabah"][0]), "urutan kunci tetap"
    assert n["nama"].startswith("[NAMA_") and n["aktif"] is True and out["versi"] == 3
    assert n["kontak"]["email"].startswith("[EMAIL_")


def test_konsistensi_antar_berkas(docx_file, csv_file, tmp_path):
    sess = run([docx_file, csv_file], tmp_path)
    csv_text = sess.results[1].output.read_text(encoding="utf-8-sig")
    assert "[NAMA_001]" in csv_text, "nama yang sama mendapat pseudonim yang sama di berkas lain"


def test_tolak_manual(txt_file, tmp_path):
    s = Settings()
    sess = Session(s)
    sess.scan([txt_file])
    for f in sess.results[0].findings:
        if f.category_id == "nama_lengkap":
            f.decision = False
    sess.apply(tmp_path / "out")
    assert "Budi Santoso" in sess.results[0].output.read_text()
    assert sess.results[0].residual == [], "temuan yang sengaja ditolak bukan sisa"


@pytest.mark.parametrize("bad", ["rusak.docx", "rusak.xlsx"])
def test_berkas_rusak_tidak_menghentikan_sesi(tmp_path, bad, txt_file):
    p = tmp_path / bad
    p.write_bytes(b"bukan zip")
    sess = Session(Settings())
    sess.scan([p, txt_file])
    assert sess.results[0].error and sess.results[1].error is None


def test_docx_komentar_revisi_tautan(tmp_path):
    """Komentar, tracked changes, dan hyperlink mailto ikut dianonimkan."""
    pytest.importorskip("docx", reason="python-docx diperlukan untuk uji Word: pip install -e \".[dev]\"")
    from docx import Document
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.oxml.ns import qn
    from lxml import etree

    d = Document()
    p = d.add_paragraph("Disetujui oleh tim. ")
    d.add_comment(p.runs, text="Konfirmasi ke Budi Santoso di 0812-3456-7890", author="Reviewer Asli", initials="RA")
    # tracked change: sisipan nama + penghapusan email
    ins = etree.SubElement(p._p, qn("w:ins"), {qn("w:id"): "1", qn("w:author"): "Editor Asli", qn("w:date"): "2026-01-01T00:00:00Z"})
    r = etree.SubElement(ins, qn("w:r"))
    etree.SubElement(r, qn("w:t")).text = "Debitur: Agus Pratama."
    dl = etree.SubElement(p._p, qn("w:del"), {qn("w:id"): "2", qn("w:author"): "Editor Asli", qn("w:date"): "2026-01-01T00:00:00Z"})
    r2 = etree.SubElement(dl, qn("w:r"))
    etree.SubElement(r2, qn("w:delText")).text = "lama: agus.lama@contoh.id"
    rid = d.part.relate_to("mailto:agus@contoh.id", RT.HYPERLINK, is_external=True)
    h = etree.SubElement(d.add_paragraph()._p, qn("w:hyperlink"), {qn("r:id"): rid})
    hr = etree.SubElement(h, qn("w:r"))
    etree.SubElement(hr, qn("w:t")).text = "Kirim email"
    src = tmp_path / "revisi.docx"
    d.save(src)

    sess = run([src], tmp_path)
    r = sess.results[0]
    raw = all_text_of_zip(r.output)
    for secret in ("Budi Santoso", "0812-3456-7890", "Reviewer Asli", "Editor Asli", "agus.lama", "agus@contoh.id", "Agus Pratama"):
        assert secret not in raw, secret
    assert "w:del " not in raw and "<w:ins " not in raw, "tracked changes diterima"
    assert r.doc.tracked_changes_accepted >= 2
    Document(r.output)  # tetap bisa dibuka


def test_csv_sel_tak_berubah_identik(tmp_path):
    """Sel yang tidak dianonimkan ditulis ulang byte demi byte, termasuk gaya Excel ="0812…"."""
    src = tmp_path / "efek.csv"
    lines = ['No;Nama Investor;Kode Efek;No. Telp.;Keterangan',
             '1;Budi Santoso;BBCA;="081234567890";"teks; dengan titik koma"',
             '2;"Siti Aminah";TLKM;="081398765432";  spasi tetap  ']
    src.write_bytes(("\r\n".join(lines) + "\r\n").encode("cp1252"))
    sess = run([src], tmp_path)
    out = sess.results[0].output.read_bytes().decode("cp1252").split("\r\n")
    assert out[0] == lines[0]
    a = out[1].split(";")
    assert a[0] == "1" and a[2] == "BBCA" and a[3] == '="[TELEPON_001]"', out[1]
    assert out[1].endswith(';"teks; dengan titik koma"')
    assert out[2].startswith('2;"[NAMA_') and out[2].endswith(";  spasi tetap  "), "kutipan asli dipertahankan"
