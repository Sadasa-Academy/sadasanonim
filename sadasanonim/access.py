"""Pemeriksaan izin baca/tulis sebelum pekerjaan berat dimulai.

Di macOS App Sandbox, aplikasi hanya boleh membaca/menulis lokasi yang diserahkan pengguna lewat dialog
sistem atau seret-lepas dari Finder. Nama & ukuran berkas di luar itu tetap terlihat (metadata), tetapi
isinya ditolak dengan `PermissionError` (Errno 1 "Operation not permitted"). Pemeriksaan ini menangkap
kondisi itu sejak awal — bukan setelah berkas 40 MB selesai diproses.
"""

from __future__ import annotations

import errno
import os
import tempfile
from pathlib import Path

PERMISSION_ERRNOS = {errno.EPERM, errno.EACCES}


def can_read(path: Path) -> bool:
    """True bila isi berkas (atau daftar isi folder) benar-benar dapat dibaca."""
    path = Path(path)
    try:
        if path.is_dir():
            next(os.scandir(path), None)
        else:
            with open(path, "rb") as fh:
                fh.read(1)
        return True
    except OSError:
        return False


def _existing_ancestor(path: Path) -> Path:
    p = Path(path)
    while not p.exists() and p != p.parent:
        p = p.parent
    return p


def can_write_dir(path: Path) -> bool:
    """True bila berkas baru dapat dibuat di folder ini (atau, bila belum ada, folder itu dapat dibuat)."""
    path = Path(path)
    target = path if path.is_dir() else _existing_ancestor(path)
    if not target.is_dir():
        return False
    try:
        with tempfile.NamedTemporaryFile(dir=target, prefix=".sadasanonim-cek-", delete=True):
            pass
        return True
    except OSError:
        return False


def can_write_file(path: Path) -> bool:
    """True bila berkas ini dapat dibuat/ditimpa. Berkas uji dihapus lagi bila sebelumnya belum ada."""
    path = Path(path)
    existed = path.exists()
    try:
        if not path.parent.exists():
            return can_write_dir(path.parent)
        with open(path, "ab"):
            pass
        if not existed:
            path.unlink()
        return True
    except OSError:
        return False


def is_permission_error(exc: BaseException) -> bool:
    return isinstance(exc, PermissionError) or (isinstance(exc, OSError) and exc.errno in PERMISSION_ERRNOS)


def permission_message(path: str | os.PathLike | None, writing: bool = False) -> str:
    name = Path(path).name if path else "lokasi ini"
    act = "menulis ke" if writing else "membaca"
    return (f"Sistem operasi tidak mengizinkan sadasanonim {act} “{name}”. "
            "Pilih ulang lewat tombol (dialog sistem) atau seret dari Finder, lalu coba lagi.")


__all__ = ["can_read", "can_write_dir", "can_write_file", "is_permission_error", "permission_message"]
