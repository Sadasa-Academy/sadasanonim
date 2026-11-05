"""Izin berkas (App Sandbox macOS disimulasikan dengan monkeypatch) dan pembersihan folder sementara."""

import errno
import os
import tempfile
import time

import pytest

from sadasanonim import access
from sadasanonim.engine import TMP_PREFIX, Session, _safe_error, cleanup_stale_tmp
from sadasanonim.settings import Settings


def _deny_dir(monkeypatch, denied):
    """Tolak pembuatan berkas di `denied` seperti sandbox macOS (EPERM)."""
    real = tempfile.NamedTemporaryFile

    def fake(*a, **kw):
        if str(kw.get("dir", "")).startswith(str(denied)):
            raise PermissionError(errno.EPERM, "Operation not permitted", str(denied))
        return real(*a, **kw)
    monkeypatch.setattr(access.tempfile, "NamedTemporaryFile", fake)


def test_cek_izin_dasar(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("x")
    assert access.can_read(f) and access.can_read(tmp_path)
    assert not access.can_read(tmp_path / "tidak-ada.txt")
    assert access.can_write_dir(tmp_path) and access.can_write_dir(tmp_path / "baru" / "lagi")
    v = tmp_path / "v" / "sesi.snvault"
    assert access.can_write_file(v) and not v.exists(), "berkas uji vault dihapus lagi"


def test_pesan_galat_izin_ramah():
    msg = _safe_error(PermissionError(errno.EPERM, "Operation not permitted", "/Users/x/Downloads/laporan.csv"))
    assert "laporan.csv" in msg and "Sistem operasi" in msg and "/Users" not in msg
    assert access.is_permission_error(OSError(errno.EACCES, "denied"))


def test_apply_berhenti_sebelum_memproses_bila_folder_ditolak(csv_file, tmp_path, monkeypatch):
    sess = Session(Settings())
    sess.scan([csv_file])
    out = tmp_path / "terkunci"
    out.mkdir()
    _deny_dir(monkeypatch, out)
    with pytest.raises(PermissionError) as ei:
        sess.apply(out)
    assert not sess.applied, "sesi tetap utuh sehingga bisa langsung diproses ulang ke folder lain"
    assert "terkunci" in _safe_error(ei.value)
    assert not any(out.iterdir())
    sess.apply(tmp_path / "boleh")
    assert sess.results[0].output and sess.results[0].output.exists()


def test_folder_sementara_malas_dan_pembersihan(csv_file, tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    sess = Session(Settings())
    sess.scan([csv_file])
    sess.apply(tmp_path / "hasil")
    assert not list(tmp_path.glob(TMP_PREFIX + "*")), "tidak ada folder sementara tersisa untuk CSV"
    lama, baru = tmp_path / (TMP_PREFIX + "lama"), tmp_path / (TMP_PREFIX + "baru")
    lama.mkdir()
    baru.mkdir()
    t = time.time() - 24 * 3600
    os.utime(lama, (t, t))
    assert cleanup_stale_tmp() == 1
    assert not lama.exists() and baru.exists()
