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

"""工具箱计算：欠薪、经济补偿、赔偿金、加班费、二倍工资、一裁终局上限。

四项纪律：
1. 每个结果都必须给出计算过程，而不是只给一个数字。
2. 必须写明适用条件，条件不满足时不给数字。
3. 必须写明本工具不判断事实是否成立，也不承诺结果。
4. 参数缺失时返回"信息不足"，不猜默认值。
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP

from . import content
from .constants import SOURCE_SELF

MONTHLY_WORK_DAYS = Decimal("21.75")   # 月计薪天数
DAILY_HOURS = Decimal("8")

DISCLAIMER = (
    "本工具只做算术，不判断你的情况是否成立、也不承诺能拿到多少。"
    "填写的数据来自你自己，最终认定由仲裁机构或法院作出。"
)


@dataclass
class CalcResult:
    title: str
    ok: bool
    amount: Decimal | None = None
    steps: list[str] = field(default_factory=list)
    conditions: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    disclaimer: str = DISCLAIMER

    @property
    def amount_text(self) -> str:
        if self.amount is None:
            return "—"
        return f"{self.amount.quantize(Decimal('0.01'), ROUND_HALF_UP):,.2f} 元"


def _money(value) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), ROUND_HALF_UP)


def _fmt(value: Decimal) -> str:
    return f"{value.quantize(Decimal('0.01'), ROUND_HALF_UP):,.2f}"


def wage_arrears(monthly_wage, months, paid: float = 0.0) -> CalcResult:
    missing = []
    if not monthly_wage:
        missing.append("月工资")
    if not months:
        missing.append("欠薪月数")
    if missing:
        return CalcResult(
            title="欠薪金额",
            ok=False,
            missing=missing,
            steps=["缺少必要数据，未作计算。"],
            conditions=_common_conditions(),
        )
    wage = _money(monthly_wage)
    month_count = _money(months)
    should = wage * month_count
    paid_amount = _money(paid or 0)
    diff = should - paid_amount
    steps = [
        f"应发合计 = 月工资 {_fmt(wage)} × 月数 {month_count} = {_fmt(should)} 元",
    ]
    if paid_amount:
        steps.append(f"已发合计 = {_fmt(paid_amount)} 元")
        steps.append(f"差额 = {_fmt(should)} − {_fmt(paid_amount)} = {_fmt(diff)} 元")
    if diff <= 0:
        steps.append("按填写数据未发现差额；如仍有未计入的月份或项目，请补充后重算。")
    return CalcResult(
        title="欠薪金额",
        ok=True,
        amount=diff if diff > 0 else Decimal("0"),
        steps=steps,
        conditions=_common_conditions()
        + ["月工资按你填写的应发数额计算，未扣除个税与社保个人部分。"],
        notes=[
            "这只是应发与已发的差额，不含加班费、未休年假折算等项目。",
            "用人单位经劳动行政部门责令限期支付仍不支付的，可能另加付赔偿金，"
            "但该加付由行政部门决定，本工具不计算，也不作为可主张金额。",
        ],
    )


def severance_base(monthly_wage, years: float) -> tuple[Decimal, Decimal, list[str]]:
    """按工作年限折算补偿月数：每满一年一个月；六个月以上不满一年按一年；不满六个月半个月。"""
    wage = _money(monthly_wage)
    years_dec = Decimal(str(years))
    full_years = int(years_dec)
    remainder = years_dec - full_years
    months = Decimal(full_years)
    steps = []
    if remainder >= Decimal("0.5"):
        months += Decimal("1")
        steps.append(f"工作年限 {years_dec} 年：{full_years} 整年 + 6 个月以上不满 1 年，按 1 年计")
    elif remainder > 0:
        months += Decimal("0.5")
        steps.append(f"工作年限 {years_dec} 年：{full_years} 整年 + 不满 6 个月，按半个月计")
    else:
        steps.append(f"工作年限 {years_dec} 年：按 {full_years} 年计")
    return wage, months, steps


def severance(monthly_wage, years: float, *, triple_cap: float = 0.0, local_avg_wage: float = 0.0) -> CalcResult:
    missing = []
    if not monthly_wage:
        missing.append("离职前十二个月平均工资")
    if not years:
        missing.append("在本单位的工作年限")
    if missing:
        return CalcResult(
            title="解除劳动合同经济补偿",
            ok=False,
            missing=missing,
            steps=["缺少必要数据，未作计算。"],
            conditions=_severance_conditions(),
        )
    wage, months, steps = severance_base(monthly_wage, years)
    used_wage = wage
    notes: list[str] = []
    if triple_cap and local_avg_wage:
        cap = _money(local_avg_wage) * Decimal("3")
        if wage > cap:
            used_wage = cap
            months = min(months, Decimal("12"))
            steps.append(
                f"月工资 {_fmt(wage)} 高于当地上年度职工月平均工资三倍（{_fmt(local_avg_wage)} × 3 = "
                f"{_fmt(cap)}），按三倍数额计算，且年限最高 12 年。"
            )
            notes.append("三倍封顶与 12 年上限只适用于高收入情形，需要当地公布的社平工资数据。")
    amount = used_wage * months
    steps.append(f"补偿月数 = {months} 个月")
    steps.append(f"经济补偿 = {_fmt(used_wage)} × {months} = {_fmt(amount)} 元")
    return CalcResult(
        title="解除劳动合同经济补偿",
        ok=True,
        amount=amount,
        steps=steps,
        conditions=_severance_conditions(),
        notes=notes
        + [
            "补偿以“本单位工作年限”和“离职前十二个月平均工资”为基数，两者都要你自己核对。",
            "是否属于应当支付经济补偿的情形，由解除原因决定，本工具不判断。",
        ],
    )


def illegal_dismissal(monthly_wage, years: float, *, triple_cap: float = 0.0, local_avg_wage: float = 0.0) -> CalcResult:
    base = severance(monthly_wage, years, triple_cap=triple_cap, local_avg_wage=local_avg_wage)
    if not base.ok or base.amount is None:
        return CalcResult(
            title="违法解除赔偿金",
            ok=False,
            missing=base.missing,
            steps=base.steps,
            conditions=[
                "以单位违法解除为前提，是否违法需由仲裁机构或法院认定，本工具不判断。",
                "赔偿金 = 经济补偿标准 × 2。",
                "赔偿金与经济补偿通常只能主张其一。",
            ],
        )
    amount = base.amount * 2
    steps = base.steps + [f"赔偿金 = 经济补偿 {_fmt(base.amount)} × 2 = {_fmt(amount)} 元"]
    return CalcResult(
        title="违法解除赔偿金",
        ok=True,
        amount=amount,
        steps=steps,
        conditions=[
            "以单位违法解除为前提，是否违法需由仲裁机构或法院认定，本工具不判断。",
            "赔偿金 = 经济补偿标准 × 2（《劳动合同法》第八十七条）。",
            "赔偿金与经济补偿通常只能主张其一。",
        ],
        notes=["若单位解除程序或理由存在瑕疵，先保留解除通知、聊天记录与考勤记录。"],
    )


def overtime(
    monthly_wage,
    *,
    weekday_hours: float = 0,
    restday_hours: float = 0,
    holiday_hours: float = 0,
    restday_compensated: bool = False,
) -> CalcResult:
    if not monthly_wage:
        return CalcResult(
            title="加班费",
            ok=False,
            missing=["月工资（加班费基数）"],
            steps=["缺少必要数据，未作计算。"],
            conditions=_overtime_conditions(),
        )
    if not (weekday_hours or restday_hours or holiday_hours):
        return CalcResult(
            title="加班费",
            ok=False,
            missing=["加班小时数"],
            steps=["未填写任何加班小时数，未作计算。"],
            conditions=_overtime_conditions(),
        )
    wage = _money(monthly_wage)
    hourly = wage / MONTHLY_WORK_DAYS / DAILY_HOURS
    steps = [
        f"小时工资 = 月工资 {_fmt(wage)} ÷ {MONTHLY_WORK_DAYS} 天 ÷ {DAILY_HOURS} 小时 = {hourly:.4f} 元",
    ]
    total = Decimal("0")
    if weekday_hours:
        part = hourly * Decimal(str(weekday_hours)) * Decimal("1.5")
        total += part
        steps.append(f"工作日延时 {weekday_hours} 小时 × 150% = {_fmt(part)} 元")
    if restday_hours:
        if restday_compensated:
            steps.append(f"休息日 {restday_hours} 小时已安排补休，按 200% 计算的部分记为 0 元")
        else:
            part = hourly * Decimal(str(restday_hours)) * Decimal("2")
            total += part
            steps.append(f"休息日 {restday_hours} 小时 × 200% = {_fmt(part)} 元")
    if holiday_hours:
        part = hourly * Decimal(str(holiday_hours)) * Decimal("3")
        total += part
        steps.append(f"法定节假日 {holiday_hours} 小时 × 300% = {_fmt(part)} 元")
    steps.append(f"合计 = {_fmt(total)} 元")
    return CalcResult(
        title="加班费",
        ok=True,
        amount=total,
        steps=steps,
        conditions=_overtime_conditions(),
        notes=[
            "加班费基数通常按劳动合同约定工资确定，约定不明时按实际工资，具体口径各地不同。",
            "休息日加班可以安排补休替代加班费；法定节假日加班不能用补休替代。",
        ],
    )


def double_wage(monthly_wage, months: float) -> CalcResult:
    if not monthly_wage or not months:
        return CalcResult(
            title="未签合同二倍工资差额",
            ok=False,
            missing=[x for x in ("月工资", "可主张月数") if not (monthly_wage if x == "月工资" else months)],
            steps=["缺少必要数据，未作计算。"],
            conditions=[
                "差额 = 月工资 × 可主张月数（最多 11 个月）。",
                "自用工之日起满一个月的次日开始计算，至满一年的前一日为止。",
                "时效算法存在地区差异，务必请仲裁立案窗口或法律援助核对。",
            ],
        )
    wage = _money(monthly_wage)
    month_count = min(Decimal(str(months)), Decimal("11"))
    amount = wage * month_count
    return CalcResult(
        title="未签合同二倍工资差额",
        ok=True,
        amount=amount,
        steps=[
            f"可主张月数 = min({months}, 11) = {month_count} 个月",
            f"差额 = 月工资 {_fmt(wage)} × {month_count} = {_fmt(amount)} 元",
        ],
        conditions=[
            "二倍工资的“另一倍”是差额，不是把工资再发一遍。",
            "最多按 11 个月计算（自用工满一个月次日起至满一年前一日）。",
            "起算与时效算法各地存在分歧，本工具按最早可能值给出，仅供准备材料参考。",
        ],
        notes=["本条不影响被拖欠工资的主张，两者可以同时存在。"],
    )


def single_award_threshold(city: str = "") -> dict:
    """一裁终局金额上限 = 当地月最低工资标准 × 12。数据来自随程序附带的内容文件。"""
    region = content.region()
    wages = content.minimum_wages()
    if not wages:
        return {
            "ok": False,
            "text": "未取得当地最低工资标准数据，无法计算一裁终局上限。",
            "source": region.get("minimum_wage", {}).get("source_document", ""),
        }
    chosen = None
    if city and city in wages:
        chosen = (city, wages[city])
    else:
        first = next(iter(wages.items()))
        chosen = first
    name, value = chosen
    threshold = Decimal(str(value)) * Decimal("12")
    mw = region.get("minimum_wage", {})
    return {
        "ok": True,
        "city": name,
        "monthly": value,
        "threshold": threshold,
        "text": (
            f"{name}月最低工资标准 {value} 元 × 12 = {_fmt(threshold)} 元。"
            "追索劳动报酬、工伤医疗费、经济补偿或赔偿金，不超过该金额的，可能适用一裁终局。"
        ),
        "effective_from": mw.get("effective_from", ""),
        "source": f"{mw.get('source_document', '')} {mw.get('source_document_no', '')}".strip(),
        "note": "最低工资标准每年可能调整，本数据随程序更新；临界金额与是否终局由仲裁委员会认定。",
    }


def _common_conditions() -> list[str]:
    return [
        "月工资按你填写的应发数额计算。",
        "本结果不含加班费、经济补偿、二倍工资等其他项目。",
        "是否存在劳动关系、工资标准如何认定，由仲裁机构根据证据判断。",
    ]


def _severance_conditions() -> list[str]:
    return [
        "经济补偿 = 在本单位工作年限 × 离职前十二个月平均工资（《劳动合同法》第四十七条）。",
        "每满一年支付一个月；六个月以上不满一年按一年计；不满六个月支付半个月。",
        "月工资高于当地上年度职工月平均工资三倍的，按三倍计算，年限最高十二年。",
        "是否属于应当支付经济补偿的情形，取决于解除原因，本工具不判断。",
    ]


def _overtime_conditions() -> list[str]:
    return [
        "小时工资 = 月工资 ÷ 21.75 天 ÷ 8 小时。",
        "工作日延时 150%；休息日不能补休 200%；法定节假日 300%（《劳动法》第四十四条）。",
        "加班时长需由考勤记录等证据支持，本工具不判断加班事实是否成立。",
    ]