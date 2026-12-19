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

"""法律期限计算。

本模块是从原产品 core.js 规则层逐条移植并补充"计算依据"元数据后的实现。
三条不可逾越的规矩：

1. 不做推测。缺少必要事实时返回 cannot_determine，界面显示
   「信息不足，暂不能准确计算」，绝不填一个看起来完整的日期。
2. 每一个计算结果都带 依据条文 / 来源链接 / 起算日 / 计算方式 / 特殊情况 /
   是否需要用户确认，写入事件的 deadline_meta，供日后复核。
3. 法定期限、机构要求的期限、用户自己定的计划日期是三类东西，本模块只负责
   第一类；后两类由事件本身的 deadline_source 标记，不允许混进自动计算。

所有不确定一律向"更早行动"偏移：不顺延节假日、缺日期不猜、
中止事由不自行推迟届满日。
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field, asdict

from . import dates as D
from .constants import (
    RISK_OK,
    RISK_SOON,
    RISK_OVERDUE,
    RISK_UNKNOWN,
    RISK_UNLIMITED,
    SOURCE_STATUTORY,
)

# ------------------------------------------------------------------ 依据来源
LAW_ARBITRATION = "《劳动争议调解仲裁法》"
LAW_INSPECTION = "《劳动保障监察条例》"
LAW_CONTRACT = "《劳动合同法》"
LAW_CONTRACT_RULE = "《劳动合同法实施条例》"

URL_ARBITRATION = "https://www.mohrss.gov.cn/xxgk2020/fdzdgknr/zcfg/fl/202011/t20201102_394628.html"
URL_INSPECTION = "https://www.gov.cn/zhengce/zhengceku/2008-03/28/content_7383.htm"
URL_CONTRACT = "https://www.mohrss.gov.cn/xxgk2020/fdzdgknr/zcfg/fl/202011/t20201102_394622.html"

DAYS_ACCEPTANCE = 5      # 第29条：收到申请之日起五日内决定是否受理
DAYS_HEARING_NOTICE = 5  # 第35条：开庭五日前书面通知
DAYS_TRIAL = 45          # 第43条：受理后四十五日内结束
DAYS_TRIAL_EXT = 60      # 第43条：延长不超过十五日
DAYS_COURT = 15          # 第48、50条：收到裁决书之日起十五日内起诉
ADVISORY_BUFFER = 30     # 产品侧建议缓冲，不是法定期限
FINAL_AWARD_MONTHS = 12  # 第47条：一裁终局金额上限为当地月最低工资标准十二个月


@dataclass
class DeadlineResult:
    """一次期限计算的全部可复核信息。"""

    rule: str
    title: str
    status: str
    conclusion: str
    start_date: dt.date | None = None
    expiry: dt.date | None = None
    advisory: dt.date | None = None
    remaining: int | None = None
    basis_law: str = ""
    basis_article: str = ""
    source_url: str = ""
    method: str = ""
    special: list[str] = field(default_factory=list)
    needs_confirmation: bool = False
    confirm_note: str = ""
    source_kind: str = SOURCE_STATUTORY
    missing: list[str] = field(default_factory=list)

    @property
    def can_calc(self) -> bool:
        return self.status not in (RISK_UNKNOWN, RISK_UNLIMITED)

    def to_meta(self) -> dict:
        data = asdict(self)
        data["start_date"] = D.iso(self.start_date)
        data["expiry"] = D.iso(self.expiry)
        data["advisory"] = D.iso(self.advisory)
        return data

    def method_summary(self) -> str:
        if not self.method:
            return "—"
        return self.method


def _risk(remaining: int | None, soon_days: int = 60) -> str:
    if remaining is None:
        return RISK_UNKNOWN
    if remaining < 0:
        return RISK_OVERDUE
    if remaining <= soon_days:
        return RISK_SOON
    return RISK_OK


def _unknown(rule: str, title: str, missing: list[str], basis_law: str, basis_article: str,
             source_url: str, note: str = "") -> DeadlineResult:
    return DeadlineResult(
        rule=rule,
        title=title,
        status=RISK_UNKNOWN,
        conclusion="信息不足，暂不能准确计算。" + (f"缺少：{'、'.join(missing)}。" if missing else ""),
        basis_law=basis_law,
        basis_article=basis_article,
        source_url=source_url,
        method="缺少起算所需的事实，不作推算。",
        special=[note] if note else [],
        needs_confirmation=True,
        confirm_note="补齐日期后可重新计算；具体起算点仍以有权机关认定为准。",
        missing=missing,
    )


def _method_text(start: dt.date, expiry: dt.date, unit: str, count: int) -> str:
    return (
        f"自 {D.iso(start)} 起算，{unit} {count}，届满日 {D.iso(expiry)}；"
        "期间连续计算，不因节假日顺延。"
    )


def _conclusion(result: DeadlineResult, label: str) -> str:
    if result.status == RISK_UNKNOWN:
        return result.conclusion
    if result.status == RISK_UNLIMITED:
        return result.conclusion
    if result.status == RISK_OVERDUE:
        return (
            f"按已填日期计算，{label}已于 {D.iso(result.expiry)} 届满，"
            f"距今 {abs(result.remaining or 0)} 天。是否仍可主张由有权机关认定，"
            "不建议自行放弃，请先向仲裁委立案窗口或法律援助咨询。"
        )
    text = (
        f"按已填日期计算，{label}届满日为 {D.iso(result.expiry)}，"
        f"距今还有 {result.remaining} 天。"
    )
    if result.status == RISK_SOON:
        text += f"已进入最后 {result.remaining} 天，建议尽快提交或咨询。"
    return text


# ------------------------------------------------------------------ 计算规则
def arbitration_limitation(
    *,
    wage_claim: bool,
    ongoing: bool,
    infringement: dt.date | None,
    termination: dt.date | None,
    interruption: dt.date | None = None,
    suspension: bool = False,
    today: dt.date | None = None,
) -> DeadlineResult:
    """仲裁申请时效：一年。

    工资类（劳动报酬）在劳动关系存续期间不受一年限制；劳动关系终止的，
    自终止之日起一年内提出。其余争议自知道或应当知道权利被侵害之日起一年。
    """
    today = today or dt.date.today()
    title = "仲裁申请期限"
    basis_article = "第二十七条"

    if wage_claim and ongoing:
        return DeadlineResult(
            rule="arbitration_limitation",
            title=title,
            status=RISK_UNLIMITED,
            conclusion=(
                "劳动关系仍在存续，且属于拖欠劳动报酬的争议：申请仲裁不受一年仲裁时效"
                "期间的限制。但劳动关系一旦终止，应当自终止之日起一年内提出，"
                "建议在离职前把日期与证据固定下来。"
            ),
            basis_law=LAW_ARBITRATION,
            basis_article="第二十七条第二款、第四款",
            source_url=URL_ARBITRATION,
            method="劳动关系存续 + 拖欠劳动报酬 → 不受一年时效限制，故不计算届满日。",
            special=["离职之日起一年内必须提出，逾期风险由本人承担。"],
            needs_confirmation=True,
            confirm_note="是否属于“劳动报酬”争议，需按主张内容判断。",
        )

    missing = []
    if wage_claim:
        if not termination and not infringement:
            missing = ["劳动关系终止之日", "权利被侵害之日"]
            return _unknown("arbitration_limitation", title, missing, LAW_ARBITRATION,
                            basis_article, URL_ARBITRATION)
        start = termination or infringement
        special = []
        if not termination:
            special.append("未填劳动关系终止日，暂按较早的权利被侵害日估算，实际起算点可能更晚。")
        article = "第二十七条第一款、第四款"
    else:
        if not infringement:
            return _unknown("arbitration_limitation", title, ["权利被侵害之日"], LAW_ARBITRATION,
                            basis_article, URL_ARBITRATION)
        start = infringement
        special = []
        article = "第二十七条第一款"

    expiry = D.add_years(start, 1)
    used_start = start
    if interruption:
        if interruption > expiry:
            result = DeadlineResult(
                rule="arbitration_limitation",
                title=title,
                status=RISK_OVERDUE,
                conclusion="",
                start_date=start,
                expiry=expiry,
                remaining=D.diff_days(today, expiry),
                basis_law=LAW_ARBITRATION,
                basis_article=article,
                source_url=URL_ARBITRATION,
                method=_method_text(start, expiry, "期间一年", 1),
                special=special + ["填写的时效中断日期晚于届满日，中断不成立。"],
                needs_confirmation=True,
                confirm_note="中断事由是否成立由仲裁机构认定。",
            )
            result.conclusion = _conclusion(result, title)
            return result
        used_start = interruption
        expiry = D.add_years(interruption, 1)
        article += "，并适用第二款时效中断（自中断之日起重新计算）"
        special.append(f"已按中断事由 {D.iso(interruption)} 重新起算。")

    remaining = D.diff_days(today, expiry)
    result = DeadlineResult(
        rule="arbitration_limitation",
        title=title,
        status=_risk(remaining, 60),
        conclusion="",
        start_date=used_start,
        expiry=expiry,
        advisory=D.add_days(expiry, -ADVISORY_BUFFER),
        remaining=remaining,
        basis_law=LAW_ARBITRATION,
        basis_article=article,
        source_url=URL_ARBITRATION,
        method=_method_text(used_start, expiry, "期间一年", 1),
        special=special,
        needs_confirmation=True,
        confirm_note="时效起算点、是否存在中止或中断，最终由仲裁机构认定；本结果仅供准备材料参考。",
    )
    if suspension and remaining <= 182:
        result.special.append("已勾选存在时效中止事由：中止期间不计入，届满日可能推后，需经认定。")
    result.conclusion = _conclusion(result, title)
    return result


def inspection_window(
    *,
    conduct_start: dt.date | None,
    conduct_end: dt.date | None = None,
    today: dt.date | None = None,
) -> DeadlineResult:
    """劳动监察查处期限：违法行为发生之日起两年，有连续或继续状态的，自行为终了之日起算。"""
    today = today or dt.date.today()
    title = "劳动保障监察查处期限"
    start = conduct_end or conduct_start
    if not start:
        return _unknown("inspection_window", title, ["违法行为发生之日"], LAW_INSPECTION, "第二十条",
                        URL_INSPECTION, "有连续或继续状态的，自行为终了之日起算。")
    expiry = D.add_years(start, 2)
    remaining = D.diff_days(today, expiry)
    special = []
    if conduct_end and conduct_start and conduct_end > conduct_start:
        special.append("已按行为终了之日起算（连续或继续状态）。")
    if not conduct_end:
        special.append("未填行为终了之日，按违法行为发生之日起算，实际可能更晚。")
    result = DeadlineResult(
        rule="inspection_window",
        title=title,
        status=_risk(remaining, 60),
        conclusion="",
        start_date=start,
        expiry=expiry,
        advisory=D.add_days(expiry, -ADVISORY_BUFFER),
        remaining=remaining,
        basis_law=LAW_INSPECTION,
        basis_article="第二十条",
        source_url=URL_INSPECTION,
        method=_method_text(start, expiry, "期间两年", 2),
        special=special + ["这是行政机关还能查处的期限，与仲裁时效是两条独立的路。"],
        needs_confirmation=True,
        confirm_note="是否存在连续或继续状态，由劳动保障行政部门认定。",
    )
    result.conclusion = _conclusion(result, title)
    return result


def filing_acceptance(*, filed: dt.date | None, today: dt.date | None = None) -> DeadlineResult:
    """仲裁申请受理审查期限：收到申请之日起五日内决定是否受理。"""
    today = today or dt.date.today()
    title = "仲裁申请受理审查期限"
    if not filed:
        return _unknown("filing_acceptance", title, ["仲裁申请书递交之日"], LAW_ARBITRATION, "第二十九条",
                        URL_ARBITRATION)
    expiry = D.add_days(filed, DAYS_ACCEPTANCE)
    remaining = D.diff_days(today, expiry)
    result = DeadlineResult(
        rule="filing_acceptance",
        title=title,
        status=_risk(remaining, 5),
        conclusion="",
        start_date=filed,
        expiry=expiry,
        advisory=expiry,
        remaining=remaining,
        basis_law=LAW_ARBITRATION,
        basis_article="第二十九条",
        source_url=URL_ARBITRATION,
        method=_method_text(filed, expiry, "自然日", DAYS_ACCEPTANCE),
        special=["不受理的，可以就该争议事项向人民法院起诉；逾期未决定的，同样可以起诉。"],
        needs_confirmation=True,
        confirm_note="实际收件日期以仲裁机构出具的收件凭证为准。",
    )
    result.conclusion = _conclusion(result, title)
    return result


def trial_deadline(*, accepted: dt.date | None, today: dt.date | None = None) -> DeadlineResult:
    """仲裁审理期限：受理之日起四十五日内结束，经批准可延长十五日。"""
    today = today or dt.date.today()
    title = "仲裁审理期限"
    if not accepted:
        return _unknown("trial_deadline", title, ["仲裁受理之日"], LAW_ARBITRATION, "第四十三条",
                        URL_ARBITRATION)
    standard = D.add_days(accepted, DAYS_TRIAL)
    extended = D.add_days(accepted, DAYS_TRIAL_EXT)
    remaining = D.diff_days(today, standard)
    result = DeadlineResult(
        rule="trial_deadline",
        title=title,
        status=_risk(remaining, 15),
        conclusion="",
        start_date=accepted,
        expiry=standard,
        advisory=standard,
        remaining=remaining,
        basis_law=LAW_ARBITRATION,
        basis_article="第四十三条",
        source_url=URL_ARBITRATION,
        method=_method_text(accepted, standard, "自然日", DAYS_TRIAL)
        + f" 案情复杂经批准可延长至 {D.iso(extended)}。",
        special=["逾期未作出裁决的，可以就该争议事项向人民法院起诉。"],
        needs_confirmation=True,
        confirm_note="是否延长审限由仲裁委员会决定。",
    )
    result.conclusion = _conclusion(result, title)
    return result


def court_filing(*, award: dt.date | None, today: dt.date | None = None) -> DeadlineResult:
    """对裁决不服的起诉期限：收到裁决书之日起十五日内。"""
    today = today or dt.date.today()
    title = "不服裁决起诉期限"
    if not award:
        return _unknown("court_filing", title, ["收到裁决书之日"], LAW_ARBITRATION, "第四十八条、第五十条",
                        URL_ARBITRATION)
    expiry = D.add_days(award, DAYS_COURT)
    remaining = D.diff_days(today, expiry)
    result = DeadlineResult(
        rule="court_filing",
        title=title,
        status=_risk(remaining, 15),
        conclusion="",
        start_date=award,
        expiry=expiry,
        advisory=expiry,
        remaining=remaining,
        basis_law=LAW_ARBITRATION,
        basis_article="第四十八条、第五十条",
        source_url=URL_ARBITRATION,
        method=_method_text(award, expiry, "自然日", DAYS_COURT),
        special=["一裁终局的裁决对劳动者不构成限制，劳动者仍可在十五日内起诉。"],
        needs_confirmation=True,
        confirm_note="起算日以裁决书送达签收日期为准。",
    )
    result.conclusion = _conclusion(result, title)
    return result


def double_wage_window(*, start: dt.date | None, today: dt.date | None = None) -> DeadlineResult:
    """未订立书面劳动合同二倍工资差额的计算窗口。

    起算日算法存在分歧，按最早可能值给（对用户更安全）：
    自用工之日起满一个月的次日开始，至满一年的前一日为止。
    """
    today = today or dt.date.today()
    title = "未签合同二倍工资差额窗口"
    if not start:
        return _unknown("double_wage_window", title, ["实际用工之日"], LAW_CONTRACT, "第八十二条",
                        URL_CONTRACT, "计算窗口的起算算法存在分歧，须由专业人员确认。")
    window_start = D.add_days(D.add_months(start, 1), 1)
    window_end = D.add_days(D.add_months(start, 12), -1)
    expiry = D.add_years(window_start, 1)
    remaining = D.diff_days(today, expiry)
    result = DeadlineResult(
        rule="double_wage_window",
        title=title,
        status=_risk(remaining, 60),
        conclusion="",
        start_date=window_start,
        expiry=expiry,
        advisory=D.add_days(expiry, -ADVISORY_BUFFER),
        remaining=remaining,
        basis_law=f"{LAW_CONTRACT}、{LAW_CONTRACT_RULE}",
        basis_article="第八十二条；实施条例第六条、第七条",
        source_url=URL_CONTRACT,
        method=(
            f"自用工之日 {D.iso(start)} 起满一个月，次日 {D.iso(window_start)} 开始计算差额，"
            f"至满一年前一日 {D.iso(window_end)} 为止；仲裁时效自 {D.iso(window_start)} 起算一年，"
            f"届满 {D.iso(expiry)}。"
        ),
        special=[
            "起算日与逐月时效的算法各地存在分歧，本结果按最早可能值给出。",
            "本模块不计算可主张金额，金额需结合工资基数与实际月份确认。",
        ],
        needs_confirmation=True,
        confirm_note="二倍工资差额的时效算法存在地区差异，务必请仲裁立案窗口或法律援助核对。",
    )
    result.conclusion = _conclusion(result, title)
    return result


# ------------------------------------------------------------------ 规则目录
# 界面按这份目录渲染"算一个期限"的表单，字段名与函数参数一一对应。
RULE_CATALOG = [
    {
        "id": "arbitration_limitation",
        "title": "仲裁申请期限",
        "summary": "一年；工资类争议在劳动关系存续期间不受一年限制。",
        "fields": ["wage_claim", "ongoing", "infringement", "termination", "interruption"],
        "basis": f"{LAW_ARBITRATION}第二十七条",
        "url": URL_ARBITRATION,
    },
    {
        "id": "inspection_window",
        "title": "劳动保障监察查处期限",
        "summary": "违法行为发生之日起两年；连续状态的自行为了结之日起算。",
        "fields": ["conduct_start", "conduct_end"],
        "basis": f"{LAW_INSPECTION}第二十条",
        "url": URL_INSPECTION,
    },
    {
        "id": "filing_acceptance",
        "title": "仲裁申请受理审查期限",
        "summary": "仲裁委收到申请之日起五日内决定是否受理。",
        "fields": ["filed"],
        "basis": f"{LAW_ARBITRATION}第二十九条",
        "url": URL_ARBITRATION,
    },
    {
        "id": "trial_deadline",
        "title": "仲裁审理期限",
        "summary": "受理之日起四十五日内结束，经批准可延长十五日。",
        "fields": ["accepted"],
        "basis": f"{LAW_ARBITRATION}第四十三条",
        "url": URL_ARBITRATION,
    },
    {
        "id": "court_filing",
        "title": "不服裁决起诉期限",
        "summary": "收到裁决书之日起十五日内向人民法院起诉。",
        "fields": ["award"],
        "basis": f"{LAW_ARBITRATION}第四十八条、第五十条",
        "url": URL_ARBITRATION,
    },
    {
        "id": "double_wage_window",
        "title": "未签合同二倍工资差额窗口",
        "summary": "自用工满一个月的次日起至满一年的前一日止；时效按最早可能值给出。",
        "fields": ["start"],
        "basis": f"{LAW_CONTRACT}第八十二条、{LAW_CONTRACT_RULE}第六条、第七条",
        "url": URL_CONTRACT,
    },
]


def compute(rule: str, **kwargs) -> DeadlineResult:
    """按规则 id 计算，供界面与测试统一调用。"""
    if rule == "arbitration_limitation":
        return arbitration_limitation(
            wage_claim=bool(kwargs.get("wage_claim")),
            ongoing=bool(kwargs.get("ongoing")),
            infringement=kwargs.get("infringement"),
            termination=kwargs.get("termination"),
            interruption=kwargs.get("interruption"),
            suspension=bool(kwargs.get("suspension")),
            today=kwargs.get("today"),
        )
    if rule == "inspection_window":
        return inspection_window(
            conduct_start=kwargs.get("conduct_start"),
            conduct_end=kwargs.get("conduct_end"),
            today=kwargs.get("today"),
        )
    if rule == "filing_acceptance":
        return filing_acceptance(filed=kwargs.get("filed"), today=kwargs.get("today"))
    if rule == "trial_deadline":
        return trial_deadline(accepted=kwargs.get("accepted"), today=kwargs.get("today"))
    if rule == "court_filing":
        return court_filing(award=kwargs.get("award"), today=kwargs.get("today"))
    if rule == "double_wage_window":
        return double_wage_window(start=kwargs.get("start"), today=kwargs.get("today"))
    raise ValueError(f"未知的期限规则：{rule}")


def deadline_for_issue(issue, *, today: dt.date | None = None, wage_claim: bool = True) -> DeadlineResult:
    """用劳动问题里已填的日期直接推一次仲裁时效。

    只使用劳动问题上明确的日期；缺日期时返回"信息不足"，不猜。
    """
    today = today or dt.date.today()
    relation = getattr(issue, "relation_status", "unknown")
    ongoing = relation == "employed"
    termination = getattr(issue, "end_date", None)
    infringement = getattr(issue, "end_date", None) or getattr(issue, "start_date", None)
    result = arbitration_limitation(
        wage_claim=wage_claim,
        ongoing=ongoing,
        infringement=infringement,
        termination=termination,
        today=today,
    )
    if not termination and not ongoing and relation == "unknown":
        result.special.append("劳动关系状态未确认：已按“可能已终止”处理，取得的期限更短。")
    return result


def rule_title(rule: str) -> str:
    for item in RULE_CATALOG:
        if item["id"] == rule:
            return item["title"]
    return "期限"