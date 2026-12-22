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

"""文书生成。

生成的每一段都带"来源标记"，用户一眼能看出哪些是自己说的、哪些是系统整理的、
哪些还没有确认：

    （据你填写的记录整理）   系统按时序把事件串起来
    【待填写】              申请书里必须由本人填的信息
    【待确认】              尚未得到确认、不能写成确定事实的内容
    （暂无关联证据）        陈述存在，但还没有关联证据

文书只是初稿：必须允许用户逐句修改，修改后的内容以用户版本为准。
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from . import content, db, services
from .constants import (
    DISPUTE_LABELS,
    KIND_FACT,
    KIND_NOTICE,
    STATUS_DONE,
)
from .models import Event, Issue

CJK_BODY_FONT = "宋体"
CJK_HEAD_FONT = "黑体"


def _apply_font(target, name: str) -> None:
    """同时设置西文与中文字体。

    python-docx 的 font.name 只写 w:ascii / w:hAnsi，中文（CJK）走的是
    w:eastAsia；不设它，Word 会用主题的东亚字体（通常是等线），宋体不生效。
    """
    from docx.oxml.ns import qn

    target.font.name = name
    element = getattr(target, "_element", None)
    if element is None:
        element = getattr(target, "element", None)
    rpr = element.get_or_add_rPr()
    rpr.get_or_add_rFonts().set(qn("w:eastAsia"), name)

PENDING = "【待填写】"
UNCONFIRMED = "【待确认】"
NO_EVIDENCE = "（暂无关联证据）"
FROM_RECORD = "（据你填写的记录整理）"

REQUEST_TEMPLATES = {
    "wage_arrears": "请求裁决被申请人支付拖欠的工资 {amount} 元（金额待核算，见证据材料）。",
    "overtime_pay": "请求裁决被申请人支付加班费 {amount} 元（金额待核算，见考勤与工资证据）。",
    "double_wage": "请求裁决被申请人支付未订立书面劳动合同期间的二倍工资差额 {amount} 元。",
    "illegal_dismissal": "请求裁决被申请人支付违法解除劳动合同的赔偿金 {amount} 元。",
    "severance": "请求裁决被申请人支付解除劳动合同的经济补偿 {amount} 元。",
    "social_insurance": "请求责令被申请人补缴社会保险费，或移交社会保险费征收机构处理。",
    "work_injury": "请求裁决被申请人支付工伤保险待遇相关费用 {amount} 元。",
    "labor_relation": "请求确认申请人与被申请人之间存在劳动关系。",
    "other": "请求裁决被申请人依法承担相应责任（具体请求待与法律援助核对后填写）。",
}


def _profile(session) -> dict:
    return {
        "name": db.get_setting(session, "profile_name", ""),
        "address": db.get_setting(session, "profile_address", ""),
        "phone": db.get_setting(session, "profile_phone", ""),
        "id_card": db.get_setting(session, "profile_id_card", ""),
        "commission": db.get_setting(session, "profile_commission", ""),
        "city": db.get_setting(session, "profile_city", ""),
    }


def _or_pending(value: str, label: str = "") -> str:
    value = (value or "").strip()
    return value if value else f"{PENDING}{label}"


def _cn_date(day: dt.date | None, fallback: str = "") -> str:
    """中文日期文本（2026年12月19日）。

    不要用 ``strftime("%Y年%m月%d日")``：strftime 的格式串要过 C 库的 locale
    编码，在非中文 locale 下（CI 的 C locale、英文版 Windows）会抛
    UnicodeEncodeError。f-string 走 int 的格式化，没有 locale 依赖。
    """
    if day is None:
        return fallback
    return f"{day.year}年{day.month:02d}月{day.day:02d}日"


def _fact_lines(session, issue: Issue) -> list[str]:
    events = services.list_events(session, issue_id=issue.id)
    facts = [e for e in events if e.kind in (KIND_FACT, KIND_NOTICE)]
    lines: list[str] = []
    for event in facts:
        day = services.event_display_date(event)
        date_text = _cn_date(day) if day else f"{UNCONFIRMED}日期"
        evidence_note = "" if event.evidence else NO_EVIDENCE
        detail = ""
        if event.description.strip():
            detail = "，" + event.description.strip().rstrip("。")
        lines.append(f"{date_text}，{event.title}{detail}{evidence_note}。")
    return lines


def _evidence_refs(session, issue: Issue) -> list[tuple[str, str, str]]:
    """返回 (编号, 名称, 证明内容)。"""
    rows = []
    for idx, entry in enumerate(sorted(issue.evidence, key=lambda e: (e.added_on, e.id)), start=1):
        note = (entry.note or "").strip() or entry.display_name
        rows.append((f"证据{idx}", entry.display_name, note))
    return rows


def build_arbitration_application(session, issue: Issue) -> tuple[str, str]:
    profile = _profile(session)
    title = "劳动人事争议仲裁申请书"
    request_lines = []
    for dispute in issue.dispute_type_list or ["other"]:
        template = REQUEST_TEMPLATES.get(dispute)
        if template:
            request_lines.append(template.format(amount=PENDING))
    if not request_lines:
        request_lines.append(REQUEST_TEMPLATES["other"])

    facts = _fact_lines(session, issue)
    evidence = _evidence_refs(session, issue)

    lines: list[str] = []
    lines.append(f"申请人：{_or_pending(profile['name'], '姓名')}，"
                 f"住址：{_or_pending(profile['address'], '住址')}，"
                 f"身份证号：{_or_pending(profile['id_card'], '身份证号')}，"
                 f"联系电话：{_or_pending(profile['phone'], '电话')}。")
    lines.append(
        f"被申请人：{_or_pending(issue.employer, '用人单位全称（以营业执照为准）')}，"
        f"住所地：{_or_pending(issue.location, '单位住所地')}，"
        f"法定代表人：{PENDING}，联系电话：{PENDING}。"
    )
    lines.append("")
    lines.append("一、仲裁请求")
    for idx, text in enumerate(request_lines, start=1):
        lines.append(f"{idx}. {text}")
    lines.append("")
    lines.append("二、事实与理由")
    if issue.start_date:
        lines.append(
            f"申请人于 {_cn_date(issue.start_date)} 到被申请人处工作，"
            f"岗位为{_or_pending(issue.position, '岗位')}。"
        )
    if issue.dispute_summary.strip():
        lines.append("申请人陈述的经过如下" + FROM_RECORD + "：")
        for para in issue.dispute_summary.strip().splitlines():
            if para.strip():
                lines.append(para.strip())
    if facts:
        lines.append("时序事实" + FROM_RECORD + "：")
        for idx, line in enumerate(facts, start=1):
            lines.append(f"（{idx}）{line}")
    else:
        lines.append(f"{UNCONFIRMED}尚未记录日期明确的事实，请在日历中补充后重新生成。")
    if issue.end_date:
        lines.append(f"双方劳动关系于 {_cn_date(issue.end_date)} 解除或终止。")
    lines.append(
        "上述事实中，已登记证据材料的部分见本申请书第三部分及证据目录；"
        "标注" + NO_EVIDENCE + "的部分目前尚无关联证据，申请人将另行补充。"
        "申请人所依据的法律规定见附页，具体适用与认定，请仲裁委员会依法审查。"
    )
    lines.append("")
    lines.append("三、证据清单")
    if evidence:
        for number, name, note in evidence:
            lines.append(f"{number}：{name}——证明{note}。")
    else:
        lines.append(f"{PENDING}尚未登记证据材料。")
    lines.append("")
    lines.append(f"此致")
    lines.append(f"{_or_pending(profile['commission'], '劳动人事争议仲裁委员会名称')}")
    lines.append("")
    lines.append(f"申请人（签名）：{PENDING}")
    lines.append(f"{_cn_date(dt.date.today())}")
    lines.append("")
    lines.append("—— 生成说明（提交前请删除本段）——")
    lines.append(
        "本申请书由软件按你填写的内容自动整理，不是法律意见。标有" + PENDING + "的地方必须由本人填写；"
        "标有" + UNCONFIRMED + "的内容尚未得到确认，不得直接作为已证明的事实提交；"
        "标有" + NO_EVIDENCE + "的陈述目前没有关联证据，请先补充材料或调整表述。"
    )
    return title, "\n".join(lines)


def build_evidence_catalog(session, issue: Issue) -> tuple[str, str]:
    title = "证据目录"
    rows = _evidence_refs(session, issue)
    lines = [f"劳动问题：{issue.title}", f"被申请人：{_or_pending(issue.employer, '单位名称')}", ""]
    if not rows:
        lines.append(f"{PENDING}尚未登记证据材料。")
    else:
        lines.append("序号｜证据名称｜证明内容｜页数")
        for number, name, note in rows:
            lines.append(f"{number}｜{name}｜{note}｜{PENDING}")
    lines.append("")
    lines.append("提交人（签名）：" + PENDING)
    lines.append(f"提交日期：{_cn_date(dt.date.today())}")
    return title, "\n".join(lines)


def build_facts_reasons(session, issue: Issue) -> tuple[str, str]:
    title = "事实与理由"
    lines = [f"一、基本情况"]
    lines.append(
        f"申请人于 {_cn_date(issue.start_date) if issue.start_date else PENDING}"
        f" 到被申请人处工作，岗位{_or_pending(issue.position, '岗位')}，"
        f"约定工资{_or_pending(issue.wage_agreed, '约定工资')}，"
        f"实际发放{_or_pending(issue.wage_actual, '实际工资')}。"
    )
    lines.append("")
    lines.append("二、争议经过" + FROM_RECORD)
    summary = issue.dispute_summary.strip()
    lines.append(summary if summary else f"{PENDING}请补充争议经过。")
    lines.append("")
    lines.append("三、时序事实" + FROM_RECORD)
    for line in _fact_lines(session, issue) or [f"{UNCONFIRMED}暂无记录"]:
        lines.append("· " + line)
    lines.append("")
    lines.append("四、证据对应关系")
    rows = _evidence_refs(session, issue)
    if rows:
        for number, name, note in rows:
            lines.append(f"{number}（{name}）：用于证明{note}。")
    else:
        lines.append(f"{PENDING}尚未登记证据材料。")
    return title, "\n".join(lines)


def build_demand_letter(session, issue: Issue) -> tuple[str, str]:
    profile = _profile(session)
    title = "书面诉求函"
    lines = [
        f"致：{_or_pending(issue.employer, '用人单位全称')}",
        "",
        f"本人{_or_pending(profile['name'], '姓名')}，自 "
        f"{_cn_date(issue.start_date) if issue.start_date else PENDING} 起在你单位工作，"
        f"岗位{_or_pending(issue.position, '岗位')}。",
        "",
        "现就以下事项提出书面诉求：",
    ]
    for idx, dispute in enumerate(issue.dispute_type_list or ["other"], start=1):
        label = DISPUTE_LABELS.get(dispute, dispute)
        lines.append(f"{idx}. 关于「{label}」：{REQUEST_TEMPLATES.get(dispute, REQUEST_TEMPLATES['other']).format(amount=PENDING)}")
    lines += [
        "",
        f"请于收到本函之日起 {PENDING}日内书面回复并处理。逾期本人将依法向劳动保障监察机构投诉，"
        "或向劳动人事争议仲裁委员会申请仲裁。",
        "",
        "本函通过微信、电子邮件或邮寄方式送达，请保留送达凭证。",
        "",
        f"提出人：{_or_pending(profile['name'], '姓名')}",
        f"联系电话：{_or_pending(profile['phone'], '电话')}",
        f"日期：{_cn_date(dt.date.today())}",
        "",
        "—— 说明：本函为沟通用文本，不构成法律意见；发送前建议先请法律援助或工会核对措辞。",
    ]
    return title, "\n".join(lines)


def build_civil_complaint(session, issue: Issue) -> tuple[str, str]:
    """民事起诉状。

    只有经过仲裁、对裁决不服或仲裁委不予受理时才用得上，所以文本里保留了
    「收到裁决书之日」这类必须由本人填写的空位，不做任何推定。
    """
    profile = _profile(session)
    title = "民事起诉状"
    requests = []
    for dispute in issue.dispute_type_list or ["other"]:
        template = REQUEST_TEMPLATES.get(dispute)
        if template:
            text = template.format(amount=PENDING)
            text = text.replace("请求裁决", "请求判令")
            requests.append(text)
    if not requests:
        requests.append("请求判令被告依法承担相应责任（具体请求待与法律援助核对后填写）。")
    requests.append("本案诉讼费用由被告承担。")

    facts = _fact_lines(session, issue)
    evidence = _evidence_refs(session, issue)

    lines: list[str] = []
    lines.append(
        f"原告：{_or_pending(profile['name'], '姓名')}，"
        f"性别/出生日期：{PENDING}，民族：{PENDING}，"
        f"住址：{_or_pending(profile['address'], '住址')}，"
        f"公民身份号码：{_or_pending(profile['id_card'], '身份证号')}，"
        f"联系电话：{_or_pending(profile['phone'], '电话')}。"
    )
    lines.append(
        f"被告：{_or_pending(issue.employer, '用人单位全称（以营业执照为准）')}，"
        f"住所地：{_or_pending(issue.location, '单位住所地')}，"
        f"统一社会信用代码：{PENDING}，"
        f"法定代表人：{PENDING}，联系电话：{PENDING}。"
    )
    lines.append("")
    lines.append("一、诉讼请求")
    for idx, request in enumerate(requests, start=1):
        lines.append(f"{idx}. {request}")
    lines.append("")
    lines.append("二、事实与理由")
    if issue.start_date:
        lines.append(
            f"原告于 {_cn_date(issue.start_date)} 入职被告处，"
            f"岗位为{_or_pending(issue.position, '岗位')}。"
        )
    if issue.dispute_summary.strip():
        lines.append("原告陈述的经过如下" + FROM_RECORD + "：")
        for para in issue.dispute_summary.strip().splitlines():
            if para.strip():
                lines.append(para.strip())
    if facts:
        lines.append("时序事实" + FROM_RECORD + "：")
        for idx, line in enumerate(facts, start=1):
            lines.append(f"（{idx}）{line}")
    if issue.end_date:
        lines.append(f"双方劳动关系于 {_cn_date(issue.end_date)} 解除或终止。")
    lines.append("")
    lines.append("三、仲裁前置情况")
    lines.append(
        f"本案已经劳动人事争议仲裁委员会处理。仲裁委员会："
        f"{_or_pending(profile['commission'], '仲裁委员会名称')}；"
        f"收到裁决书之日：{PENDING}；裁决结果：{PENDING}。"
    )
    lines.append(
        f"{UNCONFIRMED}上述仲裁信息需由本人对照裁决书填写；起诉期限为收到裁决书之日起十五日内，"
        "是否属于一裁终局、期限如何计算，请以裁决书与法院立案窗口的意见为准。"
    )
    lines.append("")
    lines.append("四、证据清单")
    if evidence:
        for number, name, note in evidence:
            lines.append(f"{number}：{name}——证明{note}。")
    else:
        lines.append(f"{PENDING}尚未登记证据材料。")
    lines.append("")
    lines.append("此致")
    lines.append(f"{PENDING}人民法院")
    lines.append("")
    lines.append("具状人（签名）：" + PENDING)
    lines.append(f"{_cn_date(dt.date.today())}")
    lines.append("")
    lines.append("附：1. 本起诉状副本　" + PENDING + " 份；2. 证据材料　" + PENDING + " 份；"
                 "3. 原告身份证明复印件 1 份；4. 仲裁裁决书复印件 1 份。")
    lines.append("")
    lines.append("—— 生成说明（提交前请删除本段）——")
    lines.append(
        "本起诉状由软件按你填写的内容自动整理，不是法律意见。标有" + PENDING + "的地方必须由本人填写；"
        "标有" + UNCONFIRMED + "的内容尚未确认，不得直接作为已证明的事实提交；"
        "起诉前请先确认仲裁前置程序与起诉期限。"
    )
    return title, "\n".join(lines)


BUILDERS = {
    "arbitration_application": build_arbitration_application,
    "civil_complaint": build_civil_complaint,
    "evidence_catalog": build_evidence_catalog,
    "facts_reasons": build_facts_reasons,
    "demand_letter": build_demand_letter,
}


def build(session, issue: Issue, doc_type: str) -> tuple[str, str]:
    builder = BUILDERS.get(doc_type, build_arbitration_application)
    return builder(session, issue)


# ------------------------------------------------------------------ 导出
def export_txt(text: str, path: str | Path) -> Path:
    path = Path(path)
    path.write_text(text, encoding="utf-8")
    return path


def export_docx(text: str, path: str | Path, *, title: str = "") -> Path:
    """导出 Word。python-docx 未安装时抛 RuntimeError，由界面提示改用文本导出。"""
    try:
        from docx import Document as Docx
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Pt
    except Exception as exc:  # pragma: no cover - 取决于环境
        raise RuntimeError("当前环境未安装 python-docx，无法导出 Word。") from exc

    path = Path(path)
    document = Docx()
    style = document.styles["Normal"]
    _apply_font(style, CJK_BODY_FONT)      # 西文 + 中文都设为宋体
    style.font.size = Pt(12)

    lines = text.splitlines()
    title_text = (title or "").strip()
    first = True
    if title_text:
        heading = document.add_paragraph()
        heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = heading.add_run(title_text)
        run.bold = True
        run.font.size = Pt(18)
        _apply_font(run, CJK_HEAD_FONT)   # 标题真正用黑体
    for raw in lines:
        line = raw.rstrip()
        if first and line.strip():
            first = False
            if not title_text:
                heading = document.add_paragraph()
                heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
                run = heading.add_run(line.strip())
                run.bold = True
                run.font.size = Pt(18)
                _apply_font(run, CJK_HEAD_FONT)
                continue
            if line.strip() == title_text:
                continue
        if not line.strip():
            document.add_paragraph("")
            continue
        if line.startswith("一、") or line.startswith("二、") or line.startswith("三、") or line.startswith("四、"):
            para = document.add_paragraph()
            run = para.add_run(line)
            run.bold = True
            run.font.size = Pt(14)
            _apply_font(run, CJK_HEAD_FONT)
            continue
        document.add_paragraph(line)
    document.save(str(path))
    return path
# ---------------------------------------------------------------- AI 写作包
AI_PACK_HEADER = """# {title} · AI 写作包

> 本文件由「劳动者维权助手」生成，**包含你的真实案件信息**。
> 发给任何 AI 之前，请先通读一遍，把不想外传的内容（身份证号、住址、电话）删掉。

---

## 一、你的任务

你是帮助普通劳动者写法律文书的助手。请把下面「三、案件材料」改写成一份《{title}》，
交给劳动人事争议仲裁委员会。读者是仲裁员，不是律师。

## 二、硬性规则（违反任何一条，这份文书就不能用）

1. **不许编造法律条文**。只能引用「三、案件材料」里已经出现的法条；没有就写「依据《劳动法》相关规定」，不要自造条号。
2. **金额、日期、单位名称必须与材料完全一致**，不得四舍五入、不得改写。
3. **材料里没有的信息，一律写「（待补充）」**，不要猜测、不要编造经历。
4. 用第一人称（「申请人」指本人），把口语改成书面语，但**不要用华丽辞藻**，不要写「恳请青天大老爷」这类话。
5. 一段只说一件事；时间用「2026 年 9 月 10 日」这种完整写法。
6. 输出**纯文本**，不要 Markdown 表格、不要加粗、不要 emoji。

## 三、案件材料（程序已整理好，可直接用）

{body}

## 四、输出格式

严格按下面顺序输出，缺哪项就写「（待补充）」：

```
劳动仲裁申请书

申请人：（姓名、性别、出生日期、住址、联系电话）
被申请人：（单位全称、统一社会信用代码、住所、法定代表人）

仲裁请求
一、……
二、……

事实与理由
（按时间顺序叙述，每段一件事）

此致
XX 市 XX 区劳动人事争议仲裁委员会

申请人（签名）：
日期：
```

## 五、交给我之前的自检

- [ ] 请求事项里每一笔金额，都能在材料里找到对应数字
- [ ] 引用的法条，材料里都出现过
- [ ] 没有出现「（待补充）」以外的新事实
- [ ] 日期、单位名称与材料逐字一致
- [ ] 全文没有 Markdown 符号
"""


def build_ai_prompt(session, issue: Issue, doc_type: str) -> tuple[str, str]:
    """生成给任意 AI 用的写作包（Markdown 文本）。

    和 build() 的区别：build() 直接产出可提交的成稿；这里产出的是
    「材料 + 规则 + 格式 + 自检清单」，让用户自己挑 AI 去写。
    两个版本并存，用户爱用哪个用哪个。
    """
    title, body = build(session, issue, doc_type)
    text = AI_PACK_HEADER.format(title=title, body=body.strip())
    return f"{title}-AI写作包", text


def export_ai_prompt(session, issue: Issue, doc_type: str, path: str | Path) -> Path:
    _title, text = build_ai_prompt(session, issue, doc_type)
    path = Path(path)
    path.write_text(text, encoding="utf-8")
    return path
