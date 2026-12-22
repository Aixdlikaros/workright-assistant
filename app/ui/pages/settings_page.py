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

"""设置：主题、我的信息、提醒、数据备份与恢复、关于。

分组设置界面，不同分组用不同排布：主题是可选卡片，信息是表单，备份是操作清单。
"""

from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPainter, QColor, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...core import backup, content, db, portable, services
from ...core.constants import APP_NAME, APP_VERSION, SCHEMA_VERSION
from .. import icons, theme
from ..widgets import (
    Badge,
    Card,
    EmptyState,
    PageHeader,
    button,
    confirm,
    divider,
    label,
    scroll_area,
)

PROFILE_FIELDS = [
    ("profile_name", "姓名", "申请书上的申请人姓名"),
    ("profile_phone", "联系电话", "仲裁委与单位联系你的号码"),
    ("profile_id_card", "身份证号", "只保存在本机，不会上传"),
    ("profile_address", "住址", "用于文书的送达地址"),
    ("profile_city", "所在城市", "用于查最低工资与一裁终局上限"),
    ("profile_commission", "仲裁机构名称", "如：XX市劳动人事争议仲裁委员会"),
]


class ThemeTile(QFrame):
    clicked = Signal(str)

    def __init__(self, item: theme.Theme, selected: bool, parent: QWidget | None = None):
        super().__init__(parent)
        self.key = item.key
        self.setObjectName("Card")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(78)
        if selected:
            self.setStyleSheet(
                f"QFrame#Card {{ border: 1.5px solid {item.accent}; background: {item.accent_tint}; }}"
            )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(10)
        swatch = QLabel()
        swatch.setFixedSize(30, 30)
        swatch.setStyleSheet(f"background: {item.accent}; border-radius: 8px;")
        layout.addWidget(swatch)
        text_box = QVBoxLayout()
        text_box.setSpacing(2)
        name = label(item.name, "CardTitle")
        text_box.addWidget(name)
        desc = label(item.description, "Micro")
        desc.setWordWrap(True)
        text_box.addWidget(desc)
        layout.addLayout(text_box, 1)
        if selected:
            check = QLabel("✓")
            check.setStyleSheet(f"color: {item.accent}; font-size: 15px; font-weight: 700;")
            layout.addWidget(check)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.key)


class SettingsPage(QWidget):
    session_replaced = Signal()
    navigate_requested = Signal(str)

    def __init__(self, context, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = context
        self._theme_tiles: list[ThemeTile] = []
        self._theme_host: QWidget | None = None
        self._profile_edits: dict[str, QLineEdit] = {}
        self._reminder_check: QCheckBox | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        host = QWidget()
        host.setObjectName("PageBody")
        self._body = QVBoxLayout(host)
        self._body.setContentsMargins(28, 20, 28, 32)
        self._body.setSpacing(16)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(label("设置", "PageTitle"))
        titles.addWidget(label("外观、我的信息、提醒与数据，都保存在这台电脑上。", "Faint"))
        header.addLayout(titles)
        header.addStretch(1)
        header.addWidget(Badge("本地存储 · 无需账号", "accent"))
        self._body.addLayout(header)

        self._build_theme_section()
        self._build_profile_section()
        self._build_reminder_section()
        self._build_data_section()
        self._build_about_section()
        self._body.addStretch(1)

        outer.addWidget(scroll_area(host), 1)
        self.ctx.data_changed.connect(self._refresh_badges)

    # ------------------------------------------------------------ 外观
    def _build_theme_section(self) -> None:
        card = Card()
        card.body().addWidget(label("外观主题", "SectionTitle"))
        card.body().addWidget(
            label(
                "只换强调色，不换版式：无论选哪个主题，背景、字号与语义色（成功 / 警告 / 危险 / 五类事件）都保持不变。",
                "Faint",
            )
        )
        self._theme_grid_host = QWidget()
        grid = QHBoxLayout(self._theme_grid_host)
        grid.setContentsMargins(0, 6, 0, 0)
        grid.setSpacing(10)
        for item in theme.PRESETS:
            tile = ThemeTile(item, item.key == self.ctx.theme_manager.theme.key)
            tile.clicked.connect(self._apply_theme)
            grid.addWidget(tile)
        card.body().addWidget(self._theme_grid_host)
        row = QHBoxLayout()
        reset = button("恢复默认主题", "ghost", icon_name="rotate")
        reset.clicked.connect(lambda: self._apply_theme(theme.DEFAULT_THEME_KEY))
        row.addWidget(reset)
        row.addStretch(1)
        card.body().addLayout(row)
        self._body.addWidget(card)

    def _apply_theme(self, key: str) -> None:
        self.ctx.theme_manager.apply(key)
        self._rebuild_theme_tiles()
        self.ctx.toast(f"已切换到{theme.get_theme(key).name}。", "ok")

    def _rebuild_theme_tiles(self) -> None:
        grid = self._theme_grid_host.layout()
        from ..widgets import clear_layout

        clear_layout(grid)
        for item in theme.PRESETS:
            tile = ThemeTile(item, item.key == self.ctx.theme_manager.theme.key)
            tile.clicked.connect(self._apply_theme)
            grid.addWidget(tile)

    # ------------------------------------------------------------ 我的信息
    def _build_profile_section(self) -> None:
        card = Card()
        card.body().addWidget(label("我的信息（用于生成文书）", "SectionTitle"))
        card.body().addWidget(
            label("这些内容只会写进你本机的文书，不会上传；留空的项在文书里显示为【待填写】。", "Faint")
        )
        grid_host = QWidget()
        grid = QVBoxLayout(grid_host)
        grid.setContentsMargins(0, 4, 0, 0)
        grid.setSpacing(6)
        for key, name, hint in PROFILE_FIELDS:
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(10)
            caption = label(name, "Faint")
            caption.setFixedWidth(96)
            row_layout.addWidget(caption)
            edit = QLineEdit(db.get_setting(self.ctx.session, key, ""))
            edit.setPlaceholderText(hint)
            edit.setFixedHeight(30)
            self._profile_edits[key] = edit
            row_layout.addWidget(edit, 1)
            grid.addWidget(row)
        card.body().addWidget(grid_host)
        row = QHBoxLayout()
        save = button("保存信息", "primary")
        save.clicked.connect(self._save_profile)
        row.addWidget(save)
        row.addStretch(1)
        card.body().addLayout(row)
        self._body.addWidget(card)

    def _save_profile(self) -> None:
        for key, edit in self._profile_edits.items():
            db.set_setting(self.ctx.session, key, edit.text().strip())
        self.ctx.commit("个人信息已保存，下次生成文书会使用。")

    # ------------------------------------------------------------ 提醒
    def _build_reminder_section(self) -> None:
        card = Card()
        card.body().addWidget(label("提醒与期限", "SectionTitle"))
        self._reminder_check = QCheckBox("在日历顶部提示临近期限（30 天内）")
        self._reminder_check.setChecked(db.get_setting(self.ctx.session, "reminders_enabled", "1") == "1")
        self._reminder_check.toggled.connect(self._save_reminders)
        card.body().addWidget(self._reminder_check)
        self._confirm_check = QCheckBox("自动计算的法定期限必须由我确认后才显示为确定日期")
        self._confirm_check.setChecked(
            db.get_setting(self.ctx.session, "deadline_confirm_required", "1") == "1"
        )
        self._confirm_check.toggled.connect(self._save_reminders)
        card.body().addWidget(self._confirm_check)
        card.body().addWidget(
            label(
                "提醒只是提示，不会替你判断期限。法定期限一定带依据条文与起算日；"
                "机构要求的期限、你自己定的计划日期会分开标注。",
                "Faint",
            )
        )
        self._body.addWidget(card)

    def _save_reminders(self) -> None:
        db.set_setting(self.ctx.session, "reminders_enabled", "1" if self._reminder_check.isChecked() else "0")
        db.set_setting(
            self.ctx.session, "deadline_confirm_required", "1" if self._confirm_check.isChecked() else "0"
        )
        self.ctx.commit("提醒设置已保存。")

    # ------------------------------------------------------------ 数据
    def _build_data_section(self) -> None:
        card = Card()
        card.body().addWidget(label("数据与备份", "SectionTitle"))
        paths = db.paths()
        path_row = QWidget()
        path_layout = QHBoxLayout(path_row)
        path_layout.setContentsMargins(0, 0, 0, 0)
        path_layout.setSpacing(8)
        path_layout.addWidget(label(str(paths["home"]), "Faint"), 1)
        open_btn = button("打开数据目录", "ghost", icon_name="folder")
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths["home"]))))
        path_layout.addWidget(open_btn)
        card.body().addWidget(path_row)
        card.body().addWidget(divider())

        self._data_status = label("", "Faint")
        card.body().addWidget(self._data_status)

        row = QHBoxLayout()
        row.setSpacing(8)
        backup_btn = button("立即备份", "primary", icon_name="database")
        backup_btn.clicked.connect(self._backup)
        row.addWidget(backup_btn)
        restore_btn = button("从备份恢复", "default", icon_name="rotate")
        restore_btn.clicked.connect(self._restore)
        row.addWidget(restore_btn)
        check_btn = button("完整性检查", "default", icon_name="shield")
        check_btn.clicked.connect(self._integrity)
        row.addWidget(check_btn)
        row.addStretch(1)
        card.body().addLayout(row)

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        export_btn = button("导出全部数据（JSON）", "ghost", icon_name="download")
        export_btn.clicked.connect(self._export_json)
        row2.addWidget(export_btn)
        import_btn = button("导入数据（追加）", "ghost", icon_name="upload")
        import_btn.clicked.connect(self._import_json)
        row2.addWidget(import_btn)
        row2.addStretch(1)
        card.body().addLayout(row2)

        card.body().addWidget(
            label(
                "备份包包含数据库快照与证据原始文件，带 SHA-256 清单，可整包校验与恢复。"
                "恢复前会自动再备份一次当前数据，便于退回去。",
                "Micro",
            )
        )
        self._body.addWidget(card)
        self._refresh_badges()

    def _refresh_badges(self) -> None:
        session = self.ctx.session
        counts = {
            "劳动问题": len(services.list_issues(session)),
            "事件": len(services.list_events(session)),
            "证据": len(services.list_evidence(session)),
        }
        backups = sorted(db.backup_dir().glob("workright-backup-*.zip"))
        latest = backups[-1].name if backups else "还没有备份"
        text = (
            f"数据库版本 schema {SCHEMA_VERSION}　·　"
            + "　".join(f"{k} {v}" for k, v in counts.items())
            + f"　·　最近备份：{latest}"
        )
        if hasattr(self, "_data_status"):
            self._data_status.setText(text)

    # ------------------------------------------------------------ 数据操作
    def _backup(self) -> None:
        try:
            path = backup.create_backup(note="手动备份")
        except Exception as exc:
            self.ctx.toast(f"备份失败：{exc}", "error")
            return
        size = path.stat().st_size / 1024 / 1024
        self.ctx.toast(f"已备份：{path.name}（{size:.1f} MB）", "ok")
        self._refresh_badges()

    def _restore(self) -> None:
        start_dir = str(db.backup_dir())
        path, _ = QFileDialog.getOpenFileName(self, "选择备份包", start_dir, "备份包 (*.zip)")
        if not path:
            return
        result = backup.verify_backup(path)
        if not result["ok"]:
            detail = "\n".join(result["errors"][:5])
            confirm(self, "备份包校验未通过", f"不会恢复。原因：\n{detail}", ok_text="知道了")
            return
        manifest = result["manifest"]
        counts = manifest.get("counts", {})
        message = (
            f"备份时间：{manifest.get('created_at', '')}\n"
            f"包含：劳动问题 {counts.get('issues', 0)} 个、事件 {counts.get('events', 0)} 条、"
            f"证据 {counts.get('evidence', 0)} 份。\n\n"
            "恢复会用备份中的数据替换当前数据。当前数据会先生成一份快照，仍可退回。"
        )
        if not confirm(self, "确认恢复备份？", message, ok_text="恢复", danger=True):
            return
        # 恢复前必须先放开数据库：否则旧的 WAL 会在恢复后被回放，把数据又盖回去。
        self.ctx.session.commit()
        self.ctx.session.close()
        self.ctx.session = None
        db.close_all()
        restored = backup.restore_backup(path)
        if not restored["ok"]:
            db.init_engine()
            db.ensure_schema()
            self.ctx.session = db.open_session()
            self.ctx.toast(restored["message"], "error")
            return
        self.ctx.session = db.open_session()
        self.ctx.current_issue_id = None
        self.session_replaced.emit()
        self.ctx.refresh()
        self.ctx.toast("恢复完成，数据已回到备份时间点。", "ok")
        self._refresh_badges()

    def _integrity(self) -> None:
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            report = backup.integrity_check()
        finally:
            QApplication.restoreOverrideCursor()
        lines = [
            f"数据库：{'完好' if report['db_ok'] else report['db_message']}",
            f"记录：{report['counts']}",
            f"证据：共 {report['evidence_total']} 份，缺失 {len(report['evidence_missing'])} 份，"
            f"指纹变化 {len(report['evidence_changed'])} 份",
            f"日期缺失或异常的事件：{report['orphan_links']} 条",
        ]
        if report["evidence_missing"]:
            lines.append("缺失文件：" + "、".join(report["evidence_missing"][:5]))
        if report["evidence_changed"]:
            lines.append("指纹变化：" + "、".join(report["evidence_changed"][:5]))
        QApplication.clipboard().setText("\n".join(lines))
        from PySide6.QtWidgets import QMessageBox

        box = QMessageBox(self)
        box.setWindowTitle("完整性检查" + ("：通过" if report["ok"] else "：发现问题"))
        box.setText("\n".join(lines[:3]))
        box.setDetailedText("\n".join(lines))
        box.exec()
        self.ctx.toast("检查完成，结果已复制到剪贴板。", "ok" if report["ok"] else "warn")

    def _export_json(self) -> None:
        default = db.paths()["exports"] / f"全部数据-{dt.date.today().isoformat()}.json"
        path, _ = QFileDialog.getSaveFileName(self, "导出全部数据", str(default), "JSON 文件 (*.json)")
        if not path:
            return
        data = portable.export_all(self.ctx.session)
        Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        self.ctx.toast(f"已导出 {len(data['events'])} 条事件、{len(data['issues'])} 个劳动问题。", "ok")

    def _import_json(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "导入数据", str(db.paths()["exports"]), "JSON 文件 (*.json)")
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except Exception as exc:
            self.ctx.toast(f"读取失败：{exc}", "error")
            return
        if not isinstance(data, dict) or "issues" not in data:
            self.ctx.toast("这个文件不是本软件导出的数据。", "error")
            return
        if not confirm(
            self,
            "导入数据？",
            f"将追加 {len(data.get('issues', []))} 个劳动问题、{len(data.get('events', []))} 条事件。"
            "原有数据不会被覆盖或删除。",
            ok_text="导入",
        ):
            return
        counts = portable.import_all(self.ctx.session, data)
        self.ctx.commit(
            f"导入完成：劳动问题 {counts['issues']} 个、事件 {counts['events']} 条、"
            f"证据登记 {counts['evidence']} 份。"
        )
        self._refresh_badges()

    # ------------------------------------------------------------ 关于
    def _build_about_section(self) -> None:
        card = Card(flat=True)
        card.body().addWidget(label("关于", "SectionTitle"))
        card.body().addWidget(
            label(f"{APP_NAME}　v{APP_VERSION}", "Body")
        )
        card.body().addWidget(
            label(
                "本地桌面软件：数据存在你自己的电脑上，不联网、不注册、不上传。"
                "本软件不提供法律意见，不预测结果，也不代替律师或法律援助。",
                "Faint",
            )
        )
        card.body().addWidget(divider())
        card.body().addWidget(label("内容来源", "CardTitle"))
        for source in content.sources()[:6]:
            law = source.get("law", "")
            origin = source.get("origin", "")
            checked = source.get("quote_checked_at", "")
            text = f"· {law}" + (f"（{origin}）" if origin else "")
            if checked:
                text += f"　核对日期 {checked}"
            line = label(text, "Micro")
            line.setWordWrap(True)
            card.body().addWidget(line)
        if content.known_gaps():
            card.body().addWidget(label("尚未覆盖的内容（不会编造）", "CardTitle"))
            for gap in content.known_gaps()[:6]:
                line = label("· " + gap, "Micro")
                line.setWordWrap(True)
                card.body().addWidget(line)
        self._body.addWidget(card)