POPUP_SHOWN = "#toolbar-menu-popup:not(.hidden)"
POPUP_HIDDEN = "#toolbar-menu-popup.hidden"


def _wait_total(page, prefix):
    page.wait_for_function(f"document.querySelector('#status').textContent.startsWith('{prefix} ')")


def _wait_idle(page):
    page.wait_for_function("!document.getElementById('load-bar').classList.contains('busy')")


def _open_menu(page):
    page.click("#toolbar-menu")
    page.wait_for_selector(POPUP_SHOWN)


def _close_menu(page):
    page.keyboard.press("Escape")
    page.wait_for_selector(POPUP_HIDDEN, state="attached")


def _set_folder_scope(page, scope):
    _open_menu(page)
    page.select_option("#folder-scope", scope)
    _close_menu(page)


def _select_root_folder(page):
    page.locator(".folder-node").nth(1).locator("span").last.click()
    _wait_total(page, "5")


def test_menu_opens_and_closes_on_outside_click_and_escape(ready_page):
    page = ready_page
    _open_menu(page)
    page.click("#status")
    page.wait_for_selector(POPUP_HIDDEN, state="attached")

    _open_menu(page)
    _close_menu(page)


def test_changing_a_setting_keeps_the_menu_open(ready_page):
    page = ready_page
    _open_menu(page)
    page.click("#include-contained")
    _wait_idle(page)
    assert page.locator(POPUP_SHOWN).count() == 1


def test_a_click_outside_only_closes_the_menu(ready_page):
    page = ready_page
    page.set_viewport_size({"width": 900, "height": 300})
    page.wait_for_function("document.querySelector('#grid-scroll').scrollHeight > document.querySelector('#grid-scroll').clientHeight")
    _open_menu(page)
    page.click("#auto-scroll-toggle")
    cell = page.locator("#grid-canvas .cell").first.bounding_box()
    page.mouse.click(cell["x"] + 5, cell["y"] + 5)
    page.wait_for_selector(POPUP_HIDDEN, state="attached")
    assert page.locator("#viewer").is_hidden()
    assert page.inner_text("#auto-scroll-toggle") == "on"


def test_a_keyboard_press_works_after_a_right_click_closed_the_menu(ready_page):
    page = ready_page
    _open_menu(page)
    page.click("#status", button="right")
    page.wait_for_selector(POPUP_HIDDEN, state="attached")
    page.focus("#toolbar-menu")
    page.keyboard.press("Enter")
    page.wait_for_selector(POPUP_SHOWN, timeout=2000)


def test_a_click_outside_does_not_open_another_popup(ready_page):
    page = ready_page
    _open_menu(page)
    page.click("#key-picker")
    page.wait_for_selector(POPUP_HIDDEN, state="attached")
    assert page.locator("#key-popup").is_hidden()


def test_menu_stays_inside_a_narrow_screen(ready_page):
    page = ready_page
    page.set_viewport_size({"width": 375, "height": 700})
    _open_menu(page)
    left, right, width = page.evaluate(
        "() => { const r = document.getElementById('toolbar-menu-popup').getBoundingClientRect(); return [r.left, r.right, innerWidth]; }"
    )
    assert left >= 0
    assert right <= width


def test_open_menu_stays_inside_the_screen_after_a_resize(ready_page):
    page = ready_page
    page.set_viewport_size({"width": 1200, "height": 800})
    _open_menu(page)
    page.set_viewport_size({"width": 375, "height": 240})
    page.evaluate("new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))")
    left, right, bottom, width, height = page.evaluate(
        "() => { const r = document.getElementById('toolbar-menu-popup').getBoundingClientRect(); return [r.left, r.right, r.bottom, innerWidth, innerHeight]; }"
    )
    assert left >= 0
    assert right <= width
    assert bottom <= height


def test_saved_direct_only_shows_as_direct(ready_page):
    page = ready_page
    page.evaluate("const s = JSON.parse(localStorage.getItem('wafer.ui')) || {}; s.directOnly = true; localStorage.setItem('wafer.ui', JSON.stringify(s))")
    page.reload()
    page.wait_for_selector("#grid-canvas .cell")
    _open_menu(page)
    assert page.input_value("#folder-scope") == "direct"


def test_folder_scope_direct_drops_files_in_subfolders(ready_page):
    page = ready_page
    _select_root_folder(page)

    _set_folder_scope(page, "direct")
    _wait_total(page, "4")

    _set_folder_scope(page, "all")
    _wait_total(page, "5")


def test_folder_scope_is_ignored_for_all_files(ready_page):
    page = ready_page
    _set_folder_scope(page, "direct")
    _wait_idle(page)
    assert page.inner_text("#status").startswith("5 ")


def test_folder_scope_survives_a_reload(ready_page):
    page = ready_page
    _select_root_folder(page)
    _set_folder_scope(page, "direct")
    _wait_total(page, "4")

    page.reload()
    _wait_total(page, "4")
    _open_menu(page)
    assert page.input_value("#folder-scope") == "direct"


CONTAINED_EXCLUDED = {"name": "contained_files", "params": {"include": False}}


def _record_queries(page):
    bodies = []
    page.on("request", lambda r: bodies.append(r.post_data_json) if r.method == "POST" and "/api/query" in r.url else None)
    return bodies


def _set_include_contained(page, checked):
    _open_menu(page)
    page.set_checked("#include-contained", checked)
    _close_menu(page)


def test_excluding_contained_files_drops_archive_members_and_survives_reload(ready_page):
    page = ready_page
    bodies = _record_queries(page)
    _wait_total(page, "5")

    _set_include_contained(page, False)
    _wait_total(page, "4")
    assert CONTAINED_EXCLUDED in bodies[-1]["filters"]

    page.reload()
    _wait_total(page, "4")
    _open_menu(page)
    assert not page.is_checked("#include-contained")


def test_excluding_contained_files_combines_with_a_folder(ready_page):
    page = ready_page
    bodies = _record_queries(page)
    _select_root_folder(page)

    _set_include_contained(page, False)
    _wait_total(page, "4")
    names = [f["name"] for f in bodies[-1]["filters"]]
    assert "directory" in names
    assert CONTAINED_EXCLUDED in bodies[-1]["filters"]


def test_menu_scrolls_to_its_last_control_on_a_short_screen(ready_page):
    page = ready_page
    page.set_viewport_size({"width": 500, "height": 240})
    _open_menu(page)
    bottom, height = page.evaluate(
        "() => [document.getElementById('toolbar-menu-popup').getBoundingClientRect().bottom, innerHeight]"
    )
    assert bottom <= height
    page.click("#auto-scroll-speed-value")
