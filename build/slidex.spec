# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec shared by the Windows, Linux and macOS builds.

Usage (from the repo root):
    pyinstaller --clean --noconfirm build/slidex.spec

The same spec works on all three platforms: ``icon`` picks the format each
platform understands (``.ico`` / ``.icns`` / ``.png``) and macOS additionally
wraps the binary in a ``SlideX.app`` bundle. Assets are always bundled under
``slidex/assets`` so ``ui/icons.py`` finds them inside ``_MEIPASS``.
"""

import re
import sys
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent
DESKTOP = ROOT / "desktop"
ENTRY = DESKTOP / "package_entry.py"
ASSETS = DESKTOP / "slidex" / "assets"
VERSION = re.search(
    r'__version__ = "([^"]+)"', (DESKTOP / "slidex" / "__init__.py").read_text(encoding="utf-8")
).group(1)

if sys.platform == "win32":
    ICON = ASSETS / "slidex.ico"
elif sys.platform == "darwin":
    ICON = ASSETS / "slidex.icns"
else:
    ICON = ASSETS / "slidex.png"

# pynput picks its platform backend by importing a private module at runtime,
# which PyInstaller's static analysis cannot see.
HIDDEN = [
    # PyQt6 does __import__("pkgutil").extend_path(...), which static analysis
    # cannot see; without this the frozen app dies on "No module named pkgutil".
    "pkgutil",
    # Optional fast path in netinfo._from_psutil(); bundled so the frozen app
    # never needs ipconfig (which used to flash a console window).
    "psutil",
    "pynput.keyboard._base",
    "pynput.mouse._base",
    "pynput._util",
]
if sys.platform == "win32":
    HIDDEN += ["pynput.keyboard._win32", "pynput.mouse._win32", "pynput._util.win32"]
elif sys.platform == "darwin":
    HIDDEN += ["pynput.keyboard._darwin", "pynput.mouse._darwin", "pynput._util.darwin"]
elif sys.platform.startswith("linux"):
    HIDDEN += ["pynput.keyboard._xorg", "pynput.mouse._xorg", "pynput._util.xorg"]

# Qt modules SlideX never uses; excluding them roughly halves the bundle.
EXCLUDES = [
    "PyQt6.QtMultimedia",
    "PyQt6.QtMultimediaWidgets",
    "PyQt6.QtWebEngineCore",
    "PyQt6.QtWebEngineWidgets",
    "PyQt6.QtWebChannel",
    "PyQt6.QtQml",
    "PyQt6.QtQuick",
    "PyQt6.QtQuick3D",
    "PyQt6.QtQuickWidgets",
    "PyQt6.QtPdf",
    "PyQt6.QtPdfWidgets",
    "PyQt6.QtBluetooth",
    "PyQt6.QtNfc",
    "PyQt6.QtPositioning",
    "PyQt6.QtSensors",
    "PyQt6.QtSerialPort",
    "PyQt6.QtSql",
    "PyQt6.QtTest",
    "PyQt6.QtXml",
    "PyQt6.QtDesigner",
    "PyQt6.QtHelp",
    "PyQt6.QtOpenGL",
    "PyQt6.QtOpenGLWidgets",
    "PyQt6.Qt3DCore",
    "PyQt6.Qt3DRender",
    "PyQt6.QtCharts",
    "PyQt6.QtDataVisualization",
    "PyQt6.QtNetworkAuth",
    "PyQt6.QtRemoteObjects",
    "PyQt6.QtScxml",
    "PyQt6.QtSpatialAudio",
    "PyQt6.QtStateMachine",
    "PyQt6.QtTextToSpeech",
    "PyQt6.QtWebSockets",
    "tkinter",
    "unittest",
    "pydoc_data",
]

a = Analysis(
    [str(ENTRY)],
    pathex=[str(DESKTOP)],
    binaries=[],
    datas=[
        (str(DESKTOP / "slidex" / "assets"), "slidex/assets"),
        (str(ROOT / "docs"), "docs"),
    ],
    hiddenimports=HIDDEN,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

COMMON = dict(
    name="SlideX",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ICON),
)

if sys.platform == "darwin":
    # macOS ships onedir inside the bundle: a onefile binary there would
    # re-extract itself to /var/folders on every launch, which users feel as a
    # multi-second delay before the window appears.
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **COMMON)
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="SlideX")
    app = BUNDLE(
        coll,
        name="SlideX.app",
        icon=str(ICON),
        bundle_identifier="com.slidex.app",
        info_plist={
            "CFBundleName": "SlideX",
            "CFBundleDisplayName": "SlideX",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "NSHighResolutionCapable": True,
            "NSLocalNetworkUsageDescription": (
                "SlideX listens on your local network so your phone can send "
                "slide commands and laser positions."
            ),
            "LSMinimumSystemVersion": "11.0",
            "LSApplicationCategoryType": "public.app-category.productivity",
            "NSHumanReadableCopyright": "MIT licensed — github.com/byte-sajid/SlideX",
        },
    )
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], **COMMON)
