# -*- coding: utf-8 -*-
"""Runtime path helpers for both source runs and the PyInstaller one-file build."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"))


def resource_dir() -> Path:
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parents[2]


def asset_dir() -> Path:
    return resource_dir() / "assets"


def app_dir() -> Path:
    """Directory that contains the EXE (or the project root while running from source)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def default_output_dir() -> Path:
    return app_dir() / "转换输出"


def find_ffmpeg() -> str:
    env = os.environ.get("WPCONV_FFMPEG")
    if env and Path(env).is_file():
        return env
    exe_name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    candidates = [
        asset_dir() / exe_name,
        resource_dir() / "ffmpeg" / exe_name,
        app_dir() / "assets" / exe_name,
    ]
    for c in candidates:
        if c.is_file():
            return str(c)
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise FileNotFoundError("未找到内置的 ffmpeg.exe，请重新下载完整的程序文件。")
