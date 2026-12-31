# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

# Converters and heavy libraries are imported on demand, so PyInstaller cannot see them by itself.
hidden = collect_submodules('morph') + ['chardet', 'openpyxl', 'pandas', 'trafilatura', 'xlsxwriter', 'xlrd', 'odf', 'pyarrow.feather', 'pyarrow.orc', 'pyarrow.parquet']

a = Analysis(
    ['morph_entry.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='morph',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
