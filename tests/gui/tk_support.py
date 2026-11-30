# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""tests/gui 共用：建立 `tkinter.Tk()`，失敗時重試。

實測（Windows 11、Tk 8.6.13）：pytest 預設 `--capture=fd` 時，Tcl 初始化偶爾讀取 init.tcl／tk.tcl 失敗
（訊息為 "couldn't read file … No error"，位置不固定）；`--capture=sys`／`-s` 與直接執行時未出現。
重試次數以 `[tk]` 前綴印出，不默默略過；沒有顯示環境（例如 WSL 未設定 DISPLAY）時每次都失敗，最後 skip。
"""

import pytest

TK_ATTEMPTS = 5


def create_root(tkinter):
    errors = []
    for _ in range(TK_ATTEMPTS):
        try:
            root = tkinter.Tk()
        except tkinter.TclError as error:
            errors.append(str(error).splitlines()[0])
            continue
        if errors:
            print(f"[tk] Tk() 重試：{len(errors)} 次失敗後成功：{errors}")
        return root
    pytest.skip(
        f"無法建立 tkinter.Tk()（已試 {TK_ATTEMPTS} 次；沒有顯示環境，例如 WSL 未設定 DISPLAY）：{errors[-1]}"
    )
