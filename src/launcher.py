# -*- coding: utf-8 -*-
"""Entry point for both the GUI and the headless CLI of Wallpaper 转换器."""
from __future__ import annotations

import multiprocessing
import sys


def main() -> None:
    argv = sys.argv[1:]
    if "--cli" in argv:
        from wpconv.cli import main as cli_main
        raise SystemExit(cli_main([a for a in argv if a != "--cli"]))
    from wpconv.gui import main as gui_main
    gui_main(argv)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
