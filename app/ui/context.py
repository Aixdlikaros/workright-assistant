# -*- coding: utf-8 -*-
"""应用上下文：一个会话、一个主题管理器、一组全局信号。

页面不自己连数据库，也不互相引用，全部通过这里交换状态：
* data_changed —— 任何写操作之后广播，所有页面重新读一次；
* issue_changed —— 当前劳动问题变了，日历与时间线跟着换；
* toast_requested —— 轻提示。
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from ..core import db


class AppContext(QObject):
    data_changed = Signal()
    issue_changed = Signal(object)
    toast_requested = Signal(str, str)
    title_changed = Signal(str)

    def __init__(self, session, theme_manager, window=None):
        super().__init__()
        self.session = session
        self.theme_manager = theme_manager
        self.window = window
        self.current_issue_id: int | None = None

    # ------------------------------------------------------------ 数据
    def commit(self, message: str = "") -> None:
        self.session.commit()
        self.data_changed.emit()
        if message:
            self.toast(message, "ok")

    def refresh(self) -> None:
        self.data_changed.emit()

    def set_current_issue(self, issue_id: int | None, *, broadcast: bool = True) -> None:
        if issue_id == self.current_issue_id:
            return
        self.current_issue_id = issue_id
        try:
            with db.session_scope() as session:
                db.set_setting(session, "last_issue_id", "" if issue_id is None else str(issue_id))
        except Exception:
            pass
        if broadcast:
            self.issue_changed.emit(issue_id)

    # ------------------------------------------------------------ 提示
    def toast(self, text: str, kind: str = "info") -> None:
        self.toast_requested.emit(text, kind)

    def set_page_title(self, text: str) -> None:
        self.title_changed.emit(text)