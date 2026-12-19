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

"""全局业务常量：事件分类、状态、日期字段含义、语义色。

这里只放"业务词汇"，不放任何界面代码。界面通过这里的键取中文文案，
避免同一个业务概念在不同页面出现两套叫法。
"""

from __future__ import annotations

APP_NAME = "劳动者维权助手"
APP_NAME_EN = "WorkRights"
APP_VERSION = "4.0.0"
SCHEMA_VERSION = 1

# ---------------------------------------------------------------- 事件分类
# 五类事件是产品的基础分类。颜色只做辅助，任何地方都必须同时出现文字。
KIND_FACT = "fact"
KIND_ACTION = "action"
KIND_TODO = "todo"
KIND_DEADLINE = "deadline"
KIND_NOTICE = "notice"

KINDS = (KIND_FACT, KIND_ACTION, KIND_TODO, KIND_DEADLINE, KIND_NOTICE)

KIND_LABELS = {
    KIND_FACT: "劳动事实",
    KIND_ACTION: "维权处理",
    KIND_TODO: "待办事项",
    KIND_DEADLINE: "法律期限",
    KIND_NOTICE: "机构通知",
}

KIND_DESCRIPTIONS = {
    KIND_FACT: "已经发生的事实：入职、发薪、加班、解除劳动关系等",
    KIND_ACTION: "已经做过的处理动作：协商、投诉、提交仲裁等",
    KIND_TODO: "还没做、准备做的事",
    KIND_DEADLINE: "有法律依据或机构要求的期限",
    KIND_NOTICE: "仲裁委、监察、法院等机构发来的通知",
}

# 颜色为语义色，不随主题变化，保证在任何主题下含义一致。
KIND_COLORS = {
    KIND_FACT: "#2F6FEB",
    KIND_ACTION: "#6D5BD0",
    KIND_TODO: "#0E7C86",
    KIND_DEADLINE: "#C2410C",
    KIND_NOTICE: "#5B6472",
}

# 事件子类型（具体事项），顺序即界面顺序。
CATEGORIES = {
    KIND_FACT: [
        ("hire", "入职"),
        ("start_work", "实际开始工作"),
        ("wage_agreed", "工资约定"),
        ("wage_paid", "工资发放"),
        ("overtime", "加班"),
        ("injury", "工伤"),
        ("arrangement_change", "工作安排变化"),
        ("dispute", "发生劳动争议"),
        ("asked_to_leave", "被要求离职"),
        ("terminated", "劳动关系解除"),
        ("other_fact", "其他事实"),
    ],
    KIND_ACTION: [
        ("negotiation", "首次协商"),
        ("written_demand", "提交书面诉求"),
        ("reply_received", "对方回复"),
        ("complaint", "提交投诉"),
        ("arbitration_filed", "申请劳动仲裁"),
        ("materials_supplement", "补充仲裁材料"),
        ("accepted_notice", "收到受理通知"),
        ("hearing_notice", "收到开庭通知"),
        ("hearing", "开庭"),
        ("award_received", "收到裁决结果"),
        ("other_action", "其他处理"),
    ],
    KIND_TODO: [
        ("organize_payroll", "整理工资流水"),
        ("collect_attendance", "收集考勤证据"),
        ("contact_employer", "联系用人单位"),
        ("supplement_materials", "补充材料"),
        ("prepare_application", "准备仲裁申请书"),
        ("check_progress", "查询办理进度"),
        ("other_todo", "其他待办"),
    ],
    KIND_DEADLINE: [
        ("arbitration_limitation", "仲裁申请期限"),
        ("supplement_deadline", "补正材料期限"),
        ("hearing_date", "开庭日期"),
        ("material_submission", "材料提交日期"),
        ("other_deadline", "其他程序性期限"),
    ],
    KIND_NOTICE: [
        ("inspection_notice", "劳动保障监察部门通知"),
        ("commission_notice", "仲裁委员会通知"),
        ("court_notice", "法院通知"),
        ("other_notice", "其他机构通知"),
    ],
}

CATEGORY_LABELS = {code: label for items in CATEGORIES.values() for code, label in items}


def category_label(code: str | None, kind: str | None = None) -> str:
    if code and code in CATEGORY_LABELS:
        return CATEGORY_LABELS[code]
    if kind:
        return KIND_LABELS.get(kind, "事件")
    return "事件"


# ---------------------------------------------------------------- 事件状态
STATUS_PLANNED = "planned"
STATUS_IN_PROGRESS = "in_progress"
STATUS_DONE = "done"
STATUS_CANCELED = "canceled"

STATUSES = (STATUS_PLANNED, STATUS_IN_PROGRESS, STATUS_DONE, STATUS_CANCELED)
STATUS_LABELS = {
    STATUS_PLANNED: "计划中",
    STATUS_IN_PROGRESS: "处理中",
    STATUS_DONE: "已完成",
    STATUS_CANCELED: "已取消",
}
STATUS_COLORS = {
    STATUS_PLANNED: "#57606A",
    STATUS_IN_PROGRESS: "#9A6700",
    STATUS_DONE: "#1A7F37",
    STATUS_CANCELED: "#8B949E",
}

# ---------------------------------------------------------------- 期限状态
RISK_OK = "ok"
RISK_SOON = "soon"
RISK_OVERDUE = "overdue"
RISK_UNKNOWN = "unknown"
RISK_UNLIMITED = "unlimited"

RISK_LABELS = {
    RISK_OK: "期限内",
    RISK_SOON: "临近",
    RISK_OVERDUE: "已过期限",
    RISK_UNKNOWN: "信息不足",
    RISK_UNLIMITED: "暂不受期限限制",
}
RISK_COLORS = {
    RISK_OK: "#1A7F37",
    RISK_SOON: "#B45309",
    RISK_OVERDUE: "#B91C1C",
    RISK_UNKNOWN: "#6B7280",
    RISK_UNLIMITED: "#1A7F37",
}

# 期限来源分三类，界面上必须分开显示，不允许混为一谈。
SOURCE_STATUTORY = "statutory"   # 法定期限
SOURCE_AGENCY = "agency"         # 机构通知明确要求的期限
SOURCE_SELF = "self"             # 用户自己定的计划日期
SOURCE_LABELS = {
    SOURCE_STATUTORY: "法定期限",
    SOURCE_AGENCY: "机构要求",
    SOURCE_SELF: "自己计划",
}

# ---------------------------------------------------------------- 日期字段
# 一个事件可以有多个日期，含义各不相同，不能混用。
DATE_FIELDS = (
    ("occurred_on", "事实发生日期"),
    ("planned_on", "计划处理日期"),
    ("completed_on", "实际完成日期"),
    ("deadline_on", "期限日期"),
    ("notice_on", "机构通知日期"),
    ("remind_on", "提醒日期"),
)
DATE_LABELS = dict(DATE_FIELDS)

# 每类事件在日历上默认用哪个日期落格。
PRIMARY_DATE_ORDER = {
    KIND_FACT: ("occurred_on", "completed_on", "planned_on"),
    KIND_ACTION: ("occurred_on", "completed_on", "planned_on"),
    KIND_TODO: ("planned_on", "completed_on", "deadline_on"),
    KIND_DEADLINE: ("deadline_on", "planned_on", "occurred_on"),
    KIND_NOTICE: ("notice_on", "occurred_on", "deadline_on"),
}

# 每类事件在编辑面板里必填的日期字段（用于动态表单）。
REQUIRED_DATE_FIELD = {
    KIND_FACT: "occurred_on",
    KIND_ACTION: "occurred_on",
    KIND_TODO: "planned_on",
    KIND_DEADLINE: "deadline_on",
    KIND_NOTICE: "notice_on",
}

# ---------------------------------------------------------------- 劳动问题
RELATION_LABELS = {
    "employed": "仍在职",
    "left": "已离职",
    "unknown": "不确定",
}

STAGE_ORDER = (
    ("collect", "整理事实与证据"),
    ("negotiate", "与单位沟通"),
    ("complaint", "投诉或举报"),
    ("arbitration", "申请劳动仲裁"),
    ("litigation", "向法院起诉"),
    ("closed", "已结束"),
)
STAGE_LABELS = dict(STAGE_ORDER)

DISPUTE_TYPES = [
    ("wage_arrears", "工资未足额支付"),
    ("overtime_pay", "加班费"),
    ("double_wage", "未签合同的二倍工资"),
    ("illegal_dismissal", "违法解除赔偿"),
    ("severance", "解除经济补偿"),
    ("social_insurance", "社会保险"),
    ("work_injury", "工伤"),
    ("labor_relation", "确认劳动关系"),
    ("other", "其他"),
]
DISPUTE_LABELS = dict(DISPUTE_TYPES)

EVIDENCE_CATEGORIES = [
    ("contract", "合同与协议"),
    ("payroll", "工资与流水"),
    ("attendance", "考勤与排班"),
    ("chat", "聊天记录"),
    ("notice", "通知与文书"),
    ("identity", "身份与工牌"),
    ("audio", "录音录像"),
    ("other", "其他材料"),
]
EVIDENCE_LABELS = dict(EVIDENCE_CATEGORIES)

DOC_TYPES = [
    ("arbitration_application", "劳动人事争议仲裁申请书"),
    ("civil_complaint", "民事起诉状"),
    ("evidence_catalog", "证据目录"),
    ("facts_reasons", "事实与理由"),
    ("demand_letter", "书面诉求函"),
]
DOC_LABELS = dict(DOC_TYPES)

# 提醒与期限的展示窗口（仅影响界面提示，不改变任何法定期限）
SOON_DAYS = 30