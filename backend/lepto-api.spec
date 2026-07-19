# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

backend_root = Path.cwd()

a = Analysis(
    ["app/runtime/sidecar_main.py"],
    pathex=[str(backend_root)],
    binaries=[],
    datas=[
        (str(backend_root / "alembic"), "alembic"),
        (str(backend_root / "alembic.ini"), "."),
    ],
    hiddenimports=[
        "app.main",
        "app.models.audit",
        "app.models.metadata",
        "app.models.records",
        "app.models.settings",
        "psycopg",
        "psycopg_binary",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tests"],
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
    name="lepto-api",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=True,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
