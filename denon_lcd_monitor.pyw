from __future__ import annotations

import os
from pathlib import Path

from denon_input import main


def run() -> int:
    script_dir = Path(__file__).resolve().parent
    os.chdir(script_dir)
    return main(["lcd-monitor"])


if __name__ == "__main__":
    raise SystemExit(run())