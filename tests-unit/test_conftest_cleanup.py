import pytest

def test_record_cleanup_error_keeps_message_and_logs(monkeypatch):
    import conftest

    messages = []
    previous = list(conftest._cleanup_errors)
    conftest._cleanup_errors.clear()
    monkeypatch.setattr(conftest, "debug_non_recursive", lambda text: messages.append(text))

    try:
        conftest._record_cleanup_error("cleanup step", RuntimeError("failed"))
        assert conftest._cleanup_errors == ["cleanup step: failed"]
        assert messages == ["[test cleanup] cleanup step: failed"]
    finally:
        conftest._cleanup_errors[:] = previous


def test_remove_links_under_deletes_links_but_not_their_targets(tmp_path):
    import _winapi

    import conftest

    target = tmp_path / "target"
    target.mkdir()
    (target / "keep.txt").write_text("keep", encoding="utf-8")
    basetemp = tmp_path / "base"
    basetemp.mkdir()
    _winapi.CreateJunction(str(target), str(basetemp / "current"))
    conftest._remove_links_under(basetemp)
    assert not (basetemp / "current").exists() and (target / "keep.txt").read_text(encoding="utf-8") == "keep"


def test_remove_links_under_deletes_file_symlinks(tmp_path):
    import conftest

    target = tmp_path / "target.txt"
    target.write_text("keep", encoding="utf-8")
    basetemp = tmp_path / "base"
    basetemp.mkdir()
    try:
        (basetemp / "file_link.txt").symlink_to(target)
    except OSError:
        pytest.skip("symlinks need privilege")
    conftest._remove_links_under(basetemp)
    assert not (basetemp / "file_link.txt").is_symlink() and target.read_text(encoding="utf-8") == "keep"


def test_teardown_hook_removes_links_a_test_left_in_its_tmp_path(tmp_path):
    import types

    import _winapi

    import conftest

    work, sibling = tmp_path / "work", tmp_path / "sibling"
    (work / "sub").mkdir(parents=True)
    sibling.mkdir()
    (work / "keep.txt").write_text("keep", encoding="utf-8")
    (sibling / "keep.txt").write_text("keep", encoding="utf-8")
    _winapi.CreateJunction(str(sibling), str(work / "link"))
    _winapi.CreateJunction(str(sibling), str(work / "sub" / "link"))
    hook = conftest.pytest_runtest_teardown(types.SimpleNamespace(funcargs={"tmp_path": work}))
    next(hook)
    with pytest.raises(StopIteration):
        next(hook)
    assert not (work / "link").exists() and not (work / "sub" / "link").exists()
    assert (work / "keep.txt").exists() and (sibling / "keep.txt").exists()


def test_clear_basetemp_removes_links_and_paths_longer_than_260_characters(tmp_path):
    import _winapi

    import conftest
    from scripts.worktree import long_path

    target = tmp_path / "target"
    target.mkdir()
    (target / "keep.txt").write_text("keep", encoding="utf-8")
    basetemp = tmp_path / "base"
    deep = basetemp / ("a" * 120) / ("b" * 120) / ("c" * 120)
    long_path(deep).mkdir(parents=True)
    _winapi.CreateJunction(str(target), str(basetemp / "loop"))
    conftest._clear_basetemp(basetemp)
    assert not basetemp.exists() and (target / "keep.txt").read_text(encoding="utf-8") == "keep"


def test_teardown_hook_skips_items_without_funcargs():
    import types

    import conftest

    hook = conftest.pytest_runtest_teardown(types.SimpleNamespace(nodeid="spec.yaml::case"))
    next(hook)
    with pytest.raises(StopIteration):
        next(hook)
