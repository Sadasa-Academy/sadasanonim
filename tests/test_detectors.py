from datetime import date

import pytest
from conftest import EMAIL, HP, NIK

from sadasanonim.detectors import DetectionPipeline
from sadasanonim.detectors import validators as v
from sadasanonim.detectors.header import HeaderMatcher
from sadasanonim.settings import Settings


@pytest.fixture(scope="module")
def pipe():
    return DetectionPipeline(Settings(keywords=["Proyek Garuda"], whitelist=["PT Bank Contoh Tbk"]), today=date(2026, 11, 5))


def cats(findings):
    return {f.category_id: f.text for f in findings}


def test_nik_structure():
    assert v.is_nik(NIK)
    assert v.nik_parts("3174014107900002")["female"]
    assert not v.is_nik("9999012501850001")      # kode provinsi tidak ada
    assert not v.is_nik("3174013213850001")      # bulan 13
    assert not v.is_nik("12345")


def test_luhn_and_card():
    assert v.is_card_number("4111 1111 1111 1111")
    assert not v.is_card_number("4111 1111 1111 1112")
    assert v.is_imei("490154203237518")


def test_identitas_dengan_label(pipe):
    f = cats(pipe.detect(f"Nama Lengkap: Budi Santoso, NIK: {NIK}, No. KK 3273011203120002"))
    assert f["nama_lengkap"] == "Budi Santoso"
    assert f["nik"] == NIK
    assert f["nomor_kk"] == "3273011203120002"


def test_kontak(pipe):
    f = cats(pipe.detect(f"Hubungi {HP} atau {EMAIL}."))
    assert f["nomor_telepon"] == HP
    assert f["alamat_email"] == EMAIL


def test_alamat(pipe):
    t = "beralamat di Jl. Kenanga No. 12, RT 004/RW 007, Kel. Cipete Utara, Jakarta Selatan"
    assert "Jl. Kenanga No. 12, RT 004/RW 007" in cats(pipe.detect(t))["alamat_rumah"]


def test_data_spesifik(pipe):
    f = cats(pipe.detect("Debitur menjalani perawatan pascaoperasi. Kolektibilitas 2 (DPK). Saldo Rp 48.250.000."))
    assert f["riwayat_penyakit"] == "perawatan pascaoperasi"
    assert f["informasi_kredit"] == "2 (DPK)"
    assert f["saldo_rekening"] == "Rp 48.250.000"


def test_anak_dari_tanggal_lahir(pipe):
    f = cats(pipe.detect("Tempat/Tgl Lahir: Bandung, 12-03-2015"))
    assert "identitas_anak" in f and "tanggal_lahir" not in f
    f = cats(pipe.detect("Tanggal lahir: 25-01-1985"))
    assert "tanggal_lahir" in f


def test_iso27001(pipe):
    t = ("Server db01.bank.internal (10.20.30.40) password: S3cr3t!x token ghp_abcdefghijklmnopqrstuvwxyz0123456789AB "
         "RAHASIA Proyek Garuda IP 36.68.12.5")
    f = pipe.detect(t)
    got = {(x.category_id, x.text) for x in f}
    assert ("infrastruktur_internal", "db01.bank.internal") in got
    assert ("infrastruktur_internal", "10.20.30.40") in got
    assert ("kredensial_secret", "S3cr3t!x") in got
    assert ("label_klasifikasi", "RAHASIA") in got
    assert ("kata_kunci_kustom", "Proyek Garuda") in got
    assert ("ip_address", "36.68.12.5") in got


def test_whitelist(pipe):
    assert not pipe.detect("kepada PT Bank Contoh Tbk cabang Kemang")


def test_tidak_ada_positif_palsu_umum(pipe):
    for t in ["Rapat dimulai pukul 10.30 di ruang 4.", "Total 1.250 unit terjual pada 2025.",
              "Versi 3.10.4 dirilis.", "Nama produk: Kopi Susu Gula Aren"]:
        risky = [f for f in pipe.detect(t) if f.confidence >= 0.6 and f.category_id != "nama_lengkap"]
        assert not risky, (t, risky)


def test_header_matcher():
    m = HeaderMatcher(Settings().categories())
    assert m.match("Nama Nasabah")[0] == "nama_lengkap"
    assert m.match("No. HP")[0] == "nomor_telepon"
    assert m.match("NIK")[0] == "nik"
    assert m.match("Nama Produk") is None
    assert m.match("Alamat Sesuai KTP")[0] == "alamat_rumah"


def test_profil_ganda_digabung():
    s = Settings(profiles=("uu_pdp", "iso27001"))
    cats_ = s.categories()
    assert len([c for c in cats_.values() if c.nomor]) == 48
    assert set(cats_["nik"].profil) == {"uu_pdp", "iso27001"}
    assert sum(c.spesifik for c in cats_.values()) == 18


def test_data_spesifik_terkunci():
    s = Settings(reversible={"riwayat_penyakit": True}, technique={"riwayat_penyakit": "pseudonim"})
    assert not s.is_reversible("riwayat_penyakit")
    s.allow_reversible_specific = True
    assert s.is_reversible("riwayat_penyakit")
    assert s.unlocked_specific() == ["riwayat_penyakit"]


def test_header_variasi_nyata():
    m = HeaderMatcher(Settings().categories())
    assert m.match("Nama Investor")[0] == "nama_lengkap"
    assert m.match("Nama Pemegang Rekening")[0] == "nama_lengkap"
    assert m.match("Alamat 1")[0] == "alamat_rumah"
    assert m.match("No. Telp. 2")[0] == "nomor_telepon"
    assert m.match("Nomor KTP")[0] == "nik"
    assert m.match("Nama Efek") is None
    assert m.match("Nama Bank") is None


def test_sel_csv_gaya_excel(pipe):
    f = pipe.detect('="081234567890"', headers=["No. Telp."])
    assert f[0].text == "081234567890", "pembungkus =\"…\" dipertahankan"


def test_pesan_password_lemah_jelas():
    from sadasanonim.engine import _safe_error
    from sadasanonim.vault import VaultError, check_password
    try:
        check_password("pendek")
    except VaultError as exc:
        assert "minimal 12" in _safe_error(exc)
