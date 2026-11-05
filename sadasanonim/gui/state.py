"""State aplikasi yang dibagi antar layar: berkas, pengaturan, sesi, hasil."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, Signal

from ..engine import FileResult, Session
from ..report import app_home
from ..settings import Settings


class AppState(QObject):
    files_changed = Signal()
    settings_changed = Signal()
    session_changed = Signal()
    report_changed = Signal()

    def __init__(self):
        super().__init__()
        self.files: list[Path] = []
        self.settings = Settings()
        self.session: Optional[Session] = None
        self.report: Optional[dict] = None
        self.output_dir: Optional[Path] = None
        self.vault_enabled = True
        self.vault_path: Optional[Path] = None
        self.current_file = 0
        self._load_prefs()

    # ── berkas ──────────────────────────────────────────────────────────────
    def add_files(self, paths: list[Path]) -> None:
        from ..engine import expand_paths
        for p in expand_paths(paths):
            if p not in self.files:
                self.files.append(p)
        self.files_changed.emit()

    def remove_file(self, p: Path) -> None:
        if p in self.files:
            self.files.remove(p)
            self.files_changed.emit()

    def clear_files(self) -> None:
        self.files.clear()
        self.session = None
        self.files_changed.emit()
        self.session_changed.emit()

    # ── sesi ────────────────────────────────────────────────────────────────
    def new_session(self) -> Session:
        self.session = Session(self.settings)
        self.report = None
        self.current_file = 0
        return self.session

    @property
    def results(self) -> list[FileResult]:
        return self.session.results if self.session else []

    @property
    def ok_results(self) -> list[FileResult]:
        return [r for r in self.results if r.doc and not r.error]

    # ── preferensi (tanpa data pribadi) ─────────────────────────────────────
    def _prefs_path(self) -> Path:
        return app_home() / "gui.json"

    def _load_prefs(self) -> None:
        try:
            d = json.loads(self._prefs_path().read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return
        if d.get("output_dir"):
            self.output_dir = Path(d["output_dir"])
        if d.get("vault_dir"):
            self.vault_path = Path(d["vault_dir"]) / "sesi.snvault"
        if d.get("preset"):
            try:
                self.settings = Settings.from_preset(d["preset"])
            except Exception:  # noqa: BLE001 — preset lama yang tidak valid diabaikan
                pass

    def save_prefs(self) -> None:
        d = {"output_dir": str(self.output_dir) if self.output_dir else None,
             "vault_dir": str(self.vault_path.parent) if self.vault_path else None,
             "preset": self.settings.to_preset()}
        try:
            self._prefs_path().write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass
