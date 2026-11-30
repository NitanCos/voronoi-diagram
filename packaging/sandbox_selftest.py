# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""Phase 3A（P3-D3）：產生 <輸出>\\sandbox_selftest.wsb，啟動 Windows Sandbox 並等待交付 exe 的 selftest 結果。

用法（repo 根目錄，先執行 packaging\\build.bat）：
    conda run --no-capture-output --prefix .\\envs python -X utf8 packaging\\sandbox_selftest.py
    ... --no-launch            只產生 .wsb 與 host 資料夾，不啟動
    ... --networking Enable    手動檢查 SmartScreen 時需要連線才改用（預設 Disable）

<輸出> 與 build.bat、make_delivery.py 相同（repo 外，F-P1）：環境變數 VORONOI_DIST_DIR，預設 repo 上一層的
Voronoi-Algorithm-dist\\。.wsb 的主機路徑是絕對路徑，依實際位置產生，寫在 <輸出>\\（不提交）；範本為 packaging\\sandbox_selftest.wsb.template。
host 資料夾（repo 外）：
- `%TEMP%\\voronoi_sandbox_inputs\\`（唯讀對應）：zip 與登入腳本 sandbox_logon.ps1；
- `%TEMP%\\voronoi_sandbox_result\\`（可寫入對應）：logon.txt、selftest.txt（冷啟動）、selftest_2.txt（第二次）。
sandbox 啟動後保持開啟，可在其中手動檢查；關閉 sandbox 會丟棄其中所有變更。
"""

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_delivery import default_output_dir  # noqa: E402  與 build.bat 相同的輸出位置

ROOT = Path(__file__).resolve().parents[1]
APP_NAME = "VoronoiDiagram"
TEMPLATE = ROOT / "packaging" / "sandbox_selftest.wsb.template"
LOGON_SCRIPT = ROOT / "packaging" / "sandbox_logon.ps1"
RESULT_FILES = ("logon.txt", "selftest.txt", "selftest_2.txt", "selftest_download.txt")
# (run 編號, 結果檔, 說明)：登入腳本的 run<編號>_launch_epoch_ms 與 selftest 的 started_epoch／window_ready_epoch
RUNS = ((1, "selftest.txt", "交付資料夾，冷啟動"), (2, "selftest_2.txt", "交付資料夾，熱啟動"),
        (3, "selftest_download.txt", "模擬下載後解壓縮"))


def render_wsb(template: str, *, delivery: Path, inputs: Path, result: Path, networking: str = "Disable") -> str:
    """以絕對路徑填入範本；路徑做 XML 跳脫。範本開頭的說明註解不寫入產生的檔案。"""
    if networking not in ("Disable", "Enable"):
        raise ValueError(f"networking 必須是 Disable 或 Enable：{networking!r}")
    body = template[template.index("<Configuration>"):]
    values = {"delivery": delivery, "inputs": inputs, "result": result}
    for key, path in values.items():
        if not Path(path).is_absolute():
            raise ValueError(f"{key} 必須是絕對路徑：{path}")
        body = body.replace("{" + key + "}", escape(str(path)))
    return body.replace("{networking}", networking)


def sandbox_executable() -> Path | None:
    for candidate in (shutil.which("WindowsSandbox.exe"),
                      Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsSandbox.exe"):
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return None


def prepare(dist: Path, temp: Path, networking: str) -> tuple[Path, Path]:
    delivery, archive = dist / APP_NAME, dist / f"{APP_NAME}.zip"
    for required in (delivery / "bin" / APP_NAME / f"{APP_NAME}.exe", archive):  # onedir（P3-D6）
        if not required.is_file():
            raise FileNotFoundError(f"找不到 {required}；請先執行 packaging\\build.bat（或以 --dist 指定輸出位置）")
    inputs, result = temp / "voronoi_sandbox_inputs", temp / "voronoi_sandbox_result"
    inputs.mkdir(parents=True, exist_ok=True)
    result.mkdir(parents=True, exist_ok=True)
    for name in RESULT_FILES:
        (result / name).unlink(missing_ok=True)
    shutil.copyfile(archive, inputs / archive.name)
    shutil.copyfile(LOGON_SCRIPT, inputs / LOGON_SCRIPT.name)
    wsb = dist / "sandbox_selftest.wsb"
    text = render_wsb(TEMPLATE.read_text(encoding="utf-8"), delivery=delivery.resolve(), inputs=inputs.resolve(),
                      result=result.resolve(), networking=networking)
    wsb.write_text(text, encoding="utf-8")
    return wsb, result


def _read(path: Path) -> str:
    """讀取結果檔；sandbox 正在寫入時檔案可能被鎖住（PermissionError），此時視為尚未完成。"""
    try:
        return path.read_text(encoding="utf-8-sig") if path.is_file() else ""
    except OSError:
        return ""


def _value(text: str, key: str) -> str | None:
    for line in text.splitlines():
        if line.startswith(key + "="):
            return line[len(key) + 1:]
    return None


def wait_for_result(result: Path, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if "done" in _read(result / "logon.txt").splitlines():
            return True
        time.sleep(2)
    return False


def startup_times(launch_ms: str | None, selftest_text: str) -> tuple[float | None, float | None]:
    """（啟動到 selftest 開始、啟動到視窗建立完成）秒數；缺資料時為 None。"""
    if not launch_ms:
        return None, None
    launch = int(launch_ms) / 1000
    started, ready = _value(selftest_text, "started_epoch"), _value(selftest_text, "window_ready_epoch")
    return (float(started) - launch if started else None), (float(ready) - launch if ready else None)


def summary(result: Path) -> str:
    logon = _read(result / "logon.txt")
    lines = []
    for run, name, label in RUNS:
        started, ready = startup_times(_value(logon, f"run{run}_launch_epoch_ms"), _read(result / name))
        if started is not None:
            window = f"{ready:.2f} s" if ready is not None else "—"
            lines.append(f"第 {run} 次（{label}）：到 selftest 開始 {started:.2f} s，到視窗建立完成 {window}"
                         f"（exit={_value(logon, f'run{run}_exit')}）")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dist", type=Path, default=None, help="建置輸出位置（預設同 build.bat）")
    parser.add_argument("--temp", type=Path, default=None, help="host 資料夾的上層（預設 %%TEMP%%）")
    parser.add_argument("--networking", choices=("Disable", "Enable"), default="Disable")
    parser.add_argument("--no-launch", action="store_true")
    parser.add_argument("--collect", action="store_true",
                        help="不重新產生、不啟動，只等待並印出已在執行的 sandbox 的結果")
    parser.add_argument("--timeout", type=float, default=900.0, help="等待 logon.txt 出現 done 的秒數")
    args = parser.parse_args(argv)

    dist = args.dist or default_output_dir()
    temp = args.temp or Path(os.environ.get("TEMP") or dist)
    if args.collect:
        result = temp / "voronoi_sandbox_result"
    else:
        wsb, result = prepare(dist, temp, args.networking)
        print(f"[sandbox] {wsb}")
        print(f"[sandbox] 結果資料夾：{result}")
        if args.no_launch:
            return 0
        executable = sandbox_executable()
        if executable is None:
            print("[sandbox] 找不到 WindowsSandbox.exe：請啟用 Windows Sandbox 並重新開機", file=sys.stderr)
            return 2
        subprocess.Popen([str(executable), str(wsb)])
        print(f"[sandbox] 已啟動 {executable}；等待最多 {args.timeout:.0f} s")
    if not wait_for_result(result, args.timeout):
        print("[sandbox] 逾時：logon.txt 沒有出現 done", file=sys.stderr)
        return 1
    for name in RESULT_FILES:
        print(f"===== {name} =====")
        print(_read(result / name).rstrip())
    print("===== 啟動時間 =====")
    print(summary(result))
    passed = all(_read(result / name).rstrip().splitlines()[-1:] == ["SELFTEST PASS"] for _, name, _ in RUNS)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
