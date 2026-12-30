"""The Search panel: two rows of conditions, their parts numbered."""

from wikitools.shoot.app import App
from wikitools.shoot.compose import annotate, around, load, record
from wikitools.shoot.pages import search

SHOTS = ["search_rows"]
ROWS = [search.text_row(None, "Coast"), search.text_row("OR", "Mountains")]


def capture(app: App) -> None:
    if "rows_0" in app.taken:
        return
    search.flow_window(app)
    try:
        app.query(ROWS)
        app.top()
        app.shot("rows_0")
    finally:
        app.clear_query()


def compose() -> None:
    """The rows of the Search: 1 the join of the second row, 2 to 4 and 7 above the first, 5 and 6 below the second."""
    data = record("rows_0")
    x, y, w, _ = data["SearchContainer"][0][:4]
    tools = search.search_tools(data)
    sort, add, remove = tools[-3], tools[-2], tools[-1]
    join, field = search.op_combos(data)[-1], search.field(data)
    bottom = field[1] + field[3] + 4
    im, (ox, _) = around(load("rows_0"), (x, y, w, bottom - y))
    keys = min(data["CheckableCombo"], key=lambda b: b[1])
    gear = search.gear({**data, "CheckableCombo": [keys]})
    first = min((b for b in data["QLineEdit"] if x <= b[0] < x + w and y <= b[1] < bottom), key=lambda b: b[1])

    def draw(note, box, brace):
        def span(n, side, edge, b):
            brace(n, side, edge, b[0] - ox + 2, b[0] + b[2] - ox - 2)

        for n, b in ((2, keys), (3, gear), (4, first), (7, remove)):
            span(n, "top", 0, b)
        for n, b in ((1, join), (5, sort), (6, add)):
            span(n, "bottom", im.height / 2, b)

    annotate(im, "search_rows", 780, draw)
