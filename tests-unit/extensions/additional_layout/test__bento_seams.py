from extensions.additional_layout._bento_seams import SeamGrid, Slot


def grid_of(cols, rows, slots):
    grid = SeamGrid(cols, rows)
    for owner, slot in enumerate(slots):
        grid.fill(Slot(*slot), owner)
    return grid


def test_straight_line_through_two_frames_counts_once():
    grid = grid_of(8, 8, [(0, 0, 4, 4), (4, 0, 4, 4), (0, 4, 4, 4), (4, 4, 4, 4)])
    assert grid.longest() == (8, 8)


def test_staggered_frames_break_the_vertical_line():
    grid = grid_of(8, 8, [(0, 0, 4, 4), (4, 0, 4, 5), (0, 4, 3, 4), (3, 5, 5, 3), (3, 4, 1, 1)])
    assert grid.longest() == (5, 5)


def test_empty_cells_make_no_seam():
    grid = grid_of(8, 4, [(0, 0, 4, 4)])
    assert grid.longest() == (0, 0)


def test_runs_touching_sees_the_neighbours_line():
    grid = grid_of(8, 8, [(0, 0, 4, 4), (4, 0, 4, 4), (0, 4, 4, 4), (4, 4, 4, 4)])
    assert grid.runs_touching(Slot(0, 0, 4, 4)) == (8, 8)


def test_outer_edge_is_not_a_seam():
    grid = grid_of(4, 4, [(0, 0, 4, 4)])
    assert grid.longest() == (0, 0)


def test_run_that_only_abuts_the_slot_is_excluded():
    grid = grid_of(8, 8, [(0, 0, 8, 4), (0, 4, 4, 4), (4, 4, 4, 4)])
    assert grid.runs_touching(Slot(0, 0, 4, 4)) == (0, 8)


def test_run_extending_past_the_slot_both_ways_counts_whole():
    grid = grid_of(8, 8, [(0, 0, 4, 8), (4, 0, 4, 2), (4, 2, 4, 4), (4, 6, 4, 2)])
    assert grid.runs_touching(Slot(4, 2, 4, 4)) == (8, 4)


def test_slot_on_the_border_ignores_its_outer_edges():
    grid = grid_of(8, 4, [(0, 0, 4, 4), (4, 0, 4, 4)])
    assert grid.runs_touching(Slot(0, 0, 4, 4)) == (4, 0)
    assert grid.runs_touching(Slot(4, 0, 4, 4)) == (4, 0)
