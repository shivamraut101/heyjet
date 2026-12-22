# PyInstaller recipe for heyjet.exe:  pyinstaller packaging/heyjet.spec  (run from the repo root)
from PyInstaller.utils.hooks import collect_all

datas, binaries, hidden = [("../heyjet/ui", "heyjet/ui")], [], []
for pkg in ("faster_whisper", "ctranslate2", "kokoro_onnx", "espeakng_loader", "onnxruntime",
            "webview", "soundcard", "pystray", "tokenizers", "phonemizer", "language_tags", "csvw",
            "segments", "winrt"):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hidden += h

a = Analysis(["heyjet_exe.py"], pathex=[".."], datas=datas, binaries=binaries,
             hiddenimports=hidden + ["heyjet.meeting", "heyjet.actions", "heyjet.vocab"],
             excludes=["tkinter", "matplotlib", "pytest", "IPython"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="heyjet", icon="../heyjet/ui/heyjet.ico",
          console=False, upx=False, version=None)
coll = COLLECT(exe, a.binaries, a.datas, name="heyjet", upx=False)
