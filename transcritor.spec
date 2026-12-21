# -*- mode: python ; coding: utf-8 -*-
# Gera o executável com PyInstaller:
#   Windows: dist/Transcritor/Transcritor.exe
#   Mac:     dist/Transcritor.app
# Uso: pyinstaller transcritor.spec --noconfirm
import sys
from PyInstaller.utils.hooks import collect_all, collect_data_files

IS_MAC = sys.platform == "darwin"

datas, binaries, hiddenimports = [], [], []
# faster-whisper traz o modelo de VAD (silero) como arquivo de dados;
# ctranslate2 e onnxruntime trazem bibliotecas nativas.
for pkg in ("faster_whisper", "ctranslate2", "onnxruntime", "tokenizers", "av"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h
datas += collect_data_files("certifi")

if IS_MAC:
    hiddenimports += ["pynput.keyboard._darwin", "pynput.mouse._darwin", "sounddevice"]
    for pkg in ("sounddevice", "_sounddevice_data"):
        try:
            d, b, h = collect_all(pkg)
            datas += d
            binaries += b
            hiddenimports += h
        except Exception:
            pass
else:
    hiddenimports += ["pyaudiowpatch", "keyboard"]

a = Analysis(
    ["transcritor.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports + ["webrtcvad", "noisereduce", "scipy.signal"],
    hookspath=[],
    runtime_hooks=[],
    excludes=["torch", "matplotlib", "IPython", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Transcritor",
    console=False,            # sem janela preta de terminal
    upx=False,
    argv_emulation=False,
)

coll = COLLECT(exe, a.binaries, a.datas, name="Transcritor", upx=False)

if IS_MAC:
    app = BUNDLE(
        coll,
        name="Transcritor.app",
        bundle_identifier="com.nezymz.transcritor",
        info_plist={
            "CFBundleName": "Transcritor",
            "CFBundleDisplayName": "Transcritor",
            "CFBundleShortVersionString": "1.0.0",
            "NSHighResolutionCapable": True,
            "NSMicrophoneUsageDescription":
                "O Transcritor lê o áudio do BlackHole para transcrever o que é falado.",
            "NSAppleEventsUsageDescription":
                "O Transcritor digita o texto transcrito no aplicativo em uso.",
        },
    )
