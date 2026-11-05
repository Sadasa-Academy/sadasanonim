"""Korpus uji SINTETIS. Semua nama, NIK, nomor, dan alamat di sini fiktif.

Jangan pernah menambahkan dokumen berisi data nyata ke folder tests/.
"""

from __future__ import annotations

import io
import json
from datetime import datetime
from pathlib import Path

import pytest

NIK = "3174012501850001"        # struktur valid (Jakarta Selatan, 25-01-1985), fiktif
NIK_ANAK = "3273015203150003"   # perempuan, 12-03-2015
HP = "0812-3456-7890"
EMAIL = "budi.santoso@contoh.co.id"


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv("SADASANONIM_HOME", str(tmp_path / "home"))


def _png(w=120, h=80) -> bytes:
    from PIL import Image
    im = Image.new("RGB", (w, h), (200, 30, 30))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


@pytest.fixture
def docx_file(tmp_path) -> Path:
    pytest.importorskip("docx", reason="python-docx diperlukan untuk uji Word: pip install -e \".[dev]\"")
    from docx import Document
    from docx.shared import RGBColor

    d = Document()
    d.core_properties.author = "Penulis Asli"
    d.core_properties.last_modified_by = "Editor Asli"
    d.core_properties.title = "Laporan untuk Budi Santoso"
    d.add_heading("II. Hasil Verifikasi Debitur", level=1)
    p = d.add_paragraph("Berdasarkan hasil verifikasi, debitur atas nama ")
    r = p.add_run("Bu")
    r.bold = True
    r2 = p.add_run("di Santoso")
    r2.bold = True
    r2.font.color.rgb = RGBColor(0x8C, 0x1A, 0x10)
    p.add_run(f" (NIK {NIK}) yang beralamat di Jl. Kenanga No. 12, RT 004/RW 007, Kel. Cipete Utara, "
              "Jakarta Selatan mengajukan restrukturisasi kredit kepada PT Bank Contoh Tbk.")
    d.add_paragraph(f"Rekening 1234567890 tercatat dengan saldo rata-rata Rp 48.250.000. Debitur dapat dihubungi "
                    f"melalui {HP} atau {EMAIL}.")
    d.add_paragraph("Catatan analis: debitur menyampaikan sedang menjalani perawatan pascaoperasi sehingga usahanya "
                    "terhenti dua bulan.")
    t = d.add_table(rows=3, cols=3)
    for i, h in enumerate(["Nama", "NIK", "No. HP"]):
        t.cell(0, i).text = h
    t.cell(1, 0).text, t.cell(1, 1).text, t.cell(1, 2).text = "Rina Wulandari", "3174014107900002", "081298765432"
    t.cell(2, 0).text, t.cell(2, 1).text, t.cell(2, 2).text = "Agus Pratama", "3171010203880004", "+62 813 1111 2222"
    sec = d.sections[0]
    sec.header.paragraphs[0].text = "RAHASIA — disiapkan untuk siti.aminah@contoh.co.id"
    pic = tmp_path / "foto.png"
    pic.write_bytes(_png())
    d.add_picture(str(pic))
    out = tmp_path / "Laporan_Debitur.docx"
    d.save(out)
    return out


@pytest.fixture
def xlsx_file(tmp_path) -> Path:
    pytest.importorskip("openpyxl", reason="openpyxl diperlukan untuk uji Excel")
    from openpyxl import Workbook
    from openpyxl.comments import Comment
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "Nasabah"
    ws.append(["Daftar Nasabah KUR"])
    headers = ["Nama Nasabah", "NIK", "Tanggal Lahir", "No HP", "Saldo", "Kota", "Plafon x2"]
    ws.append(headers)
    for c in ws[2]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="C40000")
    ws.append(["Budi Santoso", int(NIK), datetime(1985, 1, 25), "081234567890", 48250000, "Jakarta", "=E3*2"])
    ws.append(["Siti Aminah", "3273015203900003", datetime(1990, 3, 12), "0813-2222-3333", 1500000, "Bandung", "=E4*2"])
    ws.append(["Budi Santoso", int(NIK), datetime(1985, 1, 25), "081234567890", 99000, "Jakarta", "=E5*2"])
    ws["A3"].comment = Comment("Debitur prioritas, hubungi via budi.santoso@contoh.co.id", "Analis Asli")
    ws["E3"].number_format = "#,##0"
    ws.column_dimensions["A"].width = 28
    hidden = wb.create_sheet("Kontak")
    hidden.sheet_state = "hidden"
    hidden.append(["Email", "Catatan"])
    hidden.append([EMAIL, "password: S3cr3t!pass"])
    wb.properties.creator = "Penulis Asli"
    out = tmp_path / "Data_Nasabah.xlsx"
    wb.save(out)
    return out


@pytest.fixture
def csv_file(tmp_path) -> Path:
    rows = ["Nama;NIK;Email;Kota", f"Budi Santoso;{NIK};{EMAIL};Jakarta", "Agus Pratama;3171010203880004;agus@contoh.id;Bogor"]
    out = tmp_path / "export.csv"
    out.write_bytes(b"\xef\xbb\xbf" + "\r\n".join(rows).encode() + b"\r\n")
    return out


@pytest.fixture
def txt_file(tmp_path) -> Path:
    out = tmp_path / "catatan.txt"
    out.write_text(f"Wawancara dengan Bapak Budi Santoso.\nNIK: {NIK}\nHP: {HP}\n\nServer db01.bank.internal "
                   f"(10.20.30.40) password: S3cr3t!x\n", encoding="utf-8")
    return out


@pytest.fixture
def json_file(tmp_path) -> Path:
    data = {"nasabah": [{"nama": "Budi Santoso", "nik": int(NIK), "kontak": {"email": EMAIL, "hp": HP}, "aktif": True,
                         "catatan": "kolektibilitas 2 (DPK)"}], "versi": 3}
    out = tmp_path / "data.json"
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out
