"""``python -m slidex`` entry point."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import APP_NAME, __version__
from .config import Config
from .logging_setup import setup_logging


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="slidex",
        description=f"{APP_NAME} — presentation remote and gyroscope laser pointer (desktop).",
    )
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    parser.add_argument("--port", type=int, help="TCP control port (default 8765)")
    parser.add_argument("--udp-port", type=int, help="UDP motion port (default 8766)")
    parser.add_argument("--config", type=Path, help="path to a config.json")
    parser.add_argument("--log-level", choices=["DEBUG", "INFO", "WARNING", "ERROR"], help="console log level")
    parser.add_argument("--no-tray", action="store_true", help="do not create a system tray icon")
    parser.add_argument("--minimized", action="store_true", help="start hidden in the tray")
    parser.add_argument("--diagnose", action="store_true", help="print diagnostics as JSON and exit")
    parser.add_argument("--headless-selftest", action="store_true", help="run the self-test and exit")
    return parser


def _apply_overrides(config: Config, args: argparse.Namespace) -> None:
    if args.port:
        if not 1 <= args.port <= 65535:
            raise SystemExit("--port must be between 1 and 65535")
        config.tcp_port = args.port
    if args.udp_port:
        if not 1 <= args.udp_port <= 65535:
            raise SystemExit("--udp-port must be between 1 and 65535")
        config.udp_port = args.udp_port
    if config.tcp_port == config.udp_port:
        raise SystemExit("TCP and UDP ports must differ")
    if args.log_level:
        config.log_level = args.log_level


def run_diagnose(config: Config) -> int:
    from PyQt6.QtCore import QCoreApplication

    from .core.controller import Controller

    QCoreApplication.instance() or QCoreApplication([])
    controller = Controller(config)
    report: dict[str, object] = {"app": APP_NAME, "version": __version__}
    try:
        controller.start()
        report.update(controller.diagnostics())
        report["bind_ok"] = True
    except OSError as exc:
        # Still report interfaces and firewall hints: a port clash is exactly
        # when the user needs to know which address to hand to the phone.
        report.update(controller.static_diagnostics())
        report["tcp_listening"] = False
        report["udp_listening"] = False
        report["bind_ok"] = False
        report["error"] = str(exc)
    finally:
        controller.stop()
    print(json.dumps(report, indent=2))
    return 0 if report.get("bind_ok") else 1


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = Config.load(args.config)
    _apply_overrides(config, args)
    setup_logging(config.log_level)

    if args.headless_selftest:
        from .selftest import run_selftest

        return run_selftest()
    if args.diagnose:
        return run_diagnose(config)

    from PyQt6.QtWidgets import QApplication

    from .app import SlideXApp, install_exception_hook

    qapp = QApplication(sys.argv[:1])
    install_exception_hook(qapp)
    runner = SlideXApp(
        qapp,
        config,
        use_tray=not args.no_tray,
        start_minimized=args.minimized,
    )
    try:
        return runner.run()
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
