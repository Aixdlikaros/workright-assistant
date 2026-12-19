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

"""内容层：读取随程序附带、已核对过的条文与清单数据。

内容文件是从原工程的 data 目录机械复制过来的，条文原文逐字保留，
程序不重写、不概括法条。界面只负责排版。

文件清单（app/content/data/）：
    workplace_standards.rules.json     33 条常用标准，带条文原文与出处
    gd_wage_arrears.evidence.json      证据清单（按灭失速度排序）
    gd_wage_arrears.flow.json          欠薪问答流程与结论
    onboarding_checklist.checklist.json 入职前核对清单
    claim_types.json                   诉求类型与对应的时效规则
    guangdong.json                     地区数据：最低工资、管辖、热线
    worker_events.events.json          事项入口
    product.json                       原产品的期限文案与结构
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "content" / "data"


@lru_cache(maxsize=None)
def _load(name: str) -> dict:
    path = DATA_DIR / name
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def product() -> dict:
    return _load("product.json")


def rules() -> dict:
    return _load("workplace_standards.rules.json")


def claims() -> dict:
    return _load("claim_types.json")


def evidence_guide() -> dict:
    return _load("gd_wage_arrears.evidence.json")


def checklist() -> dict:
    return _load("onboarding_checklist.checklist.json")


def region() -> dict:
    return _load("guangdong.json")


def worker_events() -> dict:
    return _load("worker_events.events.json")


def flow() -> dict:
    return _load("gd_wage_arrears.flow.json")


# ------------------------------------------------------------------ 知识库
@dataclass
class Article:
    id: str
    category: str
    category_label: str
    title: str
    summary: str = ""
    answer: str = ""
    caution: str = ""
    bullets: list[str] = field(default_factory=list)
    refs: list[dict] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)


def knowledge_categories() -> list[tuple[str, str, str]]:
    """(分类键, 名称, 说明)。顺序沿用内容文件的编排。"""
    out = []
    for group in rules().get("groups", []):
        out.append((group.get("id", ""), group.get("label", ""), group.get("note", "")))
    out.append(("evidence", "证据收集", "按灭失速度排序：先把快要消失的材料固定下来。"))
    out.append(("onboarding", "入职与合同核对", "签字之前逐项核对，事后补救成本高得多。"))
    return out


def knowledge_articles() -> list[Article]:
    articles: list[Article] = []
    group_labels = {g.get("id"): g.get("label", "") for g in rules().get("groups", [])}
    for rule in rules().get("rules", []):
        articles.append(
            Article(
                id=f"rule:{rule.get('id')}",
                category=rule.get("group", "other"),
                category_label=group_labels.get(rule.get("group", ""), "法律常识"),
                title=rule.get("question", "").rstrip("？?") or rule.get("id", ""),
                summary=(rule.get("answer") or "")[:80],
                answer=rule.get("answer", ""),
                caution=rule.get("not_answered", ""),
                refs=rule.get("refs", []),
            )
        )
    ev = evidence_guide()
    for item in ev.get("urgent_expiring", []):
        articles.append(
            Article(
                id=f"evidence:{item.get('id')}",
                category="evidence",
                category_label="证据收集",
                title=item.get("name", ""),
                summary=item.get("proves", ""),
                answer=item.get("proves", ""),
                caution=item.get("why_urgent", ""),
                bullets=item.get("how_to_get", []),
                tags=["快要消失的证据"],
            )
        )
    for item in ev.get("worker_can_get_now", []):
        articles.append(
            Article(
                id=f"evidence:{item.get('id')}",
                category="evidence",
                category_label="证据收集",
                title=item.get("name", ""),
                summary=item.get("proves", ""),
                answer=item.get("proves", ""),
                caution=item.get("note", "") or item.get("risk", ""),
                bullets=item.get("how_to_get", []),
                refs=item.get("refs", []),
            )
        )
    for item in ev.get("employer_must_provide", []):
        articles.append(
            Article(
                id=f"evidence:{item.get('id')}",
                category="evidence",
                category_label="证据收集",
                title=item.get("name", ""),
                summary=item.get("note", ""),
                answer=item.get("note", ""),
                bullets=item.get("ui_note", "") and [item.get("ui_note", "")] or [],
                refs=item.get("refs", []),
                tags=["可以让单位提供"],
            )
        )
    cl_group_labels = {g.get("id"): g.get("label", "") for g in checklist().get("groups", [])}
    for item in checklist().get("items", []):
        articles.append(
            Article(
                id=f"checklist:{item.get('id')}",
                category="onboarding",
                category_label=cl_group_labels.get(item.get("group", ""), "入职与合同核对"),
                title=item.get("title", ""),
                summary=item.get("why", ""),
                answer=item.get("why", ""),
                caution=(item.get("verify", {}) or {}).get("question", ""),
                bullets=item.get("how", []) + [f"时机：{item.get('timing', '')}"] if item.get("timing") else item.get("how", []),
                refs=item.get("refs", []),
                tags=[item.get("timing", "")] if item.get("timing") else [],
            )
        )
    return articles


def search_articles(text: str) -> list[Article]:
    needle = (text or "").strip().lower()
    if not needle:
        return knowledge_articles()
    out = []
    for article in knowledge_articles():
        haystack = " ".join(
            [article.title, article.summary, article.answer, article.caution, " ".join(article.bullets)]
        ).lower()
        if needle in haystack:
            out.append(article)
    return out


def referral_channels() -> list[dict]:
    channels = region().get("referral_channels") or rules().get("referral_channels") or []
    return channels


def claims_list() -> list[dict]:
    return claims().get("types", [])


def claim_by_code(code: str) -> dict | None:
    for claim in claims_list():
        if claim.get("code") == code or claim.get("id") == code:
            return claim
    return None


def minimum_wages() -> dict[str, int]:
    """{城市: 月最低工资}。来自地区文件，兼容数值型与按城市分档两种写法。"""
    data = region().get("minimum_wage", {})
    out: dict[str, int] = {}
    for tier in data.get("tiers", []):
        value = tier.get("monthly_full_time")
        if isinstance(value, dict):
            for city, amount in value.items():
                if isinstance(amount, (int, float)):
                    out[city] = int(amount)
        elif isinstance(value, (int, float)):
            for city in tier.get("cities", []) or []:
                out[city] = int(value)
    return out


def minimum_wage_note() -> str:
    notes = region().get("minimum_wage", {}).get("notes", [])
    return " ".join(notes)


def jurisdiction() -> dict:
    return region().get("jurisdiction", {}) or {}


def places() -> list[dict]:
    return region().get("places", []) or []


def sources() -> list[dict]:
    return rules().get("sources", []) or []


def known_gaps() -> list[str]:
    return rules().get("known_gaps", []) or []


def evidence_templates() -> list[dict]:
    """证据登记时的建议分类项，供"证据资料"页的空状态与提示使用。"""
    items = []
    for key in ("urgent_expiring", "worker_can_get_now", "employer_must_provide"):
        for item in evidence_guide().get(key, []):
            items.append(
                {
                    "name": item.get("name", ""),
                    "proves": item.get("proves", "") or item.get("note", ""),
                    "how": item.get("how_to_get", []),
                    "urgent": key == "urgent_expiring",
                    "from_employer": key == "employer_must_provide",
                }
            )
    return items


def copy_text(key: str, default: str = "") -> str:
    return (product().get("copy", {}) or {}).get(key, default)