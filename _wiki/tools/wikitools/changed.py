"""The pages a branch changes from main_develop: the browser check opens only those and the pages that link to them."""

import re
import shutil
import subprocess
import tarfile
from io import BytesIO
from pathlib import Path

from wikitools.check import LIGHT_NAME, built_pages
from wikitools.parts import WikiError
from wikitools.site import build

BASE = "main_develop"
EVERY_PAGE = ("_wiki/theme/", "_wiki/tools/", "scripts/wiki.py", "wafer/plugin/kinds.py")  # the look, the check itself or the contents of every page changed
NOT_BUILT = ("_wiki/tools/wikitools/shoot/", "_wiki/checked/")  # the shooting scripts and the records of what was checked: no page shows them
BUILD_INPUTS = ("_wiki", "_resources/key_bindings/standard.json", "_resources/mouse_bindings/standard.json")
MEDIA = re.compile(r"media/[^\"'\s,)]+")
LINK = re.compile(r"href=\"([\w-]+)\.html")
MAIN = re.compile(r"<main\b.*</main>", re.S)
PAGER = re.compile(r"<nav class=\"pager\b.*?</nav>", re.S)  # names its neighbours from the contents only, which their text does not change


def git(repo: Path, *args: str, input: str | None = None) -> bytes:
    done = subprocess.run(["git", *args], cwd=repo, capture_output=True, check=False, input=None if input is None else input.encode())
    if done.returncode:
        raise WikiError(f"git {' '.join(args[:2])}: {done.stderr.decode(errors='replace').strip()}")
    return done.stdout


def _git_for_check(repo: Path, *args: str) -> bytes:
    try:
        return git(repo, *args)
    except WikiError as exc:
        raise WikiError(f"{exc} (--all checks every page without git)") from exc


def changed_files(repo: Path, base: str = BASE) -> tuple[str, list[str]]:
    """The commit this branch forked from `base`, and the files of the wiki changed since: committed, staged, in the
    working tree or new."""
    fork = _git_for_check(repo, "merge-base", base, "HEAD").decode().strip()
    paths = (*BUILD_INPUTS, *EVERY_PAGE, *(f":(exclude){path}" for path in NOT_BUILT))
    names = _git_for_check(repo, "diff", "-z", "--name-only", "--no-renames", fork, "--", *paths)
    names += _git_for_check(repo, "ls-files", "-z", "--others", "--exclude-standard", "--", *paths)
    return fork, sorted({name for name in names.decode().split("\0") if name})


def build_at(repo: Path, commit: str, work: Path) -> Path:
    """Builds the wiki as it was at `commit` with the tools of now, into work/site."""
    source = work / "source"
    if source.exists():
        shutil.rmtree(source)
    source.mkdir(parents=True)
    with tarfile.open(fileobj=BytesIO(_git_for_check(repo, "archive", commit, "--", *BUILD_INPUTS))) as archive:
        archive.extractall(source, filter="data")
    build(source / "_wiki", work / "site")
    return work / "site"


def loads(html: str) -> set[str]:
    """The media a built page may load, with the light names of each."""
    files = set(MEDIA.findall(html))
    return files | {LIGHT_NAME.sub(r"\1-light", file) for file in files}


def changed_pages(repo: Path, out: Path, work: Path, base: str = BASE) -> set[str] | None:
    """The built pages of `out` whose html or media differ from the wiki at the fork from `base`, and the pages whose
    text links to one of them. None when the theme or the tools changed: every page is checked then."""
    fork, files = changed_files(repo, base)
    if any(name.startswith(EVERY_PAGE) for name in files):
        return None
    if not files:
        return set()
    now = {name: path.read_text("utf-8") for name, path in built_pages(out).items()}
    before = built_pages(build_at(repo, fork, work))
    pages = {name for name, html in now.items() if name not in before or before[name].read_text("utf-8") != html}
    media = {name.removeprefix("_wiki/") for name in files if name.startswith("_wiki/media/")}
    pages |= {name for name, html in now.items() if loads(html) & media}
    linking = {name for name, html in now.items() if set(LINK.findall(PAGER.sub("", MAIN.search(html)[0]))) & pages}
    return pages | linking
