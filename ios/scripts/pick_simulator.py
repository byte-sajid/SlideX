#!/usr/bin/env python3
"""Print the UDID of the newest available iPhone simulator.

Used by CI so the job does not hard-code a device name that changes with every
Xcode release. Exits non-zero when no iPhone simulator is installed.
"""

from __future__ import annotations

import json
import subprocess
import sys


def main() -> int:
    try:
        raw = subprocess.run(
            ["xcrun", "simctl", "list", "devices", "available", "-j"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        runtimes = json.loads(raw)["devices"]
    except Exception as exc:  # pragma: no cover - CI only
        print(f"cannot list simulators: {exc}", file=sys.stderr)
        return 1

    # Runtime keys look like "com.apple.CoreSimulator.SimRuntime.iOS-17-5";
    # sorting them descending picks the newest iOS first.
    for runtime in sorted(runtimes, reverse=True):
        if "iOS" not in runtime:
            continue
        for device in runtimes[runtime]:
            name = device.get("name", "")
            if device.get("isAvailable") and name.startswith("iPhone"):
                print(device["udid"])
                return 0

    print("no available iPhone simulator", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
