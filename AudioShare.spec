# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

block_cipher = None

hiddenimports = ['comtypes.stream', 'aiohttp']
hiddenimports += collect_submodules('aiohttp')

a = Analysis(
    ['main.py'],
    pathex=['.'],
    binaries=[],
    datas=[('web/index.html', 'web')],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'PyQt5',
        'PyQt6.QtWebEngineCore',
        'PyQt6.QtWebEngineWidgets',
        'PyQt6.QtWebEngineQuick',
        'PyQt6.QtMultimedia',
        'PyQt6.QtQml',
        'PyQt6.QtQuick',
        'PyQt6.Qt3DCore',
        'tkinter',
        'matplotlib',
        'cv2',
        'wx',
        'pygame',
        'streamlit',
        'pyarrow',
        'selenium',
        'yt_dlp',
        'telethon',
        'vosk',
        'raylib',
        'trimesh',
        'scipy',
        'PIL',
        'test',
        'unittest',
        'pygments',
        'docutils',
        'IPython',
        'jupyter',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='AudioShare',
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
    icon='assets/audioshare.ico',
)
