# -*- coding: utf-8 -*-
"""Real-time Wallpaper Engine scene recorder (particles / shaders / scripts -> MP4).

The wallpaper is opened by Wallpaper Engine itself in a dedicated window; the window is
captured with FFmpeg's Windows Graphics Capture filter (gfxcapture, FFmpeg 8+) and encoded
to H.264/HEVC.  The user's desktop and current wallpaper are left untouched (the recording
window is placed off-screen when the system is able to render off-screen windows).

The engine automation / window capture technique is adapted from wp2video
(https://github.com/easilo/wp2video), Copyright (c) 2026 Henry Zou, MIT License.
See LICENSES/MIT-wp2video.txt.  This module is part of Wallpaper 转换器 (GPL-3.0).
"""
from __future__ import annotations

import ctypes
import functools
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import winreg
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

CREATE_NO_WINDOW = 0x08000000
RESOLUTIONS: dict[str, tuple[int, int]] = {
    "1080p": (1920, 1080),
    "1440p": (2560, 1440),
    "4k": (3840, 2160),
}
STD_FPS = [24, 30, 48, 60, 90, 120, 144, 165, 180, 240]
user32 = ctypes.windll.user32


class RenderError(RuntimeError):
    pass


class RenderCancelled(Exception):
    pass


@dataclass
class RenderOptions:
    duration: float = 10.0        # seconds to record
    fps: int = 60                 # requested frame rate (30 or 60)
    resolution: str = "1080p"     # 1080p | 1440p | 4k
    enabled: bool = True          # allow real-time rendering fallback


def normalize_resolution(value: str) -> str:
    v = str(value or "1080p").strip().lower().replace("×", "x")
    if v in ("1080", "1080p", "1920x1080", "fhd"):
        return "1080p"
    if v in ("1440", "1440p", "2560x1440", "2k", "qhd"):
        return "1440p"
    if v in ("2160", "2160p", "4k", "3840x2160", "uhd"):
        return "4k"
    raise ValueError(f"不支持的渲染分辨率：{value}（可选 1080p / 1440p / 4k）")


def normalize_options(opts: Optional["RenderOptions"]) -> RenderOptions:
    if opts is None:
        return RenderOptions()
    try:
        dur = float(opts.duration)
    except (TypeError, ValueError):
        dur = 10.0
    dur = max(2.0, min(120.0, dur))
    try:
        fps = int(opts.fps)
    except (TypeError, ValueError):
        fps = 60
    fps = 30 if fps <= 30 else 60
    return RenderOptions(duration=dur, fps=fps, resolution=normalize_resolution(opts.resolution), enabled=bool(opts.enabled))


# --------------------------------------------------------------------------- #
# Locating FFmpeg / Wallpaper Engine
# --------------------------------------------------------------------------- #
@functools.lru_cache(maxsize=8)
def has_gfxcapture(ffmpeg: str) -> bool:
    """FFmpeg 8+ with the Windows Graphics Capture source filter is required."""
    try:
        r = subprocess.run([ffmpeg, "-hide_banner", "-h", "filter=gfxcapture"], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", creationflags=CREATE_NO_WINDOW, timeout=15)
    except Exception:  # noqa: BLE001
        return False
    return "gfxcapture AVOptions" in (r.stdout or "")


def steam_libraries() -> list[str]:
    libs: list[str] = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            steam = winreg.QueryValueEx(k, "SteamPath")[0]
        libs.append(steam)
        vdf = os.path.join(steam, "steamapps", "libraryfolders.vdf")
        if os.path.exists(vdf):
            text = open(vdf, encoding="utf-8", errors="replace").read()
            libs += [m.replace("\\\\", "\\") for m in re.findall(r'"path"\s+"([^"]+)"', text)]
    except OSError:
        pass
    return list(dict.fromkeys(os.path.normpath(l) for l in libs if l))


def find_wallpaper_engine(folder: str | os.PathLike) -> str:
    env = os.environ.get("WPCONV_WALLPAPER_ENGINE")
    if env and os.path.isfile(env):
        return env
    folder = os.path.abspath(str(folder))
    m = re.match(r"(.*)\\steamapps\\workshop\\", os.path.normpath(folder), re.I)
    libs = ([m.group(1)] if m else []) + steam_libraries()
    for lib in libs:
        exe = os.path.join(lib, "steamapps", "common", "wallpaper_engine", "wallpaper64.exe")
        if os.path.exists(exe):
            return exe
    # last resort: common install locations on all fixed drives
    for drive in "CDEFGH":
        exe = f"{drive}:\\steamapps\\common\\wallpaper_engine\\wallpaper64.exe"
        if os.path.exists(exe):
            return exe
    raise RenderError("未找到 Wallpaper Engine（wallpaper64.exe）。实时渲染粒子 / 着色器场景需要本机安装 Wallpaper Engine。")


def we_running() -> bool:
    try:
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq wallpaper64.exe", "/FO", "CSV", "/NH"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           creationflags=CREATE_NO_WINDOW, timeout=15)
        return "wallpaper64.exe" in (r.stdout or "").lower()
    except Exception:  # noqa: BLE001
        return False


# --------------------------------------------------------------------------- #
# Reading the scene / user settings
# --------------------------------------------------------------------------- #
def _load_scene(folder: str) -> Optional[dict]:
    loose = os.path.join(folder, "scene.json")
    if os.path.isfile(loose):
        try:
            return json.loads(Path(loose).read_text(encoding="utf-8-sig", errors="replace"))
        except Exception:  # noqa: BLE001
            return None
    pkg_path = os.path.join(folder, "scene.pkg")
    if os.path.isfile(pkg_path):
        try:
            from .pkg import PkgFile, _json_from_bytes
            pkg = PkgFile(pkg_path)
            return _json_from_bytes(pkg.read("scene.json"))
        except Exception:  # noqa: BLE001
            return None
    return None


def scene_size(folder: str) -> Optional[tuple[int, int]]:
    """Native scene projection size from scene.json (loose or inside scene.pkg)."""
    try:
        p = _load_scene(folder)["general"]["orthogonalprojection"]
        return int(p["width"]), int(p["height"])
    except Exception:  # noqa: BLE001
        return None


def _load_we_config(we: str) -> dict:
    try:
        return json.loads(Path(os.path.dirname(we), "config.json").read_text(encoding="utf-8-sig", errors="replace"))
    except Exception:  # noqa: BLE001
        return {}


def current_properties(we: str, folder: str) -> dict:
    cfg = _load_we_config(we)
    want = os.path.normpath(folder).lower()
    for u in cfg.values():
        if not isinstance(u, dict):
            continue
        for f, mons in (u.get("wproperties") or {}).items():
            try:
                if os.path.normpath(os.path.dirname(f)).lower() == want and isinstance(mons, dict):
                    for mon in sorted(mons, key=lambda m: m not in ("Monitor0", "MonitorPositionL0T0")):
                        if isinstance(mons[mon], dict) and mons[mon]:
                            return dict(mons[mon])
            except Exception:  # noqa: BLE001
                continue
    return {}


def user_position(we: str, folder: str) -> float:
    """The user's alignment position slider (0-100) for cropping non-16:9 scenes."""
    props = current_properties(we, folder)
    if "alignmentposition" in props:
        try:
            return float(props["alignmentposition"])
        except Exception:  # noqa: BLE001
            pass
    return 50.0


# --------------------------------------------------------------------------- #
# FFmpeg encoder selection (copied/adapted from wp2video, MIT)
# --------------------------------------------------------------------------- #
@functools.lru_cache(maxsize=32)
def _works(ff: str, enc: str) -> bool:
    try:
        r = subprocess.run([ff, "-hide_banner", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=1280x720:r=30",
                            "-frames:v", "5", "-c:v", enc, "-f", "null", "-"],
                           capture_output=True, creationflags=CREATE_NO_WINDOW, timeout=30)
        return r.returncode == 0
    except Exception:  # noqa: BLE001
        return False


@functools.lru_cache(maxsize=8)
def _pick_encoder(ff: str, codec: str) -> Optional[str]:
    for vendor in ("nvenc", "amf", "qsv"):
        if _works(ff, f"{codec}_{vendor}"):
            return f"{codec}_{vendor}"
    return {"h264": "libx264", "hevc": "libx265", "av1": None}.get(codec)


def _enc_args(enc: str) -> list[str]:
    if enc.endswith("_nvenc"):
        return ["-preset", "p4", "-tune", "hq", "-rc", "constqp", "-qp", "18" if "av1" not in enc else "24"]
    if enc.endswith("_amf"):
        return ["-quality", "balanced", "-rc", "cqp", "-qp_i", "18", "-qp_p", "20"]
    if enc.endswith("_qsv"):
        return ["-preset", "medium", "-global_quality", "20", "-pix_fmt", "nv12"]
    if enc == "libx265":
        return ["-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p"]
    return ["-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"]


def _capture_encoder(ff: str, width: int, height: int, fps: int) -> Optional[str]:
    codec = "hevc" if width * height * fps > 3840 * 2160 * 60 else "h264"
    return _pick_encoder(ff, codec)


def _encoder_label(enc: str) -> str:
    pretty = {
        "h264_nvenc": "NVENC H.264", "hevc_nvenc": "NVENC HEVC", "av1_nvenc": "NVENC AV1",
        "h264_amf": "AMF H.264", "hevc_amf": "AMF HEVC", "av1_amf": "AMF AV1",
        "h264_qsv": "Quick Sync H.264", "hevc_qsv": "Quick Sync HEVC", "av1_qsv": "Quick Sync AV1",
        "libx264": "CPU libx264", "libx265": "CPU libx265", "libvpx-vp9": "CPU VP9",
    }
    return pretty.get(enc, enc)


_gpu_frames_ok: dict[tuple[str, str], bool] = {}


def _nvenc_takes_capture(ff: str, hwnd: int, enc: str) -> bool:
    """True when the hardware encoder can take gfxcapture frames straight from GPU memory."""
    key = (ff, enc)
    if key not in _gpu_frames_ok:
        try:
            r = subprocess.run([ff, "-hide_banner", "-v", "error", "-filter_complex",
                                f"gfxcapture=hwnd={hwnd}:capture_cursor=0", "-frames:v", "1", "-c:v", enc]
                               + _enc_args(enc) + ["-f", "null", "-"],
                               capture_output=True, creationflags=CREATE_NO_WINDOW, timeout=12)
            ok = r.returncode == 0
        except Exception:  # noqa: BLE001
            ok = False
        _gpu_frames_ok[key] = ok
    return _gpu_frames_ok[key]


# --------------------------------------------------------------------------- #
# Wallpaper Engine window handling (adapted from wp2video, MIT)
# --------------------------------------------------------------------------- #
def find_window(title: str) -> int:
    found: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        n = user32.GetWindowTextLengthW(h)
        if n:
            b = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(h, b, n + 1)
            if b.value == title:
                found.append(h)
        return True

    user32.EnumWindows(cb, 0)
    return found[0] if found else 0


def place_window(hwnd: int, x: int, y: int, w: int, ht: int) -> None:
    r = wintypes.RECT(0, 0, w, ht)
    user32.AdjustWindowRectEx(ctypes.byref(r), user32.GetWindowLongW(hwnd, -16), False,
                              user32.GetWindowLongW(hwnd, -20))
    # SWP_NOZORDER | SWP_NOACTIVATE | SWP_NOSENDCHANGING: allows windows larger than the screen
    user32.SetWindowPos(hwnd, 0, x, y, r.right - r.left, r.bottom - r.top, 0x0004 | 0x0010 | 0x0400)


def _wait_until_drawn(ff: str, hwnd: int, limit: float = 7.0,
                      cancel_event: Optional[threading.Event] = None) -> bool:
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if cancel_event is not None and cancel_event.is_set():
            raise RenderCancelled()
        try:
            px = subprocess.run([ff, "-v", "error", "-filter_complex",
                                 f"gfxcapture=hwnd={hwnd}:capture_cursor=0,hwdownload,format=bgra,scale=32:18,format=gray",
                                 "-frames:v", "1", "-f", "rawvideo", "-"], capture_output=True,
                                creationflags=CREATE_NO_WINDOW, timeout=5).stdout
        except subprocess.TimeoutExpired:
            px = b""
        if px and (max(px) > 12 or sum(px) / len(px) > 3):
            return True
        time.sleep(0.1)
    return False


def _measure_fps(ff: str, hwnd: int, cap_max: int,
                 cancel_event: Optional[threading.Event] = None) -> float:
    if cancel_event is not None and cancel_event.is_set():
        raise RenderCancelled()
    try:
        r = subprocess.run([ff, "-hide_banner", "-filter_complex",
                            f"gfxcapture=hwnd={hwnd}:max_framerate={cap_max}:capture_cursor=0",
                            "-t", "3", "-fps_mode", "passthrough", "-f", "null", "-"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           creationflags=CREATE_NO_WINDOW, timeout=30)
        m = re.findall(r"frame=\s*(\d+)", r.stderr)
        return int(m[-1]) / 3.0 if m else 0.0
    except subprocess.TimeoutExpired:
        return 0.0


def _thread_dpi_begin():
    """Use physical pixels on the worker thread without touching the GUI thread's DPI context."""
    try:
        prev = user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
        return prev
    except Exception:  # noqa: BLE001
        return None


def _thread_dpi_end(prev) -> None:
    if prev:
        try:
            user32.SetThreadDpiAwarenessContext(prev)
        except Exception:  # noqa: BLE001
            pass


# --------------------------------------------------------------------------- #
# Main recording routine
# --------------------------------------------------------------------------- #
def render_scene(folder: str, out_path: str, opts: RenderOptions, ffmpeg: str,
                 run_ffmpeg_fn: Callable[..., None],
                 cancel_event: Optional[threading.Event],
                 log: Callable[[str], None],
                 progress_cb: Callable[[float, str], None]) -> dict[str, Any]:
    """Record a live-rendered Scene wallpaper to ``out_path`` (MP4).

    ``run_ffmpeg_fn(ffmpeg, args, duration, cancel_event, on_progress)`` is engine.run_ffmpeg.
    Raises RenderCancelled / RenderError.
    """
    opts = normalize_options(opts)
    folder = os.path.abspath(folder)
    if not os.path.isfile(os.path.join(folder, "project.json")):
        raise RenderError("实时渲染需要一个包含 project.json 的壁纸文件夹。")
    if not has_gfxcapture(ffmpeg):
        raise RenderError("当前 FFmpeg 缺少 gfxcapture 录屏滤镜（需要 FFmpeg 8.0 或更新版本）。")

    def ck() -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise RenderCancelled()

    prev_dpi = _thread_dpi_begin()
    we: Optional[str] = None
    hwnd = 0
    opened = False
    wt = ""
    tmp_path: Optional[str] = None
    awake = False
    try:
        we = find_wallpaper_engine(folder)
        ck()
        W, H = RESOLUTIONS[opts.resolution]
        seconds = opts.duration
        target = 60 if opts.fps >= 60 else 30

        # Render native aspect (if different) then crop using the user's WE alignment setting.
        rw, rh, crop = W, H, ""
        size = scene_size(folder)
        if size:
            a, pos = size[0] / size[1], user_position(we, folder)
            if a > W / H + 0.01:
                rw = round(H * a / 2) * 2
                left = round((rw - W) * (100 - pos) / 100)
                crop = f":crop_left={left}:crop_right={rw - W - left}"
            elif a < W / H - 0.01:
                rh = round(W / a / 2) * 2
                top = round((rh - H) * (100 - pos) / 100)
                crop = f":crop_top={top}:crop_bottom={rh - H - top}"

        if not we_running():
            log("  · 未检测到 Wallpaper Engine，正在启动 …")
            subprocess.Popen([we], creationflags=CREATE_NO_WINDOW)
            time.sleep(8.0)
        ck()

        wt = f"wpconv-{os.getpid()}-{int(time.time() * 1000) % 1000000}-{threading.get_ident() % 1000}"
        vx = user32.GetSystemMetrics(76)  # leftmost edge of all monitors
        open_cmd = [we, "-control", "openWallpaper", "-file", os.path.join(folder, "project.json"),
                    "-playInWindow", wt, "-width", str(rw), "-height", str(rh),
                    "-x", str(vx - rw - 100), "-y", "0"]
        opened = True
        log(f"  · 请求 Wallpaper Engine 打开壁纸窗口（{rw}×{rh}，离屏）…")
        subprocess.run(open_cmd, creationflags=CREATE_NO_WINDOW, timeout=25)
        for _ in range(100):
            ck()
            hwnd = find_window(wt)
            if hwnd:
                break
            time.sleep(0.25)
        if not hwnd:
            raise RenderError("Wallpaper Engine 没有在 25 秒内打开壁纸窗口。请确认 Wallpaper Engine 本身可以正常播放这个壁纸。")

        ctypes.windll.kernel32.SetThreadExecutionState(0x80000003)  # keep PC and display awake
        awake = True
        place_window(hwnd, vx - rw - 100, 0, rw, rh)
        progress_cb(0.05, "等待壁纸画面")
        log("  · 等待壁纸加载出画面 …")
        onscreen_fallback = False
        if not _wait_until_drawn(ffmpeg, hwnd, 7.0, cancel_event):
            log("  · 离屏窗口没有输出画面，临时切到屏幕左上角录制 …")
            place_window(hwnd, 0, 0, rw, rh)
            onscreen_fallback = True
            if not _wait_until_drawn(ffmpeg, hwnd, 7.0, cancel_event):
                raise RenderError("Wallpaper Engine 窗口持续黑屏，未录到画面。请先在 Wallpaper Engine 中确认该壁纸能正常播放。")
        ck()
        progress_cb(0.12, "测量实时帧率")
        log(f"  · 测量实时帧率（上限 {target} fps，约 3 秒）…")
        real = _measure_fps(ffmpeg, hwnd, target, cancel_event)
        if real < 2.0 and not onscreen_fallback:
            log("  · 离屏捕获帧率过低，临时切到屏幕左上角录制 …")
            place_window(hwnd, 0, 0, rw, rh)
            onscreen_fallback = True
            time.sleep(2.0)
            real = _measure_fps(ffmpeg, hwnd, target, cancel_event)
        if real < 2.0:
            raise RenderError("捕获到的有效帧率低于 2 fps，未能录到实时画面。")
        ck()
        limit = target if real >= target * 0.9 else real * 1.05
        fps = max([f for f in STD_FPS if f <= limit] or [24])
        fps_note = ""
        if fps < target:
            fps_note = f"（本机实时渲染约 {real:.0f} fps，自动采用 {fps} fps）"

        enc = _capture_encoder(ffmpeg, W, H, fps) or _pick_encoder(ffmpeg, "h264") or "libx264"
        log(f"  · 录制 {W}×{H} @ {fps} fps · {seconds:g} 秒 · {_encoder_label(enc)} {fps_note}")

        src = f"gfxcapture=hwnd={hwnd}:max_framerate={fps}:capture_cursor=0{crop}"
        if not (enc.endswith(("_nvenc", "_amf", "_qsv")) and _nvenc_takes_capture(ffmpeg, hwnd, enc)):
            src += ",hwdownload,format=bgra"
        fd, tmp_path = tempfile.mkstemp(prefix="wpconv_render_", suffix=".mkv")
        os.close(fd)
        args = ["-filter_complex", src, "-t", f"{seconds:.3f}", "-fps_mode", "cfr", "-r", str(fps),
                "-c:v", enc] + _enc_args(enc) + [tmp_path]

        def on_rec(p: float) -> None:
            progress_cb(0.25 + 0.68 * max(0.0, min(1.0, p)), "实时渲染录制")

        progress_cb(0.25, "实时渲染录制")
        run_ffmpeg_fn(ffmpeg, args, seconds, cancel_event, on_rec)
        ck()
        if not os.path.exists(tmp_path) or os.path.getsize(tmp_path) == 0:
            raise RenderError("录屏完成但没有生成视频数据。")
        progress_cb(0.94, "整理 MP4")
        tag = ["-tag:v", "hvc1"] if ("hevc" in enc or enc == "libx265") else []
        remux = [ffmpeg, "-y", "-hide_banner", "-v", "error", "-i", tmp_path, "-c:v", "copy"] + tag + \
                ["-movflags", "+faststart", str(out_path)]
        rr = subprocess.run(remux, capture_output=True, text=True, encoding="utf-8", errors="replace",
                            creationflags=CREATE_NO_WINDOW, timeout=180)
        if rr.returncode != 0 or not os.path.exists(out_path) or os.path.getsize(out_path) == 0:
            msg = (rr.stderr or "").strip().splitlines()[-3:]
            raise RenderError("封装 MP4 失败：" + " | ".join(msg))
        progress_cb(1.0, "实时渲染录制")
        return {
            "width": W, "height": H, "fps": fps, "requested_fps": target, "duration": seconds,
            "encoder": enc, "encoder_label": _encoder_label(enc), "measured_fps": round(real, 1),
            "onscreen_fallback": onscreen_fallback, "render_width": rw, "render_height": rh,
        }
    finally:
        if tmp_path:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        if opened and we:
            try:
                subprocess.run([we, "-control", "closeWallpaper", "-location", wt],
                               creationflags=CREATE_NO_WINDOW, timeout=15)
            except Exception:  # noqa: BLE001
                pass
        if awake:
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
        _thread_dpi_end(prev_dpi)
