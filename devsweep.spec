# PyInstaller build: pyinstaller devsweep.spec  ->  dist/DevSweep.exe
import re

from PyInstaller.utils.hooks import collect_data_files
from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                 VarFileInfo, VarStruct, VSVersionInfo)

VERSION = re.search(r'__version__ = "([^"]+)"', open("devsweep/__init__.py", encoding="utf-8").read()).group(1)
nums = tuple(int(x) for x in VERSION.split(".")[:3]) + (0,)

version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=nums, prodvers=nums),
    kids=[
        StringFileInfo([StringTable("041F04B0", [   # Turkish, Unicode
            StringStruct("CompanyName", "DevSweep (açık kaynak)"),
            StringStruct("FileDescription", "DevSweep - Yazılımcı disk temizleyici"),
            StringStruct("FileVersion", VERSION),
            StringStruct("InternalName", "DevSweep"),
            StringStruct("LegalCopyright", "© 2026 DevSweep contributors · MIT License"),
            StringStruct("OriginalFilename", "DevSweep.exe"),
            StringStruct("ProductName", "DevSweep"),
            StringStruct("ProductVersion", VERSION),
            StringStruct("Comments", "https://github.com/kayaal34/devsweep"),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x041F, 1200])]),
    ],
)

a = Analysis(
    ["devsweep/__main__.py"],
    datas=collect_data_files("customtkinter") + [("devsweep/icon.ico", "devsweep"), ("devsweep/icon.png", "devsweep")],
    hiddenimports=["send2trash"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas,
    name="DevSweep",
    icon="assets/icon.ico",
    version=version_info,
    console=False,
    upx=False,
)
