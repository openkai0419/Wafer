import pytest

import wafer.plugin
from wafer.plugin import _EXPORTS


@pytest.mark.parametrize("name", sorted(_EXPORTS))
def test_every_export_resolves(name):
    assert getattr(wafer.plugin, name) is not None


def test_plugins_can_notify_the_user():
    from wafer.plugin import Notifier
    from wafer.qt.common.notifier import Notifier as QtNotifier

    assert Notifier is QtNotifier
