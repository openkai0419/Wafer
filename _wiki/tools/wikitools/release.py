# ruff: noqa: RUF001
# The rules are Japanese, so full-width parentheses are the point.

"""What only the release checks: the wiki has caught up with the app.

1. Every feature of the running app is in the wiki: the lists match the app, and each plugin type page's table lists the
   type's plugins with their extension and default.
2. No page is a stub and no command or option lacks its description (counted only, until every page is written).
3. No page or file changed since it was last checked (fresh)."""

from dataclasses import fields
from itertools import zip_longest
from pathlib import Path

from wikitools import fresh, lists, menus
from wikitools.check import RULE_UNDESCRIBED_COUNT, RULE_UNWRITTEN_COUNT, Finding, _text, _walk, is_written
from wikitools.code import watched_files
from wikitools.parts import Node, parse
from wikitools.site import Site

STOP_UNWRITTEN = False  # True once every page is written: stubs and missing descriptions then fail the release
PLUGINS_SECTION = "plugins"
BUILTIN = "組み込み"
DEFAULTS = {True: "オン", False: "オフ"}
ALWAYS_ON = "いつもオン"
RULE_LISTS_OLD = "一覧が今のアプリと違う（scripts/wiki.py lists で読み直す）"
RULE_TABLE_MISSING = "種類のページの表に無いプラグイン"
RULE_TABLE_EXTRA = "アプリに無いプラグインの行"
RULE_TABLE_WRONG = "表の拡張機能・初期設定がアプリと違う"
RULE_STALE_PAGE = "見直していないページ（scripts/wiki.py stale）"
RULE_STALE_FILE = "見ていないファイル（scripts/wiki.py stale）"
RULE_UNTIED = "どのコードとも結び付いていないページ"
RULE_UNWRITTEN = "準備中のページ"
RULE_UNDESCRIBED = "説明の無いコマンド・オプション"


def check_lists_current(saved: lists.AppLists, live: lists.AppLists) -> list[Finding]:
    """The lists the wiki was built from are those of the running app: one finding per list that differs, naming its
    first differing item as the app has it (or as the lists have it, when the app has no such item)."""
    found = []
    for item in fields(lists.AppLists):
        pairs = [(old, new) for old, new in zip_longest(getattr(saved, item.name), getattr(live, item.name)) if old != new]
        if pairs:
            old, new = pairs[0]
            found.append(Finding("lists", RULE_LISTS_OLD, f"{item.name}: {str(old if new is None else new)[:80]}"))
    return found


def table_rows(body) -> dict[str, tuple[str, str]]:
    """Plugin name -> (extension or 組み込み, default) of the rows of the table under the heading {#plugins}."""
    rows = {}
    for node, _ in _walk(parse(body.html)):
        if node.tag == "section" and node.get("id") == PLUGINS_SECTION:
            for row, above in _walk(node.children):
                if row.tag == "tr" and not any(a.tag == "thead" for a in above):
                    cells = [_text(c).strip() for c in row.children if isinstance(c, Node) and c.tag in ("th", "td")]
                    if len(cells) >= 3:
                        rows[cells[0]] = (cells[1], cells[2])
    return rows


def check_plugin_tables(site: Site, app: lists.AppLists) -> list[Finding]:
    """Each written plugin type page lists the type's plugins in its table, with their extension and default."""
    found = []
    for kind in lists.KINDS:
        page = lists.KIND_PAGE.format(kind)
        body = site.pages.get(page)
        if body is None or not is_written(body):
            continue
        rows = table_rows(body)
        wanted = {p["name"]: (p["extension"] or BUILTIN, DEFAULTS[p["enabled"]] if p["extension"] else ALWAYS_ON) for p in app.plugins if p["kind"] == kind}
        found += [Finding(page, RULE_TABLE_MISSING, name) for name in wanted if name not in rows]
        found += [Finding(page, RULE_TABLE_EXTRA, name) for name in rows if name not in wanted]
        found += [Finding(page, RULE_TABLE_WRONG, f"{name}: {' / '.join(rows[name])} → {' / '.join(want)}") for name, want in wanted.items() if name in rows and rows[name] != want]
    return found


def undescribed(root: Path, app: lists.AppLists) -> list[str]:
    """The commands, submenus and options of the command pages with no description or an empty one."""
    notes = lists.load_notes(root, app)
    params = {entry["id"]: [p["name"] for p in entry.get("params", [])] for entry in app.commands}
    found = []
    for page in lists.command_pages(app):
        page_notes = notes.get(page, lists.PageNotes(False, {}))
        for key in menus.wanted_keys(app, page):
            if not (page_notes.notes.get(key) or ("",))[0]:
                found.append(f"{page} {key}")
            options = page_notes.options.get(key, {})
            found += [f"{page} {key} {name}" for name in params.get(key, []) if not (options.get(name) or ("",))[0]]
    return found


def check_unwritten(root: Path, site: Site, app: lists.AppLists) -> list[Finding]:
    """The stubs and the missing descriptions: counted while STOP_UNWRITTEN is off, each a failure once it is on."""
    stubs = [page for page, body in site.pages.items() if not is_written(body)]
    missing = undescribed(root, app)
    if STOP_UNWRITTEN:
        return [Finding(page, RULE_UNWRITTEN, page) for page in stubs] + [Finding("commands", RULE_UNDESCRIBED, key) for key in missing]
    return [Finding("pages", RULE_UNWRITTEN_COUNT, str(len(stubs))), Finding("commands", RULE_UNDESCRIBED_COUNT, str(len(missing)))]


def check_fresh(repo: Path, site: Site, app: lists.AppLists, panels: list[dict]) -> list[Finding]:
    written = [page for page, body in site.pages.items() if is_written(body)]
    files = watched_files(repo)
    found = [Finding(item.name, RULE_STALE_PAGE, item.why) for item in fresh.stale_pages(repo, written, app, panels, files)]
    found += [Finding(item.name, RULE_STALE_FILE, item.why) for item in fresh.stale_files(repo, files)]
    found += [Finding(page, RULE_UNTIED, fresh.page_record_path(repo, page).relative_to(repo).as_posix()) for page in fresh.untied_pages(repo, written, app, panels)]
    return found


def check_release(repo: Path, root: Path, site: Site, live: lists.AppLists) -> list[Finding]:
    """The three gaps the release stops on (the normal check runs beside it)."""
    app, panels = lists.load(root), lists.load_panels(root)
    return [
        *check_lists_current(app, live),
        *check_plugin_tables(site, app),
        *check_unwritten(root, site, app),
        *check_fresh(repo, site, app, panels),
    ]
