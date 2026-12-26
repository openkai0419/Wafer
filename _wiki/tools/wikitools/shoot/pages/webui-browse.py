"""Browsing in the WebUI: the screen with its parts numbered, the films of showing, the info, a folder, searching, sorting,
the slideshow, and the fingers on a phone."""

from wikitools.shoot import webfilm
from wikitools.shoot.app import App
from wikitools.shoot.compose import Move, Script, annotate, load, mouse_film, record
from wikitools.shoot.webfilm import PHONE, add_box, matted, on_phone, opened, point_in, ring, snap

SHOTS = ["web_screen", "web_show", "web_info", "web_folder", "web_search", "web_sort", "web_slideshow", "web_touch"]
SCREEN = (880, 560)
FOLDER = "2025 Mountains"
CELL = "#grid-canvas .cell"
PHOTO = f"{CELL}[title^='photo_']"  # the first photo: the folder begins with its animation and clips
# Each film starts in its own folder, so the pages do not repeat one screen.
SHOW, INFO, SORT, SLIDESHOW, TOUCH = "2024 Coast", "2025 City", "2024 Food", "2025 Home", "2025 Flowers"
SEARCH_SORT = "size"  # the search film starts in all files like the folder film, sorted otherwise
PICKED = "2023 Animals"  # the folder the film picks: its files do not lead the name order of all files, so the list plainly changes
WORD = "coast"  # the word the film searches for: a folder's name, so the files found are plainly alike
WAIT = webfilm.WAIT


def capture(app: App) -> None:
    screen(app)
    show(app)
    info(app)
    folder(app)
    search(app)
    sort(app)
    slideshow(app)
    touch(app)


def screen(app: App) -> None:
    with opened(app, SCREEN, folder=FOLDER) as page:
        snap(app, page, "web_screen", db="#db-select", tree="#folder-tree", find="#key-picker", search="#search-input", sort="#sort-select", order="#order-toggle", menu="#toolbar-menu", grid="#grid-scroll")


def cell(n: int, of: str = CELL) -> str:
    return f"{of} >> nth={n}"


def shown_photo(page) -> str:
    """The first photo with most of its thumbnail on the screen, so the click is seen."""
    grid = page.locator("#grid-scroll").bounding_box()
    top, bottom = grid["y"], grid["y"] + grid["height"]
    for n in range(page.locator(PHOTO).count()):
        b = page.locator(cell(n, PHOTO)).bounding_box()
        if b and b["y"] < bottom and min(b["y"] + b["height"], bottom) - max(b["y"], top) >= 0.6 * b["height"]:
            return cell(n, PHOTO)
        if b and b["y"] >= bottom:
            break
    first = page.locator(cell(0, PHOTO))  # the folder opens with clips: bring its first photo to the middle
    first.evaluate("e => e.scrollIntoView({block: 'center'})")
    page.wait_for_timeout(WAIT)
    return cell(0, PHOTO)


def show(app: App) -> None:
    with opened(app, folder=SHOW) as page:
        photo = shown_photo(page)
        snap(app, page, "web_show0", cell=photo)
        page.locator(photo).click()
        page.wait_for_timeout(WAIT)
        snap(app, page, "web_show1", next="#viewer-next", close="#viewer-close")
        page.locator("#viewer-next").click()
        page.wait_for_timeout(WAIT)
        snap(app, page, "web_show2", next="#viewer-next", close="#viewer-close")
        page.locator("#viewer-close").click()
        page.wait_for_timeout(WAIT)
        snap(app, page, "web_show3")


def info(app: App) -> None:
    with opened(app, folder=INFO) as page:
        page.locator(shown_photo(page)).click()
        page.wait_for_timeout(WAIT)
        snap(app, page, "web_info0", info="#viewer-info")
        page.locator("#viewer-info").click()
        page.wait_for_timeout(WAIT)
        snap(app, page, "web_info1", info="#viewer-info", next="#viewer-next")
        page.locator("#viewer-next").click()
        page.wait_for_timeout(WAIT)
        snap(app, page, "web_info2", info="#viewer-info")
        page.locator("#viewer-info").click()  # hidden again, so the film ends as it starts
        page.wait_for_timeout(WAIT)
        snap(app, page, "web_info3")


def folder(app: App) -> None:
    with opened(app) as page:
        tree = page.locator("#folder-tree")
        tree.get_by_text("Photos", exact=True).locator("xpath=preceding-sibling::*[1]").first.click()
        page.wait_for_timeout(1200)
        target = tree.get_by_text(PICKED, exact=True).first
        snap(app, page, "web_folder0")
        page.wait_for_timeout(200)
        b = target.bounding_box()
        target.click()
        page.wait_for_timeout(2500)
        snap(app, page, "web_folder1")
        add_box("web_folder0", "folder", b)


def search(app: App) -> None:
    with opened(app, folder=None) as page:
        page.locator("#sort-select").select_option(label=SEARCH_SORT)
        page.wait_for_timeout(WAIT)
        snap(app, page, "web_search0", search="#search-input")
        page.locator("#search-input").click()
        page.wait_for_timeout(300)
        for i, n in enumerate((2, 4, 5), 1):  # the word typed in three steps
            page.locator("#search-input").fill(WORD[:n])
            page.wait_for_timeout(WAIT)
            snap(app, page, f"web_search{i}", search="#search-input")


def sort(app: App) -> None:
    with opened(app, folder=SORT) as page:
        snap(app, page, "web_sort0", sort="#sort-select", order="#order-toggle")
        page.locator("#sort-select").select_option(label="size")
        page.wait_for_timeout(WAIT)
        snap(app, page, "web_sort1", sort="#sort-select", order="#order-toggle")
        page.locator("#order-toggle").click()
        page.wait_for_timeout(WAIT)
        snap(app, page, "web_sort2", order="#order-toggle")


def slideshow(app: App) -> None:
    with opened(app, folder=SLIDESHOW) as page:
        page.locator(shown_photo(page)).click()
        page.wait_for_timeout(WAIT)
        snap(app, page, "web_slideshow0", menu="#viewer-menu")
        page.locator("#viewer-menu").click()
        page.wait_for_timeout(600)
        start = "#viewer-menu-popup >> text=start slideshow"
        snap(app, page, "web_slideshow1", start=start)
        page.locator(start).click()
        for i in (2, 3, 4):
            page.wait_for_timeout(3000)
            snap(app, page, f"web_slideshow{i}")


def touch(app: App) -> None:
    with opened(app, PHONE, mobile=True, folder=TOUCH) as page:
        photo = shown_photo(page)
        snap(app, page, "web_touch0", cell=photo)
        b = page.locator(photo).bounding_box()
        page.touchscreen.tap(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
        page.wait_for_timeout(WAIT)
        snap(app, page, "web_touch1", stage="#viewer-stage")
        cdp = page.context.new_cdp_session(page)
        y = PHONE[1] * 0.45
        xs = [PHONE[0] * 0.8 - k * PHONE[0] * 0.06 for k in range(9)]
        cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": xs[0], "y": y}]})
        for x in xs[1:5]:
            cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": y}]})
            page.wait_for_timeout(16)
        snap(app, page, "web_touch2")
        for x in xs[5:]:
            cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": y}]})
            page.wait_for_timeout(16)
        cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        page.wait_for_timeout(WAIT)
        if not page.locator("#viewer-close").is_visible():
            page.touchscreen.tap(PHONE[0] / 2, y)
            page.wait_for_timeout(600)
        snap(app, page, "web_touch3", close="#viewer-close")
        b = page.locator("#viewer-close").bounding_box()
        for _ in range(2):  # a tap on the hidden buttons only shows them again
            page.touchscreen.tap(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
            page.wait_for_timeout(WAIT)
            if page.locator("#viewer.hidden").count():
                break
        else:
            raise RuntimeError("tapping × did not close the file")
        snap(app, page, "web_touch4")
        add_box("web_touch1", "swipe", {"x": xs[0], "y": y, "width": 0, "height": 0})
        add_box("web_touch2", "swipe", {"x": xs[4], "y": y, "width": 0, "height": 0})
        add_box("web_touch3", "swipe", {"x": xs[-1], "y": y, "width": 0, "height": 0})


def compose() -> None:
    named_screen()
    show_film()
    info_film()
    folder_film()
    search_film()
    sort_film()
    slideshow_film()
    touch_film()


def named_screen() -> None:
    """The whole screen with its six parts numbered (the figcaption names them)."""
    g = record("web_screen")["boxes"]
    im = load("web_screen")
    w, h = im.width / 2, im.height / 2

    def draw(note, box, brace):
        db, find, sort, menu = ring(g["db"]), ring(g["find"], g["search"]), ring(g["sort"], g["order"]), ring(g["menu"])
        for b in (db, find, sort, menu):
            box(*b)
        note(1, -30, db[1] + db[3] / 2 - 15, db)
        _, y, _, bh = g["tree"]
        brace(2, "left", 0, y + 4, y + bh - 4)
        note(3, find[0] - 24, -34, find)  # left of the wide loop: above its middle the underline would run past the arrow
        note(4, sort[0] + sort[2] - 10, -34, sort)
        note(5, w + 30, menu[1] + menu[3] / 2 - 15, menu)
        x, _, bw, _ = g["grid"]
        brace(6, "bottom", h, x + 4, x + bw - 4)

    annotate(im, "web_screen", 11, draw)


def frames(name: str, n: int) -> list[str]:
    return [f"{name}{i}" for i in range(n)]


def rest(name: str) -> tuple[int, int]:
    """Where the mouse waits at the start: near the bottom right of the picture."""
    im = load(name)
    return round(im.width * 0.82), round(im.height * 0.86)


def show_film() -> None:
    names = frames("web_show", 4)
    s = Script(rest(names[0]))
    s.hold(0, 1.0)
    s.click(0, point_in(names[0], "cell"))
    s.hold(1, 1.2)
    s.click(1, point_in(names[1], "next"))
    s.hold(2, 1.2)
    s.click(2, point_in(names[2], "close"))
    s.hold(3, 1.6)
    mouse_film("web_show", matted(names), s.plan)


def info_film() -> None:
    names = frames("web_info", 4)
    s = Script(rest(names[0]))
    s.hold(0, 1.0)
    s.click(0, point_in(names[0], "info"))
    s.hold(1, 1.4)
    s.click(1, point_in(names[1], "next"))
    s.hold(2, 1.4)
    s.click(2, point_in(names[2], "info"))
    s.hold(3, 1.2)
    mouse_film("web_info", matted(names), s.plan)


def folder_film() -> None:
    names = frames("web_folder", 2)
    s = Script(rest(names[0]))
    s.hold(0, 1.0)
    s.click(0, point_in(names[0], "folder", dx=30))
    s.hold(1, 2.0)
    mouse_film("web_folder", matted(names), s.plan)


def search_film() -> None:
    """The mouse clicks the search field, then the letters come in three steps."""
    names = frames("web_search", 4)
    s = Script(rest(names[0]))
    s.hold(0, 1.0)
    s.click(0, point_in(names[0], "search", dx=40))
    for i in (1, 2, 3):
        s.hold(i, 0.5 if i < 3 else 2.0)
    mouse_film("web_search", matted(names), s.plan)


def sort_film() -> None:
    names = frames("web_sort", 3)
    s = Script(rest(names[0]))
    s.hold(0, 1.0)
    s.click(0, point_in(names[0], "sort"))
    s.hold(1, 1.4)
    s.click(1, point_in(names[1], "order"))
    s.hold(2, 1.8)
    mouse_film("web_sort", matted(names), s.plan)


def slideshow_film() -> None:
    names = frames("web_slideshow", 5)
    s = Script(rest(names[0]))
    s.hold(0, 1.0)
    s.click(0, point_in(names[0], "menu"))
    s.hold(1, 0.6)
    s.click(1, point_in(names[1], "start"))
    away = rest(names[0])
    s.go(2, away)
    s.hold(2, 1.4)
    s.hold(3, 1.6)
    s.hold(4, 1.6)
    mouse_film("web_slideshow", matted(names), s.plan)


def touch_film() -> None:
    """Tap a file, swipe to the next one, tap ×: the fingertip shows only while it touches."""
    names = frames("web_touch", 5)
    tap = on_phone(names[0], "cell")
    a, m, b = (on_phone(names[i], "swipe", 0, 0) for i in (1, 2, 3))
    close = on_phone(names[3], "close")
    plan = [
        Move(0, tap, tap, 1.0),
        Move(0, tap, tap, 0.25, click=True, lit=True),
        Move(1, a, a, 1.2),
        Move(1, a, a, 0.15, lit=True),
        Move(2, a, m, 0.25, lit=True),
        Move(2, m, b, 0.2, lit=True),
        Move(3, b, b, 1.0),
        Move(3, close, close, 0.25, click=True, lit=True),
        Move(4, close, close, 1.6),
    ]
    webfilm.touch_film("web_touch", webfilm.in_phone(names), plan)
