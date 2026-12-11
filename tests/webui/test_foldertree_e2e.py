def _expand_root(page):
    page.locator(".folder-node .expander").nth(1).click()
    page.wait_for_selector(".children:not(.hidden) .folder-node")


def test_folder_selection_filters(ready_page):
    page = ready_page
    _expand_root(page)

    page.click("text=sub")
    page.wait_for_function("document.querySelector('#status').textContent.startsWith('1 ')")


def test_all_files_restores_full_set(ready_page):
    page = ready_page
    _expand_root(page)
    page.click("text=sub")
    page.wait_for_function("document.querySelector('#status').textContent.startsWith('1 ')")

    page.click("text=(all files)")
    page.wait_for_function("document.querySelector('#status').textContent.startsWith('5 ')")


def _wait_total(page, prefix):
    page.wait_for_function(f"document.querySelector('#status').textContent.startsWith('{prefix} ')")


def test_expander_only_on_folders_with_children(ready_page):
    page = ready_page
    _expand_root(page)

    root = page.locator(".folder-node").nth(1)
    child = page.locator(".children:not(.hidden) .folder-node").first
    assert child.inner_text().strip() == "sub"
    assert root.locator(".expander .icon").count() == 1
    assert child.locator(".expander .icon").count() == 0


def test_a_missing_saved_folder_falls_back_to_all_files(ready_page):
    page = ready_page
    page.evaluate("const s = JSON.parse(localStorage.getItem('wafer.ui')) || {}; s.folder = 'Z:/missing'; localStorage.setItem('wafer.ui', JSON.stringify(s))")
    page.reload()
    _wait_total(page, "5")
    page.wait_for_function("document.querySelector('.folder-node.selected')?.textContent.trim() === '(all files)'")
    assert page.evaluate("JSON.parse(localStorage.getItem('wafer.ui')).folder") is None
