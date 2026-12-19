# PyInstaller recipe for GazeMouse.exe - a portable folder, no Python needed.
#   pip install -e . pyinstaller
#   pyinstaller packaging/GazeMouse.spec --noconfirm
# Result: dist/GazeMouse/GazeMouse.exe (zip the GazeMouse folder to share it).
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

datas = collect_data_files("mediapipe", includes=["**/*.tflite", "**/*.binarypb", "**/*.txt"])
hidden = (
    collect_submodules("gaze_mouse")
    + collect_submodules("comtypes", filter=lambda name: ".test" not in name)
    + collect_submodules("pycaw")
    + ["pynput.keyboard._win32", "pynput.mouse._win32", "sklearn.utils._typedefs"]
)

a = Analysis(
    ["entry.py"],
    pathex=[],
    datas=datas,
    hiddenimports=hidden,
    # matplotlib stays: mediapipe.solutions imports it (the self-test caught this)
    excludes=["tkinter", "pytest", "IPython", "jax", "tensorflow", "torch"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="GazeMouse",
    console=True,  # the window shows the steps and where the results zip is
    icon=None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="GazeMouse")
