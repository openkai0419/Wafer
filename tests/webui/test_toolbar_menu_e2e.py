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
    page.select_option("#contained-order", "grouped")
    _wait_idle(page)
    assert page.locator(POPUP_SHOWN).count() == 1


def test_menu_stays_inside_a_narrow_screen(ready_page):
    page = ready_page
    page.set_viewport_size({"width": 375, "height": 700})
    _open_menu(page)
    left, right, width = page.evaluate(
        "() => { const r = document.getElementById('toolbar-menu-popup').getBoundingClientRect(); return [r.left, r.right, innerWidth]; }"
    )
    assert left >= 0
    assert right <= width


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
