"""Memuat profil kategori (UU PDP, ISO 27001, dan profil kontribusi lain) dari berkas YAML."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Iterable

import yaml

from ..models import KLASIFIKASI, TEKNIK, Category

PROFILE_DIR = Path(__file__).resolve().parent


class ProfileError(ValueError):
    pass


def available_profiles() -> dict[str, str]:
    """id profil → nama tampilan, untuk semua berkas *.yaml di folder profil."""
    out = {}
    for p in sorted(PROFILE_DIR.glob("*.yaml")):
        data = _read(p.stem)
        out[data["profil"]] = data.get("nama", data["profil"])
    return out


@lru_cache(maxsize=None)
def _read(profile_id: str) -> dict:
    path = PROFILE_DIR / f"{profile_id}.yaml"
    if not path.is_file():
        raise ProfileError(f"Profil tidak ditemukan: {profile_id}")
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict) or data.get("profil") != profile_id:
        raise ProfileError(f"Isi profil {path.name} tidak valid (kunci 'profil' harus '{profile_id}')")
    return data


def _category_from(raw: dict, profile_id: str) -> Category:
    missing = [k for k in ("id", "nama", "kelompok", "klasifikasi", "label_token", "teknik") if k not in raw]
    if missing:
        raise ProfileError(f"Kategori di profil {profile_id} kurang kolom: {', '.join(missing)}")
    if raw["klasifikasi"] not in KLASIFIKASI:
        raise ProfileError(f"Klasifikasi tidak dikenal untuk {raw['id']}: {raw['klasifikasi']}")
    if raw["teknik"] not in TEKNIK:
        raise ProfileError(f"Teknik tidak dikenal untuk {raw['id']}: {raw['teknik']}")
    return Category(
        id=raw["id"],
        nama=raw["nama"],
        kelompok=raw["kelompok"],
        klasifikasi=raw["klasifikasi"],
        label_token=raw["label_token"],
        teknik=raw["teknik"],
        dapat_dipulihkan=bool(raw.get("dapat_dipulihkan", False)),
        detektor=tuple(raw.get("detektor") or ()),
        header=tuple(str(h) for h in (raw.get("header") or ())),
        nomor=raw.get("nomor"),
        catatan=str(raw.get("catatan") or "").strip(),
        profil=(profile_id,),
    )


def load_profile(profile_id: str) -> dict[str, Category]:
    """Kategori milik satu profil, termasuk yang diambil lewat `sertakan`."""
    data = _read(profile_id)
    cats: dict[str, Category] = {}
    for other_id, ids in (data.get("sertakan") or {}).items():
        other = load_profile(other_id)
        for cid in ids:
            if cid not in other:
                raise ProfileError(f"Profil {profile_id} menyertakan kategori tak dikenal {other_id}.{cid}")
            c = other[cid]
            cats[cid] = Category(**{**c.__dict__, "profil": tuple(sorted(set(c.profil) | {profile_id}))})
    for raw in data.get("kategori") or ():
        c = _category_from(raw, profile_id)
        if c.id in cats:
            raise ProfileError(f"Kategori ganda di profil {profile_id}: {c.id}")
        cats[c.id] = c
    return cats


def merge_profiles(profile_ids: Iterable[str]) -> dict[str, Category]:
    """Gabungan beberapa profil; kategori yang sama hanya muncul sekali (duplikat digabung)."""
    merged: dict[str, Category] = {}
    for pid in profile_ids:
        for cid, c in load_profile(pid).items():
            if cid in merged:
                prev = merged[cid]
                merged[cid] = Category(**{**prev.__dict__, "profil": tuple(sorted(set(prev.profil) | set(c.profil)))})
            else:
                merged[cid] = c
    if not merged:
        raise ProfileError("Pilih minimal satu profil.")
    return merged
