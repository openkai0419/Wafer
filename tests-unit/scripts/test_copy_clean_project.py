from scripts import copy_clean_project


def test_clean_copy_has_wiki_sources_but_not_shots_site_shoot_or_checked(tmp_path, monkeypatch):
    src, dst = tmp_path / "src", tmp_path / "dst"
    files = [
        "_wiki/pages/ja/a.md",
        "_wiki/media/a.webp",
        "_wiki/shots/a.png",
        "_wiki/site/a.html",
        "_wiki/checked/pages/a.json",
        "_wiki/checked/start.json",
        "_wiki/tools/wikitools/shoot/app.py",
        "_wiki/tools/wikitools/site.py",
        "tests-unit/_wiki/tools/test_shoot.py",
        "tests-unit/_wiki/tools/test_site.py",
    ]
    for name in files:
        (src / name).parent.mkdir(parents=True, exist_ok=True)
        (src / name).write_bytes(b"x")
    monkeypatch.setattr(copy_clean_project, "ROOT", src)

    copy_clean_project.copy_clean(dst)

    copied = {p.relative_to(dst / "_wiki").as_posix() for p in (dst / "_wiki").rglob("*") if p.is_file()}
    assert copied == {"pages/ja/a.md", "media/a.webp", "tools/wikitools/site.py"}
    tests = {p.relative_to(dst / "tests-unit").as_posix() for p in (dst / "tests-unit").rglob("*") if p.is_file()}
    assert tests == {"_wiki/tools/test_site.py"}


def test_clean_copy_has_what_the_debug_profile_and_the_tests_need(tmp_path, monkeypatch):
    src, dst = tmp_path / "src", tmp_path / "dst"
    needed = ["main.py", "main.bat", "conftest.py", "debug/agent.py", "test_support/app_data.py", "tests-unit/test_main.py"]
    for name in [*needed, "debug/__pycache__/agent.cpython-311.pyc", "test_support/left.db"]:
        (src / name).parent.mkdir(parents=True, exist_ok=True)
        (src / name).write_bytes(b"x")
    monkeypatch.setattr(copy_clean_project, "ROOT", src)

    copy_clean_project.copy_clean(dst)

    assert {p.relative_to(dst).as_posix() for p in dst.rglob("*") if p.is_file()} == set(needed)
