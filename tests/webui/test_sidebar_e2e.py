def test_sidebar_toggle_persists_across_reload(ready_page):
    page = ready_page
    assert "collapsed" not in (page.get_attribute("#sidebar", "class") or "")

    page.click("#sidebar-toggle")
    page.wait_for_function("document.querySelector('#sidebar').classList.contains('collapsed')")

    page.reload()
    page.wait_for_function("document.querySelector('#sidebar').classList.contains('collapsed')")


def test_search_persists_across_reload(ready_page):
    page = ready_page
    page.fill("#search-input", "cat")
    page.press("#search-input", "Enter")
    page.wait_for_function("document.querySelector('#status').textContent.startsWith('2 ')")

    page.reload()
    page.wait_for_function("document.querySelector('#search-input').value === 'cat'")
    page.wait_for_function("document.querySelector('#status').textContent.startsWith('2 ')")


def test_thumb_size_persists_across_reload(ready_page):
    page = ready_page
    before = page.eval_on_selector("#grid-canvas .cell", "el => el.offsetHeight")
    page.click("#toolbar-menu")
    page.wait_for_selector("#toolbar-menu-popup:not(.hidden)")

    page.select_option("#thumb-size", "512")
    page.wait_for_function("h => document.querySelector('#grid-canvas .cell').offsetHeight > h", arg=before)

    page.keyboard.press("Escape")
    page.wait_for_selector("#toolbar-menu-popup.hidden", state="attached")

    page.reload()
    page.wait_for_function("h => (document.querySelector('#grid-canvas .cell')?.offsetHeight || 0) > h", arg=before)
    page.click("#toolbar-menu")
    assert page.input_value("#thumb-size") == "512"


def test_sidebar_toggle_tip_follows_its_state(ready_page):
    page = ready_page
    assert page.get_attribute("#sidebar-toggle", "title") == "hide sidebar"
    assert page.get_attribute("#sidebar-toggle", "aria-label") == "hide sidebar"

    page.click("#sidebar-toggle")
    page.wait_for_function("document.querySelector('#sidebar-toggle').title === 'show sidebar'")
    assert page.get_attribute("#sidebar-toggle", "aria-label") == "show sidebar"
