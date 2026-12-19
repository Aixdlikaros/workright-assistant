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

"""证据资料：文件浏览器式界面。

左边分类、中间文件列表、右边预览与校验信息。原始文件永不修改：
导入只是复制一份到证据目录，并记下 SHA-256 指纹。
"""

from __future__ import annotations

import datetime as dt
import shutil
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...core import db, services
from ...core.constants import EVIDENCE_CATEGORIES, EVIDENCE_LABELS
from .. import icons, theme
from ..dialogs.evidence_dialog import EvidenceDialog
from ..widgets import (
    Badge,
    EmptyState,
    PageHeader,
    SearchBox,
    button,
    confirm,
    divider,
    label,
    scroll_area,
)

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp"}
TEXT_SUFFIXES = {".txt", ".md", ".csv", ".json", ".log"}


def human_size(size: int) -> str:
    value = float(size or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"


class EvidencePage(QWidget):
    def __init__(self, context, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = context
        self._entries: list = []
        self._shown: list = []
        self._category = "all"
        self._issue_filter: int | None = None
        self._search_text = ""
        self._current: object | None = None
        self.setAcceptDrops(True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # 顶部
        header_host = QWidget()
        header_layout = QHBoxLayout(header_host)
        header_layout.setContentsMargins(24, 18, 24, 12)
        header_layout.setSpacing(10)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self._title = label("证据资料", "PageTitle")
        self._subtitle = label("", "Faint")
        self._subtitle.setWordWrap(False)
        titles.addWidget(self._title)
        titles.addWidget(self._subtitle)
        header_layout.addLayout(titles, 1)
        header_layout.addStretch(1)
        self._verify_btn = button("校验全部", "default", icon_name="shield")
        self._verify_btn.clicked.connect(self._verify_all)
        header_layout.addWidget(self._verify_btn)
        export_btn = button("导出", "default", icon_name="download")
        export_btn.clicked.connect(self._export)
        header_layout.addWidget(export_btn)
        import_btn = button("导入文件", "primary", icon_name="upload")
        import_btn.clicked.connect(self._import_files)
        header_layout.addWidget(import_btn)
        outer.addWidget(header_host)

        # 过滤条
        filter_bar = QWidget()
        filter_layout = QHBoxLayout(filter_bar)
        filter_layout.setContentsMargins(24, 0, 24, 10)
        filter_layout.setSpacing(8)
        self._search = SearchBox("搜索证据名称或说明")
        self._search.setFixedWidth(240)
        self._search.textChanged.connect(self._on_search)
        filter_layout.addWidget(self._search)
        self._issue_combo = QComboBox()
        self._issue_combo.setFixedHeight(30)
        self._issue_combo.setMinimumWidth(180)
        self._issue_combo.currentIndexChanged.connect(self._on_issue_filter)
        filter_layout.addWidget(self._issue_combo)
        filter_layout.addStretch(1)
        self._hint = label("提示：拖动文件到窗口也可以导入", "Micro")
        filter_layout.addWidget(self._hint)
        outer.addWidget(filter_bar)

        # 主体
        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(1)

        # 分类
        cat_host = QWidget()
        cat_layout = QVBoxLayout(cat_host)
        cat_layout.setContentsMargins(16, 4, 12, 12)
        cat_layout.setSpacing(6)
        cat_layout.addWidget(label("分类", "Micro"))
        self._cat_list = QListWidget()
        self._cat_list.setFrameShape(QFrame.NoFrame)
        self._cat_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._cat_list.setWordWrap(True)
        self._cat_list.setTextElideMode(Qt.ElideNone)
        self._cat_list.setStyleSheet(f"QListWidget {{ background: transparent; border: none; }}")
        self._cat_list.currentItemChanged.connect(self._on_category)
        cat_layout.addWidget(self._cat_list, 1)
        splitter.addWidget(cat_host)

        # 表格
        table_host = QWidget()
        table_layout = QVBoxLayout(table_host)
        table_layout.setContentsMargins(0, 4, 12, 14)
        table_layout.setSpacing(0)
        self._table = QTableWidget(0, 4)
        self._table.setHorizontalHeaderLabels(["名称", "大小", "添加日期", "证明内容"])
        self._table.verticalHeader().setVisible(False)
        self._table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SingleSelection)
        self._table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self._table.setShowGrid(False)
        self._table.setAlternatingRowColors(False)
        header = self._table.horizontalHeader()
        header.setStretchLastSection(True)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setMinimumSectionSize(64)
        for index, width in ((1, 80), (2, 100)):
            header.setSectionResizeMode(index, QHeaderView.Interactive)
            self._table.setColumnWidth(index, width)
        self._table.setColumnWidth(3, 200)
        self._table.setTextElideMode(Qt.ElideRight)
        self._table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._table.setMinimumWidth(0)
        self._table.setStyleSheet(
            f"QTableWidget {{ border: 1px solid {theme.color('border')}; "
            f"border-radius: 10px; background: {theme.color('surface')}; }}"
        )
        self._table.itemSelectionChanged.connect(self._on_select)
        self._table.doubleClicked.connect(lambda _idx: self._edit_current())
        table_layout.addWidget(self._table, 1)
        self._empty = EmptyState(
            "还没有证据材料",
            "把工资流水、劳动合同、考勤截图、聊天记录导入进来。\n文件会复制一份到本地证据目录，原文件不会被改动。",
            "paperclip",
        )
        drop_btn = button("导入文件", "primary")
        drop_btn.clicked.connect(self._import_files)
        self._empty.add_action(drop_btn)
        table_layout.addWidget(self._empty, 1)
        splitter.addWidget(table_host)

        # 预览
        preview_host = QWidget()
        preview_layout = QVBoxLayout(preview_host)
        preview_layout.setContentsMargins(4, 4, 18, 14)
        preview_layout.setSpacing(8)
        preview_layout.addWidget(label("预览与校验", "Micro"))
        self._preview_image = QLabel()
        self._preview_image.setAlignment(Qt.AlignCenter)
        self._preview_image.setMinimumHeight(150)
        self._preview_image.setStyleSheet(
            f"background: {theme.color('surface_sunken')}; border: 1px solid {theme.color('border')}; "
            f"border-radius: 8px; color: {theme.color('text_tertiary')};"
        )
        self._preview_image.setText("选择一份证据查看")
        preview_layout.addWidget(self._preview_image)
        self._preview_host = QWidget()
        self._preview_layout = QVBoxLayout(self._preview_host)
        self._preview_layout.setContentsMargins(0, 0, 0, 0)
        self._preview_layout.setSpacing(6)
        preview_layout.addWidget(self._preview_host)
        preview_layout.addStretch(1)
        self._open_btn = button("打开原文件", "soft", icon_name="folder")
        self._open_btn.clicked.connect(self._open_current)
        preview_layout.addWidget(self._open_btn)
        actions = QHBoxLayout()
        actions.setSpacing(6)
        edit_btn = button("编辑信息", "default")
        edit_btn.clicked.connect(self._edit_current)
        delete_btn = button("删除", "danger")
        delete_btn.clicked.connect(self._delete_current)
        actions.addWidget(edit_btn)
        actions.addWidget(delete_btn)
        preview_layout.addLayout(actions)
        splitter.addWidget(preview_host)

        splitter.setSizes([168, 720, 280])
        outer.addWidget(splitter, 1)

        self.ctx.data_changed.connect(self.refresh)
        self.refresh()

    # ------------------------------------------------------------ 刷新
    def refresh(self) -> None:
        self._entries = services.list_evidence(self.ctx.session)
        self._rebuild_issue_combo()
        self._rebuild_categories()
        self._apply_filter()
        total = len(self._entries)
        missing = sum(1 for e in self._entries if services.evidence_file_path(e) is None)
        self._subtitle.setText(
            f"共 {total} 份材料" + (f"，{missing} 份文件缺失（建议运行校验）" if missing else "，原始文件均在本机")
        )
        self._verify_btn.setEnabled(bool(total))

    def _rebuild_issue_combo(self) -> None:
        self._issue_combo.blockSignals(True)
        self._issue_combo.clear()
        self._issue_combo.addItem("全部劳动问题", None)
        for issue in services.list_issues(self.ctx.session):
            self._issue_combo.addItem(issue.title, issue.id)
        if self._issue_filter is not None:
            index = self._issue_combo.findData(self._issue_filter)
            if index >= 0:
                self._issue_combo.setCurrentIndex(index)
        self._issue_combo.blockSignals(False)

    def _rebuild_categories(self) -> None:
        self._cat_list.blockSignals(True)
        self._cat_list.clear()
        counts: dict[str, int] = {}
        for entry in self._entries:
            counts[entry.category] = counts.get(entry.category, 0) + 1
        item = QListWidgetItem(f"全部材料　{len(self._entries)}")
        item.setData(Qt.UserRole, "all")
        self._cat_list.addItem(item)
        for code, text in EVIDENCE_CATEGORIES:
            count = counts.get(code, 0)
            item = QListWidgetItem(f"{text}　{count}" if count else text)
            item.setData(Qt.UserRole, code)
            self._cat_list.addItem(item)
        for row in range(self._cat_list.count()):
            if self._cat_list.item(row).data(Qt.UserRole) == self._category:
                self._cat_list.setCurrentRow(row)
                break
        self._cat_list.blockSignals(False)

    def _apply_filter(self) -> None:
        needle = self._search_text.lower()
        shown = []
        for entry in self._entries:
            if self._category != "all" and entry.category != self._category:
                continue
            if self._issue_filter is not None and self._issue_filter not in {i.id for i in entry.issues}:
                continue
            if needle and needle not in (entry.display_name + " " + (entry.note or "")).lower():
                continue
            shown.append(entry)
        self._shown = shown
        self._table.setRowCount(len(shown))
        for row, entry in enumerate(shown):
            name_item = QTableWidgetItem(entry.display_name or entry.original_name)
            name_item.setData(Qt.UserRole, entry.id)
            name_item.setIcon(icons.icon("paperclip" if entry.mime and "image" not in entry.mime else "image",
                                        color=theme.color("text_tertiary"), size=14))
            name_item.setToolTip(
                f"{entry.display_name}　{EVIDENCE_LABELS.get(entry.category, '')}"
                + (f"　关联：{'、'.join(i.title for i in entry.issues)}" if entry.issues else "")
            )
            self._table.setItem(row, 0, name_item)
            size_item = QTableWidgetItem(human_size(entry.size))
            size_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self._table.setItem(row, 1, size_item)
            date_item = QTableWidgetItem(entry.added_on.strftime("%Y-%m-%d"))
            self._table.setItem(row, 2, date_item)
            note_item = QTableWidgetItem(entry.note or "—")
            note_item.setToolTip(entry.note or "")
            self._table.setItem(row, 3, note_item)
            self._table.setRowHeight(row, 30)
        has_rows = bool(shown)
        self._table.setVisible(has_rows)
        self._empty.setVisible(not has_rows)
        if not has_rows and self._entries:
            self._empty.set_text(
                "没有符合条件的材料",
                "换个分类或清空搜索条件再试。",
                "search",
            )
        elif not has_rows:
            self._empty.set_text(
                "还没有证据材料",
                "把工资流水、劳动合同、考勤截图、聊天记录导入进来。\n文件会复制一份到本地证据目录，原文件不会被改动。",
                "paperclip",
            )
        if self._current is not None and getattr(self._current, "id", None) not in {e.id for e in shown}:
            self._current = None
            self._show_preview(None)

    # ------------------------------------------------------------ 过滤事件
    def _on_search(self, text: str) -> None:
        self._search_text = text.strip()
        self._apply_filter()

    def _on_category(self, current: QListWidgetItem, _previous=None) -> None:
        if current is None:
            return
        self._category = current.data(Qt.UserRole) or "all"
        self._apply_filter()

    def _on_issue_filter(self, _index: int) -> None:
        self._issue_filter = self._issue_combo.currentData()
        self._apply_filter()

    # ------------------------------------------------------------ 选中与预览
    def _on_select(self) -> None:
        rows = self._table.selectionModel().selectedRows() if self._table.selectionModel() else []
        if not rows:
            return
        row = rows[0].row()
        if 0 <= row < len(self._shown):
            self._current = self._shown[row]
            self._show_preview(self._current)

    def _show_preview(self, entry) -> None:
        while self._preview_layout.count():
            item = self._preview_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if entry is None:
            self._preview_image.setPixmap(QPixmap())
            self._preview_image.setText("选择一份证据查看")
            self._open_btn.setEnabled(False)
            return
        self._open_btn.setEnabled(True)
        path = services.evidence_file_path(entry)
        suffix = Path(entry.original_name or "").suffix.lower()
        if path and suffix in IMAGE_SUFFIXES:
            pixmap = QPixmap(str(path))
            if not pixmap.isNull():
                scaled = pixmap.scaled(QSize(252, 160), Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self._preview_image.setPixmap(scaled)
            else:
                self._preview_image.setText("无法预览这张图片")
        elif path and suffix in TEXT_SUFFIXES:
            try:
                text = path.read_text(encoding="utf-8", errors="replace")[:600]
                self._preview_image.setPixmap(QPixmap())
                self._preview_image.setText(text)
                self._preview_image.setWordWrap(True)
                self._preview_image.setAlignment(Qt.AlignTop | Qt.AlignLeft)
            except Exception:
                self._preview_image.setText("无法预览这个文件")
        else:
            self._preview_image.setPixmap(QPixmap())
            self._preview_image.setText("这个类型不在窗口内预览，可点开原文件")

        self._preview_layout.addWidget(label(entry.display_name, "CardTitle"))
        for name, value in (
            ("原始文件名", entry.original_name),
            ("大小", human_size(entry.size)),
            ("添加日期", entry.added_on.strftime("%Y-%m-%d")),
            ("分类", EVIDENCE_LABELS.get(entry.category, "其他材料")),
            ("关联问题", "、".join(i.title for i in entry.issues) or "未关联"),
            ("关联事件", f"{len(entry.events)} 个事件"),
            ("证明内容", entry.note or "未填写"),
        ):
            block = QWidget()
            block_layout = QVBoxLayout(block)
            block_layout.setContentsMargins(0, 0, 0, 0)
            block_layout.setSpacing(0)
            block_layout.addWidget(label(name, "Micro"))
            value_label = label(value or "—", "Faint")
            value_label.setWordWrap(True)
            block_layout.addWidget(value_label)
            self._preview_layout.addWidget(block)
        ok, _message = (services.verify_evidence(entry) if path else (False, "文件缺失"))
        self._preview_layout.addWidget(Badge("指纹校验通过" if ok else "文件缺失或已变更", "ok" if ok else "danger"))
        self._preview_layout.addWidget(label(f"SHA-256 {entry.sha256[:20]}…", "Micro"))

    # ------------------------------------------------------------ 操作
    def _import_files(self) -> None:
        paths, _pattern = QFileDialog.getOpenFileNames(
            self, "选择要导入的证据文件", "", "所有文件 (*.*)"
        )
        if not paths:
            return
        imported = 0
        for path in paths:
            dialog = EvidenceDialog(self.ctx.window or self, self.ctx.session, file_path=path)
            if not dialog.exec() or not dialog.payload:
                continue
            payload = dialog.payload
            try:
                entry = services.import_evidence(
                    self.ctx.session,
                    path,
                    category=payload["category"],
                    note=payload["note"],
                    display_name=payload["display_name"],
                    issue_ids=payload["issue_ids"],
                    added_on=payload["added_on"],
                )
                imported += 1
            except Exception as exc:
                self.ctx.toast(f"导入失败：{exc}", "error")
        if imported:
            self.ctx.commit(f"已导入 {imported} 份证据，原文件未改动。")
            self.refresh()

    def _edit_current(self) -> None:
        if self._current is None:
            return
        dialog = EvidenceDialog(self.ctx.window or self, self.ctx.session, entry=self._current)
        if dialog.exec() and dialog.payload:
            services.update_evidence(self.ctx.session, self._current, dialog.payload)
            from ...core import services as svc

            svc.set_issue_evidence(self.ctx.session, self._current, dialog.payload["issue_ids"])
            self.ctx.commit("证据信息已更新（原始文件未改动）。")
            self.refresh()

    def _delete_current(self) -> None:
        if self._current is None:
            return
        entry = self._current
        if not confirm(
            self,
            "删除这份证据记录？",
            f"「{entry.display_name}」的记录会从清单里移除，与事件的关联也一并解除。\n"
            "证据目录里的文件副本会保留，不会被删除，需要的话可以之后再导入。",
            ok_text="删除记录",
            danger=True,
        ):
            return
        services.delete_evidence(self.ctx.session, entry, remove_file=False)
        self._current = None
        self.ctx.commit("证据记录已删除，文件仍然保留在证据目录。")
        self.refresh()

    def _open_current(self) -> None:
        if self._current is None:
            return
        path = services.evidence_file_path(self._current)
        if path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:
            self.ctx.toast("找不到原始文件，请检查证据目录。", "warn")

    def _verify_all(self) -> None:
        entries = self._entries
        if not entries:
            return
        problems = []
        for entry in entries:
            ok, message = services.verify_evidence(entry)
            if not ok:
                problems.append(f"{entry.display_name}：{message}")
        if problems:
            self.ctx.toast(f"{len(problems)} 份证据需要处理，详见提示。", "warn")
            from PySide6.QtWidgets import QMessageBox

            box = QMessageBox(self)
            box.setWindowTitle("校验结果")
            box.setText(f"{len(problems)} 份证据存在问题：")
            box.setDetailedText("\n".join(problems))
            box.exec()
        else:
            self.ctx.toast(f"全部 {len(entries)} 份证据校验通过。", "ok")

    def _export(self) -> None:
        entries = self._shown or self._entries
        if not entries:
            self.ctx.toast("没有可导出的证据。", "warn")
            return
        folder = QFileDialog.getExistingDirectory(self, "选择导出目录")
        if not folder:
            return
        target = Path(folder) / f"证据导出-{dt.datetime.now().strftime('%Y%m%d-%H%M%S')}"
        target.mkdir(parents=True, exist_ok=True)
        lines = ["证据目录", f"导出时间：{dt.datetime.now().strftime('%Y-%m-%d %H:%M')}", ""]
        count = 0
        for index, entry in enumerate(entries, start=1):
            source = services.evidence_file_path(entry)
            if source and source.exists():
                shutil.copy2(source, target / f"{index:02d}_{entry.display_name}{source.suffix}")
                count += 1
            lines.append(
                f"{index:02d}　{entry.display_name}｜{EVIDENCE_LABELS.get(entry.category, '')}"
                f"｜{entry.note or '未填写证明内容'}｜SHA-256 {entry.sha256[:16]}…"
            )
        (target / "证据目录.txt").write_text("\n".join(lines), encoding="utf-8")
        self.ctx.toast(f"已导出 {count} 份文件到 {target}")

    # ------------------------------------------------------------ 拖放
    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if not paths:
            return
        imported = 0
        for path in paths:
            if not Path(path).is_file():
                continue
            dialog = EvidenceDialog(self.ctx.window or self, self.ctx.session, file_path=path)
            if not dialog.exec() or not dialog.payload:
                continue
            payload = dialog.payload
            try:
                services.import_evidence(
                    self.ctx.session,
                    path,
                    category=payload["category"],
                    note=payload["note"],
                    display_name=payload["display_name"],
                    issue_ids=payload["issue_ids"],
                    added_on=payload["added_on"],
                )
                imported += 1
            except Exception as exc:
                self.ctx.toast(f"导入失败：{exc}", "error")
        if imported:
            self.ctx.commit(f"已导入 {imported} 份证据。")
            self.refresh()