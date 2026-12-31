# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['app/launcher.py'],
    pathex=['app'],
    binaries=[],
    datas=[('data/packs', 'data/packs'), ('assets', 'assets')],
    hiddenimports=['avc_core', 'avc_core.context', 'avc_core.engine', 'avc_core.database', 'avc_core.store', 'avc_core.model', 'avc_core.packs', 'avc_core.sync', 'avc_core.ipc', 'avc_core.startup', 'avc_core.launch', 'avc_core.placement', 'avc_core.card_painter', 'avc_background', 'avc_background.main', 'avc_background.mini', 'avc_control_center', 'avc_control_center.main', 'avc_control_center.bridge', 'avc_control_center.pages', 'avc_control_center.theme'],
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
    name='AvC',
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
    icon=['assets/avc.ico'],
)
