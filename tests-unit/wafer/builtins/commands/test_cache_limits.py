import pytest
from PySide6 import QtWidgets

from wafer.builtins.commands import cache_limits
from wafer.builtins.commands.cache_limits import CacheLimitsDialog
from wafer.core.db.cache_limit import db_cache_limit_mb, save_db_cache_limit
from wafer.core.files.shared_image_cache import IMAGE_CACHE_KEY, image_cache_limit_mb, shared_image_cache
from wafer.core.store.settings import app_settings


@pytest.fixture(autouse=True)
def restore():
    image_before = shared_image_cache().max_bytes
    db_before = db_cache_limit_mb()
    yield
    app_settings.settings.remove(IMAGE_CACHE_KEY)
    shared_image_cache().max_bytes = image_before
    save_db_cache_limit(db_before)


@pytest.fixture(autouse=True)
def restart_prompts(monkeypatch):
    prompts = []
    monkeypatch.setattr(cache_limits, "ask_restart_all", lambda body, parent=None: prompts.append((body, parent)))
    return prompts


def test_changing_the_database_limit_asks_to_restart(qtbot, restart_prompts):
    save_db_cache_limit(512)
    parent = QtWidgets.QWidget()
    qtbot.addWidget(parent)
    dialog = CacheLimitsDialog(parent)
    dialog.db_limit.setValue(256)
    dialog.save()
    assert len(restart_prompts) == 1
    assert restart_prompts[0][1] is parent
    assert dialog.result() == QtWidgets.QDialog.Accepted


def test_changing_only_the_image_limit_does_not_ask_to_restart(qtbot, restart_prompts):
    save_db_cache_limit(512)
    dialog = CacheLimitsDialog()
    qtbot.addWidget(dialog)
    dialog.image_limit.setValue(1024)
    dialog.save()
    assert restart_prompts == []
    assert image_cache_limit_mb() == 1024


def test_dialog_starts_from_the_saved_values(qtbot):
    save_db_cache_limit(1024)
    dialog = CacheLimitsDialog()
    qtbot.addWidget(dialog)
    assert dialog.image_limit.value() == image_cache_limit_mb()
    assert dialog.db_limit.value() == 1024


def test_saving_stores_both_limits(qtbot):
    dialog = CacheLimitsDialog()
    qtbot.addWidget(dialog)
    dialog.image_limit.setValue(1024)
    dialog.db_limit.setValue(256)
    dialog.save()
    assert image_cache_limit_mb() == 1024
    assert shared_image_cache().max_bytes == 1024 * 1024 * 1024
    assert db_cache_limit_mb() == 256


def test_low_database_limit_warns_about_speed(qtbot):
    dialog = CacheLimitsDialog()
    qtbot.addWidget(dialog)
    dialog.db_limit.setValue(512)
    assert dialog.db_warning.isHidden()
    dialog.db_limit.setValue(128)
    assert not dialog.db_warning.isHidden()
