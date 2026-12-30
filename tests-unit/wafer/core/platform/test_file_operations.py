from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from wafer.core.common.paths import is_staging_file
from wafer.core.common.virtual_paths import build_virtual_path


def _answers(*, folder="merge", files=None, default="overwrite"):
    files = files or {}

    def ask(conflict):
        if conflict.folders:
            return folder
        return files.get(conflict.name, default)

    return ask


def test_pasting_a_file_onto_itself_keeps_it_and_saves_a_copy(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PastePlanItem

    src = tmp_path / "a.txt"
    src.write_text("x", encoding="utf-8")

    item = PastePlanItem(
        index=0,
        src=Path(src),
        is_dir=False,
        action="copy",
        dst_default=Path(src),
    )

    res = FileExecutor(ask_conflict=_answers()).execute_plans([item], {})
    assert src.read_text(encoding="utf-8") == "x"
    assert res and res[0].status == "ok"
    assert Path(res[0].dst) != src
    assert Path(res[0].dst).read_text(encoding="utf-8") == "x"


def test_build_drop_plans_rejects_virtual_destination(tmp_path):
    from wafer.qt.transfer.dragparser import ParsedItem
    from wafer.core.platform.file_operations import build_drop_plans

    src = tmp_path / "source.txt"
    src.write_text("x", encoding="utf-8")
    virtual_dst = build_virtual_path(str(tmp_path / "archive.zip"), "folder/image.png")

    plans = build_drop_plans(
        [ParsedItem(source=str(src), name=src.name, is_binary=False, size=src.stat().st_size)],
        virtual_dst,
        "copy",
    )

    assert plans == []


def test_file_executor_rejects_virtual_source(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision, PastePlanItem

    virtual_src = build_virtual_path(str(tmp_path / "archive.zip"), "image.png")
    dst = tmp_path / "image.png"
    item = PastePlanItem(
        index=0,
        src=Path(virtual_src),
        is_dir=False,
        action="copy",
        dst_default=dst,
    )

    res = FileExecutor(ask_conflict=_answers()).execute_plans([item], {0: PasteDecision(mode="create")})

    assert res and res[0].status == "skipped"
    assert res[0].error == "virtual path rejected"
    assert not dst.exists()


def test_file_executor_rename_same_path_creates_copy(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision, PastePlanItem

    src = tmp_path / "a.txt"
    src.write_text("x", encoding="utf-8")

    item = PastePlanItem(
        index=0,
        src=Path(src),
        is_dir=False,
        action="copy",
        dst_default=Path(src),
    )

    res = FileExecutor().execute_plans([item], {0: PasteDecision(mode="rename")})
    assert src.exists()
    assert src.read_text(encoding="utf-8") == "x"
    copies = [f for f in tmp_path.iterdir() if f.name != "a.txt" and f.suffix == ".txt"]
    assert len(copies) == 1
    assert copies[0].read_text(encoding="utf-8") == "x"
    assert res and res[0].status == "ok"


def test_file_executor_overwrite_replaces_existing_file(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision, PastePlanItem

    src = tmp_path / "src.txt"
    src.write_text("new", encoding="utf-8")
    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    dst = dst_dir / "src.txt"
    dst.write_text("old", encoding="utf-8")

    item = PastePlanItem(
        index=0,
        src=Path(src),
        is_dir=False,
        action="copy",
        dst_default=Path(dst),
    )

    res = FileExecutor(ask_conflict=_answers()).execute_plans([item], {0: PasteDecision(mode="create")})
    assert dst.read_text(encoding="utf-8") == "new"
    assert res and res[0].status == "ok"


def test_file_executor_copy_dir_subpath_is_skipped(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision, PastePlanItem

    src = tmp_path / "A"
    (src / "child").mkdir(parents=True)
    (src / "a.txt").write_text("x", encoding="utf-8")

    dst = src / "child" / src.name
    item = PastePlanItem(
        index=0,
        src=Path(src),
        is_dir=True,
        action="copy",
        dst_default=Path(dst),
    )

    res = FileExecutor(ask_conflict=_answers()).execute_plans([item], {0: PasteDecision(mode="create")})
    assert not dst.exists()
    assert res and res[0].status == "skipped"


def _fake_send2trash(monkeypatch, fn):
    import sys
    import types

    monkeypatch.setitem(sys.modules, "send2trash", types.SimpleNamespace(send2trash=fn))


def test_delete_to_trash_sends_all_paths_in_one_call(tmp_path, monkeypatch):
    from wafer.core.platform.file_operations import delete_to_trash

    a = tmp_path / "a.txt"
    a.write_text("x", encoding="utf-8")
    b = tmp_path / "b.txt"
    b.write_text("y", encoding="utf-8")
    calls: list = []
    _fake_send2trash(monkeypatch, calls.append)

    results = delete_to_trash([str(a), str(b), str(tmp_path / "gone.txt")])

    assert calls == [[str(a), str(b)]]
    assert [r.status for r in results] == ["ok", "ok", "skipped"]


def test_delete_to_trash_never_deletes_permanently(tmp_path, monkeypatch):
    from wafer.core.platform.file_operations import delete_to_trash

    f = tmp_path / "a.txt"
    f.write_text("x", encoding="utf-8")

    def refuse(_paths):
        raise OSError("boom")

    _fake_send2trash(monkeypatch, refuse)
    results = delete_to_trash([str(f)])
    assert results[0].status == "error"
    assert f.exists()


def test_delete_to_trash_retries_one_by_one_and_continues_after_a_locked_file(tmp_path, monkeypatch):
    from wafer.core.platform.file_operations import delete_to_trash

    files = [tmp_path / f"f{i}.txt" for i in range(4)]
    for f in files:
        f.write_text("x", encoding="utf-8")
    locked = str(files[1])

    def send(paths):
        if isinstance(paths, list):
            os.remove(paths[0])
            raise PermissionError("in use")
        if paths == locked:
            raise PermissionError("in use")
        os.remove(paths)

    _fake_send2trash(monkeypatch, send)
    infos = []
    monkeypatch.setattr("wafer.core.platform.file_operations.AppLogger.info", infos.append)
    results = delete_to_trash([str(f) for f in files])

    assert [r.status for r in results] == ["ok", "error", "ok", "ok"]
    assert [f.exists() for f in files] == [False, True, False, False]
    assert len(infos) == 1 and "3" in infos[0] and "1" in infos[0]


def test_delete_to_trash_folder_failure_keeps_folder(tmp_path, monkeypatch):
    from wafer.core.platform.file_operations import delete_to_trash

    d = tmp_path / "folder"
    d.mkdir()
    (d / "child.txt").write_text("x", encoding="utf-8")

    def refuse(_paths):
        raise OSError("boom")

    _fake_send2trash(monkeypatch, refuse)
    results = delete_to_trash([str(d)])
    assert results[0].status == "error"
    assert d.exists()


def test_delete_to_trash_missing_file(tmp_path):
    from wafer.core.platform.file_operations import delete_to_trash

    results = delete_to_trash([str(tmp_path / "nonexistent.txt")])
    assert results[0].status == "skipped"


def test_delete_to_trash_empty_list():
    from wafer.core.platform.file_operations import delete_to_trash

    assert delete_to_trash([]) == []


@pytest.mark.parametrize("action", ["copy", "cut"])
def test_keeping_both_folders_numbers_the_whole_dotted_name(tmp_path, action):
    from wafer.core.platform.file_operations import FileExecutor, PastePlanItem

    src = tmp_path / "src" / "2024.01.01"
    src.mkdir(parents=True)
    (src / "a.txt").write_text("x", encoding="utf-8")
    dst_dir = tmp_path / "dst"
    (dst_dir / "2024.01.01").mkdir(parents=True)

    item = PastePlanItem(index=0, src=src, is_dir=True, action=action, dst_default=dst_dir / src.name)
    res = FileExecutor(ask_conflict=lambda conflict: "rename").execute_plans([item], {})

    assert res[0].status == "ok"
    assert Path(res[0].dst) == dst_dir / "2024.01.01 (2)"
    assert (dst_dir / "2024.01.01 (2)" / "a.txt").read_text(encoding="utf-8") == "x"


def test_file_executor_copy_dir_rename_on_conflict(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision, PastePlanItem

    src = tmp_path / "folder"
    src.mkdir()
    (src / "a.txt").write_text("x", encoding="utf-8")

    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    existing = dst_dir / "folder"
    existing.mkdir()
    (existing / "old.txt").write_text("old", encoding="utf-8")

    dst_default = dst_dir / src.name
    item = PastePlanItem(
        index=0,
        src=Path(src),
        is_dir=True,
        action="copy",
        dst_default=Path(dst_default),
    )

    res = FileExecutor().execute_plans([item], {0: PasteDecision(mode="rename")})
    assert existing.exists()
    assert (existing / "old.txt").read_text(encoding="utf-8") == "old"
    assert res and res[0].status == "ok"


def test_a_folder_pasted_onto_a_same_named_folder_is_merged(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision, PastePlanItem

    src = tmp_path / "srcdir"
    src.mkdir()
    (src / "a.txt").write_text("x", encoding="utf-8")

    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    dst = dst_dir / "srcdir"
    dst.mkdir()
    (dst / "old.txt").write_text("old", encoding="utf-8")

    item = PastePlanItem(
        index=0,
        src=Path(src),
        is_dir=True,
        action="copy",
        dst_default=Path(dst),
    )

    res = FileExecutor(ask_conflict=_answers()).execute_plans([item], {0: PasteDecision(mode="create")})
    assert (dst / "a.txt").read_text(encoding="utf-8") == "x"
    assert (dst / "old.txt").read_text(encoding="utf-8") == "old"
    assert res and res[0].status == "ok"


def test_file_executor_merge_dir_overwrite_child(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PastePlanItem

    src = tmp_path / "folder"
    src.mkdir()
    (src / "a.txt").write_text("new", encoding="utf-8")
    (src / "sub").mkdir()
    (src / "sub" / "b.txt").write_text("newb", encoding="utf-8")

    dst_root = tmp_path / "dst"
    dst_root.mkdir()
    dst = dst_root / "folder"
    dst.mkdir()
    (dst / "a.txt").write_text("old", encoding="utf-8")
    (dst / "sub").mkdir()
    (dst / "sub" / "b.txt").write_text("oldb", encoding="utf-8")

    item = PastePlanItem(
        index=0,
        src=Path(src),
        is_dir=True,
        action="copy",
        dst_default=Path(dst),
    )

    res = FileExecutor(ask_conflict=_answers()).execute_plans([item], {})
    assert (dst / "a.txt").read_text(encoding="utf-8") == "new"
    assert (dst / "sub" / "b.txt").read_text(encoding="utf-8") == "newb"
    assert res and res[0].status == "ok"


def test_file_executor_merge_dir_skip_child(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PastePlanItem

    src = tmp_path / "folder"
    src.mkdir()
    (src / "a.txt").write_text("new", encoding="utf-8")

    dst_root = tmp_path / "dst"
    dst_root.mkdir()
    dst = dst_root / "folder"
    dst.mkdir()
    (dst / "a.txt").write_text("old", encoding="utf-8")

    item = PastePlanItem(
        index=0,
        src=Path(src),
        is_dir=True,
        action="copy",
        dst_default=Path(dst),
    )

    res = FileExecutor(ask_conflict=_answers(files={"a.txt": "skip"})).execute_plans([item], {})
    assert (dst / "a.txt").read_text(encoding="utf-8") == "old"
    assert res and res[0].status == "ok"


def test_file_executor_merge_dir_rename_child(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PastePlanItem

    src = tmp_path / "folder"
    src.mkdir()
    (src / "a.txt").write_text("new", encoding="utf-8")

    dst_root = tmp_path / "dst"
    dst_root.mkdir()
    dst = dst_root / "folder"
    dst.mkdir()
    (dst / "a.txt").write_text("old", encoding="utf-8")

    item = PastePlanItem(
        index=0,
        src=Path(src),
        is_dir=True,
        action="copy",
        dst_default=Path(dst),
    )

    res = FileExecutor(ask_conflict=_answers(files={"a.txt": "rename"})).execute_plans([item], {})
    assert (dst / "a.txt").read_text(encoding="utf-8") == "old"
    renamed = [f for f in dst.iterdir() if f.name != "a.txt" and f.suffix == ".txt"]
    assert len(renamed) == 1
    assert renamed[0].read_text(encoding="utf-8") == "new"
    assert res and res[0].status == "ok"


def test_file_executor_merge_adds_new_files(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PastePlanItem

    src = tmp_path / "folder"
    src.mkdir()
    (src / "new.txt").write_text("added", encoding="utf-8")

    dst_root = tmp_path / "dst"
    dst_root.mkdir()
    dst = dst_root / "folder"
    dst.mkdir()
    (dst / "existing.txt").write_text("keep", encoding="utf-8")

    item = PastePlanItem(
        index=0,
        src=Path(src),
        is_dir=True,
        action="copy",
        dst_default=Path(dst),
    )

    res = FileExecutor(ask_conflict=_answers()).execute_plans([item], {})
    assert (dst / "existing.txt").read_text(encoding="utf-8") == "keep"
    assert (dst / "new.txt").read_text(encoding="utf-8") == "added"
    assert res and res[0].status == "ok"


def test_execute_item_case_rename(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    src = tmp_path / "hello.txt"
    src.write_text("content", encoding="utf-8")

    dst = tmp_path / "Hello.txt"
    res = FileExecutor(ask_conflict=_answers())._execute_item(src, dst, "cut", PasteDecision(mode="create"))
    assert res.status == "ok"
    actual = [f for f in tmp_path.iterdir() if f.suffix == ".txt"]
    assert len(actual) == 1
    assert actual[0].read_text(encoding="utf-8") == "content"


def test_a_failed_case_only_rename_is_logged(tmp_path, monkeypatch):
    from wafer.core.logs import AppLogger
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision, PastePlanItem

    src = tmp_path / "hello.txt"
    src.write_text("content", encoding="utf-8")
    warnings = []
    monkeypatch.setattr(AppLogger, "warning", lambda msg, *a, **kw: warnings.append(msg))

    def refuse(self, target):
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(Path, "rename", refuse)
    plan = PastePlanItem(index=0, src=src, is_dir=False, action="cut", dst_default=tmp_path / "Hello.txt")
    res = FileExecutor(ask_conflict=_answers()).execute_one(plan, PasteDecision(mode="create"))

    assert res.status == "error"
    assert len(warnings) == 1 and str(src) in warnings[0]


def test_execute_item_same_path_cut_noop(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    src = tmp_path / "a.txt"
    src.write_text("x", encoding="utf-8")

    res = FileExecutor(ask_conflict=_answers())._execute_item(src, src, "cut", PasteDecision(mode="create"))
    assert res.status == "skipped"
    assert src.exists()
    assert src.read_text(encoding="utf-8") == "x"


def _overwrite_plan(src, dst):
    from wafer.core.platform.file_operations import PastePlanItem

    return PastePlanItem(index=0, src=src, is_dir=src.is_dir(), action="copy", dst_default=dst)


def test_overwrite_cancelled_before_copy_keeps_the_old_file(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    src = tmp_path / "src" / "a.txt"
    src.parent.mkdir()
    src.write_text("new", encoding="utf-8")
    dst = tmp_path / "a.txt"
    dst.write_text("old", encoding="utf-8")

    res = FileExecutor(ask_conflict=_answers(), cancel_check=lambda: True).execute_one(_overwrite_plan(src, dst), PasteDecision(mode="create"))

    assert res.error == "cancelled"
    assert dst.read_text(encoding="utf-8") == "old"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.txt", "src"]


def test_overwrite_with_unreadable_source_keeps_the_old_file(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    dst = tmp_path / "a.txt"
    dst.write_text("old", encoding="utf-8")

    res = FileExecutor(ask_conflict=_answers())._execute_item(tmp_path / "missing" / "a.txt", dst, "copy", PasteDecision(mode="create"))

    assert res.status == "error"
    assert dst.read_text(encoding="utf-8") == "old"
    assert [p.name for p in tmp_path.iterdir()] == ["a.txt"]


def test_overwrite_replaces_the_file(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    src = tmp_path / "src" / "a.txt"
    src.parent.mkdir()
    src.write_text("new", encoding="utf-8")
    dst = tmp_path / "a.txt"
    dst.write_text("old", encoding="utf-8")

    res = FileExecutor(ask_conflict=_answers()).execute_one(_overwrite_plan(src, dst), PasteDecision(mode="create"))

    assert res.status == "ok"
    assert dst.read_text(encoding="utf-8") == "new"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.txt", "src"]


def test_overwrite_never_replaces_a_folder_with_a_file(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    src = tmp_path / "src" / "export"
    src.parent.mkdir()
    src.write_text("file", encoding="utf-8")
    folder = tmp_path / "export"
    folder.mkdir()
    (folder / "keep.txt").write_text("keep", encoding="utf-8")

    res = FileExecutor(ask_conflict=_answers()).execute_one(_overwrite_plan(src, folder), PasteDecision(mode="create"))

    assert res.status == "ok"
    assert (folder / "keep.txt").read_text(encoding="utf-8") == "keep"
    assert Path(res.dst) != folder
    assert Path(res.dst).read_text(encoding="utf-8") == "file"


def test_merge_overwrite_keeps_a_folder_that_shares_a_file_name(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    src = tmp_path / "src" / "d"
    src.mkdir(parents=True)
    (src / "x").write_text("file", encoding="utf-8")
    dst = tmp_path / "d"
    (dst / "x").mkdir(parents=True)
    (dst / "x" / "keep.txt").write_text("keep", encoding="utf-8")

    res = FileExecutor(ask_conflict=_answers())._execute_item(src, dst, "copy", PasteDecision(mode="create"))

    assert res.status == "ok"
    assert (dst / "x" / "keep.txt").read_text(encoding="utf-8") == "keep"
    assert sorted(p.name for p in dst.iterdir()) == ["x", "x (2)"]


def test_merge_cancel_keeps_every_destination_file(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    src = tmp_path / "src" / "d"
    src.mkdir(parents=True)
    dst = tmp_path / "d"
    dst.mkdir()
    for i in range(3):
        (src / f"f{i}").write_text(f"new{i}", encoding="utf-8")
        (dst / f"f{i}").write_text(f"old{i}", encoding="utf-8")
    copies = []

    executor = FileExecutor(progress_callback=copies.append, cancel_check=lambda: len(copies) >= 1, ask_conflict=_answers())
    res = executor._execute_item(src, dst, "copy", PasteDecision(mode="create"))

    assert res.error == "cancelled"
    assert sorted(p.name for p in dst.iterdir()) == ["f0", "f1", "f2"]
    assert [(dst / f"f{i}").read_text(encoding="utf-8") for i in range(3)] == ["new0", "old1", "old2"]


def _album(root, files, text):
    root.mkdir(parents=True)
    for name in files:
        (root / name).write_text(f"{text} {name}", encoding="utf-8")
    return {name: f"{text} {name}" for name in files}


def _contents(*roots):
    found = {}
    for root in roots:
        for p in root.rglob("*") if root.exists() else ():
            if p.is_file():
                found.setdefault(p.read_text(encoding="utf-8"), []).append(p)
    return found


def _assert_nothing_lost(originals, *roots):
    found = _contents(*roots)
    missing = [text for text in originals.values() if text not in found]
    assert missing == []


windows_only = pytest.mark.skipif(sys.platform != "win32", reason="an open file blocks rename and delete only on Windows")


@windows_only
def test_merging_a_moved_folder_with_an_open_file_loses_nothing(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    src = tmp_path / "src" / "album"
    dst = tmp_path / "dst" / "album"
    originals = {**_album(src, ["a.txt", "b.txt", "c.txt"], "new"), **_album(dst, ["old.txt"], "old")}

    with open(src / "b.txt", "rb"):
        res = FileExecutor(ask_conflict=_answers())._execute_item(src, dst, "cut", PasteDecision(mode="create"))

    assert res.status == "error"
    _assert_nothing_lost(originals, src, dst)
    assert "b.txt" in [p.name for p in src.iterdir()]
    assert sorted(p.name for p in dst.parent.iterdir()) == ["album"]


@windows_only
def test_overwrite_move_of_an_open_file_loses_nothing(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    src = tmp_path / "src" / "a.txt"
    src.parent.mkdir()
    src.write_text("new", encoding="utf-8")
    dst = tmp_path / "dst" / "a.txt"
    dst.parent.mkdir()
    dst.write_text("old", encoding="utf-8")

    with open(src, "rb"):
        res = FileExecutor(ask_conflict=_answers())._execute_item(src, dst, "cut", PasteDecision(mode="create"))

    assert res.status == "error"
    assert src.read_text(encoding="utf-8") == "new"
    assert dst.read_text(encoding="utf-8") == "old"
    assert [p.name for p in dst.parent.iterdir()] == ["a.txt"]


def test_create_saves_under_a_new_name_when_the_destination_appeared(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    src = tmp_path / "src" / "a.txt"
    src.parent.mkdir()
    src.write_text("new", encoding="utf-8")
    dst = tmp_path / "a.txt"
    dst.write_text("appeared", encoding="utf-8")

    res = FileExecutor()._execute_item(src, dst, "cut", PasteDecision(mode="create"))

    assert res.status == "ok"
    assert dst.read_text(encoding="utf-8") == "appeared"
    assert Path(res.dst).read_text(encoding="utf-8") == "new"


def test_no_decision_pastes_and_keeps_an_existing_file(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PastePlanItem

    src = tmp_path / "src" / "a.txt"
    src.parent.mkdir()
    src.write_text("data", encoding="utf-8")
    dst = tmp_path / "a.txt"
    dst.write_text("existing", encoding="utf-8")
    plan = PastePlanItem(index=0, src=src, is_dir=False, action="copy", dst_default=dst)

    res = FileExecutor().execute_plans([plan], decisions={})

    assert res[0].status == "ok"
    assert dst.read_text(encoding="utf-8") == "existing"
    assert Path(res[0].dst).read_text(encoding="utf-8") == "data"


def test_a_nested_merge_conflict_is_asked_where_it_is_found(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PastePlanItem

    src = tmp_path / "src_dir"
    dst = tmp_path / "dst_dir"
    (src / "sub").mkdir(parents=True)
    (dst / "sub").mkdir(parents=True)
    (src / "sub" / "nested.txt").write_text("src", encoding="utf-8")
    (dst / "sub" / "nested.txt").write_text("dst", encoding="utf-8")
    asked = []

    def ask(conflict):
        asked.append(conflict)
        return "merge" if conflict.folders else "skip"

    plan = PastePlanItem(index=0, src=src, is_dir=True, action="copy", dst_default=dst)
    res = FileExecutor(ask_conflict=ask).execute_plans([plan], {})

    assert res[0].status == "ok"
    assert [(c.dst, c.in_merge, c.selected_item) for c in asked if not c.folders] == [(dst / "sub" / "nested.txt", True, False)]
    assert (dst / "sub" / "nested.txt").read_text(encoding="utf-8") == "dst"


def test_create_never_merges_into_a_folder_that_appeared(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    src = tmp_path / "src" / "d"
    _album(src, ["x.txt"], "new")
    dst = tmp_path / "d"
    _album(dst, ["x.txt"], "appeared")

    res = FileExecutor()._execute_item(src, dst, "copy", PasteDecision(mode="create"))

    assert res.status == "ok"
    assert (dst / "x.txt").read_text(encoding="utf-8") == "appeared x.txt"
    assert (Path(res.dst) / "x.txt").read_text(encoding="utf-8") == "new x.txt"


def test_create_moves_to_a_free_destination_and_renames_by_case(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    src = tmp_path / "Photo.PNG"
    src.write_text("x", encoding="utf-8")

    res = FileExecutor()._execute_item(src, tmp_path / "photo.png", "cut", PasteDecision(mode="create"))

    assert res.status == "ok"
    assert [p.name for p in tmp_path.iterdir()] == ["photo.png"]


def test_remote_create_never_replaces_a_file_that_appeared(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    plan = _remote_plan(tmp_path, b"new", binary=True)
    (tmp_path / "image.png").write_bytes(b"appeared")

    res = FileExecutor().execute_one(plan, PasteDecision(mode="create"))

    assert res.status == "ok"
    assert (tmp_path / "image.png").read_bytes() == b"appeared"
    assert Path(res.dst).read_bytes() == b"new"


class _FakeResponse:
    def __init__(self, status_code, chunks=()):
        self.status_code = status_code
        self._chunks = chunks

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def iter_content(self, chunk_size):
        yield from self._chunks


def _remote_plan(tmp_path, source, *, binary=False):
    from wafer.core.platform.file_operations import DropPlanItem
    from wafer.qt.transfer.dragparser import ParsedItem

    dst = tmp_path / "image.png"
    item = ParsedItem(source=source, name=dst.name, is_binary=binary, mime_type="" if binary else "url")
    return DropPlanItem(index=0, src=None, name=dst.name, is_dir=False, action="copy", dst_default=dst, parsed_item=item)


def test_remote_overwrite_keeps_the_old_file_when_the_download_fails(tmp_path, monkeypatch):
    import requests

    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    (tmp_path / "image.png").write_bytes(b"old")
    monkeypatch.setattr(requests.Session, "get", lambda self, url, **kw: _FakeResponse(403))

    res = FileExecutor(ask_conflict=_answers()).execute_one(_remote_plan(tmp_path, "https://example.com/image.png"), PasteDecision(mode="create"))

    assert res.status == "error"
    assert (tmp_path / "image.png").read_bytes() == b"old"
    assert [p.name for p in tmp_path.iterdir()] == ["image.png"]


def test_remote_overwrite_replaces_the_file_after_download(tmp_path, monkeypatch):
    import requests

    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    (tmp_path / "image.png").write_bytes(b"old")
    monkeypatch.setattr(requests.Session, "get", lambda self, url, **kw: _FakeResponse(200, [b"ne", b"w"]))

    res = FileExecutor(ask_conflict=_answers()).execute_one(_remote_plan(tmp_path, "https://example.com/image.png"), PasteDecision(mode="create"))

    assert res.status == "ok"
    assert (tmp_path / "image.png").read_bytes() == b"new"
    assert [p.name for p in tmp_path.iterdir()] == ["image.png"]


def test_remote_drop_failure_mid_download_leaves_no_partial_file(tmp_path, monkeypatch):
    import requests

    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    def broken_chunks():
        yield b"half"
        raise requests.ConnectionError("reset")

    monkeypatch.setattr(requests.Session, "get", lambda self, url, **kw: _FakeResponse(200, broken_chunks()))

    res = FileExecutor(ask_conflict=_answers()).execute_one(_remote_plan(tmp_path, "https://example.com/image.png"), PasteDecision(mode="create"))

    assert res.status == "error"
    assert list(tmp_path.iterdir()) == []


def _held_briefly_on_first_publish(monkeypatch, pick_held, publish="replace"):
    real_publish = getattr(os, publish)
    attempts = []

    def held_once(src, dst):
        attempts.append(src)
        if len(attempts) == 1:
            with open(pick_held(src, dst), "rb"):
                real_publish(src, dst)
        real_publish(src, dst)

    monkeypatch.setattr(os, publish, held_once)
    return attempts


@windows_only
def test_a_drop_waits_while_another_program_reads_the_unfinished_file(tmp_path, monkeypatch):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    attempts = _held_briefly_on_first_publish(monkeypatch, lambda src, dst: src, publish="rename")

    res = FileExecutor().execute_one(_remote_plan(tmp_path, b"new", binary=True), PasteDecision(mode="create"))

    assert res.status == "ok"
    assert len(attempts) > 1
    assert [p.name for p in tmp_path.iterdir()] == ["image.png"]
    assert (tmp_path / "image.png").read_bytes() == b"new"


@windows_only
def test_an_overwrite_waits_while_another_program_reads_the_old_file(tmp_path, monkeypatch):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    src = tmp_path / "src" / "a.txt"
    src.parent.mkdir()
    src.write_text("new", encoding="utf-8")
    dst = tmp_path / "dst" / "a.txt"
    dst.parent.mkdir()
    dst.write_text("old", encoding="utf-8")
    attempts = _held_briefly_on_first_publish(monkeypatch, lambda src, dst: dst)

    res = FileExecutor(ask_conflict=_answers())._execute_item(src, dst, "copy", PasteDecision(mode="create"))

    assert res.status == "ok", (res.error, attempts)
    assert len(attempts) > 1
    assert [p.name for p in dst.parent.iterdir()] == ["a.txt"]
    assert dst.read_text(encoding="utf-8") == "new"


def _copy_tree(tmp_path):
    src = tmp_path / "src" / "album"
    (src / "sub").mkdir(parents=True)
    (src / "a.png").write_bytes(b"a")
    (src / "sub" / "b.png").write_bytes(b"b")
    return src, tmp_path / "dst" / "album"


@pytest.mark.parametrize("folder", [False, True], ids=["file", "folder"])
def test_a_copy_is_never_visible_under_its_name_while_written(tmp_path, monkeypatch, folder):
    import shutil

    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    src, dst = _copy_tree(tmp_path)
    if not folder:
        src, dst = src / "a.png", dst.parent / "a.png"
    dst.parent.mkdir(parents=True, exist_ok=True)
    written = []
    real_copy2 = shutil.copy2

    def copy2(source, target, **kwargs):
        final = Path(target).with_name(Path(target).name.rsplit(".", 2)[0])
        written.append((is_staging_file(target), final.exists()))
        return real_copy2(source, target, **kwargs)

    monkeypatch.setattr(shutil, "copy2", copy2)
    res = FileExecutor()._execute_item(src, dst, "copy", PasteDecision(mode="create"))

    assert res.status == "ok"
    assert written and all(staged and not visible for staged, visible in written)
    assert not [p for p in dst.parent.rglob("*") if is_staging_file(p)]


def test_a_file_that_appears_during_a_copy_is_not_overwritten(tmp_path, monkeypatch):
    import shutil

    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    src = tmp_path / "a.png"
    src.write_bytes(b"new")
    dst = tmp_path / "dst" / "a.png"
    dst.parent.mkdir()
    real_copy2 = shutil.copy2

    def copy2_then_someone_saves(source, target, **kwargs):
        real_copy2(source, target, **kwargs)
        dst.write_bytes(b"someone else's")

    monkeypatch.setattr(shutil, "copy2", copy2_then_someone_saves)
    res = FileExecutor()._execute_item(src, dst, "copy", PasteDecision(mode="create"))

    assert res.status == "error"
    assert dst.read_bytes() == b"someone else's"
    assert [p.name for p in dst.parent.iterdir()] == ["a.png"]


def test_a_copy_that_fails_midway_leaves_no_partial_file(tmp_path, monkeypatch):
    import shutil

    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    src, dst = _copy_tree(tmp_path)
    real_copy2 = shutil.copy2

    def copy2_fails_on_b(source, target, **kwargs):
        real_copy2(source, target, **kwargs)
        if Path(source).name == "b.png":
            raise OSError("disk full")

    monkeypatch.setattr(shutil, "copy2", copy2_fails_on_b)
    res = FileExecutor()._execute_item(src, dst, "copy", PasteDecision(mode="create"))

    assert res.status == "error"
    assert (dst / "a.png").read_bytes() == b"a"
    assert not (dst / "sub" / "b.png").exists()
    assert not [p for p in dst.rglob("*") if is_staging_file(p)]


@windows_only
def test_a_drop_that_stays_blocked_fails_and_names_the_leftover(tmp_path, monkeypatch):
    from wafer.core.common import atomic_file
    from wafer.core.logs import AppLogger
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    monkeypatch.setattr(atomic_file, "_IN_USE_TIMEOUT", 0.0)
    warnings = []
    monkeypatch.setattr(AppLogger, "warning", lambda msg, *a, **kw: warnings.append(msg))
    real_rename = os.rename
    handles = []

    def rename_while_held(src, dst):
        handles.append(open(src, "rb"))
        real_rename(src, dst)

    monkeypatch.setattr(os, "rename", rename_while_held)
    try:
        res = FileExecutor().execute_one(_remote_plan(tmp_path, b"new", binary=True), PasteDecision(mode="create"))
    finally:
        for handle in handles:
            handle.close()

    assert res.status == "error"
    (leftover,) = tmp_path.iterdir()
    assert leftover.name.startswith("image.png.") and is_staging_file(leftover)
    assert any(leftover.name in w for w in warnings)


def test_binary_drop_skip_and_rename(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    (tmp_path / "image.png").write_bytes(b"old")
    plan = _remote_plan(tmp_path, b"new", binary=True)

    skipped = FileExecutor().execute_one(plan, PasteDecision(mode="skip"))
    renamed = FileExecutor().execute_one(plan, PasteDecision(mode="rename"))

    assert skipped.status == "skipped"
    assert renamed.status == "ok"
    assert (tmp_path / "image.png").read_bytes() == b"old"
    assert Path(renamed.dst).read_bytes() == b"new"


@pytest.fixture
def debug_profile(monkeypatch, tmp_path):
    import wafer.core.common.paths as paths
    from wafer.core.common.paths import scratch_root
    from wafer.core.common.profile import current_profile

    root = str(tmp_path / "appdata")

    class _TmpPlatformDirs:
        def __init__(self, appname=None):
            self.user_data_dir = root
            self.user_config_dir = root

    monkeypatch.setattr(paths, "PlatformDirs", _TmpPlatformDirs)
    sample = tmp_path / "sample"
    sample.mkdir()
    monkeypatch.setenv("WAFER_DEBUG_SAMPLE_ROOT", str(sample))
    monkeypatch.setattr(sys, "argv", ["main.py", "--profile", "debug-fo"])
    current_profile.cache_clear()
    scratch = scratch_root("debug-fo")
    scratch.mkdir(parents=True, exist_ok=True)
    yield sample, scratch
    current_profile.cache_clear()


def test_delete_to_trash_refuses_sample_in_profile(debug_profile):
    from wafer.core.platform.file_operations import delete_to_trash

    sample, _ = debug_profile
    target = sample / "keep.txt"
    target.write_text("x", encoding="utf-8")
    results = delete_to_trash([target])
    assert [r.status for r in results] == ["error"]
    assert target.exists()


def test_paste_into_scratch_is_allowed_in_profile(debug_profile):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision, PastePlanItem

    sample, scratch = debug_profile
    src = sample / "a.txt"
    src.write_text("x", encoding="utf-8")
    dst = scratch / "a.txt"
    plan = PastePlanItem(index=0, src=src, is_dir=False, action="copy", dst_default=dst)
    results = FileExecutor(ask_conflict=_answers()).execute_plans([plan], {0: PasteDecision(mode="create")})
    assert results[0].status == "ok"
    assert dst.read_text(encoding="utf-8") == "x"


def test_paste_outside_scratch_is_refused_in_profile(debug_profile, tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision, PastePlanItem

    sample, scratch = debug_profile
    src = scratch / "a.txt"
    src.write_text("x", encoding="utf-8")
    copy_dst = sample / "copied.txt"
    cut_plan = PastePlanItem(index=1, src=sample / "b.txt", is_dir=False, action="cut", dst_default=scratch / "b.txt")
    (sample / "b.txt").write_text("y", encoding="utf-8")
    copy_plan = PastePlanItem(index=0, src=src, is_dir=False, action="copy", dst_default=copy_dst)
    results = FileExecutor(ask_conflict=_answers()).execute_plans([copy_plan, cut_plan], {0: PasteDecision(mode="create"), 1: PasteDecision(mode="create")})
    assert [r.status for r in results] == ["error", "error"]
    assert not copy_dst.exists()
    assert (sample / "b.txt").exists()


def test_file_operations_unchanged_without_profile(tmp_path):
    from wafer.core.platform.file_operations import FileExecutor, PasteDecision, PastePlanItem

    src = tmp_path / "a.txt"
    src.write_text("x", encoding="utf-8")
    plan = PastePlanItem(index=0, src=src, is_dir=False, action="copy", dst_default=tmp_path / "b.txt")
    assert FileExecutor(ask_conflict=_answers()).execute_plans([plan], {0: PasteDecision(mode="create")})[0].status == "ok"


def test_remote_drop_outside_scratch_is_refused_in_profile(debug_profile, monkeypatch):
    import requests

    from wafer.core.platform.file_operations import FileExecutor, PasteDecision

    sample, scratch = debug_profile
    monkeypatch.setattr(requests.Session, "get", lambda self, url, **kw: _FakeResponse(200, [b"new"]))

    refused = FileExecutor(ask_conflict=_answers()).execute_one(_remote_plan(sample, "https://example.com/image.png"), PasteDecision(mode="create"))
    allowed = FileExecutor(ask_conflict=_answers()).execute_one(_remote_plan(scratch, "https://example.com/image.png"), PasteDecision(mode="create"))

    assert refused.status == "error"
    assert not (sample / "image.png").exists()
    assert allowed.status == "ok"
    assert (scratch / "image.png").read_bytes() == b"new"
