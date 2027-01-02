# ruff: noqa: RUF001
# What check, stale and confirm tell is Japanese, so full-width parentheses are the point.

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(1, str(ROOT / "_wiki" / "tools"))

from wafer.core.common.profile import PROFILE_ARG, TOOLS_PROFILE  # noqa: E402
from wikitools.lists import AppLists  # noqa: E402
from wikitools.parts import WikiError  # noqa: E402
from wikitools.site import build  # noqa: E402

NOTICE_PREFIX = "知らせ: "  # starts a line that check tells without failing


def run_build(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    out = (args.out or root / "site").resolve()
    try:
        site = build(root, out)
    except WikiError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    sys.stdout.write(f"built {len(site.pages)} pages, {len(site.index)} index rows -> {out}\n")
    return 0


def use_tools_profile() -> None:
    """Runs this process as the debug tools' profile, so its own logs stay out of the normal Wafer's data folder."""
    sys.argv += [PROFILE_ARG, TOOLS_PROFILE]


def read_app() -> AppLists:
    """The lists of the running app: a fresh debug app is started, read and stopped."""
    use_tools_profile()
    from wafer.core.logs import AppLogger
    from wikitools.lists import dump
    from wikitools.shoot.app import App

    AppLogger.set_role("wiki")
    with App.fresh(ROOT) as app:
        app.idle(database=None)
        return dump(app, ROOT)


def run_lists(args: argparse.Namespace) -> int:
    from debug.mcp_server import DebugError
    from wikitools.lists import LISTS_FILE, save

    root = args.root.resolve()
    try:
        lists = read_app()
    except DebugError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    save(root, lists)
    counts = f"{len(lists.commands)} commands, {len(lists.menus)} menu rows, {len(lists.panels)} panels, {len(lists.plugins)} plugins, {len(lists.extensions)} extensions"
    sys.stdout.write(f"{counts} -> {root / LISTS_FILE}\n")
    return 0


def run_shoot(args: argparse.Namespace) -> int:
    use_tools_profile()
    from debug.mcp_server import DebugError
    from wafer.core.logs import AppLogger
    from wikitools import shoot

    AppLogger.set_role("wiki")
    unknown = [page for page in args.pages if page not in shoot.PAGES]
    if unknown:
        sys.stderr.write(f"unknown pages {', '.join(unknown)}; use {', '.join(shoot.PAGES)}\n")
        return 1
    try:
        changed = shoot.run(args.pages or None, capture=not args.compose_only)
    except (DebugError, OSError, RuntimeError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    sys.stdout.write("".join(f"changed: {name}\n" for name in changed) or "no picture changed\n")
    return 0


def run_serve(args: argparse.Namespace) -> int:
    from wikitools.serve import serve

    root = args.root.resolve()
    serve(root, ROOT / ".temp" / "wiki-serve", args.port, browser=not args.no_browser, host=args.host)
    return 0


def use_utf8_output() -> None:
    """Findings contain characters a legacy console code page (cp932) cannot encode."""
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")


def run_check(args: argparse.Namespace) -> int:
    from wikitools import check
    from wikitools.changed import BASE, changed_pages
    from wikitools.lists import load, load_panels
    from wikitools.release import check_release

    root = args.root.resolve()
    out = ROOT / ".temp" / "wiki-check"
    live = None
    if args.release:
        from debug.mcp_server import DebugError

        try:
            live = read_app()
        except DebugError as exc:
            sys.stderr.write(f"{exc}\n")
            return 1
    try:
        site = build(root, out)
        only = None if args.all or args.release or root != ROOT / "_wiki" else changed_pages(ROOT, out, ROOT / ".temp" / "wiki-check-base")
        which = "every page" if only is None else f"{len(only)} pages changed since {BASE} and the pages linking to them (--all: every page)"
        sys.stderr.write("".join(f"{line}\n" for line in [f"browser: {which}", *(f"  {name}" for name in sorted(only or ()))]))
        findings = [
            *check.check_text(site, load_panels(root)),
            *check.check_theme_ids(site, root),
            *check.check_menu_names(site, load(root)),
            *check.check_plugins(site, load(root)),
            *check.check_media(site, root),
            *check.check_empty_media(root),
            *check.check_lists(root),
            *check.check_notes(root),
            *check.check_private(root),
            *check.check_related(out),
            *check.check_browser(out, only),
            *(check_release(ROOT, root, site, live) if live is not None else ()),
        ]
    except WikiError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    return report(findings)


def written_pages(root: Path) -> list[str]:
    """The pages of the wiki that are written (not stubs)."""
    from wikitools.check import is_written
    from wikitools.site import render

    site = render(root)
    return [page for page, body in site.pages.items() if is_written(body)]


def change_line(path: str, before: str, now: str) -> str:
    if not before:
        return f"  {path}: 新しいファイル（git show {now}）"
    if not now:
        return f"  {path}: 消えたファイル（git show {before}）"
    return f"  {path}: git diff {before} {now}"


def run_stale(args: argparse.Namespace) -> int:
    from wikitools import fresh
    from wikitools.code import watched_files
    from wikitools.lists import load, load_panels

    root = args.root.resolve()
    try:
        written, app, panels = written_pages(root), load(root), load_panels(root)
        files = watched_files(ROOT)
        pages, changed = fresh.stale_pages(ROOT, written, app, panels, files), fresh.stale_files(ROOT, files)
    except WikiError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    lines = []
    for item in pages:
        lines += [f"{item.name}: {item.why}", *(change_line(*change) for change in item.changes), ""]
    codes = fresh.page_codes(ROOT, written, app, panels)
    for item in changed:
        tied = fresh.pages_of(item.name, codes)
        lines += [f"{item.name}: {item.why}", *(change_line(*change) for change in item.changes), f"  ページ: {', '.join(tied) or 'なし'}", ""]
    lines.append(f"見直すページ {len(pages)}、見るファイル {len(changed)}")
    sys.stdout.write("".join(f"{line}\n" for line in lines))
    return 0


def run_confirm(args: argparse.Namespace) -> int:
    from wikitools import fresh
    from wikitools.lists import load, load_panels

    root = args.root.resolve()
    try:
        path = fresh.confirm(ROOT, args.name, args.reason, written_pages(root), load(root), load_panels(root))
    except WikiError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    sys.stdout.write(f"{path.relative_to(ROOT).as_posix()}\n")
    return 0


def report(findings: list) -> int:
    """Prints the broken rules, then the notices after NOTICE_PREFIX; only a broken rule fails the check."""
    errors = [f for f in findings if f.fails]
    notices = [f for f in findings if not f.fails]
    sys.stdout.write("".join(f"{f.page}: {f.rule}: {f.text}\n" for f in errors))
    sys.stdout.write("".join(f"{NOTICE_PREFIX}{f.page}: {f.rule}: {f.text}\n" for f in notices))
    return 1 if errors else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Wafer wiki tools")
    commands = parser.add_subparsers(dest="command", required=True)
    build_parser = commands.add_parser("build", help="build the site from _wiki")
    build_parser.add_argument("--root", type=Path, default=ROOT / "_wiki")
    build_parser.add_argument("--out", type=Path)
    build_parser.set_defaults(run=run_build)
    lists_parser = commands.add_parser("lists", help="read the panels, commands, plugins and extensions from the debug app into lists/app.json")
    lists_parser.add_argument("--root", type=Path, default=ROOT / "_wiki")
    lists_parser.set_defaults(run=run_lists)
    check_parser = commands.add_parser("check", help="check the pages against the agreed rules")
    check_parser.add_argument("--root", type=Path, default=ROOT / "_wiki")
    check_parser.add_argument("--all", action="store_true", help="open every page in the browser, not only the changed ones")
    check_parser.add_argument(
        "--release", action="store_true", help="--all, and stop on what the wiki has not caught up with: the running app's features, stubs and pages or files changed since checked"
    )
    check_parser.set_defaults(run=run_check)
    stale_parser = commands.add_parser("stale", help="list the pages to look at again and the files to look at, changed since they were checked")
    stale_parser.add_argument("--root", type=Path, default=ROOT / "_wiki")
    stale_parser.set_defaults(run=run_stale)
    confirm_parser = commands.add_parser("confirm", help="record that a page or a file was checked against the code of now")
    confirm_parser.add_argument("name", help="a page id, or a file's path from the repository's root")
    confirm_parser.add_argument("reason", help="what was fixed, or why nothing was, in one line")
    confirm_parser.add_argument("--root", type=Path, default=ROOT / "_wiki")
    confirm_parser.set_defaults(run=run_confirm)
    shoot_parser = commands.add_parser("shoot", help="shoot the debug app and compose the pictures of the pages (all when none is given)")
    shoot_parser.add_argument("pages", nargs="*")
    shoot_parser.add_argument("--compose-only", action="store_true", help="compose from the shots already taken")
    shoot_parser.set_defaults(run=run_shoot)
    serve_parser = commands.add_parser("serve", help="preview the site and reload the browser when the sources change")
    serve_parser.add_argument("--root", type=Path, default=ROOT / "_wiki")
    serve_parser.add_argument("--host", default="0.0.0.0", help="127.0.0.1: this PC only")
    serve_parser.add_argument("--port", type=int, default=8765)
    serve_parser.add_argument("--no-browser", action="store_true", help="only print the address")
    serve_parser.set_defaults(run=run_serve)
    use_utf8_output()
    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
