# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

# Шрифты Roboto, сабсеты Material Symbols Rounded, иконка/логотипы и JSON-скины
# вшиваются внутрь onefile EXE и распаковываются в sys._MEIPASS/m3skin/...
m3skin_datas = [
    ('m3skin/assets', 'm3skin/assets'),
    ('m3skin/skins', 'm3skin/skins'),
]

a = Analysis(
    ['app.py'],
    pathex=['.'],
    binaries=[],
    datas=m3skin_datas,
    hiddenimports=collect_submodules('m3skin') + [
        'PIL',
        'PIL.Image',
        'PIL.ImageTk',
        'PIL.ImageDraw',
        'PIL.ImageFont',
    ],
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
    name='FileHunter',
    icon='m3skin/assets/app.ico',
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
