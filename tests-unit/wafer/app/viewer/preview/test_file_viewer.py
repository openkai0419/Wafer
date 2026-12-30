from unittest.mock import MagicMock
from PySide6 import QtGui
from wafer.app.viewer.preview.file_viewer import _format_meta, FileViewerController
from wafer.app.viewer.preview.content_viewer import ContentViewerWidget
from wafer.plugin.viewer.base import ViewerContext, WidgetViewerPlugin
from wafer.builtins.image_viewer.viewer import ImageViewer

_IMAGE_VIEWER_NAME = ImageViewer.NAME


def _save_image(path, width: int, height: int):
    image = QtGui.QImage(width, height, QtGui.QImage.Format_RGB32)
    image.fill(QtGui.QColor("white"))
    assert image.save(str(path))


def _context(path: str, *, source: str | None = None, render_path: str | None = None) -> ViewerContext:
    return ViewerContext(path=path, source=source or path, render_path=render_path or path)


def _image_viewer(controller):
    return controller.viewer_plugin(_IMAGE_VIEWER_NAME)


def _mock_engine(**overrides):
    engine = MagicMock()
    if "get_all_metadata" in overrides:
        file_rec, tags, meta = overrides.pop("get_all_metadata")
        overrides.setdefault("file_record", file_rec)
        overrides.setdefault("meta_info_with_lock", {k: (v, False) for k, v in meta.items()})
        overrides.setdefault("tags_with_lock", {k: (v, False) for k, v in tags.items()})
    defaults = {
        "source_record": {"source": "/a.png", "size": None, "modified": None, "created": None, "collected": None},
        "file_record": {"path": "/a.png", "source": "/a.png", "name": "a.png", "aspect_ratio": None, "source_extension": None},
        "meta_info_with_lock": {},
        "tags_with_lock": {},
        "file_hash": "h1",
        "get_collection_status": [],
    }
    defaults.update(overrides)
    if "size" in defaults["file_record"] or "modified" in defaults["file_record"] or "created" in defaults["file_record"] or "collected" in defaults["file_record"]:
        for k in ("size", "modified", "created", "collected"):
            if k in defaults["file_record"]:
                defaults["source_record"][k] = defaults["file_record"].pop(k)
    defaults["source_record"].setdefault("file_hash", defaults["file_hash"])
    engine.get_all_metadata_with_locks.return_value = (
        defaults["source_record"],
        defaults["file_record"],
        defaults["file_hash"],
        defaults["tags_with_lock"],
        defaults["meta_info_with_lock"],
    )
    engine.get_collection_status.return_value = defaults["get_collection_status"]
    return engine


def test_format_meta_source_same_as_path():
    engine = _mock_engine()
    result = _format_meta(engine, "/a.png", "")
    source_section = result["source"]
    file_section = result["file"]
    assert source_section["source"] == "/a.png"
    assert file_section["path"] == "/a.png"


def test_format_meta_source_differs_from_path():
    engine = _mock_engine(
        source_record={"source": "/other/a.png", "file_hash": "h1", "size": None, "modified": None, "created": None, "collected": None},
        file_record={"path": "/a.png", "source": "/other/a.png", "name": "a.png", "aspect_ratio": None, "source_extension": None},
    )
    result = _format_meta(engine, "/a.png", "")
    assert result["source"]["source"] == "/other/a.png"
    assert result["file"]["path"] == "/a.png"


def test_format_meta_includes_resolved_file_hash_in_source():
    engine = _mock_engine(file_hash="resolved_hash")
    result = _format_meta(engine, "/a.png", "")
    assert result["source"]["file_hash"] == "resolved_hash"


def test_format_meta_formats_size_and_timestamps():
    engine = _mock_engine(
        source_record={"source": "/a.png", "file_hash": "h1", "size": "2048", "modified": "1700000000", "created": "1700000000", "collected": "1700000000"},
    )
    result = _format_meta(engine, "/a.png", "")
    source_section = result["source"]
    assert isinstance(source_section["created"], str)
    assert isinstance(source_section["collected"], str)
    assert isinstance(source_section["modified"], str)
    assert isinstance(source_section["size"], str)
    assert source_section["size"] != "2048"


def test_format_meta_sorts_tags_and_meta():
    engine = _mock_engine(
        tags_with_lock={"z_tag": ("1", False), "a_tag": ("2", False)},
        meta_info_with_lock={"exif.width": ("100", False)},
    )
    result = _format_meta(engine, "/a.png", "")
    tags = result["tag"]
    file_section = result["file"]
    assert list(tags.keys()) == ["a_tag", "z_tag"]
    assert "name" in file_section
    assert "exif" in result["prefixed"]


def test_format_meta_aspect_ratio():
    engine = _mock_engine(
        file_record={"path": "/a.png", "source": "/a.png", "name": "a.png", "aspect_ratio": 1.5, "source_extension": None},
    )
    result = _format_meta(engine, "/a.png", "")
    assert isinstance(result["file"]["aspect_ratio"], str)


def test_format_meta_source_extension_only_when_set():
    engine_without = _mock_engine()
    assert "source_extension" not in _format_meta(engine_without, "/a.png", "")["file"]
    engine_with = _mock_engine(
        file_record={"path": "/a.png", "source": "/a.png", "name": "a.png", "aspect_ratio": None, "source_extension": "zip"},
    )
    assert _format_meta(engine_with, "/a.png", "")["file"]["source_extension"] == "zip"


def test_format_meta_splits_prefixed_meta():
    engine = _mock_engine(
        tags_with_lock={"rating": ("5", False)},
        meta_info_with_lock={"exif.width": ("100", False), "exif.height": ("200", False)},
    )
    result = _format_meta(engine, "/a.png", "")
    file_section = result["file"]
    root_meta = result["meta"]
    prefixed = result["prefixed"]
    assert "name" in file_section
    assert root_meta == {}
    assert result["tag"] == {"rating": "5"}
    assert "exif" in prefixed
    assert "width" in prefixed["exif"]
    assert "height" in prefixed["exif"]


def test_format_meta_embeds_collector_html():
    engine = _mock_engine(get_collection_status=[("exif", "ok"), ("animated", "fail")])
    result = _format_meta(engine, "/a.png", "")
    source_section = result["source"]
    assert "collected by" in source_section
    assert "\u25cf" in source_section["collected by"]
    assert "animated" in source_section["collected by"]
    assert "exif" in source_section["collected by"]


class TestAutoplayState:
    def _make_controller(self, qtbot):
        from wafer.app.viewer.preview.file_model import FileViewModel
        from wafer.app.viewer.preview.meta_panel import MetaViewerWidget

        model = FileViewModel()
        cv = ContentViewerWidget()
        mv = MetaViewerWidget()
        qtbot.addWidget(cv)
        qtbot.addWidget(mv)
        w = FileViewerController(model, cv, mv)
        if _image_viewer(w) is not None:
            _image_viewer(w).set_image_spread(pages=1)
        return w, model

    def test_save_state_includes_autoplay(self, qtbot):
        w, _ = self._make_controller(qtbot)
        w._autoplay_interval = 5000
        w._autoplay_loop = False
        state = w._save_state()
        assert state["autoplay_interval"] == 5000
        assert state["autoplay_loop"] is False
        assert "autoplay_active" not in state

    def test_restore_state_sets_autoplay_fields(self, qtbot):
        w, _ = self._make_controller(qtbot)
        w._restore_state(
            {
                "autoplay_interval": 7000,
                "autoplay_loop": True,
            }
        )
        assert w._autoplay_interval == 7000
        assert w._autoplay_loop is True
        assert w._autoplay_active is False

    def test_state_includes_file_list_provider(self, qtbot):
        from wafer.app.viewer.preview.file_list_provider import FileListProvider, ListMode
        from wafer.app.viewer.preview.file_model import FileViewModel
        from wafer.app.viewer.grid.items import GridItemModel
        from wafer.app.viewer.preview.meta_panel import MetaViewerWidget

        model = FileViewModel()
        grid_items = GridItemModel()
        provider = FileListProvider(model, grid_items)
        cv = ContentViewerWidget()
        mv = MetaViewerWidget()
        qtbot.addWidget(cv)
        qtbot.addWidget(mv)
        w = FileViewerController(model, cv, mv, provider)

        provider.set_mode(ListMode.DIR)
        provider.set_open_contained_files_as_list(True)
        state = w._save_state()
        provider.restore_ui_state({"list_mode": "sync", "open_contained_files_as_list": False})
        w._restore_state({**state, "list_mode": "fv.list_fix"})

        assert state["list_mode"] == "dir"
        assert state["open_contained_files_as_list"] is True
        assert provider.mode == ListMode.FIX
        assert provider.open_contained_files_as_list is True

    def test_start_stop_autoplay(self, qtbot):
        w, _ = self._make_controller(qtbot)
        w.start_autoplay(interval_ms=2000, loop=False)
        assert w.autoplay_active is True
        assert w._autoplay_interval == 2000
        assert w._autoplay_loop is False
        w.stop_autoplay()
        assert w.autoplay_active is False

    def test_toggle_autoplay(self, qtbot):
        w, _ = self._make_controller(qtbot)
        w.toggle_autoplay(interval_ms=4000)
        assert w.autoplay_active is True
        w.toggle_autoplay()
        assert w.autoplay_active is False

    def test_arm_autoplay_starts_timer_for_default_plugin(self, qtbot):
        w, _ = self._make_controller(qtbot)
        w._autoplay_active = True
        w._autoplay_interval = 1000
        w.content_viewer._current_plugin_name = _IMAGE_VIEWER_NAME
        w._arm_autoplay()
        assert w._autoplay_timer.isActive()
        assert not w._autoplay_held
        w.stop_autoplay()

    def test_arm_autoplay_holds_for_plugin_returning_true(self, qtbot):
        w, _ = self._make_controller(qtbot)

        class HoldPlugin(WidgetViewerPlugin):
            NAME = "_test_hold"
            EXTENSIONS = (".test",)
            PRIORITY = 1

            def set_autoplay(self, advance):
                self._advance = advance
                return advance is not None

        from wafer.plugin.viewer.handler import viewer_resolver

        plugin = HoldPlugin()
        viewer_resolver.registry._instances["_test_hold"] = plugin

        w._autoplay_active = True
        w.content_viewer._current_plugin_name = "_test_hold"
        w._arm_autoplay()
        assert w._autoplay_held is True
        assert not w._autoplay_timer.isActive()

        del viewer_resolver.registry._instances["_test_hold"]
        w.stop_autoplay()

    def test_generation_guards_stale_advance(self, qtbot):
        from wafer.app.viewer.preview.file_model import FileViewModel
        from wafer.app.viewer.preview.meta_panel import MetaViewerWidget

        model = FileViewModel()
        model.set_items(["a", "b", "c"], None)
        model.set_current_index(0)
        cv = ContentViewerWidget()
        mv = MetaViewerWidget()
        qtbot.addWidget(cv)
        qtbot.addWidget(mv)
        w = FileViewerController(model, cv, mv)
        old_gen = w._autoplay_generation
        w._autoplay_active = True
        w._autoplay_generation += 1
        w._on_plugin_advance(old_gen)
        assert model.current_index() == 0
        w.stop_autoplay()

    def test_interval_min_clamp(self, qtbot):
        w, _ = self._make_controller(qtbot)
        w.start_autoplay(interval_ms=100)
        assert w._autoplay_interval == 500
        w.stop_autoplay()


class TestViewerBatchNavigation:
    def _make_controller(self, qtbot):
        from wafer.app.viewer.preview.file_model import FileViewModel
        from wafer.app.viewer.preview.meta_panel import MetaViewerWidget

        model = FileViewModel()
        cv = ContentViewerWidget()
        mv = MetaViewerWidget()
        qtbot.addWidget(cv)
        qtbot.addWidget(mv)
        w = FileViewerController(model, cv, mv)
        return w, model

    def test_navigate_next_prev_defaults_to_single_item(self, qtbot):
        w, model = self._make_controller(qtbot)
        model.set_items(["a", "b", "c"], None)
        model.set_current_index(0)

        assert w.navigate_next() == "b"
        assert model.current_index() == 1
        assert w.navigate_prev() == "a"
        assert model.current_index() == 0

    def test_navigate_default_step_one_ignores_display_count(self, qtbot):
        w, model = self._make_controller(qtbot)
        model.set_items(["a", "b", "c", "d", "e"], None)
        model.set_current_index(0)
        w._set_target_contexts((_context("a"), _context("b")))

        assert w.navigate_next() == "b"
        assert model.current_index() == 1

    def test_navigate_by_display_count_advances_by_target_contexts(self, qtbot):
        w, model = self._make_controller(qtbot)
        model.set_items(["a", "b", "c", "d", "e"], None)
        model.set_current_index(0)
        w._set_target_contexts((_context("a"), _context("b")))

        assert w.navigate_next(by_display_count=True) == "c"
        assert model.current_index() == 2

    def test_navigate_prev_by_display_count_steps_back_by_target_contexts(self, qtbot):
        w, model = self._make_controller(qtbot)
        model.set_items(["a", "b", "c", "d", "e", "f"], None)
        model.set_current_index(4)
        w._set_target_contexts((_context("e"), _context("f")))

        assert w.navigate_prev(by_display_count=True) == "c"
        assert model.current_index() == 2

    def test_navigate_step_multiplies_display_count(self, qtbot):
        w, model = self._make_controller(qtbot)
        model.set_items([str(i) for i in range(8)], None)
        model.set_current_index(0)
        w._set_target_contexts((_context("0"), _context("1")))

        assert w.navigate_next(step=2, by_display_count=True) == "4"
        assert model.current_index() == 4

    def test_navigate_step_without_display_count_is_plain_multiplier(self, qtbot):
        w, model = self._make_controller(qtbot)
        model.set_items(["a", "b", "c", "d", "e"], None)
        model.set_current_index(0)

        assert w.navigate_next(step=2) == "c"
        assert model.current_index() == 2

    def test_navigate_single_viewer_by_display_count_advances_one(self, qtbot):
        w, model = self._make_controller(qtbot)
        model.set_items(["a", "b", "c"], None)
        model.set_current_index(0)
        w._set_target_contexts((_context("a"),))

        assert w.navigate_next(by_display_count=True) == "b"
        assert model.current_index() == 1

    def test_navigate_loop_wraps_with_default_step(self, qtbot):
        w, model = self._make_controller(qtbot)
        model.set_items(["a", "b", "c", "d", "e"], None)
        model.set_current_index(0)

        assert w.navigate_prev(loop=True) == "e"
        assert model.current_index() == 4
        assert w.navigate_next(loop=True) == "a"
        assert model.current_index() == 0

    def test_autoplay_advance_uses_display_count(self, qtbot):
        w, model = self._make_controller(qtbot)
        model.set_items(["a", "b", "c", "d"], None)
        model.set_current_index(0)
        w._set_target_contexts((_context("a"), _context("b")))
        w._autoplay_active = True

        w._do_advance()

        assert model.current_index() == 2

    def test_image_display_count_uses_declared_max_without_orientation_probe(self, qtbot, tmp_path):
        first = tmp_path / "first.png"
        spread = tmp_path / "spread.png"
        last = tmp_path / "last.png"
        _save_image(first, 100, 200)
        _save_image(spread, 300, 150)
        _save_image(last, 100, 200)
        w, model = self._make_controller(qtbot)
        model.set_items([str(first), str(spread), str(last)], None)
        _image_viewer(w).set_image_spread(pages=3)

        assert _image_viewer(w).display_count(0, model.paths) == 3
        assert len(w._resolve_viewer_batch(model.paths, 0, str(first)).contexts) == 3

    def test_single_widget_viewer_does_not_expand_display_count(self, qtbot):
        class GreedySingleViewer(WidgetViewerPlugin):
            NAME = "_test_single_display_count_ignored"
            EXTENSIONS = (".singleview",)
            PRIORITY = 1

            def display_count(self, current_index, paths):
                return 3

        from wafer.plugin.viewer.handler import viewer_resolver

        viewer_resolver.registry.register(GreedySingleViewer)
        w, model = self._make_controller(qtbot)
        model.set_items(["a.singleview", "b.singleview", "c.singleview"], None)

        assert w._display_count(GreedySingleViewer.NAME, 0, model.paths) == 1


def test_format_meta_no_collectors_omits_key():
    engine = _mock_engine(get_collection_status=[])
    result = _format_meta(engine, "/a.png", "")
    file_rec = result["source"]
    assert "collected by" not in file_rec


class TestPathChangedClear:
    def _make_controller(self, qtbot):
        from wafer.app.viewer.preview.file_model import FileViewModel
        from wafer.app.viewer.preview.meta_panel import MetaViewerWidget

        model = FileViewModel()
        cv = ContentViewerWidget()
        mv = MetaViewerWidget()
        qtbot.addWidget(cv)
        qtbot.addWidget(mv)
        w = FileViewerController(model, cv, mv)
        return w, model, cv, mv

    def test_path_none_clears_viewers(self, qtbot):
        w, model, cv, mv = self._make_controller(qtbot)
        from wafer.app.viewer.preview.content_viewer import _PLACEHOLDER_PAGE

        w._on_path_changed(None)
        assert cv._current_plugin_name == _PLACEHOLDER_PAGE
        assert not mv._placeholder.isHidden()
        assert w._loading_path is None
        assert w._pending_meta is None
        assert w._pending_content is None

    def test_fetch_meta_closes_its_engine(self, qtbot, monkeypatch):
        w, model, _cv, _mv = self._make_controller(qtbot)
        model._dbpath_getter = lambda: "missing.db"
        closed = []
        monkeypatch.setattr("wafer.app.viewer.preview.file_viewer.FileSearchEngine.close", lambda self: closed.append(self))
        monkeypatch.setattr(w._dispatcher, "post", lambda fn, **kwargs: fn())
        monkeypatch.setattr(w._dispatcher, "invoke", lambda fn: None)

        w._fetch_meta("a.png", lambda *a: None)

        assert len(closed) == 1


class TestReloadShownFiles:
    FIRST = _context("/archive.zip::first.png", source="/archive.zip", render_path="/cache/first.png")
    SECOND = _context("/archive.zip::second.png", source="/archive.zip", render_path="/cache/second.png")

    def _showing(self, qtbot, monkeypatch, current, contexts):
        from wafer.app.viewer.preview.file_model import FileViewModel
        from wafer.app.viewer.preview.meta_panel import MetaViewerWidget

        model = FileViewModel()
        cv, mv = ContentViewerWidget(), MetaViewerWidget()
        qtbot.addWidget(cv)
        qtbot.addWidget(mv)
        controller = FileViewerController(model, cv, mv)
        monkeypatch.setattr(controller._dispatcher, "post", lambda *args, **kwargs: None)
        monkeypatch.setattr(controller._dispatcher, "invoke", lambda fn: None)
        paths = list(dict.fromkeys([current, *(c.path for c in contexts)]))
        model.set_items(paths, paths)
        model.set_path(current)
        controller._set_target_contexts(contexts)
        reloaded = []
        monkeypatch.setattr(controller, "_on_path_changed", reloaded.append)
        return controller, model, reloaded

    def test_settings_change_reloads_from_the_first_shown_file(self, qtbot, monkeypatch):
        controller, model, reloaded = self._showing(qtbot, monkeypatch, self.SECOND.path, (self.FIRST, self.SECOND))

        controller._on_viewer_settings_changed()

        assert model.path() == self.FIRST.path

    def test_settings_change_reloads_in_place_when_the_first_shown_file_is_current(self, qtbot, monkeypatch):
        controller, model, reloaded = self._showing(qtbot, monkeypatch, self.FIRST.path, (self.FIRST, self.SECOND))

        controller._on_viewer_settings_changed()

        assert model.path() == self.FIRST.path
        assert reloaded == [self.FIRST.path]

    def test_a_changed_shown_file_rerenders(self, qtbot, monkeypatch):
        controller, model, reloaded = self._showing(qtbot, monkeypatch, "/a.png", (_context("/a.png"), _context("/b.png")))

        assert controller.reload_paths(["/b.png"]) is True
        assert reloaded == ["/a.png"]

    def test_a_changed_render_path_rerenders(self, qtbot, monkeypatch):
        controller, model, reloaded = self._showing(qtbot, monkeypatch, self.FIRST.path, (self.FIRST,))

        assert controller.reload_paths([self.FIRST.render_path]) is True
        assert reloaded == [self.FIRST.path]

    def test_other_files_do_not_rerender(self, qtbot, monkeypatch):
        controller, model, reloaded = self._showing(qtbot, monkeypatch, "/a.png", (_context("/a.png"),))

        assert controller.reload_paths(["/c.png"]) is False
        assert reloaded == []


def test_image_viewer_reads_the_new_image_after_its_paths_are_discarded(qtbot, tmp_path):
    path = tmp_path / "a.png"
    _save_image(path, 40, 30)
    viewer = ImageViewer()
    assert viewer.load_images([str(path)])[0][1].size().toTuple() == (40, 30)
    _save_image(path, 80, 60)

    viewer._image_cache.discard_paths([str(path)])

    assert viewer.load_images([str(path)])[0][1].size().toTuple() == (80, 60)


class TestSpreadFollowsTheGatheredList:
    ARCHIVE = "C:/a/z.zip"
    M1, M2, M3 = (f"C:/a/z.zip::{name}" for name in ("1.png", "2.png", "3.png"))
    P, Q, R = "C:/a/p.png", "C:/a/q.png", "C:/a/r.png"

    def _setup(self, qtbot, monkeypatch, viewer_inline: bool, grid_paths=None):
        from types import SimpleNamespace
        from wafer.app.viewer.grid.items import GridItemModel
        from wafer.app.viewer.preview.file_list_provider import FileListProvider, ListMode
        from wafer.app.viewer.preview.file_model import FileViewModel
        from wafer.app.viewer.preview.meta_panel import MetaViewerWidget
        from wafer.builtins.filters import SourceChildrenFilter
        from wafer.core.common.virtual_paths import source_path
        from wafer.plugin.viewer.handler import viewer_resolver

        members = [self.M1, self.M2, self.M3]
        model = FileViewModel()
        model._dbpath_getter = lambda: ":memory:"
        grid = GridItemModel()
        provider = FileListProvider(model, grid)
        cv, mv = ContentViewerWidget(), MetaViewerWidget()
        qtbot.addWidget(cv)
        qtbot.addWidget(mv)
        controller = FileViewerController(model, cv, mv, provider)
        _image_viewer(controller).set_image_spread(pages=2)
        provider_queue, viewer_queue, rendered = [], [], []
        monkeypatch.setattr(provider._dispatcher, "post", lambda fn, cancel=None, **k: provider_queue.append((fn, cancel)))
        monkeypatch.setattr(provider._dispatcher, "invoke", lambda fn: provider_queue.append((fn, None)))
        monkeypatch.setattr(
            provider._composer,
            "execute",
            lambda engine, entries, *a: (members, [source_path(p) for p in members], [1.0] * 3) if entries[0][0] is SourceChildrenFilter else ([], [], []),
        )
        monkeypatch.setattr("wafer.app.viewer.preview.file_viewer._format_meta", lambda engine, path, dbpath: {"_path": path})
        monkeypatch.setattr(mv, "set_data", lambda data: None)
        if viewer_inline:
            monkeypatch.setattr(controller._dispatcher, "post", lambda fn, cancel=None, **k: fn())
            monkeypatch.setattr(controller._dispatcher, "invoke", lambda fn: fn())
        else:
            monkeypatch.setattr(controller._dispatcher, "post", lambda fn, cancel=None, **k: viewer_queue.append((fn, cancel)))
            monkeypatch.setattr(controller._dispatcher, "invoke", lambda fn: viewer_queue.append((fn, None)))
        monkeypatch.setattr(viewer_resolver, "render", lambda contexts, plugin_name=None: rendered.append(tuple(c.path for c in contexts)))

        def drain(queue):
            while queue:
                fn, cancel = queue.pop(0)
                if cancel is None or not cancel.is_cancelled():
                    fn()

        paths = grid_paths or [self.P, self.M3, self.Q, self.M1, self.R]
        grid.set_items(paths, [source_path(p) for p in paths], [1.0] * len(paths))
        provider.set_mode(ListMode.SYNC)
        provider.set_open_contained_files_as_list(True)
        return SimpleNamespace(
            model=model,
            controller=controller,
            provider=provider,
            provider_queue=provider_queue,
            viewer_queue=viewer_queue,
            drain=drain,
            rendered=rendered,
        )

    def teardown_method(self):
        from wafer.plugin.viewer.handler import viewer_resolver

        viewer_resolver.registry.instance(_IMAGE_VIEWER_NAME).set_image_spread(pages=1)

    def test_a_spread_shows_the_gathered_neighbour(self, qtbot, monkeypatch):
        s = self._setup(qtbot, monkeypatch, viewer_inline=True)
        s.provider.on_file_set(self.M1)
        assert s.controller.current_paths() == (self.M1, self.R)

        s.drain(s.provider_queue)

        assert s.model.paths == [self.P, self.Q, self.M1, self.M2, self.M3, self.R]
        assert s.controller.current_paths() == (self.M1, self.M2)
        assert s.rendered[-1] == (self.M1, self.M2)
        assert s.controller.navigate_next(by_display_count=True) == self.M3

    def test_a_spread_step_pressed_while_gathering_moves_through_the_gathered_list(self, qtbot, monkeypatch):
        s = self._setup(qtbot, monkeypatch, viewer_inline=True)
        s.provider.on_file_set(self.M1)
        assert s.controller.current_paths() == (self.M1, self.R)

        assert s.controller.navigate_next(by_display_count=True) is None
        s.drain(s.provider_queue)

        assert s.model.path() == self.M3
        assert s.controller.current_paths() == (self.M3, self.R)
        assert s.rendered[-1] == (self.M3, self.R)

    def test_a_member_at_the_end_of_the_list_shows_the_gathered_neighbour(self, qtbot, monkeypatch):
        s = self._setup(qtbot, monkeypatch, viewer_inline=True, grid_paths=[self.P, self.Q, self.M1])
        s.provider.on_file_set(self.M1)
        assert s.controller.current_paths() == (self.M1,)

        s.drain(s.provider_queue)

        assert s.model.paths == [self.P, self.Q, self.M1, self.M2, self.M3]
        assert s.controller.current_paths() == (self.M1, self.M2)
        assert s.rendered[-1] == (self.M1, self.M2)

    def test_a_resolve_waiting_for_meta_does_not_draw_the_pre_gather_spread(self, qtbot, monkeypatch):
        s = self._setup(qtbot, monkeypatch, viewer_inline=False)
        s.provider.on_file_set(self.M1)
        meta_task, resolve_task = s.viewer_queue.pop(0), s.viewer_queue.pop(0)
        resolve_task[0]()
        s.viewer_queue.pop(0)[0]()

        s.drain(s.provider_queue)
        meta_task[0]()
        s.drain(s.viewer_queue)

        assert s.rendered == [(self.M1, self.M2)]
        assert s.controller.current_paths() == (self.M1, self.M2)

    def test_an_equal_list_does_not_render_again(self, qtbot, monkeypatch):
        s = self._setup(qtbot, monkeypatch, viewer_inline=True)
        s.provider.on_file_set(self.M1)
        s.drain(s.provider_queue)
        rendered = len(s.rendered)

        s.model.set_items(list(s.model.paths), list(s.model.sources))

        assert len(s.rendered) == rendered
        assert s.controller.current_paths() == (self.M1, self.M2)

    def test_a_gather_that_lands_before_the_viewer_resolves_still_renders(self, qtbot, monkeypatch):
        s = self._setup(qtbot, monkeypatch, viewer_inline=False)
        s.provider.on_file_set(self.M1)

        s.drain(s.provider_queue)
        s.drain(s.viewer_queue)

        assert s.rendered == [(self.M1, self.M2)]
        assert s.controller.current_paths() == (self.M1, self.M2)

    def test_a_resolve_against_a_replaced_list_is_dropped(self, qtbot, monkeypatch):
        s = self._setup(qtbot, monkeypatch, viewer_inline=False)
        s.provider.set_open_contained_files_as_list(False)
        s.provider.on_file_set(self.M1)
        s.model.itemsChanged.disconnect()

        s.model.set_items([self.P, self.M1, self.Q], [self.P, self.ARCHIVE, self.Q])
        s.drain(s.viewer_queue)

        assert s.rendered == []


class TestShownFileOutsideTheList:
    ARCHIVE = "C:/a/z.foo"
    M1, M2, M3 = (f"C:/a/z.foo::{name}" for name in ("1.png", "2.png", "3.png"))
    P, Q, R, X = "C:/a/p.png", "C:/a/q.png", "C:/a/r.png", "C:/b/x.png"

    def _setup(self, qtbot, monkeypatch, grid_paths):
        from types import SimpleNamespace
        from wafer.app.viewer.grid.items import GridItemModel
        from wafer.app.viewer.preview.file_list_provider import FileListProvider, ListMode
        from wafer.app.viewer.preview.file_model import FileViewModel
        from wafer.app.viewer.preview.meta_panel import MetaViewerWidget
        from wafer.builtins.filters import SourceChildrenFilter
        from wafer.core.common.virtual_paths import source_path
        from wafer.plugin.viewer.handler import viewer_resolver

        members = [self.M1, self.M2, self.M3]
        model = FileViewModel(dbpath_getter=lambda: ":memory:")
        grid = GridItemModel()
        provider = FileListProvider(model, grid)
        cv, mv = ContentViewerWidget(), MetaViewerWidget()
        qtbot.addWidget(cv)
        qtbot.addWidget(mv)
        controller = FileViewerController(model, cv, mv, provider)
        _image_viewer(controller).set_image_spread(pages=1)
        provider_queue, viewer_queue, rendered, meta = [], [], [], []
        monkeypatch.setattr(provider._dispatcher, "post", lambda fn, cancel=None, **k: provider_queue.append((fn, cancel)))
        monkeypatch.setattr(provider._dispatcher, "invoke", lambda fn: provider_queue.append((fn, None)))
        monkeypatch.setattr(
            provider._composer,
            "execute",
            lambda engine, entries, *a: (members, [source_path(p) for p in members], [1.0] * 3) if entries[0][0] is SourceChildrenFilter and entries[0][1]["source"] == self.ARCHIVE else ([], [], []),
        )
        monkeypatch.setattr("wafer.app.viewer.preview.file_viewer._format_meta", lambda engine, path, dbpath: {"_path": path})
        monkeypatch.setattr(mv, "set_data", lambda data: meta.append(data["_path"]))
        monkeypatch.setattr(controller._dispatcher, "post", lambda fn, cancel=None, **k: viewer_queue.append((fn, cancel)))
        monkeypatch.setattr(controller._dispatcher, "invoke", lambda fn: viewer_queue.append((fn, None)))
        monkeypatch.setattr(viewer_resolver, "render", lambda contexts, plugin_name=None: rendered.append(tuple(c.path for c in contexts)))

        def drain(*queues):
            for queue in queues or (provider_queue, viewer_queue):
                while queue:
                    fn, cancel = queue.pop(0)
                    if cancel is None or not cancel.is_cancelled():
                        fn()

        def search(paths):
            provider.on_search_results(paths, [source_path(p) for p in paths])

        grid.set_items(grid_paths, [source_path(p) for p in grid_paths], [1.0] * len(grid_paths))
        provider.set_mode(ListMode.SYNC)
        return SimpleNamespace(model=model, controller=controller, provider=provider, provider_queue=provider_queue, viewer_queue=viewer_queue, drain=drain, search=search, rendered=rendered, meta=meta)

    def _start_slideshow(self, s):
        s.controller._restore_state({"autoplay_interval": 1, "autoplay_loop": True})
        s.controller.start_autoplay()

    def _wait_for(self, qtbot, s, condition, *queues):
        def ready():
            s.drain(*queues)
            return condition()

        qtbot.waitUntil(ready, timeout=1000)

    def test_a_file_opened_outside_the_new_list_is_drawn(self, qtbot, monkeypatch):
        s = self._setup(qtbot, monkeypatch, [self.P, self.Q, self.R])
        s.provider.on_file_set(self.P)
        s.drain()

        s.provider.on_file_set(self.X)
        s.search([self.P, self.Q])
        s.drain()

        assert s.model.path() == self.X
        assert s.rendered[-1] == (self.X,)
        assert s.meta[-1] == self.X

    def test_the_slideshow_goes_on_when_its_file_leaves_the_list(self, qtbot, monkeypatch):
        s = self._setup(qtbot, monkeypatch, [self.P, self.Q, self.R])
        s.provider.on_file_set(self.P)
        s.drain()
        self._start_slideshow(s)
        qtbot.waitUntil(lambda: s.model.path() == self.Q, timeout=1000)

        s.search([self.P, self.R])
        self._wait_for(qtbot, s, lambda: s.rendered[-1] == (self.Q,))
        self._wait_for(qtbot, s, lambda: s.model.path() == self.P)

        s.controller.stop_autoplay()

    def test_reloading_a_file_outside_the_list_draws_that_file(self, qtbot, monkeypatch):
        s = self._setup(qtbot, monkeypatch, [self.P, self.Q, self.R])
        s.provider.on_file_set(self.X)
        s.drain()
        s.search([self.Q, self.R])
        s.drain()
        assert s.model.current_index() is None

        assert s.controller.reload_paths([self.X]) is True
        s.drain()

        assert s.rendered[-1] == (self.X,)
        assert s.meta[-1] == self.X

    def test_a_slideshow_step_held_over_new_search_results_goes_on(self, qtbot, monkeypatch):
        s = self._setup(qtbot, monkeypatch, [self.P, self.M1, self.Q, self.R])
        s.provider.set_open_contained_files_as_list(True)
        s.provider.on_file_set(self.P)
        s.drain()
        self._start_slideshow(s)
        self._wait_for(qtbot, s, lambda: s.rendered[-1] == (self.M1,), s.viewer_queue)
        assert s.provider.is_gathering
        qtbot.waitUntil(lambda: not s.controller._autoplay_timer.isActive(), timeout=1000)
        assert s.model.path() == self.M1

        s.search([self.P, self.M1, self.Q, self.R, self.X])
        self._wait_for(qtbot, s, lambda: s.rendered[-1] == (self.M2,))
        self._wait_for(qtbot, s, lambda: s.model.path() == self.M3)

        s.controller.stop_autoplay()
