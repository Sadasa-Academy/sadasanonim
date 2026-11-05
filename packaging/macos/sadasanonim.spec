# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec untuk sadasanonim.app (macOS).
#   pyinstaller --noconfirm packaging/macos/sadasanonim.spec
# Lalu tanda tangani & buat .dmg dengan packaging/macos/build_dmg.sh (ad-hoc, tanpa Apple Developer ID).

import os
import sys
from PyInstaller.utils.hooks import collect_data_files

root = os.path.abspath(os.path.join(SPECPATH, "..", ".."))
version = {}
exec(open(os.path.join(root, "sadasanonim", "__init__.py")).read(), version)

a = Analysis(
    [os.path.join(SPECPATH, "launcher.py")],
    pathex=[root],
    datas=collect_data_files("sadasanonim", includes=["profiles/*.yaml", "dictionaries/*", "gui/assets/*",
                                                      "gui/assets/fonts/*"]),
    hiddenimports=["argon2", "argon2.low_level", "lxml.etree", "PySide6.QtSvg", "PySide6.QtPrintSupport"],
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtNetwork",
              "PySide6.Qt3DCore", "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtMultimedia"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="sadasanonim", debug=False, strip=False, upx=False,
          console=False, target_arch=os.environ.get("SADASANONIM_ARCH") or None)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="sadasanonim")
if sys.platform == "darwin":
  app = BUNDLE(
      coll,
      name="sadasanonim.app",
      icon=os.path.join(SPECPATH, "sadasanonim.icns") if os.path.exists(os.path.join(SPECPATH, "sadasanonim.icns")) else None,
      bundle_identifier="id.sadasa.sadasanonim",
      version=version["__version__"],
      info_plist={
          "CFBundleName": "sadasanonim",
          "CFBundleDisplayName": "sadasanonim",
          "CFBundleShortVersionString": version["__version__"],
          "LSMinimumSystemVersion": "12.0",
          "NSHighResolutionCapable": True,
          "NSHumanReadableCopyright": "Apache License 2.0 · Kontributor sadasanonim",
          "LSApplicationCategoryType": "public.app-category.productivity",
      },
  )
