"""Make ``slidebeam`` importable when running pytest from desktop/."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("SLIDEBEAM_CONFIG_DIR", str(Path(__file__).parent / ".tmp-config"))

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
