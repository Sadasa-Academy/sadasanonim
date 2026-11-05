"""Kill switch jaringan di dalam proses.

Ini lapisan cadangan. Lapisan utama di macOS adalah App Sandbox tanpa entitlement jaringan (diatur
saat build), yang ditegakkan oleh sistem operasi. Kill switch memastikan bahwa bahkan saat
dijalankan dari source (pipx/CLI), tidak ada library yang bisa membuka koneksi TCP/UDP diam-diam.

Socket Unix (AF_UNIX) tetap diizinkan karena dipakai untuk IPC lokal (mis. oleh Qt).
"""

from __future__ import annotations

import socket
import threading
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timezone

_LOCK = threading.Lock()
_ORIG: dict[str, object] = {}
_INET = {socket.AF_INET, socket.AF_INET6}


class NetworkBlocked(ConnectionError):
    pass


@dataclass
class BlockLog:
    attempts: list[dict] = field(default_factory=list)

    def record(self, op: str, target: str) -> None:
        caller = "?"
        for fr in reversed(traceback.extract_stack()[:-3]):
            if "sadasanonim/network.py" not in fr.filename.replace("\\", "/"):
                caller = f"{fr.filename.rsplit('/', 1)[-1]}:{fr.lineno}"
                break
        # host/port bukan data pribadi; dicatat untuk audit
        self.attempts.append({"waktu": datetime.now(timezone.utc).isoformat(timespec="seconds"), "operasi": op,
                              "tujuan": target, "pemanggil": caller})


LOG = BlockLog()


def _blocked(op: str, target) -> None:
    LOG.record(op, str(target)[:120])
    raise NetworkBlocked("Akses jaringan diblokir oleh sadasanonim (kill switch).")


def enable() -> None:
    """Pasang kill switch. Aman dipanggil berkali-kali."""
    with _LOCK:
        if _ORIG:
            return
        _ORIG["connect"] = socket.socket.connect
        _ORIG["connect_ex"] = socket.socket.connect_ex
        _ORIG["sendto"] = socket.socket.sendto
        _ORIG["create_connection"] = socket.create_connection
        _ORIG["getaddrinfo"] = socket.getaddrinfo

        def connect(self, address):
            if self.family in _INET:
                _blocked("connect", address)
            return _ORIG["connect"](self, address)

        def connect_ex(self, address):
            if self.family in _INET:
                _blocked("connect_ex", address)
            return _ORIG["connect_ex"](self, address)

        def sendto(self, data, *args):
            if self.family in _INET:
                _blocked("sendto", args[-1] if args else "?")
            return _ORIG["sendto"](self, data, *args)

        def create_connection(address, *a, **kw):
            _blocked("create_connection", address)

        def getaddrinfo(host, *a, **kw):
            if host in (None, "localhost", "127.0.0.1", "::1"):
                return _ORIG["getaddrinfo"](host, *a, **kw)
            _blocked("getaddrinfo", host)

        socket.socket.connect = connect
        socket.socket.connect_ex = connect_ex
        socket.socket.sendto = sendto
        socket.create_connection = create_connection
        socket.getaddrinfo = getaddrinfo


def disable() -> None:
    """Lepas kill switch (hanya untuk pengujian)."""
    with _LOCK:
        if not _ORIG:
            return
        socket.socket.connect = _ORIG["connect"]
        socket.socket.connect_ex = _ORIG["connect_ex"]
        socket.socket.sendto = _ORIG["sendto"]
        socket.create_connection = _ORIG["create_connection"]
        socket.getaddrinfo = _ORIG["getaddrinfo"]
        _ORIG.clear()


def is_enabled() -> bool:
    return bool(_ORIG)


def self_test() -> dict:
    """Coba koneksi ke alamat dokumentasi (TEST-NET-1, tidak pernah dirutekan). Harus gagal."""
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(1.0)
    try:
        s.connect(("192.0.2.1", 9))
        result, by = "GAGAL — koneksi berhasil dibuat", None
    except NetworkBlocked:
        result, by = "LULUS", "kill switch sadasanonim"
    except PermissionError:
        result, by = "LULUS", "sistem operasi (sandbox/firewall)"
    except OSError as exc:
        # tanpa kill switch, kegagalan rute/timeout bukan bukti pemblokiran
        result, by = ("LULUS" if is_enabled() else "TIDAK TERBUKTI"), f"OSError: {exc.__class__.__name__}"
    finally:
        s.close()
    return {"waktu": started, "hasil": result, "diblokir_oleh": by, "kill_switch_aktif": is_enabled(),
            "upaya_diblokir": len(LOG.attempts)}
