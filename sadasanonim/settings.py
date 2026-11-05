"""Pengaturan satu sesi anonimisasi: profil, ambang, teknik per kategori, pengecualian."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Optional

import yaml

from .models import TEKNIK, Category
from .profiles import merge_profiles


@dataclass
class Settings:
    profiles: tuple[str, ...] = ("uu_pdp", "iso27001")
    threshold: float = 0.60
    # Kategori yang dimatikan pengguna (tree checkbox di GUI)
    disabled: set[str] = field(default_factory=set)
    # id kategori → teknik / dapat_dipulihkan, menimpa default profil
    technique: dict[str, str] = field(default_factory=dict)
    reversible: dict[str, bool] = field(default_factory=dict)
    # Teks yang tidak boleh dianonimkan (nama perusahaan sendiri, nama regulator, dll.)
    whitelist: list[str] = field(default_factory=list)
    # Kata kunci rahasia (nama proyek, codename) → kategori kata_kunci_kustom
    keywords: list[str] = field(default_factory=list)
    # Opsi adapter
    scrub_metadata: bool = True
    remove_images: bool = True
    accept_tracked_changes: bool = True
    # Mengizinkan data spesifik dibuat reversible. Default False: data spesifik dikunci ke teknik
    # tak terpulihkan; membuka kunci harus disengaja dan tercatat di laporan.
    allow_reversible_specific: bool = False
    suffix: str = "_anon"

    _categories: Optional[dict[str, Category]] = field(default=None, repr=False, compare=False)

    # ── kategori efektif ────────────────────────────────────────────────────
    def categories(self) -> dict[str, Category]:
        if self._categories is None:
            self._categories = merge_profiles(self.profiles)
        return self._categories

    def active_categories(self) -> dict[str, Category]:
        return {cid: c for cid, c in self.categories().items() if cid not in self.disabled}

    def technique_for(self, cid: str) -> str:
        cat = self.categories()[cid]
        t = self.technique.get(cid, cat.teknik)
        if t not in TEKNIK:
            raise ValueError(f"Teknik tidak dikenal untuk {cid}: {t}")
        return t

    def is_reversible(self, cid: str, technique: str | None = None, want: bool | None = None) -> bool:
        """Apakah nilai kategori ini disimpan di vault. `technique`/`want` = penimpaan dari rencana/field."""
        cat = self.categories()[cid]
        if cid == "kredensial_secret":
            return False  # secret tidak pernah disimpan di vault
        if want is None:
            want = self.reversible.get(cid, cat.dapat_dipulihkan)
        if cat.spesifik and not self.allow_reversible_specific:
            return False
        return bool(want) and (technique or self.technique_for(cid)) in ("pseudonim", "sintetis", "hmac")

    def unlocked_specific(self) -> list[str]:
        """Kategori spesifik yang dibuat reversible — wajib dicatat di laporan audit."""
        if not self.allow_reversible_specific:
            return []
        return [cid for cid, c in self.categories().items()
                if c.spesifik and self.reversible.get(cid, c.dapat_dipulihkan)
                and self.technique_for(cid) in ("pseudonim", "sintetis", "hmac")]

    def with_profiles(self, profiles: tuple[str, ...]) -> "Settings":
        return replace(self, profiles=tuple(profiles), _categories=None)

    # ── preset ──────────────────────────────────────────────────────────────
    def to_preset(self) -> dict:
        return {
            "profil": list(self.profiles),
            "ambang": self.threshold,
            "nonaktif": sorted(self.disabled),
            "teknik": dict(sorted(self.technique.items())),
            "dapat_dipulihkan": dict(sorted(self.reversible.items())),
            "whitelist": list(self.whitelist),
            "kata_kunci": list(self.keywords),
            "bersihkan_metadata": self.scrub_metadata,
            "hapus_gambar": self.remove_images,
            "terima_tracked_changes": self.accept_tracked_changes,
            "akhiran": self.suffix,
        }

    @classmethod
    def from_preset(cls, data: dict) -> "Settings":
        s = cls(
            profiles=tuple(data.get("profil") or ("uu_pdp", "iso27001")),
            threshold=float(data.get("ambang", 0.60)),
            disabled=set(data.get("nonaktif") or ()),
            technique=dict(data.get("teknik") or {}),
            reversible={k: bool(v) for k, v in (data.get("dapat_dipulihkan") or {}).items()},
            whitelist=list(data.get("whitelist") or ()),
            keywords=list(data.get("kata_kunci") or ()),
            scrub_metadata=bool(data.get("bersihkan_metadata", True)),
            remove_images=bool(data.get("hapus_gambar", True)),
            accept_tracked_changes=bool(data.get("terima_tracked_changes", True)),
            suffix=str(data.get("akhiran", "_anon")),
        )
        cats = s.categories()
        unknown = (set(s.technique) | set(s.reversible) | s.disabled) - set(cats)
        if unknown:
            raise ValueError(f"Preset menyebut kategori yang tidak ada di profil terpilih: {', '.join(sorted(unknown))}")
        for cid in s.technique:
            s.technique_for(cid)
        return s

    @classmethod
    def load(cls, path: Path) -> "Settings":
        with Path(path).open(encoding="utf-8") as fh:
            return cls.from_preset(yaml.safe_load(fh) or {})

    def save(self, path: Path) -> None:
        with Path(path).open("w", encoding="utf-8") as fh:
            yaml.safe_dump(self.to_preset(), fh, allow_unicode=True, sort_keys=False)
