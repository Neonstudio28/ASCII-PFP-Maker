# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for ASCII Studio.app (macOS, windowed, self-contained)."""

from PyInstaller.utils.hooks import collect_all

datas = []
binaries = []
hiddenimports = []
try:
    heif_datas, heif_binaries, heif_hidden = collect_all("pillow_heif")
except Exception:
    pass
else:
    datas += heif_datas
    binaries += heif_binaries
    hiddenimports += heif_hidden

a = Analysis(
    ["ascii_gui.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tests"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ASCII Studio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/ASCII Studio.icns",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="ASCII Studio",
)

app = BUNDLE(
    coll,
    name="ASCII Studio.app",
    icon="assets/ASCII Studio.icns",
    bundle_identifier="com.harshit.asciistudio",
    version="1.0.0",
    info_plist={
        "CFBundleDisplayName": "ASCII Studio",
        "CFBundleShortVersionString": "1.0.0",
        "CFBundleVersion": "1.0.0",
        "NSHighResolutionCapable": True,
        "NSRequiresAquaSystemAppearance": False,
        "LSMinimumSystemVersion": "11.0",
        "LSApplicationCategoryType": "public.app-category.graphics-design",
        "NSHumanReadableCopyright": "© 2026 Harshit",
        "CFBundleDocumentTypes": [
            {
                "CFBundleTypeName": "Image",
                "CFBundleTypeRole": "Viewer",
                "LSHandlerRank": "Alternate",
                "LSItemContentTypes": ["public.image"],
            }
        ],
    },
)
