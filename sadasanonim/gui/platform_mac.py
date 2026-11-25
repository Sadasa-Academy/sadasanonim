"""Integrasi keamanan jaringan macOS: status firewall, pendaftaran aplikasi, sandbox, firewall keluar.

Semua perintah berjalan lokal (tidak ada akses jaringan). Di Windows/Linux fungsi mengembalikan
status "tidak tersedia" — implementasinya direncanakan di v0.3.
"""

from __future__ import annotations

import os
import platform
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

SOCKETFILTERFW = "/usr/libexec/ApplicationFirewall/socketfilterfw"
IS_MAC = platform.system() == "Darwin"


@dataclass
class Layer:
    key: str
    title: str
    desc: str
    state: str          # teks status
    ok: bool | None     # True = aman, False = perlu perhatian, None = tidak tersedia
    action: str | None = None


def _run(args: list[str], timeout: int = 5) -> str:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def app_path() -> str | None:
    """Path .app bila berjalan dari bundel PyInstaller, selain itu interpreter Python."""
    exe = Path(sys.executable).resolve()
    for p in exe.parents:
        if p.suffix == ".app":
            return str(p)
    return str(exe)


def sandboxed() -> bool:
    return bool(os.environ.get("APP_SANDBOX_CONTAINER_ID"))


def firewall_enabled() -> bool | None:
    if not IS_MAC:
        return None
    out = _run([SOCKETFILTERFW, "--getglobalstate"])
    if not out:
        return None
    return "enabled" in out.lower() or "state = 1" in out.lower() or "state = 2" in out.lower()


def stealth_enabled() -> bool | None:
    if not IS_MAC:
        return None
    out = _run([SOCKETFILTERFW, "--getstealthmode"])
    return None if not out else ("enabled" in out.lower() or "on" in out.lower().split())


def app_blocked() -> bool | None:
    if not IS_MAC:
        return None
    out = _run([SOCKETFILTERFW, "--getappblocked", app_path() or ""])
    if not out:
        return None
    return "blocked" in out.lower() and "not" not in out.lower().split("blocked")[0][-6:]


def outbound_firewall() -> str | None:
    for name in ("LuLu", "Little Snitch"):
        for base in ("/Applications", str(Path.home() / "Applications")):
            if Path(base, f"{name}.app").exists():
                return name
    return None


def open_firewall_settings() -> None:
    if not IS_MAC:
        return
    for url in ("x-apple.systempreferences:com.apple.Network-Settings.extension?Firewall",
                "x-apple.systempreferences:com.apple.preference.security?Firewall"):
        if subprocess.run(["open", url], capture_output=True).returncode == 0:
            return


def register_and_block() -> tuple[bool, str]:
    """Daftarkan aplikasi ke firewall dan blokir koneksi masuk (meminta password admin lewat dialog macOS)."""
    if not IS_MAC:
        return False, "Hanya tersedia di macOS."
    path = app_path()
    if not path:
        return False, "Lokasi aplikasi tidak diketahui."
    q = path.replace('"', '\\"')
    script = (f'do shell script "{SOCKETFILTERFW} --add \\"{q}\\" && {SOCKETFILTERFW} --blockapp \\"{q}\\"" '
              'with administrator privileges')
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    if r.returncode == 0:
        return True, "Aplikasi terdaftar di firewall dan koneksi masuk diblokir."
    return False, "Dibatalkan atau gagal (izin administrator diperlukan)."


def layers() -> list[Layer]:
    from .. import network
    out = []
    if IS_MAC:
        sb = sandboxed()
        out.append(Layer("sandbox", "App Sandbox tanpa izin jaringan",
                         "Dikunci oleh macOS tanpa entitlement network.client maupun network.server",
                         "Aktif" if sb else "Tidak aktif (dijalankan dari source)", True if sb else None))
    else:
        out.append(Layer("sandbox", "Sandbox sistem operasi", "macOS App Sandbox / Flatpak (v0.3)", "Tidak tersedia", None))
    ks = network.is_enabled()
    out.append(Layer("killswitch", "Kill switch socket internal", "Memblokir koneksi TCP/UDP jika ada library yang mencoba terhubung",
                     "Aktif" if ks else "Tidak aktif", ks))
    fw = firewall_enabled()
    out.append(Layer("firewall", "Firewall sistem", "Memblokir koneksi masuk",
                     {True: "Aktif", False: "Mati", None: "Tidak diketahui"}[fw], fw,
                     "Buka Pengaturan Firewall" if IS_MAC else None))
    ab = app_blocked()
    out.append(Layer("registered", "sadasanonim diblokir di firewall",
                     "Diatur lewat socketfilterfw (butuh password admin)",
                     {True: "Ya", False: "Belum", None: "Tidak diketahui"}[ab], ab, "Daftarkan" if IS_MAC else None))
    st = stealth_enabled()
    out.append(Layer("stealth", "Stealth mode", "Tidak merespons ping maupun pemindaian port",
                     {True: "Aktif", False: "Mati", None: "Tidak diketahui"}[st], st,
                     "Buka Pengaturan Firewall" if IS_MAC else None))
    ob = outbound_firewall()
    out.append(Layer("outbound", "Firewall keluar (LuLu / Little Snitch)", "Memantau dan memblokir koneksi keluar per aplikasi",
                     ob or "Tidak terdeteksi", True if ob else False, "Panduan LuLu"))
    return out
