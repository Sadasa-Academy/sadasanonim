"""Vault pemulihan (.snvault): tabel pengganti → nilai asli, terenkripsi.

Format berkas:

    b"SNVAULT1" | uint32 panjang header | header JSON (UTF-8) | ciphertext

Header (tidak terenkripsi, tetapi diautentikasi sebagai AAD) memuat versi, parameter KDF, salt,
nonce, waktu pembuatan, dan hash SHA-256 berkas hasil. Ciphertext adalah AES-256-GCM atas payload
JSON berisi entri pemetaan. Kunci diturunkan dengan Argon2id dari password pengguna; password tidak
pernah disimpan.

Catatan hukum: selama vault ini ada, berkas hasil berstatus pseudonim dan tetap tergolong Data
Pribadi menurut UU PDP. Vault sendiri berisi data asli dan harus dikelola seperti data spesifik.
"""

from __future__ import annotations

import base64
import json
import os
import struct
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from argon2.low_level import Type, hash_secret_raw
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import __version__
from .transform import VaultEntry

MAGIC = b"SNVAULT1"
MIN_PASSWORD = 12

# Parameter Argon2id (RFC 9106, profil "second recommended"): 64 MiB, 3 iterasi.
DEFAULT_KDF = {"alg": "argon2id", "time_cost": 3, "memory_cost": 65536, "parallelism": 4, "hash_len": 32}


class VaultError(ValueError):
    pass


@dataclass
class Vault:
    entries: dict[str, VaultEntry] = field(default_factory=dict)
    files: dict[str, str] = field(default_factory=dict)  # nama berkas hasil → sha256
    created: str = ""
    app_version: str = __version__
    hmac_key: bytes | None = None

    # ── simpan / buka ───────────────────────────────────────────────────────
    def save(self, path: Path, password: str, kdf: dict | None = None) -> None:
        check_password(password)
        kdf = dict(kdf or DEFAULT_KDF)
        salt, nonce = os.urandom(16), os.urandom(12)
        key = _derive(password, salt, kdf)
        header = {
            "versi": 1,
            "aplikasi": f"sadasanonim {self.app_version}",
            "dibuat": self.created or datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "kdf": kdf,
            "salt": _b64(salt),
            "nonce": _b64(nonce),
            "berkas": self.files,
            "jumlah_entri": len(self.entries),
            "status_hukum": "pseudonim (berkas hasil tetap Data Pribadi selama vault masih ada)",
        }
        hbytes = json.dumps(header, ensure_ascii=False, sort_keys=True).encode()
        payload = {
            "entri": [{"pengganti": e.replacement, "asli": e.original, "kategori": e.category_id}
                      for e in self.entries.values()],
            "hmac_key": _b64(self.hmac_key) if self.hmac_key else None,
        }
        ct = AESGCM(key).encrypt(nonce, json.dumps(payload, ensure_ascii=False).encode(), hbytes)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        tmp = Path(str(path) + ".tmp")
        with open(tmp, "wb") as fh:
            fh.write(MAGIC + struct.pack(">I", len(hbytes)) + hbytes + ct)
        os.replace(tmp, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass

    @classmethod
    def read_header(cls, path: Path) -> dict:
        data = Path(path).read_bytes()
        return _split(data)[0]

    @classmethod
    def open(cls, path: Path, password: str) -> "Vault":
        data = Path(path).read_bytes()
        header, hbytes, ct = _split(data)
        key = _derive(password, _unb64(header["salt"]), header["kdf"])
        try:
            plain = AESGCM(key).decrypt(_unb64(header["nonce"]), ct, hbytes)
        except InvalidTag as exc:
            raise VaultError("Password salah atau berkas vault sudah rusak atau diubah.") from exc
        payload = json.loads(plain)
        entries = {e["pengganti"]: VaultEntry(e["pengganti"], e["asli"], e["kategori"]) for e in payload["entri"]}
        hk = payload.get("hmac_key")
        return cls(entries=entries, files=dict(header.get("berkas") or {}), created=header.get("dibuat", ""),
                   hmac_key=_unb64(hk) if hk else None)


def check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise VaultError(f"Password vault minimal {MIN_PASSWORD} karakter.")
    classes = sum(any(f(c) for c in password) for f in (str.islower, str.isupper, str.isdigit,
                                                          lambda c: not c.isalnum()))
    if classes < 2 and len(password) < 20:
        raise VaultError("Password vault terlalu lemah. Gunakan kombinasi huruf, angka, atau simbol (atau panjang minimal 20 karakter).")


def password_strength(password: str) -> int:
    """0–4 untuk indikator kekuatan di GUI."""
    if len(password) < MIN_PASSWORD:
        return 0
    classes = sum(any(f(c) for c in password) for f in (str.islower, str.isupper, str.isdigit,
                                                          lambda c: not c.isalnum()))
    score = 1 + (classes >= 3) + (len(password) >= 16) + (len(password) >= 24 and classes >= 3)
    return min(score, 4)


def _derive(password: str, salt: bytes, kdf: dict) -> bytes:
    if kdf.get("alg") != "argon2id":
        raise VaultError(f"Algoritma KDF tidak didukung: {kdf.get('alg')}")
    return hash_secret_raw(password.encode(), salt, time_cost=int(kdf["time_cost"]), memory_cost=int(kdf["memory_cost"]),
                           parallelism=int(kdf["parallelism"]), hash_len=int(kdf.get("hash_len", 32)), type=Type.ID)


def _split(data: bytes) -> tuple[dict, bytes, bytes]:
    if not data.startswith(MAGIC) or len(data) < len(MAGIC) + 4:
        raise VaultError("Berkas ini bukan vault sadasanonim (.snvault).")
    (hlen,) = struct.unpack(">I", data[len(MAGIC):len(MAGIC) + 4])
    start = len(MAGIC) + 4
    hbytes = data[start:start + hlen]
    try:
        header = json.loads(hbytes)
    except json.JSONDecodeError as exc:
        raise VaultError("Header vault rusak dan tidak bisa dibaca.") from exc
    return header, hbytes, data[start + hlen:]


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def _unb64(s: str) -> bytes:
    return base64.b64decode(s)
