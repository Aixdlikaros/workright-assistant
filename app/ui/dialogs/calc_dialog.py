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

"""工具箱：工资、补偿、赔偿金、加班费、二倍工资、一裁终局上限。

每个结果都给出：计算过程、适用条件、必要说明，以及"本工具不判断什么"。
"""

from __future__ import annotations

from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ...core import calc
from ...core import content
from .. import theme
from ..widgets import Segmented, button, label
from .base import BaseDialog, form_row

TOOLS = [
    ("arrears", "欠薪金额"),
    ("severance", "经济补偿"),
    ("penalty", "赔偿金"),
    ("overtime", "加班费"),
    ("double", "二倍工资差额"),
    ("threshold", "一裁终局上限"),
]


def _spin(value: float = 0.0, *, maximum: float = 9999999.0, suffix: str = " 元", decimals: int = 2) -> QDoubleSpinBox:
    box = QDoubleSpinBox()
    box.setDecimals(decimals)
    box.setMaximum(maximum)
    box.setSingleStep(100.0)
    box.setSuffix(suffix)
    box.setValue(value)
    box.setFixedHeight(30)
    box.setGroupSeparatorShown(True)
    return box


class CalcDialog(BaseDialog):
    def __init__(self, parent: QWidget, *, monthly_wage: str = "", tool: str = "arrears",
                 years: str = ""):
        super().__init__("计算工具", "只做算术，不判断事实是否成立", parent, width=580)
        self._inputs: dict[str, QWidget] = {}
        self._result_host: QWidget | None = None

        body = self.body_layout
        self._seg = Segmented(TOOLS, current=tool)
        self._seg.setFixedHeight(32)
        body.addWidget(self._seg)

        self._form_host = QWidget()
        self._form_layout = QVBoxLayout(self._form_host)
        self._form_layout.setContentsMargins(0, 4, 0, 0)
        self._form_layout.setSpacing(8)
        body.addWidget(self._form_host)

        self._prefill_wage = monthly_wage
        self._prefill_years = years
        self._rebuild()

        self._seg.changed.connect(lambda _key: self._rebuild())
        calc_btn = button("计算", "primary", icon_name="spark")
        calc_btn.clicked.connect(self._compute)
        self.add_footer(calc_btn)
        close = button("关闭")
        close.clicked.connect(self.accept)
        self.add_footer(close)
        self.resize(580, 620)

    # ------------------------------------------------------------ 动态表单
    def _clear_form(self) -> None:
        while self._form_layout.count():
            item = self._form_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
            elif item.layout():
                while item.layout().count():
                    sub = item.layout().takeAt(0)
                    if sub.widget():
                        sub.widget().deleteLater()
        self._inputs = {}
        if self._result_host is not None:
            self._result_host.deleteLater()
            self._result_host = None

    def _spin_field(self, key: str, caption: str, value: float = 0.0, *, suffix: str = " 元",
                    hint: str = "", decimals: int = 2) -> QDoubleSpinBox:
        box = _spin(value, suffix=suffix, decimals=decimals)
        self._inputs[key] = box
        widget = form_row(caption, box, hint=hint, label_width=112)
        self._form_layout.addWidget(widget)
        return box

    def _check_field(self, key: str, text: str, checked: bool = False, hint: str = "") -> QCheckBox:
        box = QCheckBox(text)
        box.setChecked(checked)
        box.setStyleSheet(f"font-size: {theme.TYPE['small']}px;")
        self._inputs[key] = box
        self._form_layout.addWidget(form_row("", box, hint=hint, label_width=112))
        return box

    def _rebuild(self) -> None:
        self._clear_form()
        tool = self._seg.current()
        wage = float(self._prefill_wage or 0) if str(self._prefill_wage or "").replace(".", "", 1).isdigit() else 0.0
        years = float(self._prefill_years or 0) if str(self._prefill_years or "").replace(".", "", 1).isdigit() else 0.0
        if tool == "arrears":
            self._spin_field("wage", "月工资（应发）", wage, hint="劳动合同约定的月工资或实际应发数额")
            self._spin_field("months", "欠薪月数", 1.0, suffix=" 个月", decimals=1)
            self._spin_field("paid", "其中已发（可选）", 0.0)
        elif tool in ("severance", "penalty"):
            self._spin_field("wage", "离职前 12 个月平均工资", wage)
            self._spin_field("years", "在本单位工作年限", years, suffix=" 年", decimals=2,
                             hint="例如 1 年 7 个月，填 1.58")
            self._spin_field("avg", "当地上年度职工月平均工资（可选）", 0.0,
                             hint="只在月工资明显高于社平工资三倍时才需要填")
            self._check_field("triple", "按三倍封顶计算", False,
                              hint="月工资高于当地社平工资三倍时，按三倍计算且年限最高 12 年")
        elif tool == "overtime":
            self._spin_field("wage", "加班费基数（月工资）", wage)
            self._spin_field("weekday", "工作日延时（小时）", 0.0, suffix=" 小时", decimals=1)
            self._spin_field("restday", "休息日加班（小时）", 0.0, suffix=" 小时", decimals=1)
            self._spin_field("holiday", "法定节假日加班（小时）", 0.0, suffix=" 小时", decimals=1)
            self._check_field("compensated", "休息日已安排补休", False)
        elif tool == "double":
            self._spin_field("wage", "月工资", wage)
            self._spin_field("months", "可主张月数（最多 11）", 1.0, suffix=" 个月", decimals=1)
        else:
            wages = content.minimum_wages()
            combo = QComboBox()
            combo.setFixedHeight(30)
            for city, value in wages.items():
                combo.addItem(f"{city}　{value} 元/月", city)
            self._inputs["city"] = combo
            self._form_layout.addWidget(form_row("选择城市", combo, label_width=112))
            note = label(
                "一裁终局上限 = 当地月最低工资标准 × 12。数据随程序附带，每年可能调整。",
                "Faint",
            )
            note.setWordWrap(True)
            self._form_layout.addWidget(note)

        self._result_host = QWidget()
        self._result_layout = QVBoxLayout(self._result_host)
        self._result_layout.setContentsMargins(0, 8, 0, 0)
        self._result_layout.setSpacing(6)
        self._form_layout.addWidget(self._result_host)
        self._compute()

    # ------------------------------------------------------------ 计算
    def _compute(self) -> None:
        if self._result_host is None:
            return
        while self._result_layout.count():
            item = self._result_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        tool = self._seg.current()
        result = self._run(tool)
        if result is None:
            return

        head = QWidget()
        head_layout = QHBoxLayout(head)
        head_layout.setContentsMargins(0, 0, 0, 0)
        head_layout.setSpacing(8)
        head_layout.addWidget(label(result.title, "CardTitle"))
        head_layout.addStretch(1)
        head_layout.addWidget(label(result.amount_text, "SectionTitle"))
        self._result_layout.addWidget(head)

        if result.missing:
            self._result_layout.addWidget(
                label("信息不足：" + "、".join(result.missing), "Warning")
            )
        if result.steps:
            step_box = QWidget()
            step_layout = QVBoxLayout(step_box)
            step_layout.setContentsMargins(0, 0, 0, 0)
            step_layout.setSpacing(2)
            for step in result.steps:
                item = label("· " + step, "BodySecondary")
                step_layout.addWidget(item)
            self._result_layout.addWidget(step_box)
        if result.conditions:
            self._result_layout.addWidget(label("适用条件", "Faint"))
            for condition in result.conditions:
                self._result_layout.addWidget(label("· " + condition, "Faint"))
        if result.notes:
            self._result_layout.addWidget(label("说明", "Faint"))
            for note in result.notes:
                self._result_layout.addWidget(label("· " + note, "Faint"))
        disclaimer = label(result.disclaimer, "Micro")
        disclaimer.setWordWrap(True)
        self._result_layout.addWidget(disclaimer)

    def _run(self, tool: str):
        def value(key: str) -> float:
            widget = self._inputs.get(key)
            if isinstance(widget, QDoubleSpinBox):
                return widget.value()
            return 0.0

        def checked(key: str) -> bool:
            widget = self._inputs.get(key)
            return bool(widget.isChecked()) if isinstance(widget, QCheckBox) else False

        if tool == "arrears":
            return calc.wage_arrears(value("wage"), value("months"), value("paid"))
        if tool == "severance":
            return calc.severance(
                value("wage"), value("years"),
                triple_cap=value("avg") if checked("triple") else 0.0,
                local_avg_wage=value("avg") if checked("triple") else 0.0,
            )
        if tool == "penalty":
            return calc.illegal_dismissal(
                value("wage"), value("years"),
                triple_cap=value("avg") if checked("triple") else 0.0,
                local_avg_wage=value("avg") if checked("triple") else 0.0,
            )
        if tool == "overtime":
            return calc.overtime(
                value("wage"),
                weekday_hours=value("weekday"),
                restday_hours=value("restday"),
                holiday_hours=value("holiday"),
                restday_compensated=checked("compensated"),
            )
        if tool == "double":
            return calc.double_wage(value("wage"), value("months"))
        data = calc.single_award_threshold(self._inputs["city"].currentData() if "city" in self._inputs else "")
        result = calc.CalcResult(
            title="一裁终局金额上限",
            ok=bool(data.get("ok")),
            amount=Decimal(str(data.get("threshold"))) if data.get("ok") else None,
            steps=[data.get("text", "")] if data.get("ok") else [data.get("text", "无法计算")],
            conditions=[
                "追索劳动报酬、工伤医疗费、经济补偿或赔偿金，不超过当地月最低工资标准十二个月金额的争议，可能适用一裁终局。",
                "一裁终局对劳动者不构成限制：不服仍可在收到裁决书之日起十五日内起诉。",
            ],
            notes=[
                f"数据来源：{data.get('source', '')}（{data.get('effective_from', '')} 起执行）",
                data.get("note", ""),
            ],
        )
        return result