# PyInstaller recipe for the Windows build: pyinstaller skyglass.spec --noconfirm
# Makes dist/Skyglass/ (Skyglass.exe + _internal/). Velopack then turns that folder into
# Skyglass-win-Setup.exe + update files (see .github/workflows/release.yml)
import glob
import os

data_files = []
for name in glob.glob("*.json"):
    if name != "hypixel_data.json":           # old debug dump, not app data
        data_files.append((name, "."))
data_files.append(("heads/pet_heads.json", "heads"))
data_files.append(("LICENSE", "."))
data_files.append(("THIRD_PARTY_NOTICES.md", "."))

analysis = Analysis(
    ["skyglass.py"],
    datas=data_files,
    excludes=["tkinter", "customtkinter", "matplotlib", "pytest"],
)
# Qt parts the app never uses (~37 MB): software OpenGL, Quick/QML, PDF, on-screen keyboard, translations
UNUSED = ("opengl32sw.dll", "Qt6Quick", "Qt6Qml", "Qt6Pdf", "Qt6VirtualKeyboard", "qtvirtualkeyboard", "qpdf.dll",
          "PySide6/translations/")


def is_used(entry):
    name = entry[0].replace("\\", "/")
    for part in UNUSED:
        if part in name:
            return False
    return True


kept = []
for entry in analysis.binaries:
    if is_used(entry):
        kept.append(entry)
analysis.binaries = kept
kept = []
for entry in analysis.datas:
    if is_used(entry):
        kept.append(entry)
analysis.datas = kept

code = PYZ(analysis.pure)
exe = EXE(
    code,
    analysis.scripts,
    exclude_binaries=True,
    name="Skyglass",
    icon="assets/skyglass.ico",
    console=os.environ.get("SKYGLASS_CONSOLE") == "1",   # 1 = test build that prints errors instead of popping a box
    upx=False,
)
COLLECT(exe, analysis.binaries, analysis.datas, name="Skyglass", upx=False)
