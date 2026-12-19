# -*- coding: utf-8 -*-
# workright-assistant - labor rights assistant for ordinary workers
# Copyright (C) 2026 Aixdlikaros
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""启动入口。双击运行或 `python run.py`。

启动阶段的异常必须留下痕迹：打包成 --windowed 的 exe 时没有控制台，
未捕获异常会让进程静默退出，用户看到的只是「双击没反应」。
因此这里把 import 和启动都包在 try 里，异常写入
%LOCALAPPDATA%\\WorkRightsAssistant\\crash.log（或 WORKRIGHTS_HOME 下），
并在有 Qt 的情况下弹窗显示。
"""

import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _data_home() -> Path:
    base = os.environ.get("WORKRIGHTS_HOME")
    if not base:
        local = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
        base = os.path.join(local, "WorkRightsAssistant")
    return Path(base)


def _write_crash_log(exc_text: str) -> Path | None:
    try:
        target = _data_home() / "crash.log"
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "a", encoding="utf-8") as fh:
            fh.write("==== %s ====\n" % __import__("datetime").datetime.now().isoformat(" ", "seconds"))
            fh.write("python: %s\n" % sys.version.replace("\n", " "))
            fh.write("frozen: %s\n" % getattr(sys, "frozen", False))
            fh.write("cwd: %s\n" % os.getcwd())
            fh.write(exc_text)
            fh.write("\n")
        return target
    except Exception:
        return None


def _report(exc_text: str) -> None:
    log_path = _write_crash_log(exc_text)
    try:
        print(exc_text, file=sys.stderr)
    except Exception:
        pass
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox

        app = QApplication.instance() or QApplication([])
        box = QMessageBox()
        box.setIcon(QMessageBox.Critical)
        box.setWindowTitle("劳动者维权助手 — 启动失败")
        box.setText("软件没能启动起来。下面是错误信息，可以把它发给维护者。")
        if log_path is not None:
            box.setInformativeText("错误已记录到：\n%s" % log_path)
        box.setDetailedText(exc_text)
        box.exec()
    except Exception:
        # 连 Qt 都起不来时，退回系统对话框
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(
                0,
                "启动失败：\n\n%s\n\n错误日志：%s" % (exc_text[-800:], log_path),
                "劳动者维权助手",
                0x10,
            )
        except Exception:
            pass


def main() -> int:
    from app.main import main as app_main

    return app_main()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except BaseException:
        _report(traceback.format_exc())
        raise SystemExit(1)