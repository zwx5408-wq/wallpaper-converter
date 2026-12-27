# -*- coding: utf-8 -*-
"""Conversion engine: ffmpeg probing, MP4/MP3 jobs, batch orchestration."""
from __future__ import annotations

import os
import re
import subprocess
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

from . import __version__
from .paths import find_ffmpeg
from .pkg import Asset, TaskSpec, analyze_input, cleanup_temp_files
from . import we_render
from .we_render import (RESOLUTIONS, RenderError, RenderOptions, RenderCancelled,
                        find_wallpaper_engine, has_gfxcapture, normalize_options)

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class ConversionError(Exception):
    pass


class CancelledError(Exception):
    pass


@dataclass
class Probe:
    duration: Optional[float] = None
    vcodec: Optional[str] = None
    acodec: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    fps: Optional[float] = None


@dataclass
class OutputFile:
    kind: str                 # "mp4" | "mp3"
    path: str
    size: int
    source: str = ""
    note: str = ""
    lossless_video: Optional[bool] = None
    rendered: bool = False


@dataclass
class TaskResult:
    input_path: str
    kind: str
    title: str
    status: str               # success | failed | skipped | cancelled
    output_dir: str = ""
    outputs: list[OutputFile] = field(default_factory=list)
    message: str = ""
    notes: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #
_INVALID_FN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def sanitize_name(name: str, maxlen: int = 70, fallback: str = "壁纸") -> str:
    s = _INVALID_FN.sub("_", str(name or ""))
    s = re.sub(r"\s+", " ", s).strip().rstrip(". ")
    if len(s) > maxlen:
        s = s[:maxlen].rstrip(". ")
    if not s:
        return fallback
    if s.upper() in _RESERVED_NAMES:
        s = "_" + s
    return s


def format_size(num: float) -> str:
    num = float(num)
    if num >= 1024 ** 3:
        return f"{num / 1024 ** 3:.2f} GB"
    if num >= 1024 ** 2:
        return f"{num / 1024 ** 2:.2f} MB"
    if num >= 1024:
        return f"{num / 1024:.1f} KB"
    return f"{int(num)} B"


def _unique_stem(base: str, used: set[str]) -> str:
    cand = base
    i = 2
    while cand.lower() in used:
        cand = f"{base}_{i}"
        i += 1
    used.add(cand.lower())
    return cand


def _unique_task_dir(outroot: Path, base: str) -> Path:
    name = sanitize_name(base, 80, "壁纸")
    cand = outroot / name
    i = 2
    while cand.exists() and (not cand.is_dir() or any(cand.iterdir())):
        cand = outroot / f"{name} ({i})"
        i += 1
    cand.mkdir(parents=True, exist_ok=True)
    return cand


def _unique_file_path(path: Path) -> Path:
    if not path.exists():
        return path
    i = 2
    while True:
        cand = path.with_name(f"{path.stem} ({i}){path.suffix}")
        if not cand.exists():
            return cand
        i += 1


# --------------------------------------------------------------------------- #
# ffmpeg probing / subprocess helpers
# --------------------------------------------------------------------------- #
def probe_media(ffmpeg: str, src: str) -> Probe:
    cmd = [ffmpeg, "-hide_banner", "-nostdin", "-i", str(src)]
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           stdin=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
    except OSError as e:
        raise ConversionError(f"无法启动 ffmpeg：{e}") from e
    text = p.stderr.decode("utf-8", errors="replace")
    if "Input #0" not in text:
        tail = " | ".join(x.strip() for x in text.strip().splitlines()[-3:])
        raise ConversionError(f"媒体探测失败：{tail or '未知错误'}")
    pr = Probe()
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    if m:
        pr.duration = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    for raw in text.splitlines():
        line = raw.strip()
        if not line.startswith("Stream #"):
            continue
        if "Video:" in line and pr.vcodec is None and "attached pic" not in line.lower():
            m = re.search(r"Video:\s*([A-Za-z0-9_]+)", line)
            if m:
                pr.vcodec = m.group(1).lower()
            m = re.search(r"(\d{2,5})x(\d{2,5})", line)
            if m:
                pr.width, pr.height = int(m.group(1)), int(m.group(2))
            m = re.search(r"([\d.]+)\s*fps", line)
            if m:
                try:
                    pr.fps = float(m.group(1))
                except ValueError:
                    pass
        elif "Audio:" in line and pr.acodec is None:
            m = re.search(r"Audio:\s*([A-Za-z0-9_]+)", line)
            if m:
                pr.acodec = m.group(1).lower()
    if pr.vcodec is None and pr.acodec is None:
        raise ConversionError("文件中没有可识别的音频或视频流")
    return pr


def _terminate(p: subprocess.Popen) -> None:
    try:
        p.terminate()
    except OSError:
        pass
    try:
        p.wait(timeout=3)
    except Exception:  # noqa: BLE001
        try:
            p.kill()
        except OSError:
            pass
        try:
            p.wait(timeout=2)
        except Exception:  # noqa: BLE001
            pass


_PROGRESS_KEYS = {
    "frame", "fps", "stream_0_0_q", "bitrate", "total_size", "out_time_us",
    "out_time_ms", "out_time", "dup_frames", "drop_frames", "speed", "progress",
    "packet", "best_effort_timestamp_time",
}


def run_ffmpeg(ffmpeg: str, args: list[str], duration: Optional[float],
               cancel_event: Optional[threading.Event] = None,
               on_progress: Optional[Callable[[float], None]] = None) -> None:
    cmd = [ffmpeg, "-hide_banner", "-nostdin", "-y", "-loglevel", "error",
           "-nostats", "-progress", "pipe:1"] + args
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, bufsize=1, text=True,
                             encoding="utf-8", errors="replace",
                             creationflags=CREATE_NO_WINDOW)
    except OSError as e:
        raise ConversionError(f"无法启动 ffmpeg：{e}") from e
    error_lines: list[str] = []
    cancelled = False
    try:
        assert p.stdout is not None
        for raw in p.stdout:
            if cancel_event is not None and cancel_event.is_set():
                cancelled = True
                _terminate(p)
                break
            line = raw.strip()
            if not line:
                continue
            if "=" in line:
                k, v = line.split("=", 1)
                if k not in _PROGRESS_KEYS:
                    error_lines.append(line)
                    continue
                if k in ("out_time_us", "out_time_ms"):
                    try:
                        sec = int(v) / 1_000_000.0
                        if on_progress and duration and duration > 0:
                            on_progress(max(0.0, min(0.995, sec / duration)))
                    except (ValueError, OSError):
                        pass
                elif k == "progress" and v == "end":
                    if on_progress:
                        on_progress(1.0)
            else:
                error_lines.append(line)
        try:
            rc = p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            _terminate(p)
            rc = -1
    finally:
        try:
            if p.stdout is not None:
                p.stdout.close()
        except Exception:  # noqa: BLE001
            pass
    if cancelled or (cancel_event is not None and cancel_event.is_set()):
        raise CancelledError()
    if rc != 0:
        tail = " | ".join(error_lines[-4:]) if error_lines else f"退出码 {rc}"
        raise ConversionError(f"ffmpeg 处理失败：{tail}")


def audio_is_silent(ffmpeg: str, src: str) -> bool:
    """Return True when the first audio stream is effectively digital silence."""
    cmd = [ffmpeg, "-hide_banner", "-nostdin", "-i", str(src), "-map", "0:a:0",
           "-vn", "-af", "volumedetect", "-f", "null", "-"]
    try:
        p = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                           stdin=subprocess.DEVNULL, timeout=600,
                           creationflags=CREATE_NO_WINDOW)
    except Exception:  # noqa: BLE001
        return False
    text = p.stderr.decode("utf-8", errors="replace")
    if p.returncode != 0:
        return False
    m = re.search(r"max_volume:\s*(-?[\d.]+|-inf)\s*dB", text)
    if not m:
        return False
    val = -999.0 if m.group(1) == "-inf" else float(m.group(1))
    return val <= -75.0


# --------------------------------------------------------------------------- #
# Output argument builders
# --------------------------------------------------------------------------- #
def _video_args(src: str, out: Path, pr: Probe, audible: bool, title: str) -> tuple[list[str], bool, str]:
    copy_video = (pr.vcodec or "").lower() in ("h264", "hevc")
    args: list[str] = ["-i", str(src), "-map", "0:v:0"]
    if audible:
        args += ["-map", "0:a:0"]
    if copy_video:
        args += ["-c:v", "copy"]
    else:
        args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                 "-pix_fmt", "yuv420p", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2"]
    if audible:
        ac = (pr.acodec or "").lower()
        if ac in ("aac", "mp3"):
            args += ["-c:a", "copy"]
        else:
            args += ["-c:a", "aac", "-b:a", "192k"]
    else:
        args += ["-an"]
    args += ["-map_metadata", "-1", "-metadata", f"title={title}",
             "-movflags", "+faststart", str(out)]
    if copy_video:
        note = "原码流无损复制" + ("（含音频）" if audible else "")
    else:
        note = "转码为 H.264" + (" + AAC" if audible else "（无音轨）")
    return args, copy_video, note


def _audio_extract_args(src: str, out: Path, acodec: Optional[str], copy_mp3_if_possible: bool = True) -> list[str]:
    args: list[str] = ["-i", str(src), "-vn", "-map", "0:a:0"]
    if copy_mp3_if_possible and (acodec or "").lower() == "mp3":
        args += ["-c:a", "copy"]
    else:
        args += ["-c:a", "libmp3lame", "-q:a", "0"]
    args += [str(out)]
    return args


# --------------------------------------------------------------------------- #
# Single task conversion
# --------------------------------------------------------------------------- #
def convert_task(task: TaskSpec, outroot: Path, want_mp4: bool, want_mp3: bool,
                 cancel_event: Optional[threading.Event],
                 log: Callable[[str], None],
                 progress_cb: Callable[[float, str], None],
                 render_options: Optional[RenderOptions] = None) -> TaskResult:
    title = task.title or Path(task.input_path).stem or "壁纸"
    title_safe = sanitize_name(title, 60, "壁纸")
    result = TaskResult(input_path=task.input_path, kind=task.kind, title=title, status="skipped")
    result.notes.extend(task.notes)

    if task.error:
        result.status = "failed"
        result.message = task.error
        return result

    ffmpeg = find_ffmpeg()
    ropts = normalize_options(render_options)
    used_video: set[str] = set()
    used_audio: set[str] = set()
    render_plan: Optional[dict[str, Any]] = None

    # ---- decide whether this Scene needs Wallpaper Engine's real-time renderer ----
    want_render = bool(task.needs_render and task.render_kind == "scene" and want_mp4 and ropts.enabled)
    if want_render:
        reason = ""
        folder = task.render_folder
        if not folder or not (Path(folder) / "project.json").is_file():
            reason = "没有可作为 Wallpaper Engine 工程打开的 project.json"
        elif not has_gfxcapture(ffmpeg):
            reason = "当前 FFmpeg 缺少 gfxcapture 录屏滤镜（需要 FFmpeg 8.0 或更新版本）"
        else:
            try:
                find_wallpaper_engine(folder)
            except RenderError as e:
                reason = str(e)
        if not reason:
            stem = _unique_stem(title_safe, used_video)
            render_plan = {"type": "render", "info": {"stem": stem, "folder": str(folder)}}
            W, H = RESOLUTIONS[ropts.resolution]
            log(f"  · 实时渲染模式：{W}×{H} @ {ropts.fps} fps · {ropts.duration:g} 秒"
                f"（Wallpaper Engine 现场渲染粒子 / 着色器 / 脚本）")
            if task.videos:
                log(f"  · 场景同时含 {len(task.videos)} 个内嵌视频纹理；为保留粒子等实时图层，本次采用完整实时渲染录制")
        elif task.videos:
            log(f"  · 实时渲染暂不可用（{reason}），改用内嵌视频纹理提取")
        else:
            raise ConversionError(f"该 Scene 壁纸由粒子 / 着色器实时渲染，需要 Wallpaper Engine 与带 gfxcapture 的 FFmpeg：{reason}")

    # ---- plan video names / probes ----------------------------------------
    video_infos: list[dict[str, Any]] = []
    if render_plan is None:
        for idx, asset in enumerate(task.videos):
            if len(task.videos) == 1:
                base = title_safe
            else:
                lab = sanitize_name(asset.label or f"视频{idx + 1}", 24, "")
                base = f"{title_safe}_{lab}" if lab else f"{title_safe}_{idx + 1}"
                if asset.default is True:
                    base += "（默认）"
            stem = _unique_stem(base, used_video)
            pr = probe_media(ffmpeg, asset.path)
            if not pr.vcodec:
                raise ConversionError(f"素材“{asset.label or Path(asset.path).name}”中没有视频流")
            audible = False
            if pr.acodec:
                audible = not audio_is_silent(ffmpeg, asset.path)
            if want_mp3 and audible:
                _unique_stem(stem, used_audio)  # reserve the MP3 stem derived from this video
            video_infos.append({"asset": asset, "stem": stem, "probe": pr, "audible": audible})
            dur = f"{pr.duration:.2f}s" if pr.duration else "时长未知"
            res = f"{pr.width}×{pr.height}" if pr.width else "分辨率未知"
            fps = f" · {pr.fps:g} fps" if pr.fps else ""
            ainfo = ""
            if pr.acodec:
                ainfo = " · 音频 " + (pr.acodec + ("（静音，已忽略）" if not audible else "（有声）"))
            log(f"  · 视频[{asset.label or stem}] {res}{fps} · {pr.vcodec} · {dur}{ainfo}")

    # ---- plan standalone audio names / probes ------------------------------
    audio_infos: list[dict[str, Any]] = []
    for idx, asset in enumerate(task.audios):
        if len(task.audios) == 1:
            base = title_safe
        else:
            lab = sanitize_name(asset.label or f"音频{idx + 1}", 24, "")
            base = f"{title_safe}_{lab}"
        stem = _unique_stem(base, used_audio)
        pr = None
        if want_mp3:
            pr = probe_media(ffmpeg, asset.path)
            if not pr.acodec:
                raise ConversionError(f"音频素材“{asset.label or Path(asset.path).name}”中没有音频流")
            dur = f"{pr.duration:.2f}s" if pr.duration else "时长未知"
            log(f"  · 音频[{asset.label or stem}] {pr.acodec} · {dur}")
        audio_infos.append({"asset": asset, "stem": stem, "probe": pr})

    # ---- build ordered job list -------------------------------------------
    jobs: list[dict[str, Any]] = []
    if render_plan is not None:
        jobs.append(render_plan)
    else:
        for vi in video_infos:
            if want_mp4:
                jobs.append({"type": "video", "info": vi})
            if want_mp3 and vi["audible"]:
                jobs.append({"type": "audio_from_video", "info": vi})
    if want_mp3:
        for ai in audio_infos:
            jobs.append({"type": "audio", "info": ai})

    if not jobs:
        reasons: list[str] = []
        if not want_mp4 and not want_mp3:
            reasons.append("未勾选任何输出格式")
        elif task.needs_render and not want_mp4 and not task.audios:
            reasons.append("该 Scene 壁纸的动画由实时渲染驱动，只输出 MP3 时没有可提取的音频")
        elif task.needs_render and want_mp4 and not ropts.enabled and not task.videos and not task.audios:
            reasons.append("该 Scene 壁纸需要实时渲染录制；当前已关闭实时渲染，且场景没有可提取的音频")
        elif task.videos and not task.audios and want_mp3 and not want_mp4:
            reasons.append("所选视频的音轨为静音或不含音频，没有可提取的 MP3")
        elif task.audios and not task.videos and want_mp4 and not want_mp3:
            reasons.append("该项目只包含音频，且未勾选 MP3 输出")
        elif not task.videos and not task.audios:
            reasons.append(task.notes[0] if task.notes else "未发现可转换的视频或音频素材")
        else:
            reasons.append("没有符合当前输出选项的媒体素材")
        result.message = "；".join(reasons)
        result.notes.append(result.message)
        return result

    # ---- output directory --------------------------------------------------
    if task.output_mode == "flat":
        dest_dir = outroot
    else:
        dest_dir = _unique_task_dir(outroot, title_safe)
    result.output_dir = str(dest_dir)

    errors: list[str] = []
    total_jobs = len(jobs)
    for i, job in enumerate(jobs):
        if cancel_event is not None and cancel_event.is_set():
            raise CancelledError()
        jtype = job["type"]
        info = job["info"]
        if jtype == "render":
            stem = info["stem"]
            out_path = dest_dir / f"{stem}.mp4"
            if task.output_mode == "flat":
                out_path = _unique_file_path(out_path)

            def on_render_prog(frac: float, desc: str, _i: int = i, _name: str = out_path.name) -> None:
                progress_cb((_i + max(0.0, min(1.0, frac))) / total_jobs, _name)

            progress_cb(i / total_jobs, out_path.name)
            try:
                meta = we_render.render_scene(info["folder"], str(out_path), ropts, ffmpeg, run_ffmpeg,
                                              cancel_event, log, on_render_prog)
                if not out_path.exists() or out_path.stat().st_size == 0:
                    raise ConversionError("实时渲染完成但没有生成输出文件")
                size = out_path.stat().st_size
                note = (f"Wallpaper Engine 实时渲染录制（{meta['width']}×{meta['height']} @ {meta['fps']} fps，"
                        f"{meta['duration']:g} 秒，{meta['encoder_label']}）")
                if meta.get("onscreen_fallback"):
                    note += "；离屏渲染受限，录制期间临时使用了屏幕左上角窗口"
                result.outputs.append(OutputFile(kind="mp4", path=str(out_path), size=size,
                                                 source=info["folder"], note=note, lossless_video=False,
                                                 rendered=True))
                log(f"    ✓ {out_path.name}（{note}，{format_size(size)}）")
            except RenderCancelled:
                try:
                    if out_path.exists():
                        out_path.unlink()
                except OSError:
                    pass
                raise CancelledError() from None
            except CancelledError:
                try:
                    if out_path.exists():
                        out_path.unlink()
                except OSError:
                    pass
                raise
            except Exception as e:  # noqa: BLE001
                try:
                    if out_path.exists():
                        out_path.unlink()
                except OSError:
                    pass
                errors.append(f"{out_path.name}: {e}")
                log(f"    ✗ {out_path.name}：{e}")
            progress_cb((i + 1) / total_jobs, out_path.name)
            continue
        asset: Asset = info["asset"]
        stem = info["stem"]
        pr: Probe = info["probe"]
        source = str(asset.path)
        log(f"  · [{i + 1}/{total_jobs}] 处理 {stem} …")

        if jtype == "video":
            out_path = dest_dir / f"{stem}.mp4"
            if task.output_mode == "flat":
                out_path = _unique_file_path(out_path)
            args, copy_video, note = _video_args(source, out_path, pr, info["audible"], stem)
            kind, ext = "mp4", ".mp4"
        elif jtype == "audio_from_video":
            out_path = dest_dir / f"{stem}.mp3"
            if task.output_mode == "flat":
                out_path = _unique_file_path(out_path)
            args = _audio_extract_args(source, out_path, pr.acodec, True)
            note, copy_video = "从视频音轨提取 MP3", None
            kind, ext = "mp3", ".mp3"
        else:  # standalone audio
            out_path = dest_dir / f"{stem}.mp3"
            if task.output_mode == "flat":
                out_path = _unique_file_path(out_path)
            args = _audio_extract_args(source, out_path, pr.acodec, True)
            note, copy_video = ("MP3 原样复制" if (pr.acodec or "").lower() == "mp3" else "转为 MP3（LAME V0）"), None
            kind, ext = "mp3", ".mp3"

        duration = pr.duration or 0.0

        def on_prog(frac: float, _i: int = i, _name: str = out_path.name) -> None:
            progress_cb((_i + max(0.0, min(1.0, frac))) / total_jobs, _name)

        progress_cb(i / total_jobs, out_path.name)
        try:
            run_ffmpeg(ffmpeg, args, duration, cancel_event, on_prog)
            if not out_path.exists() or out_path.stat().st_size == 0:
                raise ConversionError("ffmpeg 执行完成但没有生成输出文件")
            size = out_path.stat().st_size
            result.outputs.append(OutputFile(kind=kind, path=str(out_path), size=size, source=source,
                                             note=note, lossless_video=copy_video))
            log(f"    ✓ {out_path.name}（{note}，{format_size(size)}）")
        except CancelledError:
            try:
                if out_path.exists():
                    out_path.unlink()
            except OSError:
                pass
            raise
        except Exception as e:  # noqa: BLE001
            try:
                if out_path.exists():
                    out_path.unlink()
            except OSError:
                pass
            errors.append(f"{out_path.name}: {e}")
            log(f"    ✗ {out_path.name}：{e}")
        progress_cb((i + 1) / total_jobs, out_path.name)

    if errors:
        result.status = "failed"
        result.message = "；".join(errors)
    else:
        result.status = "success"
    return result


# --------------------------------------------------------------------------- #
# Batch orchestration
# --------------------------------------------------------------------------- #
Emit = Optional[Callable[[str, dict], None]]


def run_batch(inputs: list[str], output_dir: str, want_mp4: bool = True, want_mp3: bool = True,
              emit: Emit = None, cancel_event: Optional[threading.Event] = None,
              render_options: Optional[RenderOptions] = None) -> dict[str, Any]:
    """Convert all inputs sequentially. Returns a JSON-serialisable summary dict."""
    outroot = Path(output_dir).expanduser()
    outroot.mkdir(parents=True, exist_ok=True)
    ffmpeg = find_ffmpeg()
    ropts = normalize_options(render_options)
    total = max(1, len(inputs))
    logs: list[str] = []
    results: list[TaskResult] = []
    cancelled = False

    def emit_ev(kind: str, payload: dict) -> None:
        if emit is not None:
            try:
                emit(kind, payload)
            except Exception:  # noqa: BLE001
                pass

    def log(msg: str) -> None:
        line = str(msg)
        logs.append(line)
        emit_ev("log", {"text": line})

    log(f"Wallpaper 转换器 v{__version__} · 开始处理 {len(inputs)} 项")
    log(f"输出目录：{outroot}")
    log(f"输出格式：{'MP4' if want_mp4 else ''}{' + ' if want_mp4 and want_mp3 else ''}{'MP3' if want_mp3 else ''}")
    if ropts.enabled:
        log(f"实时渲染设置：{ropts.resolution} @ {ropts.fps} fps · {ropts.duration:g} 秒"
            f"（仅用于粒子 / 着色器 Scene；需要本机 Wallpaper Engine）")
    else:
        log("实时渲染：已关闭（Scene 仅提取内嵌视频纹理与音频）")

    for idx, inp in enumerate(inputs):
        if cancel_event is not None and cancel_event.is_set():
            cancelled = True
            break
        emit_ev("item", {"index": idx, "state": "working", "text": "分析中…"})
        log(f"[{idx + 1}/{len(inputs)}] {inp}")
        task: Optional[TaskSpec] = None
        res: Optional[TaskResult] = None
        try:
            task = analyze_input(inp)
            for n in task.notes:
                log(f"  · {n}")
            if task.error:
                res = TaskResult(input_path=task.input_path, kind=task.kind, title=task.title,
                                 status="failed", message=task.error, notes=list(task.notes))
            else:
                def item_cb(frac: float, desc: str, _idx: int = idx) -> None:
                    overall = (_idx + max(0.0, min(1.0, frac))) / total
                    emit_ev("progress", {"overall": min(1.0, overall), "index": _idx,
                                         "item_frac": max(0.0, min(1.0, frac)), "desc": desc})
                    emit_ev("item", {"index": _idx, "state": "working",
                                     "text": f"转换中 {int(max(0.0, min(1.0, frac)) * 100)}%",
                                     "sub": desc})
                res = convert_task(task, outroot, want_mp4, want_mp3, cancel_event, log, item_cb,
                                   render_options=ropts)
        except CancelledError:
            cancelled = True
            res = TaskResult(input_path=str(inp), kind=(task.kind if task else "unknown"),
                             title=(task.title if task else Path(inp).stem),
                             status="cancelled", message="用户已取消", notes=(list(task.notes) if task else []))
            log("  × 已取消")
        except Exception as e:  # noqa: BLE001
            res = TaskResult(input_path=str(inp), kind=(task.kind if task else "unknown"),
                             title=(task.title if task else Path(inp).stem),
                             status="failed", message=str(e), notes=(list(task.notes) if task else []))
            log(f"  ✗ 失败：{e}")
        finally:
            cleanup_temp_files(task)

        if res is None:
            res = TaskResult(input_path=str(inp), kind="unknown", title=Path(inp).stem,
                             status="failed", message="未知错误")
        # A cancelled / failed task may have created an empty per-wallpaper folder.
        if res.status in ("cancelled", "failed", "skipped") and res.output_dir:
            try:
                d = Path(res.output_dir)
                if d.is_dir() and d != outroot and not any(d.iterdir()):
                    d.rmdir()
            except OSError:
                pass
        results.append(res)

        if res.status == "success":
            emit_ev("item", {"index": idx, "state": "done", "text": f"完成 · {len(res.outputs)} 个文件"})
            log(f"  ✓ 完成：生成 {len(res.outputs)} 个文件 → {res.output_dir}")
        elif res.status == "failed":
            emit_ev("item", {"index": idx, "state": "failed", "text": "失败"})
            log(f"  ✗ 失败：{res.message}")
        elif res.status == "skipped":
            emit_ev("item", {"index": idx, "state": "skipped", "text": "跳过"})
            log(f"  · 跳过：{res.message}")
        elif res.status == "cancelled":
            emit_ev("item", {"index": idx, "state": "cancelled", "text": "已取消"})
        emit_ev("progress", {"overall": min(1.0, (idx + 1) / total), "index": idx, "item_frac": 1.0 if res.status != "cancelled" else 0.0, "desc": ""})
        if cancelled:
            break

    if cancelled:
        processed = len(results)
        for j in range(processed, len(inputs)):
            emit_ev("item", {"index": j, "state": "cancelled", "text": "已取消"})

    counts = {"success": 0, "failed": 0, "skipped": 0, "cancelled": 0}
    files = {"mp4": 0, "mp3": 0}
    rendered = 0
    for r in results:
        counts[r.status] = counts.get(r.status, 0) + 1
        for o in r.outputs:
            files[o.kind] = files.get(o.kind, 0) + 1
            if o.rendered:
                rendered += 1
    if cancelled:
        counts["cancelled"] += max(0, len(inputs) - len(results))
    summary = {
        "total": len(inputs),
        "success": counts["success"],
        "failed": counts["failed"],
        "skipped": counts["skipped"],
        "cancelled": counts["cancelled"],
        "mp4": files.get("mp4", 0),
        "mp3": files.get("mp3", 0),
        "rendered": rendered,
        "output_dir": str(outroot),
        "cancelled": cancelled,
    }
    log("──────────────────────────────────────────")
    if cancelled:
        log(f"已取消：成功 {summary['success']} 项，失败 {summary['failed']} 项，跳过 {summary['skipped']} 项；共 {summary['mp4']} 个 MP4、{summary['mp3']} 个 MP3")
    else:
        log(f"处理完成：成功 {summary['success']} 项，失败 {summary['failed']} 项，跳过 {summary['skipped']} 项；共 {summary['mp4']} 个 MP4、{summary['mp3']} 个 MP3")
    log(f"输出位置：{outroot}")

    # append run log into the output directory
    try:
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(outroot / "转换日志.txt", "a", encoding="utf-8") as f:
            f.write(f"\n===== {stamp} =====\n")
            f.write("\n".join(logs))
            f.write("\n")
    except OSError:
        pass

    return {
        "version": __version__,
        "time": datetime.now().isoformat(timespec="seconds"),
        "input_count": len(inputs),
        "summary": summary,
        "results": [asdict(r) for r in results],
        "logs": logs,
        "ffmpeg": ffmpeg,
        "output_dir": str(outroot),
        "render_options": asdict(ropts),
    }
