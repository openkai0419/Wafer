from __future__ import annotations

import random
import string
from datetime import datetime

from ..plugin.rename.base import BaseRenameSourcePlugin, RenameConfigWidget
from ..core.lang.manager import t


class NameSource(BaseRenameSourcePlugin):
    NAME = "name"
    DISPLAY_NAME = "Name"

    def evaluate(self, segment):
        return segment.stem


class FixedSource(BaseRenameSourcePlugin):
    NAME = "fixed"
    DISPLAY_NAME = "Fixed"

    def __init__(self, text: str = "_"):
        self.text = text

    def evaluate(self, segment):
        return self.text

    def settings(self):
        return {"text": self.text}

    def load_settings(self, settings):
        self.text = settings.get("text", "_")

    def create_config_widget(self, parent=None, **context):
        w = RenameConfigWidget(parent)
        w.add_text(self, "text", t("text"))
        return w


class SequentialSource(BaseRenameSourcePlugin):
    NAME = "seq"
    DISPLAY_NAME = "Sequential"
    FOLLOWS_ROW_ORDER = True

    def __init__(self, start: int = 1, step: int = 1, padding: int = 3):
        self.start = start
        self.step = step
        self.padding = padding

    def evaluate(self, segment):
        return str(self.start + segment.index * self.step).zfill(self.padding)

    def settings(self):
        return {"start": self.start, "step": self.step, "padding": self.padding}

    def load_settings(self, settings):
        self.start = settings.get("start", 1)
        self.step = settings.get("step", 1)
        self.padding = settings.get("padding", 3)

    def create_config_widget(self, parent=None, **context):
        w = RenameConfigWidget(parent)
        w.add_number("Start: ", self, "start", 0, 9999)
        w.add_number("Step: ", self, "step", 0, 9999)
        w.add_number("Pad: ", self, "padding", 0, 9999)
        return w


class DateSource(BaseRenameSourcePlugin):
    NAME = "datetime"
    DISPLAY_NAME = "Datetime"
    DEFAULT_FMT = "%Y%m%d_%H%M%S"

    def __init__(self, source: str = "modified", fmt: str = ""):
        self.source = source
        self.fmt = fmt or self.DEFAULT_FMT

    def evaluate(self, segment):
        if self.source == "now":
            ts = datetime.now().timestamp()
        else:
            raw = segment.metadata.get(self.source)
            ts = float(raw) if raw else None
        if not ts:
            return ""
        try:
            return datetime.fromtimestamp(ts).strftime(self.fmt)
        except (ValueError, OSError):
            return "?"

    def settings(self):
        return {"source": self.source, "fmt": self.fmt}

    def load_settings(self, settings):
        self.source = settings.get("source", "modified")
        self.fmt = settings.get("fmt", "") or self.DEFAULT_FMT

    def create_config_widget(self, parent=None, **context):
        w = RenameConfigWidget(parent)
        w.add_choice("Source", ["modified", "created", "now"], self, "source")
        w.add_text(self, "fmt", t("format e.g. %Y%m%d"))
        return w


class MetaSource(BaseRenameSourcePlugin):
    NAME = "meta"
    DISPLAY_NAME = "Meta (Raw)"

    def __init__(self, key: str = ""):
        self.key = key

    def evaluate(self, segment):
        return segment.metadata.get(self.key, "")

    def settings(self):
        return {"key": self.key}

    def load_settings(self, settings):
        self.key = settings.get("key", "")

    def create_config_widget(self, parent=None, **context):
        meta_keys = context.get("meta_keys") or ["width", "height", "dpi", "name", "size"]
        if not self.key:
            self.key = meta_keys[0]
        w = RenameConfigWidget(parent)
        w.add_choice("Key", meta_keys, self, "key")
        return w


class RandomSource(BaseRenameSourcePlugin):
    NAME = "random"
    DISPLAY_NAME = "Random"

    POOLS = {
        "alphanum": string.ascii_lowercase + string.digits,
        "hex": string.hexdigits[:16],
        "digits": string.digits,
        "alpha": string.ascii_lowercase,
    }

    def __init__(self, chars: str = "alphanum", length: int = 6):
        self.chars = chars
        self.length = length
        self.drawn: dict[str, str] = {}

    def evaluate(self, segment):
        key = str(segment.original_path)
        if key not in self.drawn:
            pool = self.POOLS.get(self.chars, self.POOLS["alphanum"])
            self.drawn[key] = "".join(random.choices(pool, k=self.length))
        return self.drawn[key]

    def settings(self):
        return {"chars": self.chars, "length": self.length}

    def load_settings(self, settings):
        self.chars = settings.get("chars", "alphanum")
        self.length = settings.get("length", 6)
        self.drawn.clear()

    def create_config_widget(self, parent=None, **context):
        w = RenameConfigWidget(parent)
        w.add_choice("Chars", list(self.POOLS), self, "chars", then=self.drawn.clear)
        w.add_number("Len: ", self, "length", 1, 32, then=self.drawn.clear)
        return w
