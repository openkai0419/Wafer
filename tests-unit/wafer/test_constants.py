import importlib.util

import pytest

from wafer import constants


def load_constants(monkeypatch, **env):
    for name in ("WAFER_DEV", "WAFER_MEMWATCH"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    spec = importlib.util.spec_from_file_location("constants_under_test", constants.__file__)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("env, memwatch, trace", [
    ({}, False, False),
    ({"WAFER_MEMWATCH": "1"}, False, False),
    ({"WAFER_MEMWATCH": "trace"}, False, False),
    ({"WAFER_DEV": "1"}, False, False),
    ({"WAFER_DEV": "1", "WAFER_MEMWATCH": "1"}, True, False),
    ({"WAFER_DEV": "1", "WAFER_MEMWATCH": "on"}, True, False),
    ({"WAFER_DEV": "1", "WAFER_MEMWATCH": "trace"}, True, True),
    ({"WAFER_DEV": "1", "WAFER_MEMWATCH": "off"}, False, False),
])
def test_memwatch_runs_only_in_dev_mode_when_asked(monkeypatch, env, memwatch, trace):
    module = load_constants(monkeypatch, **env)
    assert (module.MEMWATCH, module.MEMWATCH_TRACE) == (memwatch, trace)
