# -*- mode: python ; coding: utf-8 -*-
# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

# PyInstaller 6.22.3 spec（Phase 3A）：onedir（P3-D6）、windowed，進入點 main.py；
# 輸出 <distpath>\VoronoiDiagram\VoronoiDiagram.exe 與 <distpath>\VoronoiDiagram\_internal\。
# 由 packaging\build.bat 呼叫；路徑以 SPECPATH（本檔所在資料夾）為基準，不依賴目前工作目錄。
# Tcl/Tk 資料檔由 PyInstaller 內建的 tkinter hook 自動加入（_tcl_data、_tk_data）。

import os
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, os.pardir))
ENV = os.path.normcase(os.path.abspath(sys.base_prefix))

# 二進位相依（DLL）以 PATH 搜尋：先放建置環境自己的資料夾，避免拿到 PATH 上其他程式的同名 DLL
# （實測：Git for Windows 的 C:\Git\mingw64\bin\libcrypto-3-x64.dll 曾被打包進 exe）。
os.environ["PATH"] = os.pathsep.join(
    [os.path.join(sys.base_prefix, "Library", "bin"), os.path.join(sys.base_prefix, "DLLs"), sys.base_prefix,
     os.environ.get("PATH", "")]
)

# 執行期只用標準函式庫；以下為開發／測試依賴與非執行期程式，明確排除（以 build\ 的 TOC 與 warn 檔確認）。
EXCLUDES = [
    "numpy", "scipy", "matplotlib", "pytest", "_pytest", "pluggy", "iniconfig", "pygments",
    "PyInstaller", "setuptools", "pkg_resources", "tests", "bench",
    "voronoi.engines._dcel_probe",  # 白箱測試探針，不是執行期程式（P3-D4）
]

a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
    optimize=0,
)

# 所有打包的 DLL／pyd 都必須來自建置環境（sys.base_prefix）；否則中止建置，不產生 exe。
foreign = [(name, source) for name, source, _ in a.binaries
           if not os.path.normcase(os.path.abspath(source)).startswith(ENV + os.sep)]
if foreign:
    raise SystemExit("binaries outside the build environment " + ENV + ": " + repr(foreign))

pyz = PYZ(a.pure)

# onedir（P3-D6）：EXE 只含 bootloader 與腳本，DLL／pyd／資料檔由 COLLECT 放在 <distpath>\VoronoiDiagram\_internal\，
# 啟動時不必先解壓縮到暫存資料夾。
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="VoronoiDiagram",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # 不壓縮，降低防毒軟體誤判
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="VoronoiDiagram",
)
