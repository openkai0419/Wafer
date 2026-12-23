import pytest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from wafer.app.viewer.preview.file_list_provider import FileListProvider, ListMode, gather_contained
from wafer.app.viewer.preview.file_model import FileViewModel
from wafer.app.viewer.grid.items import GridItemModel
from wafer.builtins.filters import DirectoryFilter, SourceChildrenFilter
from wafer.builtins.sorts import NaturalPathSort
from wafer.core.common.virtual_paths import build_virtual_path, source_path
from wafer.plugin.query.composer import CONTAINED_GROUPED_REVERSED, group_contained
from wafer.qt.common.notifier import Notifier

Z = "C:/a/z.zip"
M1, M2, M3 = (build_virtual_path(Z, name) for name in ("1.png", "2.png", "3.png"))
Y = "C:/a/y.zip"
Y1, Y2, Y3 = (build_virtual_path(Y, name) for name in ("1.png", "2.png", "3.png"))
P, Q, R = "C:/a/p.png", "C:/a/q.png", "C:/a/r.png"
MEMBERS = {Z: [M1, M2, M3], Y: [Y1, Y2, Y3]}


def sources_of(paths):
    return [source_path(p) for p in paths]


@pytest.fixture
def file_model():
    return FileViewModel()


@pytest.fixture
def grid_items():
    return GridItemModel()


@pytest.fixture
def provider(file_model, grid_items):
    return FileListProvider(file_model, grid_items)


class TestGatherContained:
    def test_gathers_scattered_members_at_the_anchor(self):
        paths = [P, M3, Q, M1, R, Z]

        result = gather_contained(paths, sources_of(paths), Z, [M1, M2, M3], M1, False)

        assert result == ([P, Q, Z, M1, M2, M3, R], [P, Q, Z, Z, Z, Z, R])

    def test_archive_row_is_not_added_when_missing(self):
        paths = [P, M2, Q]

        result = gather_contained(paths, sources_of(paths), Z, [M1, M2], M2, False)

        assert result == ([P, M1, M2, Q], [P, Z, Z, Q])

    def test_already_gathered_returns_none(self):
        paths = [P, Z, M1, M2, Q]

        assert gather_contained(paths, sources_of(paths), Z, [M1, M2], M1, False) is None

    def test_reverse_inside(self):
        paths = [P, Z, M1, M2, Q]

        result = gather_contained(paths, sources_of(paths), Z, [M1, M2], M1, True)

        assert result == ([P, Z, M2, M1, Q], [P, Z, Z, Z, Q])

    def test_no_members_returns_none(self):
        paths = [P, Q]

        assert gather_contained(paths, sources_of(paths), Z, [], Z, False) is None

    def test_members_in_the_list_are_kept_when_the_query_returns_fewer(self):
        paths = [M2, P, M1]

        result = gather_contained(paths, sources_of(paths), Z, [M1], M1, False)

        assert result == ([P, M1, M2], [P, Z, Z])

    def test_anchor_missing_from_the_list_uses_the_archive_row(self):
        paths = [P, Z, Q]

        result = gather_contained(paths, sources_of(paths), Z, [M1, M2], M1, False)

        assert result == ([P, Z, M1, M2, Q], [P, Z, Z, Z, Q])

    def test_names_tied_in_natural_order_sort_by_their_text(self):
        names = ["img1.png", "img01.png", "img001.png", "img0001.png", "IMG1.png", "IMG01.png", "Img1.png", "iMG001.png"]
        members = [build_virtual_path(Z, name) for name in names]
        paths = [P, Z, Q]

        forward = gather_contained(paths, sources_of(paths), Z, members, Z, False)
        backward = gather_contained(paths, sources_of(paths), Z, members[::-1], Z, False)

        assert forward == backward
        assert forward[0] == [P, Z, *sorted(members), Q]

    def test_a_grouped_search_result_with_tied_names_is_already_gathered(self):
        names = ["img1.png", "img01.png", "img001.png", "IMG1.png", "img2.png"]
        members = [build_virtual_path(Z, name) for name in names]
        searched = [Z, *members[::-1], P]
        grouped, sources, _ = group_contained(searched, sources_of(searched), [1.0] * len(searched), False)

        assert gather_contained(grouped, sources, Z, members, members[0], False) is None

    def test_does_not_modify_its_inputs(self):
        paths = [P, M3, Q, M1]
        sources = sources_of(paths)

        gather_contained(paths, sources, Z, [M1, M2, M3], M1, False)

        assert paths == [P, M3, Q, M1]
        assert sources == sources_of(paths)


def install_bg(provider, file_model, monkeypatch, qtbot):
    queue = []
    calls = []
    directory = {"paths": []}

    def post(fn, cancel=None, **kwargs):
        queue.append((fn, cancel))

    def invoke(fn):
        queue.append((fn, None))

    def execute(engine, entries, sort_plugin, ascending, *args):
        filter_cls, params, _ = entries[0]
        calls.append((filter_cls, params, sort_plugin, ascending))
        if filter_cls is SourceChildrenFilter:
            members = MEMBERS.get(params["source"], [])
            return list(members), sources_of(members), [1.0] * len(members)
        paths = directory["paths"]
        return list(paths), sources_of(paths), [1.0] * len(paths)

    def drain():
        while queue:
            fn, cancel = queue.pop(0)
            if cancel is None or not cancel.is_cancelled():
                fn()

    monkeypatch.setattr(provider._dispatcher, "post", post)
    monkeypatch.setattr(provider._dispatcher, "invoke", invoke)
    monkeypatch.setattr(provider._composer, "execute", execute)
    file_model._dbpath_getter = lambda: ":memory:"
    return SimpleNamespace(queue=queue, calls=calls, directory=directory, drain=drain)


@pytest.fixture
def bg(provider, file_model, monkeypatch, qtbot):
    return install_bg(provider, file_model, monkeypatch, qtbot)


def contained_queries(bg):
    return [params["source"] for filter_cls, params, _, _ in bg.calls if filter_cls is SourceChildrenFilter]


def show_grid(provider, grid_items, paths):
    grid_items.set_items(paths, sources_of(paths), [1.0] * len(paths))
    provider.set_mode(ListMode.SYNC)


class TestContainedFilesListOption:
    def test_save_restore_ui_state(self, provider):
        provider.set_mode(ListMode.DIR)
        provider.set_open_contained_files_as_list(True)

        state = provider.save_ui_state()
        provider.restore_ui_state({"list_mode": "fv.list_fix", "open_contained_files_as_list": False})

        assert state == {"list_mode": "dir", "open_contained_files_as_list": True}
        assert provider.mode == ListMode.FIX
        assert provider.open_contained_files_as_list is False

    def test_opening_a_member_gathers_its_archive_and_next_continues_after_it(self, provider, file_model, grid_items, bg):
        show_grid(provider, grid_items, [P, M3, Q, M1, R])
        provider.set_open_contained_files_as_list(True)

        provider.on_file_set(M1)
        assert file_model.path() == M1
        bg.drain()

        assert file_model.paths == [P, Q, M1, M2, M3, R]
        assert file_model.sources == [P, Q, Z, Z, Z, R]
        assert file_model.path() == M1
        assert file_model.current_index() == 2
        assert [file_model.move_current_next() for _ in range(3)] == [M2, M3, R]
        assert [(c[0], c[1], c[2], c[3]) for c in bg.calls] == [(SourceChildrenFilter, {"source": Z}, NaturalPathSort, True)]

    def test_opening_the_archive_itself_gathers_its_members_after_it(self, provider, file_model, grid_items, bg):
        show_grid(provider, grid_items, [P, M2, Z, Q, M1])
        provider.set_open_contained_files_as_list(True)

        provider.on_file_set(Z)
        bg.drain()

        assert file_model.paths == [P, Z, M1, M2, M3, Q]
        assert file_model.path() == Z
        assert file_model.current_index() == 1

    def test_grid_list_object_is_not_mutated(self, provider, file_model, grid_items, bg):
        show_grid(provider, grid_items, [P, M3, Q, M1, R])
        grid_paths, grid_sources = grid_items.paths, grid_items.sources
        provider.set_open_contained_files_as_list(True)

        provider.on_file_set(M1)
        bg.drain()

        assert grid_items.paths is grid_paths
        assert grid_items.paths == [P, M3, Q, M1, R]
        assert grid_items.sources is grid_sources
        assert grid_items.sources == sources_of([P, M3, Q, M1, R])
        assert file_model.paths is not grid_paths

    def test_navigating_onto_an_ungathered_member_gathers_it(self, provider, file_model, grid_items, bg):
        show_grid(provider, grid_items, [P, Y2, Q, Y1, R])
        provider.set_open_contained_files_as_list(True)
        provider.on_file_set(P)
        bg.drain()
        assert file_model.paths == [P, Y2, Q, Y1, R]

        assert file_model.move_current_next() == Y2
        bg.drain()

        assert file_model.paths == [P, Y1, Y2, Y3, Q, R]
        assert file_model.path() == Y2
        assert file_model.current_index() == 2
        assert contained_queries(bg) == [P, Y]

    def test_same_archive_is_queried_once_per_list(self, provider, file_model, grid_items, bg):
        show_grid(provider, grid_items, [P, M3, Q, M1, R])
        provider.set_open_contained_files_as_list(True)

        provider.on_file_set(M1)
        assert file_model.move_current_prev(step=2) == M3
        bg.drain()
        assert file_model.paths == [P, Q, M1, M2, M3, R]
        assert [file_model.move_current_prev() for _ in range(2)] == [M2, M1]
        bg.drain()

        assert contained_queries(bg) == [Z]

    def test_already_gathered_archive_is_not_queried_again_after_visiting_another(self, provider, file_model, grid_items, bg):
        show_grid(provider, grid_items, [P, Z, M1, M2, M3, Q, Y, Y1, Y2, Y3, R])
        provider.set_open_contained_files_as_list(True)

        provider.on_file_set(M3)
        bg.drain()
        assert file_model.move_current_next(step=3) == Y1
        bg.drain()
        assert file_model.move_current_prev(step=3) == M3
        bg.drain()

        assert file_model.paths is grid_items.paths
        assert contained_queries(bg) == [Z, Y]

    def test_failed_archive_is_not_queried_again_after_visiting_another(self, provider, file_model, grid_items, bg, monkeypatch):
        show_grid(provider, grid_items, [P, M1, Q, Y, Y1, Y2, Y3, R])
        provider.set_open_contained_files_as_list(True)
        monkeypatch.setattr(Notifier, "warning", lambda text, **kw: None)
        execute = provider._composer.execute
        queried = []

        def fail_for_z(engine, entries, *args):
            queried.append(entries[0][1]["source"])
            if entries[0][1]["source"] == Z:
                raise RuntimeError("database is locked")
            return execute(engine, entries, *args)

        monkeypatch.setattr(provider._composer, "execute", fail_for_z)

        provider.on_file_set(M1)
        bg.drain()
        assert file_model.move_current_next(step=3) == Y1
        bg.drain()
        assert file_model.move_current_prev(step=3) == M1
        bg.drain()

        assert file_model.paths is grid_items.paths
        assert queried == [Z, Y]

    def test_stale_gather_is_dropped_when_the_list_changes(self, provider, file_model, grid_items, bg):
        show_grid(provider, grid_items, [P, M3, Q, M1, R])
        provider.set_open_contained_files_as_list(True)
        provider.on_file_set(M1)
        assert bg.queue

        provider.on_search_results([P, Q], [P, Q])
        bg.drain()

        assert file_model.paths == [P, Q]

    def test_fix_mode_reopen_resets_then_gathers(self, provider, file_model, grid_items, bg):
        grid_items.set_items([P, M3, Q, M1, R], sources_of([P, M3, Q, M1, R]), [1.0] * 5)
        provider.set_mode(ListMode.FIX)
        provider.set_open_contained_files_as_list(True)
        provider.on_file_set(M1)
        bg.drain()
        assert file_model.paths == [P, Q, M1, M2, M3, R]

        provider.on_file_set(M3)
        assert file_model.paths is grid_items.paths
        bg.drain()

        assert file_model.paths == [P, M1, M2, M3, Q, R]
        assert file_model.path() == M3
        assert contained_queries(bg) == [Z, Z]

    def test_dir_mode_lists_the_archive_folder_for_a_nested_member(self, provider, file_model, bg):
        provider.set_mode(ListMode.DIR)

        provider.on_file_set(build_virtual_path(Z, "sub/b.png"))
        bg.drain()

        directory_calls = [params for filter_cls, params, _, _ in bg.calls if filter_cls is DirectoryFilter]
        assert len(directory_calls) == 1
        assert [Path(d) for d in directory_calls[0]["directories"]] == [Path("C:/a")]
        assert directory_calls[0]["include_subfolders"] is False

    def test_dir_mode_gathers_after_the_folder_list_arrives(self, provider, file_model, bg):
        provider.set_mode(ListMode.DIR)
        provider.set_open_contained_files_as_list(True)
        bg.directory["paths"] = [P, Z, Q]

        provider.on_file_set(M2)
        assert file_model.path() == M2
        bg.drain()

        assert [c[0] for c in bg.calls] == [DirectoryFilter, SourceChildrenFilter]
        assert file_model.paths == [P, Z, M1, M2, M3, Q]
        assert file_model.path() == M2
        assert file_model.current_index() == 3

    def test_option_off_does_not_gather(self, provider, file_model, grid_items, bg):
        show_grid(provider, grid_items, [P, M3, Q, M1, R])

        provider.on_file_set(M1)
        file_model.move_current_next()
        bg.drain()

        assert bg.calls == []
        assert file_model.paths is grid_items.paths
        assert file_model.path() == R

    def test_grouped_reversed_search_gathers_in_reverse(self, file_model, grid_items, monkeypatch, qtbot):
        provider = FileListProvider(file_model, grid_items, contained_order=lambda: CONTAINED_GROUPED_REVERSED)
        bg = install_bg(provider, file_model, monkeypatch, qtbot)
        show_grid(provider, grid_items, [P, M3, Q, M1, R])
        provider.set_open_contained_files_as_list(True)

        provider.on_file_set(M1)
        bg.drain()

        assert file_model.paths == [P, Q, M3, M2, M1, R]
        assert file_model.move_current_next() == R

    def test_a_failed_contained_query_keeps_the_file_and_the_list(self, provider, file_model, grid_items, bg, monkeypatch):
        show_grid(provider, grid_items, [P, M3, Q, M1, R])
        provider.set_open_contained_files_as_list(True)
        notices = []
        monkeypatch.setattr(Notifier, "warning", lambda text, **kw: notices.append((text, kw)))

        def broken(*a):
            raise RuntimeError("database is locked")

        monkeypatch.setattr(provider._composer, "execute", broken)

        provider.on_file_set(M1)
        bg.drain()

        assert file_model.path() == M1
        assert file_model.paths is grid_items.paths
        [(text, kw)] = notices
        assert text == "Could not gather z.zip"
        assert Z in kw["detail"] and isinstance(kw["exc"], RuntimeError)

    def test_a_failed_folder_query_is_reported_and_gathering_resumes(self, provider, file_model, bg, monkeypatch):
        provider.set_mode(ListMode.DIR)
        provider.set_open_contained_files_as_list(True)
        notices = []
        monkeypatch.setattr(Notifier, "warning", lambda text, **kw: notices.append((text, kw)))
        execute = provider._composer.execute

        def fail_for_folders(engine, entries, *args):
            if entries[0][0] is DirectoryFilter:
                raise RuntimeError("database is locked")
            return execute(engine, entries, *args)

        monkeypatch.setattr(provider._composer, "execute", fail_for_folders)

        provider.on_file_set(P)
        bg.drain()
        file_model.set_path(M2)
        bg.drain()

        [(text, kw)] = notices
        assert text == "Could not list a"
        assert str(Path(P).parent) in kw["detail"] and isinstance(kw["exc"], RuntimeError)
        assert contained_queries(bg) == [Z]
        assert file_model.path() == M2

    def test_every_archive_a_step_lands_on_is_gathered(self, provider, file_model, grid_items, bg):
        show_grid(provider, grid_items, [P, Y1, M1, Q])
        provider.set_open_contained_files_as_list(True)
        provider.on_file_set(P)
        bg.drain()

        assert provider.navigate(1) == Y1
        assert provider.navigate(1) is None
        bg.drain()

        assert contained_queries(bg) == [P, Y]
        assert file_model.paths == [P, Y1, Y2, Y3, M1, Q]
        assert file_model.path() == Y2

    def test_steps_pressed_while_gathering_move_through_the_gathered_list(self, provider, file_model, grid_items, bg):
        show_grid(provider, grid_items, [P, M1, Q, M3, R])
        provider.set_open_contained_files_as_list(True)
        provider.on_file_set(P)
        bg.drain()

        provider.navigate(1)
        provider.navigate(1)
        provider.navigate(1)
        bg.drain()

        assert file_model.paths == [P, M1, M2, M3, Q, R]
        assert file_model.path() == M3

    @pytest.mark.parametrize("offsets", [[1] * 7, [1, 1, 1, -1, 1, 1, 1, -2, 3], [2, 2, -1, 3]])
    def test_the_list_does_not_depend_on_how_fast_steps_are_pressed(self, file_model, grid_items, monkeypatch, qtbot, offsets):
        grid = [P, M2, Y3, Q, M1, Y1, R, M3]

        def run(wait_each_step):
            model = FileViewModel()
            provider = FileListProvider(model, GridItemModel())
            bg = install_bg(provider, model, monkeypatch, qtbot)
            provider._grid_items.set_items(grid, sources_of(grid), [1.0] * len(grid))
            provider.set_mode(ListMode.SYNC)
            provider.set_open_contained_files_as_list(True)
            provider.on_file_set(P)
            bg.drain()
            for offset in offsets:
                provider.navigate(offset)
                if wait_each_step:
                    bg.drain()
            bg.drain()
            return model.paths, model.path()

        assert run(wait_each_step=False) == run(wait_each_step=True)

    def test_a_file_opened_from_the_grid_drops_held_steps_and_keeps_the_running_gather(self, provider, file_model, grid_items, bg):
        show_grid(provider, grid_items, [P, M3, Q, M1, R])
        provider.set_open_contained_files_as_list(True)
        provider.on_file_set(M1)
        provider.navigate(1)

        provider.on_file_set(P)
        bg.drain()

        assert file_model.paths == [P, Q, M1, M2, M3, R]
        assert file_model.path() == P

    def test_a_gather_whose_list_gained_a_file_runs_again_on_the_new_list(self, provider, file_model, grid_items, bg):
        new = "C:/a/new.png"
        show_grid(provider, grid_items, [P, M3, Q, M1, R])
        provider.set_open_contained_files_as_list(True)
        provider.on_file_set(M1)

        provider.on_file_set(new)
        bg.drain()

        assert file_model.paths == [P, Q, M1, M2, M3, new, R]
        assert file_model.path() == new
        assert contained_queries(bg) == [Z, Z, new]

    def test_a_step_held_over_new_search_results_moves_through_the_regathered_list(self, provider, file_model, grid_items, bg):
        show_grid(provider, grid_items, [P, M1, Q])
        provider.set_open_contained_files_as_list(True)
        provider.on_file_set(M1)
        provider.navigate(1)

        provider.on_search_results([P, M1, Q, R], sources_of([P, M1, Q, R]))
        bg.drain()

        assert file_model.paths == [P, M1, M2, M3, Q, R]
        assert file_model.path() == M2

    def test_a_step_held_over_new_search_results_without_the_archive_moves_from_the_start(self, provider, file_model, grid_items, bg):
        show_grid(provider, grid_items, [P, M1, Q])
        provider.set_open_contained_files_as_list(True)
        provider.on_file_set(M1)
        provider.navigate(1)

        provider.on_search_results([P, Q], sources_of([P, Q]))
        bg.drain()

        assert file_model.paths == [P, Q]
        assert file_model.path() == P

    @pytest.mark.parametrize("mode", [ListMode.SYNC, ListMode.FIX, ListMode.DIR])
    def test_a_step_held_over_a_list_mode_change_moves_through_the_regathered_list(self, provider, file_model, grid_items, bg, mode):
        show_grid(provider, grid_items, [P, M1, Q])
        provider.set_open_contained_files_as_list(True)
        provider.on_file_set(M1)
        provider.navigate(1)

        provider.set_mode(mode)
        bg.drain()

        assert file_model.paths == [P, M1, M2, M3, Q]
        assert file_model.path() == M2

    @pytest.mark.parametrize("mode", [ListMode.SYNC, ListMode.FIX, ListMode.DIR])
    def test_a_list_mode_change_keeps_the_gathered_archive_in_the_list(self, provider, file_model, grid_items, bg, mode):
        show_grid(provider, grid_items, [P, M1, Q])
        provider.set_open_contained_files_as_list(True)
        provider.on_file_set(M1)
        bg.drain()
        assert file_model.paths == [P, M1, M2, M3, Q]

        provider.set_mode(mode)
        bg.drain()

        assert file_model.paths == [P, M1, M2, M3, Q]
        assert provider.navigate(1) == M2

    def test_new_search_results_regather_the_shown_archive_at_its_row(self, provider, file_model, grid_items, bg):
        show_grid(provider, grid_items, [P, Z, Q])
        provider.set_open_contained_files_as_list(True)
        provider.on_file_set(M2)
        bg.drain()
        assert file_model.paths == [P, Q, Z, M1, M2, M3]

        provider.on_search_results([P, Z, Q, R], sources_of([P, Z, Q, R]))
        bg.drain()

        assert file_model.paths == [P, Z, M1, M2, M3, Q, R]
        assert provider.navigate(1) == M3
        assert contained_queries(bg) == [Z, Z]

    def test_new_search_results_regather_the_shown_archive_at_the_shown_file(self, provider, file_model, grid_items, bg):
        show_grid(provider, grid_items, [P, M2, Q])
        provider.set_open_contained_files_as_list(True)
        provider.on_file_set(M2)
        bg.drain()

        provider.on_search_results([P, M2, Q, R], sources_of([P, M2, Q, R]))
        bg.drain()

        assert file_model.paths == [P, M1, M2, M3, Q, R]
        assert provider.navigate(1) == M3

    def test_new_search_results_without_the_shown_archive_are_not_gathered(self, provider, file_model, grid_items, bg):
        show_grid(provider, grid_items, [P, Z, Q])
        provider.set_open_contained_files_as_list(True)
        provider.on_file_set(M2)
        bg.drain()

        provider.on_search_results([P, M1, Q, R], sources_of([P, M1, Q, R]))
        bg.drain()

        assert file_model.paths == [P, M1, Q, R]
        assert file_model.path() == M2
        assert contained_queries(bg) == [Z]
        assert provider.navigate(1) == P

    def test_enabling_the_option_gathers_the_shown_archive(self, provider, file_model, grid_items, bg):
        show_grid(provider, grid_items, [P, M1, Q, M3])
        provider.on_file_set(M1)
        bg.drain()

        provider.set_open_contained_files_as_list(True)
        bg.drain()

        assert file_model.paths == [P, M1, M2, M3, Q]
        assert provider.navigate(1) == M2

    def test_disabling_the_option_moves_the_held_steps(self, provider, file_model, grid_items, bg):
        show_grid(provider, grid_items, [P, M1, Q, R])
        provider.set_open_contained_files_as_list(True)
        provider.on_file_set(M1)
        provider.navigate(1)
        provider.navigate(1)

        provider.set_open_contained_files_as_list(False)
        bg.drain()

        assert file_model.paths is grid_items.paths
        assert file_model.path() == R

    def test_a_gather_cancelled_during_the_query_does_not_rebuild_the_list(self, provider, file_model, grid_items, bg, monkeypatch):
        show_grid(provider, grid_items, [P, M3, Q, M1, R])
        provider.set_open_contained_files_as_list(True)
        execute = provider._composer.execute
        gathered = []

        def cancel_while_querying(engine, entries, *args):
            provider._gather_cancel.cancel()
            return execute(engine, entries, *args)

        monkeypatch.setattr(provider._composer, "execute", cancel_while_querying)
        monkeypatch.setattr("wafer.app.viewer.preview.file_list_provider.gather_contained", lambda *a: gathered.append(a))

        provider.on_file_set(M1)
        bg.drain()

        assert gathered == []
        assert file_model.paths is grid_items.paths

    def test_a_gather_cancelled_while_rebuilding_does_not_index_the_list(self, provider, file_model, grid_items, bg, monkeypatch):
        show_grid(provider, grid_items, [P, M3, Q, M1, R])
        provider.set_open_contained_files_as_list(True)
        module = "wafer.app.viewer.preview.file_list_provider"
        rebuild = gather_contained
        indexed = []

        def cancel_while_rebuilding(*args):
            provider._gather_cancel.cancel()
            return rebuild(*args)

        monkeypatch.setattr(f"{module}.gather_contained", cancel_while_rebuilding)
        monkeypatch.setattr(f"{module}.index_paths", lambda paths: indexed.append(paths))

        provider.on_file_set(M1)
        bg.drain()

        assert indexed == []
        assert file_model.paths is grid_items.paths

    def test_disabling_the_option_cancels_a_pending_gather(self, provider, file_model, grid_items, bg):
        show_grid(provider, grid_items, [P, M3, Q, M1, R])
        provider.set_open_contained_files_as_list(True)
        provider.on_file_set(M1)

        provider.set_open_contained_files_as_list(False)
        bg.drain()

        assert file_model.paths is grid_items.paths


class TestSyncMode:
    def test_sync_shares_the_grid_index(self, provider, file_model, grid_items):
        grid_items.set_items(["g0", "g1"], ["s0", "s1"], [1.0, 1.0])
        provider.set_mode(ListMode.SYNC)
        assert file_model.path_index is grid_items.path_index
        index = {"a": 0}
        provider.on_search_results(["a"], ["sa"], index)
        assert file_model.path_index is index

    def test_on_search_results_updates_file_model(self, provider, file_model):
        provider.set_mode(ListMode.SYNC)
        provider.on_search_results(["a", "b", "c"], ["s1", "s2", "s3"])
        assert file_model.count() == 3
        assert file_model.paths == ["a", "b", "c"]
        assert file_model.sources == ["s1", "s2", "s3"]

    def test_on_file_set_calls_set_path(self, provider, file_model):
        provider.set_mode(ListMode.SYNC)
        file_model.set_items(["a", "b", "c"], ["s1", "s2", "s3"])
        provider.on_file_set("b")
        assert file_model.path() == "b"
        assert file_model.current_index() == 1

    def test_set_mode_sync_recovers_from_stale_directory_list(self, provider, file_model, grid_items):
        grid_items.set_items(["g0", "g1", "g2"], ["s0", "s1", "s2"], [1.0, 1.0, 1.0])
        provider.set_mode(ListMode.DIR)
        file_model.set_items(["d0", "d1", "g1", "d2"], ["sd0", "sd1", "sg1", "sd2"])
        file_model.set_path("g1")

        provider.set_mode(ListMode.SYNC)

        assert file_model.paths == ["g0", "g1", "g2"]
        assert file_model.sources == ["s0", "s1", "s2"]
        assert file_model.path() == "g1"
        assert file_model.current_index() == 1

    def test_set_mode_sync_refreshes_current_grid_even_when_already_sync(self, provider, file_model, grid_items):
        provider.set_mode(ListMode.SYNC)
        grid_items.set_items(["g0", "g1"], ["s0", "s1"], [1.0, 1.0])
        file_model.set_items(["old0", "g1", "old1"], ["so0", "stale", "so1"])
        file_model.set_path("g1")

        provider.set_mode(ListMode.SYNC)

        assert file_model.paths == ["g0", "g1"]
        assert file_model.sources == ["s0", "s1"]
        assert file_model.path() == "g1"
        assert file_model.current_index() == 1

    def test_on_file_set_sync_keeps_standalone_path_when_not_in_grid(self, provider, file_model, grid_items):
        file_model.set_items(["a", "b", "c"], ["s1", "s2", "s3"])
        grid_items.set_items(["x", "y"], ["sx", "sy"], [1.0, 1.0])

        provider.on_file_set("b")

        assert file_model.paths == ["a", "b", "c"]
        assert file_model.path() == "b"
        assert file_model.current_index() == 1


class TestFixMode:
    def test_on_search_results_ignored(self, provider, file_model, grid_items):
        grid_items.set_items(["x", "y"], ["sx", "sy"], [1.0, 1.0])
        provider.set_mode(ListMode.FIX)
        file_model.set_items(["x", "y"], ["sx", "sy"])
        provider.on_search_results(["a", "b", "c"], ["s1", "s2", "s3"])
        assert file_model.paths == ["x", "y"]

    def test_on_file_set_captures_grid_list(self, provider, file_model, grid_items):
        grid_items.set_items(["a", "b", "c"], ["s1", "s2", "s3"], [1.0, 1.0, 1.0])
        provider.set_mode(ListMode.FIX)
        provider.on_file_set("b")
        assert file_model.paths == ["a", "b", "c"]
        assert file_model.sources == ["s1", "s2", "s3"]
        assert file_model.path() == "b"
        assert file_model.current_index() == 1

    def test_fix_mode_recaptures_on_new_set(self, provider, file_model, grid_items):
        grid_items.set_items(["a", "b"], ["s1", "s2"], [1.0, 1.0])
        provider.set_mode(ListMode.FIX)
        provider.on_file_set("a")
        assert file_model.paths == ["a", "b"]
        grid_items.set_items(["x", "y", "z"], ["sx", "sy", "sz"], [1.0, 1.0, 1.0])
        provider.on_file_set("y")
        assert file_model.paths == ["x", "y", "z"]
        assert file_model.path() == "y"

    def test_fix_mode_reuses_the_grid_list_until_it_changes(self, provider, file_model, grid_items):
        grid_items.set_items(["a", "b", "c"], ["s1", "s2", "s3"], [1.0, 1.0, 1.0])
        provider.set_mode(ListMode.FIX)
        provider.on_file_set("a")
        changed = []
        file_model.itemsChanged.connect(lambda: changed.append(True))
        provider.on_file_set("b")
        assert changed == []
        assert file_model.path_index is grid_items.path_index
        grid_items.set_items(["x", "b"], ["sx", "s2"], [1.0, 1.0])
        provider.on_file_set("b")
        assert changed == [True]
        assert file_model.paths == ["x", "b"]
        assert file_model.current_index() == 1


class TestDirMode:
    def test_on_search_results_ignored(self, provider, file_model):
        provider.set_mode(ListMode.DIR)
        file_model.set_items(["x"], ["sx"])
        provider.on_search_results(["a", "b"], ["s1", "s2"])
        assert file_model.paths == ["x"]

    def test_on_file_set_sets_path_immediately(self, provider, file_model):
        provider.set_mode(ListMode.DIR)
        file_model._dbpath_getter = lambda: ":memory:"
        provider.on_file_set("/dir/test.jpg")
        assert file_model.path() == "/dir/test.jpg"

    @patch.object(FileListProvider, "_query_directory")
    def test_on_file_set_triggers_directory_query(self, mock_query, provider, file_model):
        provider.set_mode(ListMode.DIR)
        provider.on_file_set("/dir/test.jpg")
        mock_query.assert_called_once_with("/dir/test.jpg")

    def test_cancel_pending_on_mode_change(self, provider):
        from wafer.qt.common.dispatcher import CancelToken

        token = CancelToken()
        provider._dir_cancel = token
        provider.set_mode(ListMode.SYNC)
        assert token.is_cancelled()

    def test_on_dir_ready_updates_file_model(self, provider, file_model):
        from wafer.qt.common.dispatcher import CancelToken

        provider.set_mode(ListMode.DIR)
        file_model.set_items([], [])
        file_model.set_path("/dir/b.jpg")
        cancel = CancelToken()
        provider._dir_cancel = cancel
        result = (["/dir/a.jpg", "/dir/b.jpg", "/dir/c.jpg"], ["s1", "s2", "s3"], [1.0, 1.0, 1.0])
        provider._on_dir_ready(result, cancel)
        assert file_model.paths == ["/dir/a.jpg", "/dir/b.jpg", "/dir/c.jpg"]
        assert file_model.path() == "/dir/b.jpg"
        assert file_model.current_index() == 1

    def test_on_dir_ready_ignores_cancelled(self, provider, file_model):
        from wafer.qt.common.dispatcher import CancelToken

        provider.set_mode(ListMode.DIR)
        file_model.set_items(["old"], ["s_old"])
        cancel = CancelToken()
        cancel.cancel()
        result = (["/dir/a.jpg", "/dir/b.jpg"], ["s1", "s2"], [1.0, 1.0])
        provider._on_dir_ready(result, cancel)
        assert file_model.paths == ["old"]

    def test_query_directory_uses_path_sort_ascending(self, provider, file_model):
        from wafer.builtins.sorts import NaturalPathSort

        provider.set_mode(ListMode.DIR)
        file_model._dbpath_getter = lambda: ":memory:"
        captured = {}

        def fake_post(task, *args, **kwargs):
            captured["task"] = task

        with patch.object(provider._composer, "execute") as mock_exec, patch.object(provider._dispatcher, "post", side_effect=fake_post):
            mock_exec.return_value = ([], [], [])
            provider._query_directory("/dir/test.jpg")
            captured["task"]()
            args, _ = mock_exec.call_args
            assert args[2] is NaturalPathSort
            assert args[3] is True
