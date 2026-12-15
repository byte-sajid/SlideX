"""Make ``slidex`` importable when running pytest from desktop/."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("SLIDEX_CONFIG_DIR", str(Path(__file__).parent / ".tmp-config"))

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


import pytest


@pytest.fixture(scope="session", autouse=True)
def qapp():
    """One QApplication for the whole run (widgets need it, signals need it).

    A plain QCoreApplication is upgraded here so every test file shares the
    same instance and no widget is ever created against a non-GUI app object.
    """
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app
