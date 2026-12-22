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

"""文书生成测试。

重点不是文字漂不漂亮，而是：
* 未填的信息不会被编造，而是显式标出【待填写】；
* 没有证据的陈述不会被写成"已证明"；
* 三处说明（来源标记、生成说明）都在。
"""

from __future__ import annotations

import datetime as dt

from app.core import documents, services


def test_application_marks_missing_fields_and_evidence(session, sample_issue):
    session.commit()
    title, text = documents.build(session, sample_issue, "arbitration_application")
    assert title == "劳动人事争议仲裁申请书"
    assert "【待填写】" in text
    assert "（暂无关联证据）" in text
    assert "据你填写的记录整理" in text
    # 不能出现"所有事实都有证据"这种自动结论
    assert "均有相应证据材料予以证明" not in text
    assert "提交前请删除本段" in text


def test_application_uses_evidence_and_facts(session, sample_issue, tmp_path):
    event = services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "9 月少发 800 元", "kind": "fact",
         "occurred_on": dt.date(2026, 10, 10)},
    )
    source = tmp_path / "pay.txt"
    source.write_text("流水", encoding="utf-8")
    services.import_evidence(
        session, source, category="payroll", note="证明实发金额", event_ids=[event.id],
        issue_ids=[sample_issue.id],
    )
    session.commit()
    _title, text = documents.build(session, sample_issue, "arbitration_application")
    assert "9 月少发 800 元" in text
    assert "证据1" in text
    assert "证明实发金额" in text


def test_evidence_catalog_lists_files(session, sample_issue, tmp_path):
    source = tmp_path / "contract.txt"
    source.write_text("合同", encoding="utf-8")
    services.import_evidence(session, source, category="contract", note="证明劳动关系",
                             display_name="劳动合同", issue_ids=[sample_issue.id])
    session.commit()
    title, text = documents.build(session, sample_issue, "evidence_catalog")
    assert title == "证据目录"
    assert "证据1" in text
    assert "劳动合同" in text


def test_demand_letter_and_facts_reasons(session, sample_issue):
    session.commit()
    for doc_type in ("demand_letter", "facts_reasons"):
        title, text = documents.build(session, sample_issue, doc_type)
        assert title
        assert len(text) > 80


def test_export_docx_writes_file(session, sample_issue, tmp_path):
    from docx import Document

    session.commit()
    _title, text = documents.build(session, sample_issue, "arbitration_application")
    target = tmp_path / "out.docx"
    documents.export_docx(text, target, title="劳动人事争议仲裁申请书")
    assert target.exists()
    assert target.stat().st_size > 2000
    paras = [p.text for p in Document(str(target)).paragraphs]
    assert paras[0] == "劳动人事争议仲裁申请书"
    # 正文第一段（申请人）不得被标题覆盖丢失
    assert any(p.startswith("申请人：") for p in paras)
    assert any(p.startswith("被申请人：") for p in paras)


def test_export_docx_dedupes_matching_first_line(tmp_path):
    from docx import Document

    target = tmp_path / "dup.docx"
    documents.export_docx("劳动人事争议仲裁申请书\n申请人：张三", target, title="劳动人事争议仲裁申请书")
    paras = [p.text for p in Document(str(target)).paragraphs]
    assert paras == ["劳动人事争议仲裁申请书", "申请人：张三"]


def test_export_txt(session, sample_issue, tmp_path):
    session.commit()
    _title, text = documents.build(session, sample_issue, "evidence_catalog")
    target = tmp_path / "out.txt"
    documents.export_txt(text, target)
    assert target.read_text(encoding="utf-8") == text

def test_civil_complaint_marks_arbitration_prerequisite(session, sample_issue):
    session.commit()
    title, text = documents.build(session, sample_issue, "civil_complaint")
    assert title == "民事起诉状"
    assert "诉讼请求" in text
    assert "仲裁前置情况" in text
    assert "收到裁决书之日：【待填写】" in text
    assert "十五日" in text
    assert "请求判令" in text
    assert "【待填写】人民法院" in text


def test_civil_complaint_keeps_honesty_markers(session, sample_issue):
    services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "被要求离职", "kind": "fact",
         "occurred_on": dt.date(2026, 11, 25)},
    )
    session.commit()
    _title, text = documents.build(session, sample_issue, "civil_complaint")
    assert "（暂无关联证据）" in text
    assert "均有相应证据材料予以证明" not in text
