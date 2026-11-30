# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""Phase 3A：由 PyInstaller 的 onedir 輸出產生交付資料夾 <輸出>\\VoronoiDiagram\\ 與 <輸出>\\VoronoiDiagram.zip（build.bat 第 2 步）。

<輸出> 在 repo 外（F-P1），見 `default_output_dir()`：環境變數 VORONOI_DIST_DIR，預設 repo 上一層的 Voronoi-Algorithm-dist\\。
PyInstaller 輸出在 <輸出>\\pyinstaller\\VoronoiDiagram\\（VoronoiDiagram.exe 與 _internal\\，P3-D6），整個資料夾複製到交付的 bin\\。

結構：run.bat、README.txt、BUILD_INFO.txt、bin\\VoronoiDiagram\\VoronoiDiagram.exe（含 _internal\\）、VoronoiDiagram.py（原始碼合併檔，P3-D4）、
testdata\\（官方測資、自製測資輸入與每組輸出）、src\\（完整原始碼）。
自製測資的輸出由 repo 內的 dcel 產生，並逐組確認與 baseline 的 `construct` 結果 `==`。
只用標準函式庫與 repo 內的 voronoi；不 import PyInstaller 以外的建置工具。
"""

import argparse
import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import zipfile
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

APP_NAME = "VoronoiDiagram"
# 建置輸出放在 repo 外（F-P1）：凍結的 tests/test_runtime_imports.py 會掃描 repo 內所有 .py，交付資料夾的 src\bench\ 不能在 repo 內。
OUTPUT_ENV = "VORONOI_DIST_DIR"
OUTPUT_DIR_NAME = "Voronoi-Algorithm-dist"
RUNTIME_PACKAGES = ("voronoi", "gui")
RUNTIME_SCRIPTS = ("main.py",)
COMBINED_EXCLUDES = frozenset({"voronoi/engines/_dcel_probe.py"})  # 白箱測試探針（P3-D4）
BEGIN_MARK = "# ===== BEGIN FILE: {} ====="
END_MARK = "# ===== END FILE: {} ====="
OFFICIAL_FILES = ("vd_testdata.in", "vd_testdata_pure.in", "sample_a.txt", "sample_b.txt")
CUSTOM_SOURCES = (("custom", ROOT / "data" / "custom"), ("phase2", ROOT / "data" / "phase2"))
CASE_MARK = "# case:"
# git 不可用時（例如在 src\ 重新建置）以目錄走訪取代 git ls-files，排除下列名稱。
WALK_EXCLUDES = frozenset({".git", "envs", ".venv", "build", "dist", "__pycache__", ".pytest_cache", ".claude", "archive"})
# 不放進交付資料夾 src\ 的路徑（避免交付的 zip 內含 zip）。
SOURCE_EXCLUDES = ("submission/",)

RUN_BAT = r"""@echo off
rem Voronoi Diagram (VoronoiDiagram): double-click to start. No arguments and no administrator rights needed.
if not exist "%~dp0bin\VoronoiDiagram\VoronoiDiagram.exe" (
  echo bin\VoronoiDiagram\VoronoiDiagram.exe was not found. Please extract the whole zip file first, then run run.bat again.
  pause
  exit /b 1
)
start "" "%~dp0bin\VoronoiDiagram\VoronoiDiagram.exe"
"""
APP_EXE = f"{APP_NAME}.exe"  # onedir 資料夾 bin\VoronoiDiagram\ 內的主程式

COMBINED_HEADER = """# $LAN=PYTHON$
#
# 課程：國立中山大學「演算法設計與分析」Term Project — Voronoi Diagram（Divide-and-Conquer）
#
# 本檔是原始碼合併檔（供閱讀），不可直接執行：各區段原本是獨立模組，彼此以 import 引用。
# 執行程式：雙擊交付資料夾的 run.bat（啟動 bin\\VoronoiDiagram.exe）。
# 重新建置：依 src\\README.md（Conda 環境 + packaging\\build.bat）。
#
# 內容：執行期程式 voronoi\\、gui\\、main.py 的全部 .py，依下列順序逐位元組照抄（P3-D4）；
# 每個區段前後以 BEGIN FILE／END FILE 註解分隔，標示相對路徑。
# 測試用探針（voronoi\\engines\\_dcel_probe.py）與測試（tests\\）不在合併檔內，完整原始碼見 src\\。
#
# 檔案順序：
"""



def default_output_dir(root: Path = ROOT) -> Path:
    """建置輸出位置：環境變數 VORONOI_DIST_DIR，未設定時為 repo 上一層的 Voronoi-Algorithm-dist\\（與 build.bat 相同規則）。"""
    override = os.environ.get(OUTPUT_ENV)
    return Path(override).resolve() if override else root.resolve().parent / OUTPUT_DIR_NAME


# ---------------------------------------------------------------- 原始碼合併檔


def _package_files(directory: Path) -> list[Path]:
    files = sorted(directory.glob("*.py"), key=lambda path: (path.name != "__init__.py", path.name))
    for child in sorted(directory.iterdir()):
        if child.is_dir() and (child / "__init__.py").is_file():
            files += _package_files(child)
    return files


def runtime_sources(root: Path = ROOT) -> list[str]:
    """合併檔的檔案（相對路徑，POSIX 分隔）：每個套件 __init__.py 在前，其餘依檔名，子套件在後；最後是 main.py。"""
    paths = [path for package in RUNTIME_PACKAGES for path in _package_files(root / package)]
    paths += [root / name for name in RUNTIME_SCRIPTS]
    names = [path.relative_to(root).as_posix() for path in paths]
    return [name for name in names if name not in COMBINED_EXCLUDES]


def combined_source(root: Path = ROOT) -> bytes:
    names = runtime_sources(root)
    parts = [COMBINED_HEADER.encode("utf-8")]
    parts += [f"#   {name}\n".encode("utf-8") for name in names]
    for name in names:
        data = (root / name).read_bytes()
        if not data.endswith(b"\n"):
            raise ValueError(f"{name} 的檔尾沒有換行，無法逐位元組串接")
        parts += [b"\n", (BEGIN_MARK.format(name) + "\n").encode("utf-8"), data,
                  (END_MARK.format(name) + "\n").encode("utf-8")]
    return b"".join(parts)


# ---------------------------------------------------------------- 測資與輸出


def _case_chunks(path: Path) -> list[tuple[str, bytes]]:
    """依 `# case: <id>` 切分；沒有標記時整份檔案依序命名 groupNN。"""
    chunks: list[tuple[str, list[bytes]]] = []
    for line in path.read_bytes().splitlines(keepends=True):
        if line.startswith(CASE_MARK.encode("utf-8")):
            chunks.append((line[len(CASE_MARK):].decode("utf-8").strip(), []))
        elif chunks:
            chunks[-1][1].append(line)
    if chunks:
        return [(case_id, b"".join(body)) for case_id, body in chunks]
    return [("", path.read_bytes())]


def _cases(path: Path):
    from voronoi.io_formats import InputCase, InputStop, parse_input

    index = 0
    for case_id, body in _case_chunks(path):
        for item in parse_input(BytesIO(body)):
            if isinstance(item, InputStop):
                break
            if isinstance(item, InputCase):
                index += 1
                yield index, case_id or f"group{index:02d}", list(item.points)


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_") or "case"


def build_testdata(dest: Path) -> list[str]:
    from voronoi.engines import baseline, dcel
    from voronoi.io_formats import build_output, serialize_output

    dest.mkdir(parents=True)
    for name in OFFICIAL_FILES:
        shutil.copyfile(ROOT / "data" / "official" / name, dest / name)
    summary = []
    for folder, source in CUSTOM_SOURCES:
        (dest / folder).mkdir()
        for path in sorted(source.glob("*.in")) + sorted(source.glob("README.md")):
            shutil.copyfile(path, dest / folder / path.name)
        for path in sorted(source.glob("*.in")):
            out_dir = dest / "outputs" / path.stem
            out_dir.mkdir(parents=True)
            count = 0
            for index, case_id, points in _cases(path):
                fast = dcel.construct(points)
                if fast != baseline.construct(points):
                    raise RuntimeError(f"{folder}/{path.name} {case_id}：dcel 與 baseline 的結果不同")
                text = serialize_output(build_output(fast.diagram))
                (out_dir / f"{index:02d}_{_safe(case_id)}.txt").write_bytes(text.encode("utf-8"))
                count += 1
            summary.append(f"{folder}\\{path.name}：{count} 組 → outputs\\{path.stem}\\")
    lines = [
        "測資說明",
        "",
        "vd_testdata.in、vd_testdata_pure.in   官方輸入（各 20 組；前者含註解，0 之後另有干擾資料）",
        "sample_a.txt、sample_b.txt            官方輸出範例（P 行即輸入點）",
        "custom\\                               自製測資輸入（Phase 1B；README.md 說明各檔用途）",
        "phase2\\                               Phase 2 具名測資輸入（README.md 說明用途）",
        "outputs\\<檔名>\\<序號>_<case>.txt     自製測資每一組的輸出；由 DCEL engine 產生，",
        "                                      並在建置時逐組確認與 Baseline engine 的結果相同",
        "",
        "所有 .in 都可用程式的「載入測資檔」開啟，再以「下一組」逐組讀取（# 開頭的註解行會略過）。",
        "",
        "各檔組數：",
        *summary,
    ]
    _write_windows_text(dest / "README.txt", "\n".join(lines) + "\n")
    return summary


# ---------------------------------------------------------------- 完整原始碼


def tracked_files(root: Path = ROOT) -> tuple[list[str], str | None, list[str]]:
    """回傳（檔案清單、commit、未提交的變更）；git 不可用時改用目錄走訪，commit 為 None。

    清單為受追蹤檔案加上未被 .gitignore 排除的新檔案（尚未 commit 時也完整），不含 `SOURCE_EXCLUDES`。
    """
    try:
        listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                                cwd=root, capture_output=True, check=True).stdout
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, check=True,
                                text=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, check=True,
                               text=True).stdout.splitlines()
        names = [name for name in listed.decode("utf-8").split("\0") if name]
        return [name for name in names if (root / name).is_file() and _in_source(name)], commit, dirty
    except (OSError, subprocess.CalledProcessError):
        names = [path.relative_to(root).as_posix() for path in sorted(root.rglob("*"))
                 if path.is_file() and not WALK_EXCLUDES & set(path.relative_to(root).parts)]
        return [name for name in names if _in_source(name)], None, []


def _in_source(name: str) -> bool:
    """POSIX 相對路徑是否放進交付的 src\\（排除 `SOURCE_EXCLUDES`）。"""
    return not name.startswith(SOURCE_EXCLUDES)


def copy_sources(dest: Path, names: list[str]) -> None:
    for name in names:
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)


# ---------------------------------------------------------------- 共用


def _write_windows_text(path: Path, text: str) -> None:
    """以記事本開啟的說明檔：UTF-8 with BOM、CRLF。"""
    path.write_bytes(b"\xef\xbb\xbf" + text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _pyinstaller_version() -> str:
    try:
        from importlib.metadata import version

        return version("pyinstaller")
    except Exception as error:  # 只用於 BUILD_INFO，不影響建置
        return f"未知（{error}）"


def make_zip(folder: Path, archive: Path) -> None:
    archive.unlink(missing_ok=True)
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                bundle.write(path, (Path(folder.name) / path.relative_to(folder)).as_posix())


def _folder_stats(folder: Path) -> tuple[int, int]:
    files = [path for path in folder.rglob("*") if path.is_file()]
    return len(files), sum(path.stat().st_size for path in files)


def make_delivery(app: Path, out_dir: Path) -> Path:
    """`app` 為 PyInstaller onedir 資料夾（含 VoronoiDiagram.exe 與 _internal\\）。"""
    started = time.perf_counter()
    if not (app / APP_EXE).is_file():
        raise FileNotFoundError(f"找不到 {app / APP_EXE}；請先執行 PyInstaller（packaging\\build.bat）")
    delivery = out_dir / APP_NAME
    if delivery.exists():
        if delivery.resolve().parent != out_dir.resolve():
            raise RuntimeError(f"拒絕刪除非預期的路徑：{delivery}")
        shutil.rmtree(delivery)
    delivery.mkdir(parents=True)

    (delivery / "bin").mkdir()
    shutil.copytree(app, delivery / "bin" / APP_NAME)
    (delivery / "run.bat").write_bytes(RUN_BAT.replace("\n", "\r\n").encode("ascii"))
    _write_windows_text(delivery / "README.txt", (ROOT / "packaging" / "delivery_README.txt").read_text(encoding="utf-8"))
    (delivery / f"{APP_NAME}.py").write_bytes(combined_source())
    summary = build_testdata(delivery / "testdata")
    names, commit, dirty = tracked_files()
    copy_sources(delivery / "src", names)

    exe_copy = delivery / "bin" / APP_NAME / APP_EXE
    app_files, app_bytes = _folder_stats(delivery / "bin" / APP_NAME)
    info = [
        "建置資訊",
        "",
        f"建置時間：{time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"commit：{commit or '未知（非 git 工作目錄）'}",
        f"未提交的變更：{len(dirty)} 項" + ("" if not dirty else "（" + "；".join(line.strip() for line in dirty[:20]) + "）"),
        f"Python：{sys.version.splitlines()[0]}",
        f"PyInstaller：{_pyinstaller_version()}",
        f"建置平台：{platform.platform()}",
        f"bin\\{APP_NAME}\\{APP_EXE}：{exe_copy.stat().st_size} bytes，SHA-256 {_sha256(exe_copy)}",
        f"bin\\{APP_NAME}\\（onedir，P3-D6）：{app_files} 個檔案，共 {app_bytes} bytes",
        f"{APP_NAME}.py：{len(runtime_sources())} 個檔案，SHA-256 {_sha256(delivery / f'{APP_NAME}.py')}",
        f"src\\：{len(names)} 個檔案",
        "testdata\\outputs：",
        *(f"  {line}" for line in summary),
    ]
    _write_windows_text(delivery / "BUILD_INFO.txt", "\n".join(info) + "\n")

    archive = out_dir / f"{APP_NAME}.zip"
    make_zip(delivery, archive)
    print(f"[make_delivery] {delivery}")
    print(f"[make_delivery] {archive}：{archive.stat().st_size} bytes")
    if dirty:
        print(f"[make_delivery] 警告：工作目錄有 {len(dirty)} 項未提交的變更，src\\ 為目前檔案內容")
    print(f"[make_delivery] {time.perf_counter() - started:.1f} s")
    return delivery


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=None, help=f"輸出位置（預設見 default_output_dir：{OUTPUT_ENV}）")
    parser.add_argument("--app", type=Path, default=None,
                        help="PyInstaller onedir 資料夾（預設 <out>\\pyinstaller\\VoronoiDiagram）")
    args = parser.parse_args(argv)
    out = args.out or default_output_dir()
    make_delivery(args.app or out / "pyinstaller" / APP_NAME, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
