# -*- coding: utf-8 -*-
"""Headless command-line interface (used for batch scripting and automated tests)."""
from __future__ import annotations

import argparse
import io
import json
import os
import sys
from pathlib import Path

from . import __version__
from .engine import run_batch
from .paths import default_output_dir
from .pkg import expand_input
from .we_render import RenderOptions, normalize_options


def _out(msg: str) -> None:
    if sys.stdout is None:
        return
    try:
        print(msg, flush=True)
    except Exception:  # noqa: BLE001
        pass


def main(argv: list[str] | None = None) -> int:
    # PyInstaller --windowed builds have no stdout; give argparse somewhere to write.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")

    parser = argparse.ArgumentParser(
        prog="WallpaperConverter --cli",
        description="Wallpaper 转换器 CLI：把 Wallpaper Engine 壁纸 / 媒体文件转为 MP4 与 MP3",
    )
    parser.add_argument("inputs", nargs="+", help="壁纸目录、project.json、scene.pkg、.tex、视频或音频文件")
    parser.add_argument("-o", "--out", "--output", dest="out", default=None, help="输出根目录")
    parser.add_argument("--no-mp4", action="store_true", help="不输出 MP4")
    parser.add_argument("--no-mp3", action="store_true", help="不输出 MP3")
    parser.add_argument("--render-seconds", type=float, default=10.0,
                        help="粒子/着色器 Scene 实时渲染录制的时长（秒，2~120，默认 10）")
    parser.add_argument("--render-fps", type=int, default=60, choices=[30, 60],
                        help="实时渲染 Scene 的目标帧率（30 或 60，默认 60）")
    parser.add_argument("--render-res", default="1080p",
                        help="实时渲染 Scene 的分辨率：1080p / 1440p / 4k（默认 1080p）")
    parser.add_argument("--no-render", action="store_true",
                        help="关闭粒子/着色器 Scene 的实时渲染录制（仅提取内嵌视频与音频）")
    parser.add_argument("--report", default=None, help="把 JSON 转换报告写入该文件")
    parser.add_argument("-q", "--quiet", action="store_true", help="不打印实时日志")
    parser.add_argument("--version", action="version", version=f"Wallpaper 转换器 {__version__}")
    args = parser.parse_args(argv)

    try:
        ropts = normalize_options(RenderOptions(
            duration=args.render_seconds, fps=args.render_fps,
            resolution=args.render_res, enabled=not args.no_render,
        ))
    except ValueError as e:
        parser.error(str(e))

    outroot = Path(args.out).expanduser() if args.out else default_output_dir()
    expanded: list[str] = []
    seen: set[str] = set()
    for raw in args.inputs:
        for item in expand_input(raw):
            k = os.path.normcase(os.path.abspath(item))
            if k not in seen:
                seen.add(k)
                expanded.append(item)
    if not expanded:
        _out("没有可处理的输入。")
        return 2

    def emit(kind: str, payload: dict) -> None:
        if args.quiet:
            return
        if kind == "log":
            _out(payload.get("text", ""))

    want_mp4 = not args.no_mp4
    want_mp3 = not args.no_mp3
    try:
        report = run_batch(expanded, str(outroot), want_mp4=want_mp4, want_mp3=want_mp3, emit=emit,
                           render_options=ropts)
    except Exception as e:  # noqa: BLE001
        _out(f"错误：{e}")
        if args.report:
            try:
                rp = Path(args.report)
                rp.parent.mkdir(parents=True, exist_ok=True)
                rp.write_text(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False, indent=2), encoding="utf-8")
            except OSError:
                pass
        return 1

    summary = report["summary"]
    report["ok"] = (summary["failed"] == 0 and not summary.get("cancelled", False))
    if args.report:
        try:
            rp = Path(args.report)
            rp.parent.mkdir(parents=True, exist_ok=True)
            rp.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        except OSError as e:
            _out(f"报告写入失败：{e}")

    if args.quiet:
        _out(f"完成：成功 {summary['success']}，失败 {summary['failed']}，跳过 {summary['skipped']}；"
             f"MP4 {summary['mp4']} 个，MP3 {summary['mp3']} 个 → {summary['output_dir']}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
