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

import sys, tempfile, datetime as dt, os
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import tempfile as _tempfile
os.environ.setdefault('WORKRIGHTS_SETTINGS', str(Path(_tempfile.mkdtemp(prefix='wr-ui-')) / 'ui.ini'))
import tools.shoot as shoot
from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication([])
home = tempfile.mkdtemp(prefix="wr-dlg-")
shoot.seed(home)
from app import main as app_main
app, window = app_main.create_app([])
window.resize(1440,900); window.show()
for _ in range(3): app.processEvents()
from app.core import services
from app.ui.dialogs.event_dialog import EventDialog
from app.ui.dialogs.deadline_dialog import DeadlineDialog
from app.ui.dialogs.issue_dialog import IssueDialog
from app.ui.dialogs.calc_dialog import CalcDialog
from app.ui.dialogs.document_dialog import DocumentDialog
from app.ui.dialogs.analysis_dialog import AnalysisDialog
from app.ui.dialogs.evidence_dialog import EvidenceDialog

s = window.ctx.session
issue = services.list_issues(s)[0]
ev = services.list_events(s, issue_id=issue.id)[0]
shots = []
d = EventDialog(window, s, event=ev); d.show(); app.processEvents(); d.grab().save("shots/dlg-event.png"); d.close()
d = DeadlineDialog(window, s, issue_id=issue.id); d.show(); app.processEvents()
d._fields["termination"].set_value(dt.date(2026,10,20)); d._fields["infringement"].set_value(dt.date(2026,10,20)); d._compute(); app.processEvents()
d.grab().save("shots/dlg-deadline.png"); d.close()
d = IssueDialog(window, s, issue=issue); d.show(); app.processEvents(); d.grab().save("shots/dlg-issue.png"); d.close()
d = CalcDialog(window, monthly_wage="6500", tool="severance", years="1.6"); d.show(); app.processEvents(); d.grab().save("shots/dlg-calc.png"); d.close()
d = DocumentDialog(window, s, issue); d.show(); app.processEvents(); d.grab().save("shots/dlg-doc.png"); d.close()
d = AnalysisDialog(window, s, issue); d.show(); app.processEvents(); d.grab().save("shots/dlg-analysis.png"); d.close()
d = EvidenceDialog(window, s, entry=services.list_evidence(s)[0]); d.show(); app.processEvents(); d.grab().save("shots/dlg-evidence.png"); d.close()
print("done")
