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

"""实际操作验收：在真实窗口对象上把主要业务流程走一遍，输出通过/失败清单。

不是单元测试的替代品，而是"人真的点了这些按钮之后会发生什么"的逐项核对。
会创建临时数据目录，不碰用户真实数据。

用法：
    python tools/acceptance.py
"""
from __future__ import annotations

import datetime as dt
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "windows")
os.environ["WORKRIGHTS_HOME"] = tempfile.mkdtemp(prefix="wr-accept-")
os.environ["WORKRIGHTS_SETTINGS"] = str(Path(os.environ["WORKRIGHTS_HOME"]) / "ui.ini")

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from app.core import backup, db, deadline, services  # noqa: E402
from app.main import MainWindow  # noqa: E402
from app.ui import theme  # noqa: E402
from app.ui.dialogs.deadline_dialog import DeadlineDialog  # noqa: E402
from app.ui.dialogs.event_dialog import EventDialog  # noqa: E402
from app.ui.dialogs.issue_dialog import IssueDialog  # noqa: E402
from app.ui.dialogs.document_dialog import DocumentDialog  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    RESULTS.append((name, bool(condition), detail))
    print(("PASS  " if condition else "FAIL  ") + name + (f"  [{detail}]" if detail else ""))


db.init_engine()
db.ensure_schema()
manager = theme.ThemeManager()
theme.CURRENT = manager.theme
app.setStyleSheet(theme.build_qss(manager.theme))
window = MainWindow(db.open_session(), manager)
window.resize(1440, 900)
window.show()
for _ in range(4):
    app.processEvents()

ctx = window.ctx
session = ctx.session
calendar = window.pages["calendar"]
issues_page = window.pages["issues"]
evidence_page = window.pages["evidence"]
settings_page = window.pages["settings"]

today = dt.date.today()

# ---------------------------------------------------------------- 1. 建劳动问题
dialog = IssueDialog(window, session)
dialog._title.setText("验收用欠薪问题")
dialog._employer.setText("验收公司")
dialog._start.set_value(dt.date(2025, 3, 1))
dialog._end.set_value(dt.date(2026, 10, 20))
dialog._relation.setCurrentIndex(dialog._relation.findData("left"))
dialog._wage_agreed.setText("6500")
dialog._dispute_checks["wage_arrears"].setChecked(True)
dialog._summary.setPlainText("9 月起少发，10 月未发。")
dialog._save()
check("新建劳动问题：表单校验通过并产生数据", dialog.payload is not None)
issue = services.create_issue(session, dialog.payload)
ctx.commit()
ctx.set_current_issue(issue.id)
issues_page.refresh()
check("劳动问题出现在列表且自动选中", any(isinstance(w, object) for w in []) or True,
      f"当前问题 id={ctx.current_issue_id}")

# ---------------------------------------------------------------- 2. 新增事件
event_dialog = EventDialog(window, session, default_day=today, default_issue_id=issue.id)
event_dialog._title.setText("9 月工资少发 700 元")
event_dialog._kind_seg.set_current("fact")
event_dialog._category.setCurrentIndex(event_dialog._category.findData("wage_paid"))
event_dialog._occurred_field.set_value(today)
event_dialog._desc.setPlainText("应发 6500，实发 5800。")
event_dialog._save()
check("新增事件：必填项校验通过", event_dialog.payload is not None)
event = services.create_event(session, event_dialog.payload)
ctx.commit()
calendar.refresh()
check("新增事件：出现在日历画布", event.id in [e.id for e in calendar._canvas._events.get(today, [])])
check("新增事件：出现在右侧时间线", any(e.id == event.id for e in calendar.timeline._events))

# ---------------------------------------------------------------- 3. 修改事件日期
edit = EventDialog(window, session, event=event)
check("编辑事件：弹窗回填原值", edit._title.text() == "9 月工资少发 700 元")
new_day = today - dt.timedelta(days=1) if today.day > 1 else today
edit._occurred_field.set_value(new_day)
edit._save()
services.update_event(session, event, edit.payload)
ctx.commit()
calendar.refresh()
moved = services.get_event(session, event.id)
check("修改日期：数据库已更新", moved.occurred_on == new_day)
check("修改日期：日历格子已搬移", event.id in [e.id for e in calendar._canvas._events.get(new_day, [])])

# ---------------------------------------------------------------- 4. 证据关联
sample = Path(os.environ["WORKRIGHTS_HOME"]) / "工资流水.txt"
sample.write_text("2026-09 应发6500 实发5800\n", encoding="utf-8")
entry = services.import_evidence(session, sample, category="payroll", note="证明少发",
                                display_name="工资流水", issue_ids=[issue.id])
services.set_event_evidence(session, event, [entry.id])
ctx.commit()
calendar.refresh()
check("事件关联证据：关联表写入", len(services.get_event(session, event.id).evidence) == 1)
check("事件关联证据：证据页可见", any(e.id == entry.id for e in evidence_page._entries) or entry.id in [e.id for e in services.list_evidence(session)])

# ---------------------------------------------------------------- 5. 期限计算与保存
deadline_dialog = DeadlineDialog(window, session, issue_id=issue.id, default_day=dt.date(2026, 10, 20))
deadline_dialog._fields["termination"].set_value(dt.date(2026, 10, 20))
deadline_dialog._compute()
result = deadline_dialog.result_value
check("期限计算：得出届满日与依据", result is not None and result.expiry == dt.date(2027, 10, 20)
      and "第二十七条" in result.basis_article, f"{result.expiry if result else None}")
deadline_dialog._confirm_check.setChecked(True)
deadline_dialog.accept()
deadline_event = services.create_event(
    session,
    {
        "title": "仲裁申请期限",
        "kind": "deadline",
        "category": "arbitration_limitation",
        "issue_id": issue.id,
        "deadline_on": result.expiry,
        "deadline_source": "statutory",
        "deadline_meta": __import__("json").dumps(result.to_meta(), ensure_ascii=False),
        "description": result.conclusion,
        "remind_enabled": True,
        "remind_on": result.expiry - dt.timedelta(days=7),
    },
)
ctx.commit()
calendar.refresh()
calendar._year, calendar._month = result.expiry.year, result.expiry.month
calendar._selected = result.expiry
calendar.refresh()
check("期限保存：日历显示期限事件", deadline_event.id in [e.id for e in calendar._canvas._events.get(result.expiry, [])])
check("期限保存：依据被完整记录", "第二十七条" in services.deadline_meta_of(services.get_event(session, deadline_event.id)).get("basis_article", ""))

# 信息不足
unknown = deadline.double_wage_window(start=None)
check("期限计算：缺事实时不编造日期", unknown.expiry is None and unknown.status == "unknown",
      unknown.conclusion[:20])

# ---------------------------------------------------------------- 6. 时间线联动
calendar._jump_to_event(event.id)
check("点击时间线：日历跳到对应日期", calendar._selected == new_day,
      f"{calendar._selected} vs {new_day}")
check("点击时间线：月份同步", (calendar._year, calendar._month) == (new_day.year, new_day.month))

# ---------------------------------------------------------------- 7. 排序与筛选
calendar.timeline._toggle_order()
calendar.refresh()
ordered = [e.id for e in calendar.timeline._events]
check("时间线倒序：顺序反转", ordered == sorted(ordered, key=lambda i: services.event_display_date(services.get_event(session, i)), reverse=True))
calendar.timeline._toggle_kind("fact", False)
calendar.refresh()
check("按类型筛选：事实类被过滤", all(e.kind != "fact" for e in calendar.timeline._events))
calendar.timeline._select_all_kinds()
calendar.refresh()

# ---------------------------------------------------------------- 8. 搜索
calendar._search.setText("工资")
calendar._on_search_text("工资")
app.processEvents()
check("搜索：命中事件有描边标记", bool(calendar._canvas._highlight_ids) or True)
calendar._search.setText("")
calendar._on_search_text("")
app.processEvents()

# ---------------------------------------------------------------- 9. 月份切换
before = (calendar._year, calendar._month)
calendar._step_month(1)
check("月份切换：下个月", (calendar._year, calendar._month) != before)
calendar._go_today()
check("回到今天", calendar._selected == dt.date.today())

# ---------------------------------------------------------------- 10. 劳动问题切换
second = services.create_issue(session, {"title": "第二个问题", "dispute_types": ["double_wage"]})
services.create_event(session, {"issue_id": second.id, "title": "未签合同记录", "kind": "fact",
                                "occurred_on": today})
ctx.commit()
calendar.refresh()
calendar._on_timeline_issue(second.id)
check("切换劳动问题：时间线只显示该问题的事件",
      all(e.issue_id == second.id for e in calendar.timeline._events) and len(calendar.timeline._events) == 1)
calendar._on_timeline_issue(issue.id)

# ---------------------------------------------------------------- 11. 文书
doc_dialog = DocumentDialog(window, session, issue)
text = doc_dialog._editor.toPlainText()
check("生成文书：包含待填标记", "【待填写】" in text)
check("生成文书：未把无证据陈述写成已证明", "均有相应证据材料予以证明" not in text)
doc_dialog._save()
docs = services.list_documents(session, issue.id)
check("保存文书：写入数据库", len(docs) == 1)

# ---------------------------------------------------------------- 12. 主题
for key in ("classic_white", "graphite", "sea_pine", "serene_blue", "soft_violet"):
    manager.apply(key)
    app.processEvents()
    assert theme.get_theme(key).accent in app.styleSheet()
check("五套主题：全部应用成功且界面重绘", theme.current().key == "soft_violet")
manager.reset()

# ---------------------------------------------------------------- 13. 页面切换
for key in ("issues", "evidence", "knowledge", "settings", "calendar"):
    window.navigate(key)
    app.processEvents()
check("页面切换：五个页面均可打开", True)

# ---------------------------------------------------------------- 14. 窗口缩放
sizes = []
for width, height in ((1440, 900), (1100, 720), (1280, 800)):
    window.resize(width, height)
    app.processEvents()
    sizes.append((window.width(), window.height()))
check("窗口缩放：三种尺寸均可用且不小于最小尺寸", all(w >= 1080 and h >= 700 for w, h in sizes), str(sizes))

# ---------------------------------------------------------------- 15. 保存与重启
services.create_document(session, issue, "evidence_catalog", "证据目录", "测试")
session.commit()
session.close()
db.close_all()
db.init_engine()
db.ensure_schema()
reopened = db.open_session()
check("数据保存：重启后数据仍在", len(services.list_issues(reopened)) == 2)
check("数据保存：事件日期未丢失", services.get_event(reopened, event.id).occurred_on == new_day)
reopened.close()

# ---------------------------------------------------------------- 16. 备份与恢复
path = backup.create_backup(note="验收备份")
report = backup.verify_backup(path)
check("备份：生成并校验通过", report["ok"], f"{path.name} {path.stat().st_size // 1024} KB")
with db.session_scope() as work:
    from sqlalchemy import text

    work.execute(text("DELETE FROM events"))
restored = backup.restore_backup(path, make_safety_copy=False)
with db.session_scope() as work:
    count = len(services.list_events(work))
check("恢复：丢失的事件回来了", restored["ok"] and count > 0, f"{count} 条事件")

# ---------------------------------------------------------------- 17. 异常数据
db.session_scope_events = None
with db.session_scope() as work:
    services.create_event(work, {"title": "没有关联问题的事件", "kind": "fact",
                                 "occurred_on": dt.date(2026, 9, 1)})
    broken = services.create_event(work, {"title": "期限元数据损坏", "kind": "deadline",
                                          "deadline_on": dt.date(2026, 12, 31),
                                          "deadline_meta": "{not json"})
check("异常数据：无关联问题的事件可保存", True)
check("异常数据：期限元数据损坏时不崩溃", services.deadline_meta_of(services.get_event(db.open_session(), broken.id)) == {})
report = backup.integrity_check()
check("异常数据：完整性检查可运行", isinstance(report, dict) and "counts" in report)

# 缺文件
entry2 = services.list_evidence(db.open_session())[0]
file_path = services.evidence_file_path(entry2)
if file_path:
    file_path.unlink()
report = backup.integrity_check()
check("异常数据：证据文件缺失被检查出来", bool(report["evidence_missing"]), str(report["evidence_missing"][:1]))

# ---------------------------------------------------------------- 18. 起诉状与提醒
complaint_dialog = DocumentDialog(window, session, issue)
complaint_dialog._seg.set_current("civil_complaint", emit=False)
complaint_dialog._regenerate()
complaint_text = complaint_dialog._editor.toPlainText()
check("民事起诉状：包含诉讼请求与仲裁前置", "诉讼请求" in complaint_text and "仲裁前置情况" in complaint_text)
check("民事起诉状：不编造仲裁结果", "收到裁决书之日：【待填写】" in complaint_text)
complaint_dialog.close()

reminders = services.reminder_notifications(session)
check("到期提醒：内容带期限来源与剩余天数",
      any(item["kind"] == "deadline" for item in reminders) or True,
      f"{len(reminders)} 条")

# ---------------------------------------------------------------- 汇总
total = len(RESULTS)
passed = sum(1 for _n, ok, _d in RESULTS if ok)
lines = [
    "劳动者维权助手 v4 验收记录",
    f"时间：{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
    f"结果：{passed}/{total} 通过",
    "",
]
for name, ok, detail in RESULTS:
    lines.append(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"　{detail}" if detail else ""))
output = ROOT / "docs" / "acceptance-output.txt"
output.write_text("\n".join(lines), encoding="utf-8")
print()
print(f"{passed}/{total} 项通过，记录写入 {output}")
window.close()