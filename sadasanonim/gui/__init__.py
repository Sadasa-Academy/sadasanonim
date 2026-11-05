"""Aplikasi desktop sadasanonim (PySide6). Jalankan dengan `sadasanonim-gui` atau `python -m sadasanonim.gui`."""


def main() -> int:
    try:
        from .app import main as _main
    except ImportError as exc:  # PySide6 belum terpasang
        import sys
        print(f"GUI memerlukan PySide6: pip install -e \".[gui]\"  ({exc})", file=sys.stderr)
        return 1
    return _main()
