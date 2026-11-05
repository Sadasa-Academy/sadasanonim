"""Inventaris field, field manual, rencana, templat, dan copy-on-write shared string."""

import pytest

from sadasanonim.engine import Session
from sadasanonim.plan import FieldRule, Plan, header_signature, save_template
from sadasanonim.settings import Settings
from sadasanonim.transform import mask

ROWS = [
    "No;Nama Investor;Nomor Rekening;Nomor SID;Kode Partisipan;Alamat 1;Alamat 2;Kewarganegaraan",
    "1;Budi Santoso;AG3MYLR90137;IDD2205123456A1;AB001X9Z;Jakarta Barat;Jakarta Barat;INDONESIA",
    "2;Siti Aminah;AG7QRG110119;IDD2205987654B2;CD002Y8W;Jl. Melati No. 5 RT 01/RW 02;Jawa Tengah;INDONESIA",
    "3;Agus Pratama;AG1RBEJ00114;IDD2205555555C3;EF003Z7V;Depok;Jawa Barat;INDONESIA",
    "4;Rina Wulandari;AG9RXJ330158;IDD2205777777D4;GH004A6U;Bogor;Jawa Barat;INDONESIA",
    "5;Dewi Lestari;AG2VULX20125;IDD2205888888E5;IJ005B5T;Jambi;Jambi;INDONESIA",
]


@pytest.fixture
def efek_csv(tmp_path):
    p = tmp_path / "efek.csv"
    p.write_text("\n".join(ROWS) + "\n", encoding="utf-8")
    return p


def scan(path, plan=None, **kw):
    s = Settings(**kw)
    sess = Session(s, plan=plan)
    sess.scan([path])
    assert sess.results[0].error is None, sess.results[0].error
    return sess, sess.results[0]


def test_masking_alfanumerik():
    assert mask("AG3MYLR90137", "nomor_rekening") == "********0137"
    assert mask("3174012501850001", "nik") == "3174********0001"
    assert mask("0812-3456-7890") == "****-****-7890"


def test_sid_dikenali_header(efek_csv):
    sess, r = scan(efek_csv)
    action, cid, tech, _ = sess.field_action(r, "Nomor SID")
    assert (action, cid, tech) == ("anonimkan", "pengenal_investor", "pseudonim")


def test_inventaris_dan_peringatan_pengenal(efek_csv):
    sess, r = scan(efek_csv)
    st = r.fields["Kode Partisipan"]
    assert st.cells == 5 and st.unique_ratio == 1.0
    assert st.potential_identifier, "kolom kode unik yang tidak dianonimkan harus diberi peringatan"
    assert not r.fields["Alamat 2"].potential_identifier
    assert all("Budi" not in s for s in r.fields["Nama Investor"].samples), "contoh selalu tersamar"


def test_field_manual_dan_biarkan(efek_csv, tmp_path):
    plan = Plan(fields={"Kode Partisipan": FieldRule(category="pengenal_lain", technique="masking"),
                        "Kewarganegaraan": FieldRule(action="biarkan")})
    sess, r = scan(efek_csv, plan)
    sess.apply(tmp_path / "out")
    lines = r.output.read_text().splitlines()
    cols = lines[1].split(";")
    assert cols[1].startswith("[NAMA_") and cols[3].startswith("[SID_")
    assert cols[2] == "********0137"
    assert cols[4] == mask("AB001X9Z", "pengenal_lain") == "****1X9Z"
    assert cols[7] == "INDONESIA", "kolom yang dibiarkan tidak berubah"
    assert r.residual == []


def test_regex_nama_kolom(efek_csv):
    plan = Plan(fields={"re:^Alamat": FieldRule(action="biarkan")})
    sess, r = scan(efek_csv, plan)
    assert sess.field_action(r, "Alamat 1")[0] == "biarkan"


def test_shared_string_copy_on_write(tmp_path):
    """'Jakarta Barat' di Alamat 1 (dianonimkan) tidak boleh mengubah 'Jakarta Barat' di Alamat 2 (dibiarkan)."""
    pytest.importorskip("openpyxl", reason="openpyxl diperlukan untuk uji Excel")
    import openpyxl
    pytest.importorskip("openpyxl", reason="openpyxl diperlukan untuk uji Excel")
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    for row in ROWS:
        ws.append(row.split(";"))
    src = tmp_path / "efek.xlsx"
    wb.save(src)
    plan = Plan(fields={"Alamat 1": FieldRule(category="alamat_rumah", technique="redaksi")})
    sess, r = scan(src, plan)
    sess.apply(tmp_path / "out")
    out = openpyxl.load_workbook(r.output).active
    assert out["F2"].value == "[ALAMAT DIHAPUS]"
    assert out["G2"].value == "Jakarta Barat"
    assert out["D2"].value.startswith("[SID_")


def test_rencana_yaml_bolak_balik(efek_csv, tmp_path):
    sess, r = scan(efek_csv)
    path = tmp_path / "rencana.yaml"
    sess.effective_plan(r).save(path)
    loaded = Plan.load(path)
    assert loaded.fields["Nomor SID"].category == "pengenal_investor"
    assert loaded.fields["Kode Partisipan"].action == "biarkan"
    loaded.fields["Kewarganegaraan"] = FieldRule(action="biarkan")
    sess2, r2 = scan(efek_csv, loaded)
    assert sess2.field_action(r2, "Kewarganegaraan")[0] == "biarkan"


def test_templat_otomatis(efek_csv, tmp_path):
    sess, r = scan(efek_csv)
    plan = sess.effective_plan(r)
    plan.fields["Kewarganegaraan"] = FieldRule(action="biarkan")
    save_template(plan, "KSEI Daftar Pemegang")
    other = tmp_path / "efek_minggu_depan.csv"
    other.write_text("\n".join(ROWS[:3]) + "\n", encoding="utf-8")
    sess2, r2 = scan(other)
    assert r2.template_applied == "KSEI Daftar Pemegang"
    assert sess2.field_action(r2, "Kewarganegaraan")[0] == "biarkan"
    assert r2.signature == header_signature(ROWS[0].split(";"))


def test_keputusan_pengguna_menang(efek_csv, tmp_path):
    sess, r = scan(efek_csv)
    target = next(f for f in r.findings if f.text == "Budi Santoso")
    sess.set_decision(target.id, False)
    sess.evaluate(r)
    sess.apply(tmp_path / "out")
    assert "Budi Santoso" in r.output.read_text()
    assert r.residual == []


def test_pola_nilai_manual_di_teks_bebas(tmp_path):
    from sadasanonim.plan import ValuePattern
    p = tmp_path / "memo.txt"
    p.write_text("Investor dengan SID IDD2205123456A1 mengajukan keberatan.\n", encoding="utf-8")
    plan = Plan(patterns=[ValuePattern(r"IDD\w{10,}", "pengenal_investor")])
    sess, r = scan(p, plan)
    sess.apply(tmp_path / "out")
    assert "IDD2205123456A1" not in r.output.read_text()
    assert "[SID_001]" in r.output.read_text()
