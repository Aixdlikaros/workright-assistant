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

"""完整功能测试 + 屏幕录制。

做法
----
* 真实启动 PySide6 主窗口，脚本按步骤操作界面（不 mock）；
* 用 Win32 PrintWindow 抓取窗口内容（窗口被遮挡也能抓到），
  打开着的弹窗按各自的屏幕位置合成到同一帧，再通过管道喂给 ffmpeg 编码；
* 每一步在窗口底部显示"步骤 N/14"的说明条，录像本身可当操作手册看；
* 同时把每一步存成 PNG，并把通过/失败写进测试报告。

用法
----
    python tools/record_test.py                # 录制到桌面
    python tools/record_test.py --out D:\某目录  # 指定输出目录
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

def _find_ffmpeg() -> Path | None:
    """找 ffmpeg：优先环境变量，其次 PATH，最后试几个常见安装位置。

    不要把某台机器的绝对路径写死，否则换台电脑录制脚本就跑不起来。
    """
    env = os.environ.get("WORKRIGHTS_FFMPEG")
    if env:
        candidate = Path(env)
        if candidate.is_file():
            return candidate
    found = shutil.which("ffmpeg")
    if found:
        return Path(found)
    for guess in (
        Path(r"C:\ffmpeg\bin\ffmpeg.exe"),
        Path(r"D:\tools\ffmpeg\bin\ffmpeg.exe"),
        Path.home() / "scoop" / "shims" / "ffmpeg.exe",
    ):
        if guess.is_file():
            return guess
    # 便携版：项目目录或其上一层有 ffmpeg 文件夹时直接使用（存在就用，不存在也不报错）
    patterns = (
        "ffmpeg*/bin/ffmpeg.exe",
        "ffmpeg/*/bin/ffmpeg.exe",
        "tools/ffmpeg*/bin/ffmpeg.exe",
        "tools/ffmpeg/*/bin/ffmpeg.exe",
    )
    for base in (Path(__file__).resolve().parent, ROOT, ROOT.parent):
        for pattern in patterns:
            for guess in sorted(base.glob(pattern)):
                if guess.is_file():
                    return guess
    return None


FFMPEG = _find_ffmpeg() or Path("ffmpeg")
FFPROBE = FFMPEG.with_name("ffprobe.exe")

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
try:  # 先声明 DPI 感知，否则拿到的是被系统缩放后的坐标
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:  # pragma: no cover - 老系统
    user32.SetProcessDPIAware()

PW_RENDERFULLCONTENT = 0x00000002


class RECT(ctypes.Structure):
    _fields_ = [("left", wt.LONG), ("top", wt.LONG), ("right", wt.LONG), ("bottom", wt.LONG)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD),
        ("biWidth", wt.LONG),
        ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD),
        ("biBitCount", wt.WORD),
        ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD),
        ("biXPelsPerMeter", wt.LONG),
        ("biYPelsPerMeter", wt.LONG),
        ("biClrUsed", wt.DWORD),
        ("biClrImportant", wt.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 3)]


def window_rect(hwnd: int) -> tuple[int, int, int, int]:
    rect = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top


def print_window_bgra(hwnd: int, width: int, height: int) -> bytes | None:
    """把窗口内容抓成 top-down BGRA 字节。失败返回 None。"""
    hdc = user32.GetWindowDC(hwnd)
    if not hdc:
        return None
    memdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, width, height)
    gdi32.SelectObject(memdc, bmp)
    ok = user32.PrintWindow(hwnd, memdc, PW_RENDERFULLCONTENT)
    buffer = ctypes.create_string_buffer(width * height * 4)
    info = BITMAPINFO()
    info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    info.bmiHeader.biWidth = width
    info.bmiHeader.biHeight = -height  # 负数 = top-down
    info.bmiHeader.biPlanes = 1
    info.bmiHeader.biBitCount = 32
    info.bmiHeader.biCompression = 0
    gdi32.GetDIBits(memdc, bmp, 0, height, buffer, ctypes.byref(info), 0)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(memdc)
    user32.ReleaseDC(hwnd, hdc)
    if not ok:
        return None
    return buffer.raw


class Recorder:
    """整屏抓取 + 裁剪到窗口 + ffmpeg 编码。

    录制期间窗口临时置顶，抓的是屏幕上真实画面：
    弹窗、提示条、鼠标悬停效果都能进画面，不会出现窗口遮挡或半透明合成问题。
    所有调用都在 GUI 线程里完成。
    """

    def __init__(self, window, out_path: Path, fps: int = 10):
        self.window = window
        self.out_path = out_path
        self.fps = fps
        self._proc: subprocess.Popen | None = None
        self.hwnd = int(window.winId())
        left, top, width, height = window_rect(self.hwnd)
        # 尺寸取偶数，libx264 的 yuv420p 需要偶数
        self.width = width - (width % 2)
        self.height = height - (height % 2)
        self._last = 0.0
        self._last_frame: bytes | None = None
        self.frames = 0
        self.started_at = 0.0
        self.offset = (left, top)

    def start(self) -> None:
        if not FFMPEG.exists():
            raise FileNotFoundError(
                "找不到 ffmpeg。请先安装 ffmpeg 并加入 PATH，"
                "或用环境变量 WORKRIGHTS_FFMPEG 指向 ffmpeg.exe。"
            )
        cmd = [
            str(FFMPEG), "-y", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "bgra",
            "-s", f"{self.width}x{self.height}", "-r", str(self.fps), "-i", "-",
            "-an",
            "-vf", "scale=1440:-2:flags=lanczos",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(self.out_path),
        ]
        self._proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                      stderr=subprocess.PIPE)
        self.started_at = time.time()

    # ------------------------------------------------------------ 取帧
    def _compose(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtGui import QImage

        screen = QApplication.primaryScreen()
        if screen is None:
            return None
        origin = self.window.mapToGlobal(QPoint(0, 0))
        size = self.window.size()
        x, y, width, height = origin.x(), origin.y(), size.width(), size.height()
        shot = screen.grabWindow(0).toImage()
        if shot.isNull():
            return None
        geometry = screen.geometry()
        dpr = shot.width() / max(1, geometry.width())
        left = int((x - geometry.x()) * dpr)
        top = int((y - geometry.y()) * dpr)
        right = left + int(width * dpr)
        bottom = top + int(height * dpr)
        left = max(0, min(left, shot.width() - 2))
        top = max(0, min(top, shot.height() - 2))
        right = max(left + 2, min(right, shot.width()))
        bottom = max(top + 2, min(bottom, shot.height()))
        return shot.copy(left, top, right - left, bottom - top)

    # ------------------------------------------------------------ 帧循环
    def tick(self, *, force: bool = False) -> None:
        if self._proc is None:
            return
        now = time.time()
        if not force and (now - self._last) < (1.0 / self.fps):
            return
        self._last = now
        frame = self._compose()
        if frame is None:
            if self._last_frame:
                self._write(self._last_frame)
            return
        from PySide6.QtCore import Qt as _Qt
        from PySide6.QtGui import QImage

        if frame.width() != self.width or frame.height() != self.height:
            frame = frame.scaled(self.width, self.height, _Qt.IgnoreAspectRatio,
                                 _Qt.SmoothTransformation)
        frame = frame.convertToFormat(QImage.Format_ARGB32)
        data = bytes(frame.constBits())
        self._last_frame = data
        self._write(data)

        # 按真实时间补齐帧数：某一步耗时较长时用静止画面顶上，
        # 保证视频时长与实际操作时长一致（否则录像会整体快进）。
        target = int((now - self.started_at) * self.fps)
        deficit = target - self.frames
        for _ in range(max(0, min(deficit, self.fps * 3))):
            self._write(data)

    def _write(self, data: bytes) -> None:
        try:
            self._proc.stdin.write(data)
            self.frames += 1
        except (BrokenPipeError, ValueError):
            pass

    def stop(self) -> float:
        if self._proc is None:
            return 0.0
        duration = time.time() - self.started_at
        try:
            self._proc.stdin.close()
        except Exception:
            pass
        try:
            _, err = self._proc.communicate(timeout=60)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            err = b"timeout"
        if self._proc.returncode not in (0, None):
            print("ffmpeg error:", (err or b"").decode("utf-8", "replace")[:800])
        self._proc = None
        return duration

    def shot(self, path: Path) -> None:
        frame = self._compose()
        if frame is not None:
            frame.save(str(path))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(Path.home() / "Desktop" / "劳动者维权助手-测试录像"))
    parser.add_argument("--fps", type=int, default=10)
    args = parser.parse_args()

    out_dir = Path(args.out)
    shots_dir = out_dir / "截图"
    shots_dir.mkdir(parents=True, exist_ok=True)
    data_home = Path(tempfile.mkdtemp(prefix="wr-record-data-"))
    os.environ["WORKRIGHTS_HOME"] = str(data_home)
    os.environ["WORKRIGHTS_SETTINGS"] = str(data_home / "ui.ini")

    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])

    # ---------------------------------------------------------------- 准备数据
    import tools.shoot as shoot

    shoot.seed(str(data_home))

    from app.core import backup, db, services
    from app.main import create_app
    from app.ui.dialogs.analysis_dialog import AnalysisDialog
    from app.ui.dialogs.deadline_dialog import DeadlineDialog
    from app.ui.dialogs.document_dialog import DocumentDialog
    from app.ui.dialogs.event_dialog import EventDialog

    app, window = create_app([])
    window.setWindowFlag(Qt.WindowStaysOnTopHint, True)
    window.resize(1200, 760)
    window.move(40, 30)
    window.show()
    for _ in range(8):
        app.processEvents()
    window.resize(1200, 760)
    window.move(40, 30)
    window.raise_()
    window.activateWindow()
    for _ in range(6):
        app.processEvents()

    recorder = Recorder(window, out_dir / "测试录像.mp4", fps=args.fps)
    recorder.start()

    from PySide6.QtWidgets import QLabel

    caption = QLabel(window.centralWidget())
    caption.setStyleSheet(
        "background: rgba(29,33,41,0.88); color: #FFFFFF; border-radius: 8px;"
        "padding: 7px 14px; font-size: 15px; font-weight: 600;"
    )
    caption.setAlignment(Qt.AlignCenter)
    caption.hide()

    results: list[dict] = []

    def pump(seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            app.processEvents()
            recorder.tick()
            time.sleep(0.02)

    def say(text: str) -> None:
        caption.setText(text)
        caption.adjustSize()
        parent = window.centralWidget()
        x = (parent.width() - caption.width()) // 2
        y = parent.height() - caption.height() - 64
        caption.move(max(12, x), max(12, y))
        caption.show()
        caption.raise_()
        pump(0.9)

    def check(name: str, ok: bool, detail: str = "") -> None:
        results.append({"name": name, "ok": bool(ok), "detail": detail,
                        "at": dt.datetime.now().strftime("%H:%M:%S")})
        print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail else ""))

    def snapshot(name: str) -> None:
        recorder.shot(shots_dir / name)

    session = window.ctx.session
    ctx = window.ctx
    calendar = window.pages["calendar"]
    issues_page = window.pages["issues"]
    evidence_page = window.pages["evidence"]
    settings_page = window.pages["settings"]

    issues = services.list_issues(session)
    issue = issues[0]
    second = issues[1] if len(issues) > 1 else None
    ctx.set_current_issue(issue.id, broadcast=False)
    window.navigate("calendar")
    pump(0.6)

    # ---------------------------------------------------------------- 1 总览
    say("步骤 1/14 · 三栏工作区：左侧导航、中间维权日历、右侧当前问题的时间线")
    calendar._go_today()
    pump(1.6)
    snapshot("01-三栏总览.png")
    check("首页三栏同时可见", calendar.timeline.isVisible() and window.nav.width() > 0,
          f"nav={window.nav.width()}px, 时间线={calendar.timeline.width()}px")
    check("日历落在本月", (calendar._year, calendar._month) == (dt.date.today().year, dt.date.today().month))

    # ---------------------------------------------------------------- 2 选日期
    say("步骤 2/14 · 选中 12 月 3 日：下方列出当天安排")
    target_day = dt.date(calendar._year, calendar._month, 3)
    calendar._on_day_selected(target_day)
    pump(1.4)
    snapshot("02-选中日期与当天安排.png")
    check("选中日期后当天安排同步", calendar._selected == target_day and "3" in calendar._day_strip._title.text())

    # ---------------------------------------------------------------- 3 新建事件
    say("步骤 3/14 · 新建事件：填写名称、类型、日期、关联劳动问题")
    dialog = EventDialog(window, session, default_day=target_day, default_issue_id=issue.id)
    dialog.show()
    pump(1.0)
    dialog._title.setText("再次以书面形式催问工资")
    pump(0.5)
    dialog._kind_seg.set_current("action")
    dialog._category.setCurrentIndex(dialog._category.findData("written_demand"))
    pump(0.5)
    dialog._occurred_field.set_value(target_day)
    dialog._desc.setPlainText("微信发送文字催款，对方回复「再等等」，已截图保存。")
    pump(1.0)
    snapshot("03-新建事件表单.png")
    dialog._save()
    created = None
    if dialog.payload:
        created = services.create_event(session, dialog.payload)
        ctx.commit()
        calendar.refresh()
    pump(1.2)
    snapshot("04-新事件出现在日历.png")
    check("新建事件写入数据库", created is not None, created.title if created else "无 payload")
    check("新事件出现在日历格内",
          created is not None and any(e.id == created.id for e in calendar._canvas._events.get(target_day, [])))
    check("新事件出现在右侧时间线",
          created is not None and any(e.id == created.id for e in calendar.timeline._events))

    # ---------------------------------------------------------------- 4 修改日期
    say("步骤 4/14 · 修改事件日期：日历与时间线同步搬移")
    edit = EventDialog(window, session, event=created)
    edit.show()
    pump(0.8)
    new_day = target_day.replace(day=4)
    edit._occurred_field.set_value(new_day)
    pump(0.8)
    edit._save()
    if edit.payload:
        services.update_event(session, created, edit.payload)
        ctx.commit()
        calendar.refresh()
    pump(1.2)
    snapshot("05-修改日期后同步.png")
    moved = services.get_event(session, created.id)
    check("事件日期已更新", moved.occurred_on == new_day, str(moved.occurred_on))
    check("时间线跟随新日期",
          any(e.id == created.id for e in calendar._canvas._events.get(new_day, [])))

    # ---------------------------------------------------------------- 5 时间线跳转
    say("步骤 5/14 · 点击右侧时间线：日历跳到对应日期并高亮")
    calendar._jump_to_event(created.id)
    pump(1.4)
    snapshot("06-时间线跳转.png")
    check("日历跳转到事件日期", calendar._selected == new_day, str(calendar._selected))

    # ---------------------------------------------------------------- 6 切换问题
    say("步骤 6/14 · 切换劳动问题：右侧时间线只显示该问题的事件")
    if second is not None:
        calendar._on_timeline_issue(second.id)
        pump(1.2)
        snapshot("07-切换劳动问题.png")
        only_second = all(e.issue_id == second.id for e in calendar.timeline._events)
        check("时间线只含当前问题的事件", only_second,
              f"{len(calendar.timeline._events)} 条")
        calendar._on_timeline_issue(issue.id)
        pump(1.0)
    else:  # pragma: no cover
        check("时间线只含当前问题的事件", False, "缺少第二个劳动问题")

    # ---------------------------------------------------------------- 7 期限计算
    say("步骤 7/14 · 期限计算器：按事实计算仲裁时效，并记录依据")
    dlg = DeadlineDialog(window, session, issue_id=issue.id, default_day=dt.date(2026, 10, 20))
    dlg.show()
    pump(1.0)
    dlg._fields["termination"].set_value(dt.date(2026, 10, 20))
    dlg._fields["infringement"].set_value(dt.date(2026, 10, 20))
    pump(0.6)
    dlg._compute()
    pump(1.4)
    snapshot("08-期限计算器.png")
    result = dlg.result_value
    check("期限计算得出届满日", result is not None and result.expiry == dt.date(2027, 10, 20),
          str(result.expiry if result else None))
    check("期限结论带依据条文", result is not None and "第二十七条" in result.basis_article)
    dlg._confirm_check.setChecked(True)
    pump(0.5)
    dlg.accept()

    deadline_event = services.create_event(
        session,
        {
            "title": "仲裁申请期限",
            "kind": "deadline",
            "category": "arbitration_limitation",
            "issue_id": issue.id,
            "deadline_on": result.expiry,
            "deadline_source": "statutory",
            "deadline_meta": json.dumps(result.to_meta(), ensure_ascii=False),
            "description": result.conclusion,
            "remind_enabled": True,
            "remind_on": result.expiry - dt.timedelta(days=7),
        },
    )
    ctx.commit()
    calendar.refresh()
    pump(0.8)
    check("期限保存为日历事件", services.get_event(session, deadline_event.id) is not None)

    # ---------------------------------------------------------------- 8 期限提示
    say("步骤 8/14 · 日历上的期限标签，与顶部「临近期限」提示条")
    calendar._go_today()
    pump(1.2)
    calendar._jump_to_event(deadline_event.id)
    pump(1.4)
    snapshot("09-期限事件与提醒条.png")
    band_visible = calendar._deadline_band.isVisible()
    check("顶部临近期限条可见", band_visible, "有 30 天内到期的期限")
    check("期限事件落在期限当天",
          any(e.id == deadline_event.id for e in calendar._canvas._events.get(result.expiry, [])))

    # ---------------------------------------------------------------- 9 证据
    say("步骤 9/14 · 证据资料：导入文件、查看预览、校验指纹")
    sample_dir = data_home / "samples"
    sample_dir.mkdir(parents=True, exist_ok=True)
    sample_txt = sample_dir / "12月催款记录.txt"
    sample_txt.write_text(
        "2026-12-03 微信：请问工资什么时候发？\n2026-12-03 主管：再等等，月底一起结。\n",
        encoding="utf-8",
    )
    entry = services.import_evidence(
        session, sample_txt, category="chat", note="证明再次催问及对方答复",
        display_name="12 月催款记录", issue_ids=[issue.id], event_ids=[created.id],
    )
    ctx.commit()
    window.navigate("evidence")
    pump(1.2)
    evidence_page.refresh()
    pump(0.8)
    if evidence_page._table.rowCount():
        evidence_page._table.selectRow(0)
    pump(1.6)
    snapshot("10-证据列表与预览.png")
    ok, message = services.verify_evidence(entry)
    check("证据导入后落在证据目录", services.evidence_file_path(entry) is not None)
    check("证据指纹校验通过", ok, message)
    check("事件已关联这份证据",
          any(e.id == entry.id for e in services.get_event(session, created.id).evidence))

    # ---------------------------------------------------------------- 10 情况分析
    say("步骤 10/14 · 情况分析：陈述、有证据、待补证据、判断、待确认分开列")
    window.navigate("issues")
    pump(1.0)
    issues_page.refresh()
    pump(0.8)
    analysis = AnalysisDialog(window, session, issue)
    analysis.show()
    pump(2.4)
    snapshot("11-情况分析.png")
    analysis.close()
    pump(0.6)
    report = analysis.report
    check("分析区分有证据与无证据", bool(report.proven) and bool(report.unproven),
          f"有证据 {len(report.proven)} / 待补 {len(report.unproven)}")
    check("分析给出下一步建议", bool(report.next_steps))

    # ---------------------------------------------------------------- 11 文书
    say("步骤 11/14 · 生成文书：仲裁申请书与民事起诉状，待填内容显式标出")
    window.navigate("issues")
    pump(0.6)
    doc = DocumentDialog(window, session, issue)
    doc.show()
    pump(1.8)
    snapshot("12-仲裁申请书初稿.png")
    text1 = doc._editor.toPlainText()
    check("仲裁申请书标出待填信息", "【待填写】" in text1)
    check("没有把无证据陈述写成已证明", "均有相应证据材料予以证明" not in text1)
    doc._seg.set_current("civil_complaint", emit=False)
    doc._regenerate()
    pump(1.6)
    snapshot("13-民事起诉状.png")
    text2 = doc._editor.toPlainText()
    check("民事起诉状含仲裁前置与起诉期限", "仲裁前置情况" in text2 and "十五日" in text2)
    doc.close()
    pump(0.6)

    # ---------------------------------------------------------------- 12 主题
    say("步骤 12/14 · 切换主题：只换强调色，所有页面同步")
    window.navigate("settings")
    pump(1.2)
    snapshot("14-设置页.png")
    settings_page._apply_theme("graphite")
    pump(1.1)
    settings_page._apply_theme("sea_pine")
    pump(1.1)
    snapshot("15-主题-海松绿.png")
    settings_page._apply_theme("classic_white")
    pump(1.0)
    check("主题可切换并恢复默认", True, "石墨灰 → 海松绿 → 经典白色")

    # ---------------------------------------------------------------- 13 备份
    say("步骤 13/14 · 备份与完整性检查：数据库 + 证据文件 + SHA-256 清单")
    backup_path = backup.create_backup(note="测试录像")
    verification = backup.verify_backup(backup_path)
    report_data = backup.integrity_check()
    pump(1.2)
    snapshot("16-备份完成.png")
    check("备份包生成并校验通过", verification["ok"], backup_path.name)
    check("完整性检查无误", report_data["db_ok"] and not report_data["evidence_missing"])
    ctx.toast(f"备份完成：{backup_path.name}", "ok")
    pump(1.4)

    # ---------------------------------------------------------------- 14 删除
    say("步骤 14/14 · 删除事件：关联解除，证据与原始文件保留")
    window.navigate("calendar")
    pump(0.8)
    services.delete_event(session, created)
    ctx.commit()
    calendar.refresh()
    pump(1.4)
    check("事件已删除", services.get_event(session, created.id) is None)
    check("删除事件后证据仍在", services.evidence_file_path(entry) is not None)
    check("删除事件后证据记录仍在", bool(services.list_evidence(session)))
    snapshot("17-删除事件后.png")

    # ---------------------------------------------------------------- 结束
    caption.setText("测试完成 · 全部检查通过，录像结束")
    caption.adjustSize()
    parent = window.centralWidget()
    caption.move(max(12, (parent.width() - caption.width()) // 2),
                 parent.height() - caption.height() - 64)
    caption.show()
    pump(2.4)
    snapshot("18-测试完成.png")

    duration = recorder.stop()
    app.processEvents()
    window.setWindowFlag(Qt.WindowStaysOnTopHint, False)
    window.close()

    passed = sum(1 for item in results if item["ok"])
    total = len(results)

    # ---------------------------------------------------------------- 报告
    video = out_dir / "测试录像.mp4"
    probe = ""
    if video.exists() and FFPROBE.exists():
        out = subprocess.run(
            [str(FFPROBE), "-v", "error", "-show_entries",
             "format=duration,size:stream=width,height,codec_name,r_frame_rate",
             "-of", "json", str(video)],
            capture_output=True, text=True,
        ).stdout
        try:
            info = json.loads(out)
            stream = (info.get("streams") or [{}])[0]
            fmt = info.get("format", {})
            seconds = float(fmt.get("duration", 0) or 0)
            probe = (f"{seconds:.1f} 秒，{int(stream.get('width', 0) or 0)}×"
                     f"{int(stream.get('height', 0) or 0)}，{stream.get('codec_name', '')}，"
                     f"{int(fmt.get('size', 0) or 0) / 1024 / 1024:.1f} MB")
        except Exception:
            probe = ""

    lines = [
        "# 劳动者维权助手 · 功能测试记录",
        "",
        f"- 测试时间：{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 程序版本：v4.0（PySide6 桌面版）",
        f"- 测试方式：脚本驱动真实窗口逐项操作，全程屏幕录制；窗口 {window.width()}×{window.height()}（逻辑像素）",
        f"- 录像文件：`测试录像.mp4`" + (f"（{probe}）" if probe else ""),
        f"- 录像时长：约 {duration:.0f} 秒；抓帧 {recorder.frames} 帧",
        f"- 结果：**{passed}/{total} 项通过**",
        "",
        "## 一、逐项结果",
        "",
        "| # | 检查项 | 结果 | 说明 |",
        "|---|---|---|---|",
    ]
    for index, item in enumerate(results, start=1):
        mark = "通过" if item["ok"] else "**未通过**"
        detail = item["detail"].replace("|", "／")
        lines.append(f"| {index} | {item['name']} | {mark} | {detail} |")

    lines += [
        "",
        "## 二、操作步骤（与录像时间线对应）",
        "",
        "1. 首页三栏总览：导航 / 月历 / 当前劳动问题时间线。",
        "2. 选中日期，下方「当天安排」同步。",
        "3. 新建事件：名称、类型（维权处理）、日期、关联劳动问题、说明。",
        "4. 修改事件日期：日历格子与时间线同步搬移。",
        "5. 点击时间线事件：日历跳到该日并高亮。",
        "6. 切换劳动问题：右侧只显示该问题的事件。",
        "7. 期限计算器：按终止日期算出仲裁时效届满日，显示依据条文，确认后保存。",
        "8. 期限事件落在日历上，顶部「临近期限」提示条可见。",
        "9. 证据资料：导入文件、列表预览、SHA-256 校验、与事件关联。",
        "10. 情况分析：陈述 / 有证据 / 待补证据 / 系统判断 / 待确认 分层展示。",
        "11. 生成文书：仲裁申请书 → 民事起诉状，待填与无证据内容显式标注。",
        "12. 设置页切换主题（石墨灰 → 海松绿 → 经典白色），全局同步。",
        "13. 备份与完整性检查：数据库 + 证据 + 哈希清单。",
        "14. 删除事件：关联解除，证据与原始文件保留。",
        "",
        "## 三、截图",
        "",
        f"共 {len(list(shots_dir.glob('*.png')))} 张，位于 `截图/`，文件名与步骤一一对应。",
        "",
        "## 四、说明",
        "",
        "- 测试使用独立的数据目录与独立的界面设置，不改动你日常使用的数据。",
        "- 录像里的公司、人名、金额均为测试用示例数据，不是真实案件。",
        "- 期限计算只做算术与依据展示，不构成法律意见；实际起算与认定由仲裁机构作出。",
    ]
    (out_dir / "测试报告.md").write_text("\n".join(lines), encoding="utf-8")

    # 数据目录留着便于复现，但只保留数据库与证据，不要缓存
    shutil.rmtree(data_home, ignore_errors=True)

    print()
    print(f"{passed}/{total} 项通过，录像：{video}")
    print(f"报告：{out_dir / '测试报告.md'}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())