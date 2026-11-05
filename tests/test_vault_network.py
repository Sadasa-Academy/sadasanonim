import socket

import pytest
from conftest import NIK

from sadasanonim import network
from sadasanonim.engine import Session, restore
from sadasanonim.settings import Settings
from sadasanonim.vault import Vault, VaultError, password_strength

PW = "Uji-Password-2026"


def test_siklus_vault(xlsx_file, docx_file, tmp_path):
    pytest.importorskip("openpyxl", reason="openpyxl diperlukan untuk uji Excel")
    import openpyxl
    sess = Session(Settings())
    sess.scan([xlsx_file, docx_file])
    vpath = tmp_path / "aman" / "sesi.snvault"
    sess.apply(tmp_path / "out", vpath, PW)
    assert vpath.exists()
    header = Vault.read_header(vpath)
    assert "Budi" not in vpath.read_bytes().decode("latin-1"), "isi vault terenkripsi"
    assert header["jumlah_entri"] > 0

    v = Vault.open(vpath, PW)
    out_xlsx = sess.results[0].output
    res = restore(out_xlsx, v, tmp_path / "pulih")
    assert res.hash_match is True
    ws = openpyxl.load_workbook(res.output)["Nasabah"]
    assert ws["A3"].value == "Budi Santoso", "nama dipulihkan"
    assert ws["B3"].value == "3174********0001", "masking tidak dapat dipulihkan"
    assert res.restored.get("nama_lengkap", 0) >= 2


def test_vault_password_salah(tmp_path, txt_file):
    sess = Session(Settings())
    sess.scan([txt_file])
    vp = tmp_path / "v.snvault"
    sess.apply(tmp_path / "out", vp, PW)
    with pytest.raises(VaultError):
        Vault.open(vp, "password-yang-salah-123")


def test_vault_diubah_ditolak(tmp_path, txt_file):
    sess = Session(Settings())
    sess.scan([txt_file])
    vp = tmp_path / "v.snvault"
    sess.apply(tmp_path / "out", vp, PW)
    data = bytearray(vp.read_bytes())
    data[-5] ^= 0xFF
    vp.write_bytes(bytes(data))
    with pytest.raises(VaultError):
        Vault.open(vp, PW)


def test_password_lemah_ditolak(tmp_path):
    with pytest.raises(VaultError):
        Vault().save(tmp_path / "x.snvault", "pendek")
    assert password_strength("Uji-Password-2026-Panjang") >= 3


def test_secret_tidak_pernah_masuk_vault(txt_file, tmp_path):
    s = Settings(technique={"kredensial_secret": "pseudonim"}, reversible={"kredensial_secret": True})
    sess = Session(s)
    sess.scan([txt_file])
    sess.apply(tmp_path / "out", tmp_path / "v.snvault", PW)
    v = Vault.open(tmp_path / "v.snvault", PW)
    assert all(e.category_id != "kredensial_secret" for e in v.entries.values())
    assert NIK not in {e.original for e in v.entries.values()}, "NIK dimasking, bukan pseudonim"


def test_kill_switch():
    network.enable()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        with pytest.raises(network.NetworkBlocked):
            s.connect(("192.0.2.1", 80))
        s.close()
        with pytest.raises(network.NetworkBlocked):
            socket.create_connection(("example.com", 443))
        assert network.self_test()["hasil"] == "LULUS"
        assert network.LOG.attempts
    finally:
        network.disable()


def test_cli(tmp_path, docx_file, monkeypatch, capsys):
    from sadasanonim.cli import main
    monkeypatch.setenv("SADASANONIM_VAULT_PASSWORD", PW)
    assert main(["anonimkan", str(docx_file), "-o", str(tmp_path / "o"), "--vault", str(tmp_path / "v" / "a.snvault"),
                 "--laporan", "keduanya", "--diam"]) == 0
    html = (tmp_path / "o" / "laporan_audit.html").read_text()
    assert "Budi" not in html and NIK not in html, "laporan tanpa nilai data pribadi"
    assert main(["pindai", str(docx_file)]) == 0
    out = capsys.readouterr().out
    assert NIK not in out, "keluaran pindai tersamar"
    assert main(["pulihkan", str(tmp_path / "o" / "Laporan_Debitur_anon.docx"), "--vault", str(tmp_path / "v" / "a.snvault"),
                 "-o", str(tmp_path / "p")]) == 0
    network.disable()
