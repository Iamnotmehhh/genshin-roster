# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['genshin-helper.py'],
    pathex=[],
    binaries=[],
    datas=[('index.html', '.'), ('af-sets-data.js', '.'), ('backup-format.js', '.'), ('sync-policy.js', '.'), ('allocation-search.js', '.')],
    hiddenimports=[],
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
    name='genshin-roster',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
