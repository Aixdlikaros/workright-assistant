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

"""备份、恢复与完整性检查。

备份包结构（zip）：
    manifest.json     版本号、生成时间、各文件 SHA-256、表内条数
    workright.db      数据库快照（用 SQLite 在线备份接口，拷贝过程中不断写坏）
    evidence/…        证据原始文件，逐字节复制

恢复原则：
1. 先校验，再恢复。校验不通过不允许覆盖现有数据。
2. 覆盖之前自动生成一份"恢复前快照"，用户仍可退回去。
3. 恢复只动 workright.db 与 evidence 目录，不碰用户其他文件。
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import shutil
import sqlite3
import tempfile
import zipfile
from pathlib import Path

from sqlalchemy import func, inspect, select, text

from . import db
from .constants import APP_VERSION, SCHEMA_VERSION
from .models import Event, Evidence, Issue


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 256), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _counts() -> dict:
    with db.session_scope() as session:
        return {
            "issues": int(session.scalar(select(func.count(Issue.id))) or 0),
            "events": int(session.scalar(select(func.count(Event.id))) or 0),
            "evidence": int(session.scalar(select(func.count(Evidence.id))) or 0),
        }


def _snapshot_db(target: Path) -> None:
    ensure_paths = db.paths()
    source = ensure_paths["db"]
    if not source.exists():
        raise FileNotFoundError("数据库文件还不存在，先添加一点内容再备份。")
    src = sqlite3.connect(str(source))
    try:
        dst = sqlite3.connect(str(target))
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()


def create_backup(dest: Path | None = None, *, note: str = "") -> Path:
    """生成备份包，返回文件路径。"""
    db.ensure_dirs()
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    folder = dest or db.paths()["backups"]
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"workright-backup-{stamp}.zip"
    # 同一秒内连续备份时不要覆盖上一个包：否则"恢复前快照"可能盖掉用户刚选的备份。
    counter = 1
    while target.exists():
        counter += 1
        target = folder / f"workright-backup-{stamp}-{counter}.zip"

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        snapshot = tmp_dir / "workright.db"
        _snapshot_db(snapshot)

        manifest = {
            "app": "劳动者维权助手",
            "app_version": APP_VERSION,
            "schema_version": SCHEMA_VERSION,
            "created_at": dt.datetime.now().isoformat(timespec="seconds"),
            "note": note,
            "counts": _counts(),
            "files": {},
        }
        manifest["files"]["workright.db"] = {
            "sha256": _sha256_file(snapshot),
            "size": snapshot.stat().st_size,
        }

        with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(snapshot, "workright.db")
            evidence_dir = db.paths()["evidence"]
            if evidence_dir.exists():
                for path in sorted(evidence_dir.iterdir()):
                    if not path.is_file():
                        continue
                    zf.write(path, f"evidence/{path.name}")
                    manifest["files"][f"evidence/{path.name}"] = {
                        "sha256": _sha256_file(path),
                        "size": path.stat().st_size,
                    }
            zf.writestr(
                "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2)
            )
    return target


def _sha256_zip_member(zf: zipfile.ZipFile, name: str) -> str:
    digest = hashlib.sha256()
    with zf.open(name, "r") as fh:
        for chunk in iter(lambda: fh.read(1024 * 256), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_zip_members(zf: zipfile.ZipFile) -> list[str]:
    bad: list[str] = []
    for info in zf.infolist():
        name = info.filename
        if name.startswith(("/", "\\")) or ":" in name.split("/", 1)[0]:
            bad.append(name)
            continue
        parts = Path(name.replace("\\", "/")).parts
        if ".." in parts:
            bad.append(name)
    return bad


def verify_backup(path: str | Path) -> dict:
    """校验备份包：结构、哈希、数据库可打开、表内条数与清单一致。"""
    path = Path(path)
    result = {"ok": False, "errors": [], "warnings": [], "manifest": {}, "checked": 0}
    if not path.exists():
        result["errors"].append("备份文件不存在")
        return result
    if not zipfile.is_zipfile(path):
        result["errors"].append("这个文件不是有效的备份包")
        return result
    try:
        with zipfile.ZipFile(path) as zf:
            bad_members = _validate_zip_members(zf)
            if bad_members:
                result["errors"].append(f"备份包包含不安全的路径：{bad_members[0]}")
                return result
            names = set(zf.namelist())
            if "manifest.json" not in names:
                result["errors"].append("备份包缺少 manifest.json，无法校验")
                return result
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            result["manifest"] = manifest
            if "workright.db" not in names:
                result["errors"].append("备份包缺少数据库文件")
                return result
            for name, info in manifest.get("files", {}).items():
                if name not in names:
                    result["errors"].append(f"备份包缺少文件：{name}")
                    continue
                digest = _sha256_zip_member(zf, name)
                result["checked"] += 1
                if digest != info.get("sha256"):
                    result["errors"].append(f"文件校验不一致：{name}")
            version = int(manifest.get("schema_version", 0) or 0)
            if version > SCHEMA_VERSION:
                result["warnings"].append(
                    f"备份来自更新的版本（schema {version} > {SCHEMA_VERSION}），恢复后可能缺少字段。"
                )
            with tempfile.TemporaryDirectory() as tmp:
                zf.extract("workright.db", tmp)
                probe = Path(tmp) / "workright.db"
                conn = sqlite3.connect(str(probe))
                try:
                    check = conn.execute("PRAGMA integrity_check").fetchone()[0]
                    if check != "ok":
                        result["errors"].append(f"数据库完整性检查未通过：{check}")
                    counts = manifest.get("counts", {})
                    for table, expected in (
                        ("issues", counts.get("issues")),
                        ("events", counts.get("events")),
                        ("evidence", counts.get("evidence")),
                    ):
                        if expected is None:
                            continue
                        try:
                            actual = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                        except sqlite3.Error:
                            continue
                        if actual != expected:
                            result["warnings"].append(
                                f"{table} 条数与清单不一致（清单 {expected}，实际 {actual}）"
                            )
                finally:
                    conn.close()
    except Exception as exc:  # 损坏的压缩包
        result["errors"].append(f"读取备份包失败：{exc}")
        return result
    result["ok"] = not result["errors"]
    return result


def restore_backup(path: str | Path, *, make_safety_copy: bool = True) -> dict:
    """恢复备份。返回 {ok, message, safety_backup}。"""
    verification = verify_backup(path)
    if not verification["ok"]:
        return {"ok": False, "message": "校验未通过，已取消恢复。", "detail": verification["errors"]}

    safety = None
    if make_safety_copy:
        try:
            safety = create_backup(note="恢复前自动快照")
        except Exception:
            safety = None

    path = Path(path)
    paths = db.paths()
    db_file = paths["db"]
    pre_restore = db_file.with_suffix(".db.pre-restore")

    with tempfile.TemporaryDirectory() as tmp:
        # 先把备份包完整解压到临时目录并确认路径安全，再碰现有数据库。
        with zipfile.ZipFile(path) as zf:
            bad_members = _validate_zip_members(zf)
            if bad_members:
                return {"ok": False, "message": "备份包包含不安全的路径，已取消恢复。", "detail": bad_members[:5]}
            zf.extractall(tmp)
        extracted = Path(tmp)
        src_db = extracted / "workright.db"
        if not src_db.exists():
            return {"ok": False, "message": "备份包内没有数据库文件。"}

        # 先用 SQLite 在线备份保存恢复前快照（含 WAL 中尚未落盘的数据）。
        pre_restore_saved = False
        if db_file.exists():
            try:
                _snapshot_db(pre_restore)
                pre_restore_saved = True
            except Exception:
                shutil.copy2(db_file, pre_restore)
                pre_restore_saved = True

        engine = db.get_engine()
        engine.dispose()

        # 先留着当前数据库的副本，再删掉主文件和 WAL/SHM，
        # 否则旧的 -wal 会在恢复后被重新回放，把刚恢复的数据又盖回去。
        failed = []
        for candidate in (db_file, Path(str(db_file) + "-wal"), Path(str(db_file) + "-shm")):
            if candidate.exists():
                try:
                    candidate.unlink()
                except OSError:
                    failed.append(candidate.name)
        if failed:
            if pre_restore_saved and not db_file.exists():
                shutil.copy2(pre_restore, db_file)
            return {
                "ok": False,
                "message": "无法替换数据库文件（可能还有其他窗口正在使用数据）。请关闭后重试。",
                "detail": failed,
            }

        try:
            shutil.copy2(src_db, db_file)
        except Exception as exc:
            if pre_restore_saved and pre_restore.exists():
                shutil.copy2(pre_restore, db_file)
            return {"ok": False, "message": f"写入数据库文件失败，已尝试恢复原库：{exc}"}

        src_ev = extracted / "evidence"
        if src_ev.exists():
            ev_root = paths["evidence"].resolve()
            ev_root.mkdir(parents=True, exist_ok=True)
            for item in src_ev.iterdir():
                if not item.is_file():
                    continue
                target = (ev_root / item.name).resolve()
                if target.parent != ev_root:
                    continue
                shutil.copy2(item, target)

    db.init_engine()
    db.ensure_schema()
    return {
        "ok": True,
        "message": "恢复完成。数据已回到备份时间点。",
        "safety_backup": str(safety) if safety else "",
        "manifest": verification["manifest"],
    }


def integrity_check() -> dict:
    """体检：数据库是否损坏、证据文件是否齐全、指纹是否一致、关联是否断链。"""
    report = {
        "ok": True,
        "db_ok": True,
        "db_message": "",
        "evidence_total": 0,
        "evidence_missing": [],
        "evidence_changed": [],
        "orphan_links": 0,
        "counts": {},
        "paths": {k: str(v) for k, v in db.paths().items()},
        "checked_at": dt.datetime.now().isoformat(timespec="seconds"),
    }
    engine = db.get_engine()
    db.ensure_schema(engine)
    try:
        with engine.connect() as conn:
            value = conn.execute(text("PRAGMA integrity_check")).scalar()
        report["db_ok"] = value == "ok"
        report["db_message"] = "数据库结构完整" if report["db_ok"] else str(value)
    except Exception as exc:
        report["db_ok"] = False
        report["db_message"] = f"数据库检查失败：{exc}"

    from . import services

    with db.session_scope() as session:
        report["counts"] = {
            "劳动问题": int(session.scalar(select(func.count(Issue.id))) or 0),
            "事件": int(session.scalar(select(func.count(Event.id))) or 0),
            "证据": int(session.scalar(select(func.count(Evidence.id))) or 0),
        }
        entries = list(session.scalars(select(Evidence)))
        report["evidence_total"] = len(entries)
        for entry in entries:
            file_path = services.evidence_file_path(entry)
            if file_path is None:
                report["evidence_missing"].append(entry.display_name or entry.original_name)
                continue
            if _sha256_file(file_path) != entry.sha256:
                report["evidence_changed"].append(entry.display_name or entry.original_name)
        for event in session.scalars(select(Event)):
            for missing_field in ("title",):
                if not getattr(event, missing_field):
                    report["orphan_links"] += 1
            if services.event_display_date(event) is None:
                report["orphan_links"] += 1
        tables = set(inspect(engine).get_table_names())
        required = {"issues", "events", "evidence", "documents", "settings"}
        report["missing_tables"] = sorted(required - tables)
        if report["missing_tables"]:
            report["ok"] = False
    if not report["db_ok"] or report["evidence_missing"] or report["evidence_changed"] or report["orphan_links"]:
        report["ok"] = False
    return report


def prepare_export_dir() -> Path:
    db.ensure_dirs()
    return db.paths()["exports"]