import os
import time
import pytest
from pathlib import Path

from wafer.plugin.rename.base import SegmentInfo
from wafer.builtins.rename_sources import (
    NameSource,
    FixedSource,
    SequentialSource,
    MetaSource,
    DateSource,
    RandomSource,
)


def _seg(**kw):
    defaults = dict(
        index=0,
        total=5,
        original_path=Path("/test/photo.jpg"),
        stem="photo",
        ext="jpg",
    )
    defaults.update(kw)
    return SegmentInfo(**defaults)


class TestNameSource:
    def test_evaluate(self):
        assert NameSource().evaluate(_seg()) == "photo"


class TestFixedSource:
    def test_custom_text(self):
        assert FixedSource("--").evaluate(_seg()) == "--"

    def test_settings_roundtrip(self):
        s2 = FixedSource()
        s2.load_settings(FixedSource("x").settings())
        assert s2.evaluate(_seg()) == "x"


class TestSequentialSource:
    def test_default(self):
        assert SequentialSource().evaluate(_seg(index=0)) == "001"
        assert SequentialSource().evaluate(_seg(index=4)) == "005"

    def test_custom_start_step_pad(self):
        s = SequentialSource(start=10, step=5, padding=4)
        assert s.evaluate(_seg(index=2)) == "0020"

    def test_settings_roundtrip(self):
        s = SequentialSource(2, 3, 5)
        data = s.settings()
        s2 = SequentialSource()
        s2.load_settings(data)
        assert s2.start == 2
        assert s2.step == 3
        assert s2.padding == 5


class TestMetaSource:
    def test_found(self):
        s = MetaSource(key="width")
        assert s.evaluate(_seg(metadata={"width": "1920"})) == "1920"

    def test_missing(self):
        s = MetaSource(key="missing")
        assert s.evaluate(_seg()) == ""

    def test_settings_roundtrip(self):
        s = MetaSource("dpi")
        data = s.settings()
        s2 = MetaSource()
        s2.load_settings(data)
        assert s2.key == "dpi"


class TestDateSource:
    def test_modified_and_created(self):
        s = DateSource(source="modified", fmt="%Y")
        result = s.evaluate(_seg(metadata={"modified": "1700000000.0"}))
        assert result.isdigit() and len(result) == 4

        s = DateSource(source="created", fmt="%Y%m%d")
        result = s.evaluate(_seg(metadata={"created": "1700000000.0"}))
        assert len(result) == 8

    def test_now(self):
        s = DateSource(source="now", fmt="%Y")
        result = s.evaluate(_seg())
        assert result == str(time.localtime().tm_year)

    def test_no_metadata(self):
        s = DateSource(source="modified")
        assert s.evaluate(_seg()) == ""

    def test_invalid_format_returns_placeholder(self):
        s = DateSource(fmt="%Y%m%d%")
        assert s.evaluate(_seg(metadata={"modified": "1700000000.0"})) == "?"

    def test_bare_percent_returns_placeholder(self):
        s = DateSource(fmt="%")
        assert s.evaluate(_seg(metadata={"modified": "1700000000.0"})) == "?"

    def test_settings_roundtrip(self):
        s = DateSource("created", "%H%M")
        data = s.settings()
        s2 = DateSource()
        s2.load_settings(data)
        assert s2.source == "created"
        assert s2.fmt == "%H%M"

    def test_apply_empty_fmt_restores_default(self):
        s = DateSource()
        s.load_settings({"source": "now", "fmt": ""})
        assert s.fmt == DateSource.DEFAULT_FMT


class TestRandomSource:
    def test_length(self):
        s = RandomSource(length=8)
        result = s.evaluate(_seg())
        assert len(result) == 8

    def test_stable_per_path(self):
        s = RandomSource()
        r1 = s.evaluate(_seg())
        r2 = s.evaluate(_seg())
        assert r1 == r2

    def test_different_paths(self):
        s = RandomSource(length=12)
        r1 = s.evaluate(_seg(original_path=Path("a.jpg")))
        r2 = s.evaluate(_seg(original_path=Path("b.jpg")))
        assert r1 != r2

    def test_hex_pool(self):
        s = RandomSource(chars="hex", length=20)
        r = s.evaluate(_seg())
        assert all(c in "0123456789abcdef" for c in r)

    def test_settings_roundtrip(self):
        s = RandomSource("digits", 10)
        data = s.settings()
        s2 = RandomSource()
        s2.load_settings(data)
        assert s2.chars == "digits"
        assert s2.length == 10


class TestConfigWidgets:
    def test_fixed_changed_on_edit(self, qtbot):
        src = FixedSource("x")
        w = src.create_config_widget()
        qtbot.addWidget(w)
        received = []
        w.changed.connect(lambda: received.append(True))
        from PySide6 import QtWidgets

        ed = w.findChild(QtWidgets.QLineEdit)
        ed.setText("y")
        assert len(received) == 1
        assert src.text == "y"

    def test_meta_sets_initial_key(self, qtbot):
        src = MetaSource()
        w = src.create_config_widget(meta_keys=["width", "height"])
        qtbot.addWidget(w)
        assert src.key == "width"

    def test_meta_preserves_key(self, qtbot):
        src = MetaSource(key="height")
        w = src.create_config_widget(meta_keys=["width", "height"])
        qtbot.addWidget(w)
        assert src.key == "height"
