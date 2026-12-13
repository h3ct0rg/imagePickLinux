import os
import sys
from pathlib import Path

import atexit
import shutil
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# aislar QSettings (portal/authorized) de la configuración real del usuario
os.environ["XDG_CONFIG_HOME"] = _config_dir = tempfile.mkdtemp(prefix="imagetacker-test-config-")
atexit.register(shutil.rmtree, _config_dir, True)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from PyQt6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app
