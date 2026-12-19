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

"""测试夹具：每个测试用独立的临时数据目录，绝不碰用户真实数据。"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture()
def app_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("WORKRIGHTS_HOME", str(home))
    from app.core import db

    db.init_engine()
    db.ensure_schema()
    yield home
    db.close_all()


@pytest.fixture()
def session(app_home):
    from app.core import db

    session = db.open_session()
    yield session
    session.close()


@pytest.fixture()
def sample_issue(session):
    import datetime as dt

    from app.core import services

    issue = services.create_issue(
        session,
        {
            "title": "测试用劳动问题",
            "employer": "测试公司",
            "position": "操作工",
            "start_date": dt.date(2025, 3, 1),
            "end_date": dt.date(2026, 10, 20),
            "relation_status": "left",
            "wage_agreed": "6000",
            "wage_actual": "5200",
            "dispute_types": ["wage_arrears"],
            "dispute_summary": "9 月工资少发 800 元。",
            "stage": "negotiate",
        },
    )
    session.commit()
    return issue


@pytest.fixture()
def qt_app():
    from PySide6.QtWidgets import QApplication

    application = QApplication.instance() or QApplication([])
    yield application