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

"""界面截图与冒烟测试：离屏渲染整个窗口，按页面与主题输出 PNG。

用法：
    python tools/shoot.py            # 全部页面，默认主题
    python tools/shoot.py --theme    # 五个主题的日历页
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SHOTS = ROOT / "shots"
SHOTS.mkdir(exist_ok=True)


def seed(home: str) -> None:
    """在临时目录里铺一份可展示的数据（只用于截图，不随软件分发）。"""
    os.environ["WORKRIGHTS_HOME"] = home
    from app.core import db, services

    db.init_engine()
    db.ensure_schema()
    today = dt.date.today()
    with db.session_scope() as session:
        issue = services.create_issue(
            session,
            {
                "title": "某精密制造公司拖欠工资",
                "employer": "东莞某精密制造有限公司",
                "location": "广东省东莞市长安镇",
                "position": "CNC 操作工",
                "start_date": dt.date(today.year - 1, 3, 12),
                "end_date": dt.date(today.year, today.month, max(1, today.day - 6)),
                "relation_status": "left",
                "wage_agreed": "6500 元/月",
                "wage_actual": "5800 元/月",
                "dispute_types": ["wage_arrears", "overtime_pay", "double_wage"],
                "dispute_summary": (
                    "2026 年 9 月起工资开始少发，9 月少发 700 元，10 月整月未发。\n"
                    "10 月 20 日车间主管在微信里说「资金紧张，月底一起发」，之后没有再发。\n"
                    "10 月 26 日要求出具书面结算单，被拒绝，随后被告知不用再来上班。"
                ),
                "stage": "negotiate",
                "notes": "同事两人可以作证。",
            },
        )
        second = services.create_issue(
            session,
            {
                "title": "未签书面劳动合同",
                "employer": "东莞某精密制造有限公司",
                "position": "CNC 操作工",
                "start_date": dt.date(today.year - 1, 3, 12),
                "relation_status": "left",
                "end_date": dt.date(today.year, today.month, max(1, today.day - 6)),
                "wage_agreed": "6500 元/月",
                "dispute_types": ["double_wage"],
                "dispute_summary": "入职至离职一直未签书面劳动合同，也未拿到合同文本。",
                "stage": "collect",
            },
        )

        def day(offset: int) -> dt.date:
            return today + dt.timedelta(days=offset)

        events = [
            dict(title="入职并开始上班", kind="fact", category="hire", occurred_on=day(-420),
                 status="done", description="在长安厂区报到，当天开始上机。", issue_id=issue.id),
            dict(title="9 月工资少发 700 元", kind="fact", category="wage_paid", occurred_on=day(-52),
                 status="done", description="应发 6500，实发 5800，工资条未给。", issue_id=issue.id),
            dict(title="10 月工资至今未发", kind="fact", category="wage_paid", occurred_on=day(-22),
                 status="done", description="整月未发，微信询问后回复「月底一起发」。", issue_id=issue.id),
            dict(title="第一次与主管协商", kind="action", category="negotiation", occurred_on=day(-18),
                 status="done", description="口头沟通，对方表示资金紧张。", issue_id=issue.id),
            dict(title="提交书面诉求（微信）", kind="action", category="written_demand", occurred_on=day(-12),
                 status="done", description="发送文字诉求并截图保存。", issue_id=issue.id),
            dict(title="单位回复：月底一起结", kind="action", category="reply_received", occurred_on=day(-11),
                 status="done", description="主管微信回复，已截图。", issue_id=issue.id),
            dict(title="被告知不用再来上班", kind="fact", category="asked_to_leave", occurred_on=day(-6),
                 status="done", description="未出具书面解除通知。", issue_id=issue.id),
            dict(title="整理工资流水", kind="todo", category="organize_payroll", planned_on=day(2),
                 status="in_progress", description="银行流水打印并加盖业务章。", issue_id=issue.id,
                 remind_enabled=True, remind_on=day(1)),
            dict(title="收集考勤与排班截图", kind="todo", category="collect_attendance", planned_on=day(5),
                 status="planned", issue_id=issue.id),
            dict(title="准备仲裁申请书", kind="todo", category="prepare_application", planned_on=day(9),
                 status="planned", issue_id=issue.id),
            dict(title="向劳动监察投诉", kind="action", category="complaint", occurred_on=day(-3),
                 status="in_progress", description="已在 12333 登记，等待分派。", issue_id=issue.id),
            dict(title="仲裁申请期限（工资类）", kind="deadline", category="arbitration_limitation",
                 deadline_on=dt.date(today.year + 1, today.month, max(1, today.day - 6)), status="planned",
                 issue_id=issue.id,
                 description="自劳动关系终止之日起一年内提出。",
                 deadline_source="statutory"),
            dict(title="仲裁委要求补正材料", kind="notice", category="commission_notice", notice_on=day(4),
                 deadline_on=day(11), status="planned", issue_id=second.id,
                 description="补交劳动关系证明材料，七个工作日内。"),
        ]
        for data in events:
            services.create_event(session, data)

        # 证据
        sample_dir = Path(home) / "samples"
        sample_dir.mkdir(parents=True, exist_ok=True)
        (sample_dir / "工资流水说明.txt").write_text(
            "2026 年 9 月 应发 6500 实发 5800\n2026 年 10 月 应发 6500 实发 0\n",
            encoding="utf-8",
        )
        entry = services.import_evidence(
            session,
            sample_dir / "工资流水说明.txt",
            category="payroll",
            note="证明 9 月少发 700 元、10 月未发。",
            display_name="工资流水与应发记录",
            issue_ids=[issue.id],
            event_ids=[2],
        )
        image_path = sample_dir / "聊天记录.png"
        _make_sample_image(image_path)
        services.import_evidence(
            session,
            image_path,
            category="chat",
            note="证明主管承认拖欠并承诺月底发放。",
            display_name="与主管的微信记录",
            issue_ids=[issue.id],
        )
        services.create_document(
            session, issue, "arbitration_application", "劳动人事争议仲裁申请书",
            "（示例初稿，提交前需逐句核对。）",
        )


def _make_sample_image(path: Path) -> None:
    from PySide6.QtGui import QColor, QFont, QPainter, QPixmap

    pixmap = QPixmap(420, 260)
    pixmap.fill(QColor("#EDEDED"))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(QColor("#95EC69"))
    painter.setPen(QColor("#D9D9D9"))
    painter.drawRoundedRect(40, 40, 300, 60, 8, 8)
    painter.drawRoundedRect(80, 130, 300, 78, 8, 8)
    painter.setPen(QColor("#1D2129"))
    painter.setFont(QFont("Microsoft YaHei", 10))
    painter.drawText(52, 62, "主管：资金紧张，月底一起发")
    painter.drawText(92, 156, "我：9 月的 700 元和 10 月工资")
    painter.drawText(92, 180, "什么时候能发？")
    painter.end()
    pixmap.save(str(path))


def shoot(page: str, theme_key: str, size=(1440, 900), suffix: str = "") -> Path:
    from PySide6.QtWidgets import QApplication

    from app import main as app_main

    app, window = app_main.create_app([])
    window.ctx.theme_manager.apply(theme_key)
    app.processEvents()
    window.resize(*size)
    window.show()
    app.processEvents()
    window.navigate(page)
    for _ in range(4):
        app.processEvents()
    name = f"{page}-{theme_key}{suffix}-{size[0]}x{size[1]}.png"
    target = SHOTS / name
    window.grab().save(str(target))
    window.close()
    return target


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--theme", action="store_true")
    parser.add_argument("--page", default="")
    parser.add_argument("--size", default="1440x900")
    args = parser.parse_args()

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("WORKRIGHTS_SETTINGS", str(Path(tempfile.mkdtemp(prefix="wr-ui-")) / "ui.ini"))
    from PySide6.QtWidgets import QApplication

    if QApplication.instance() is None:
        QApplication([])
    home = tempfile.mkdtemp(prefix="wr-shots-")
    seed(home)
    width, height = (int(x) for x in args.size.split("x"))

    produced = []
    if args.theme:
        for key in ("classic_white", "graphite", "sea_pine", "serene_blue", "soft_violet"):
            produced.append(shoot("calendar", key, (width, height)))
    elif args.page:
        produced.append(shoot(args.page, "classic_white", (width, height)))
    else:
        for page in ("calendar", "issues", "evidence", "knowledge", "settings"):
            produced.append(shoot(page, "classic_white", (width, height)))
        produced.append(shoot("calendar", "classic_white", (1100, 720), suffix="-small"))
        produced.append(shoot("issues", "serene_blue", (1440, 900), suffix="-blue"))
    for path in produced:
        print("WROTE", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())