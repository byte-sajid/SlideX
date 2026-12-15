"""PyInstaller entry point for the packaged SlideX desktop app."""

from __future__ import annotations

from slidex.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
