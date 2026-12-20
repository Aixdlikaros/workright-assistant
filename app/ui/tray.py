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

"""系统托盘与到期提醒。

原则：
* 提醒只做提示，不改变任何期限判断，也不在通知里替用户下结论；
* 同一条事项同一天只提醒一次，避免反复弹窗；
* 没有系统托盘（远程会话、无桌面环境）时安静地跳过，不影响主程序。

托盘菜单提供：打开主窗口 / 新建事件 / 退出。
"""

from __future__ import annotations

import datetime as dt
import json

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from ..core import db, services
from . import icons

CHECK_INTERVAL_MS = 5 * 60 * 1000  # 五分钟查一次，托盘常驻也不占资源


class TrayController(QObject):
    def __init__(self, window, context) -> None:
        super().__init__(window)
        self.window = window
        self.ctx = context
        self._shown: dict[int, dt.date] = {}
        self._timer = QTimer(self)
        self._timer.setInterval(CHECK_INTERVAL_MS)
        self._timer.timeout.connect(self.check)
        self.available = QSystemTrayIcon.isSystemTrayAvailable()
        self._tray: QSystemTrayIcon | None = None
        if self.available:
            self._build()

    # ------------------------------------------------------------ 构建
    def _build(self) -> None:
        tray = QSystemTrayIcon(icons.app_icon(), self.window)
        tray.setToolTip("劳动者维权助手")
        menu = QMenu()

        open_action = QAction("打开主窗口", menu)
        open_action.triggered.connect(self._open_window)
        menu.addAction(open_action)

        new_event = QAction("新建事件…", menu)
        new_event.triggered.connect(self._new_event)
        menu.addAction(new_event)
        menu.addSeparator()

        quit_action = QAction("退出", menu)
        quit_action.triggered.connect(self._quit)
        menu.addAction(quit_action)

        tray.setContextMenu(menu)
        tray.activated.connect(self._on_activated)
        tray.show()
        self._tray = tray
        self._refresh_tooltip()

    # ------------------------------------------------------------ 提醒
    def start(self) -> None:
        self._timer.start()
        # 启动后稍等一会儿再弹，避免和窗口出现同时打扰
        QTimer.singleShot(1800, self.check)

    def stop(self) -> None:
        self._timer.stop()

    def check(self) -> None:
        if not self.available or self._tray is None:
            return
        try:
            enabled = db.get_setting(self.ctx.session, "reminders_enabled", "1") == "1"
        except Exception:
            enabled = True
        if not enabled:
            return
        try:
            items = services.reminder_notifications(self.ctx.session)
        except Exception:
            return
        today = dt.date.today()
        self._load_shown()
        fresh = []
        for item in items:
            event = item["event"]
            if self._shown.get(event.id) == today:
                continue
            self._shown[event.id] = today
            fresh.append(item)
        for item in fresh[:3]:
            self._tray.showMessage(
                item["title"],
                item["text"],
                QSystemTrayIcon.Warning if item["kind"] == "deadline" else QSystemTrayIcon.Information,
                8000,
            )
        if len(fresh) > 3:
            self._tray.showMessage(
                "还有更多事项",
                f"另有 {len(fresh) - 3} 项提醒或期限，请打开日历查看。",
                QSystemTrayIcon.Information,
                8000,
            )
        # 过期条目清理，避免字典无限增长
        self._shown = {k: v for k, v in self._shown.items() if v == today}
        self._save_shown()
        self._refresh_tooltip(len(items))

    def _load_shown(self) -> None:
        """从设置读回"今天已经提醒过谁"。

        只放内存里的话，程序每重启一次就把当天的事项再弹一遍。
        """
        try:
            raw = db.get_setting(self.ctx.session, "reminder_shown", "") or ""
            if not raw:
                return
            payload = json.loads(raw)
            today = dt.date.today()
            for key, value in payload.items():
                try:
                    if dt.date.fromisoformat(str(value)) == today:
                        self._shown[int(key)] = today
                except (TypeError, ValueError):
                    continue
        except Exception:
            return

    def _save_shown(self) -> None:
        try:
            payload = {str(k): v.isoformat() for k, v in self._shown.items()}
            db.set_setting(self.ctx.session, "reminder_shown",
                           json.dumps(payload, ensure_ascii=False))
            self.ctx.session.commit()
        except Exception:
            pass

    def _refresh_tooltip(self, pending: int | None = None) -> None:
        if self._tray is None:
            return
        if pending is None:
            try:
                pending = len(services.reminder_notifications(self.ctx.session))
            except Exception:
                pending = 0
        self._tray.setToolTip(
            "劳动者维权助手" + (f"　今天 {pending} 项待处理" if pending else "")
        )

    # ------------------------------------------------------------ 交互
    def _on_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self._open_window()

    def _open_window(self) -> None:
        window = self.window
        if window.isMinimized():
            window.showNormal()
        window.show()
        window.raise_()
        window.activateWindow()

    def _new_event(self) -> None:
        self._open_window()
        window = self.window
        window.navigate("calendar")
        window.pages["calendar"].add_event()

    def _quit(self) -> None:
        self.stop()
        if self._tray is not None:
            self._tray.hide()
        QApplication.quit()