# -*- coding: utf-8 -*-
"""Dark themed desktop GUI for Wallpaper 转换器 (Tkinter + optional native drag & drop)."""
from __future__ import annotations

import ctypes
import json
import os
import queue
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox

from . import __version__
from .engine import format_size, run_batch
from .paths import app_dir, asset_dir, default_output_dir
from .pkg import expand_input, quick_info
from .we_render import RenderOptions

try:  # native Windows drag & drop (tkdnd)
    from tkinterdnd2 import DND_FILES, TkinterDnD  # type: ignore
    HAVE_DND = True
except Exception:  # noqa: BLE001
    DND_FILES = None  # type: ignore
    TkinterDnD = None  # type: ignore
    HAVE_DND = False

# --------------------------------------------------------------------------- #
# Theme
# --------------------------------------------------------------------------- #
BG = "#0A1020"
CARD = "#111A31"
DROP_BG = "#0F1A33"
STROKE = "#233458"
STROKE_HI = "#33497A"
TEXT = "#EEF3FF"
MUTED = "#8E9DC0"
DIM = "#5F6E90"
ACCENT = "#56E0CE"
ACCENT_DIM = "#2B8C86"
PINK = "#FF8FCB"
SUCCESS = "#5EE39B"
WARN = "#FFC45C"
DANGER = "#FF7D93"
LOG_BG = "#070D1B"

FONT_UI = "Microsoft YaHei UI"
FONT_MONO = "Consolas"


def fnt(size: int, weight: str = "normal") -> tuple:
    return (FONT_UI, size, weight)


WIN_W = 1100
WIN_H = 878
BODY_PAD = 26
CONTENT_W = WIN_W - BODY_PAD * 2
RENDER_FPS_VALUES = ["30 fps", "60 fps"]
RENDER_RES_VALUES = ["1920×1080", "2560×1440", "3840×2160"]
RENDER_RES_MAP = {"1920×1080": "1080p", "2560×1440": "1440p", "3840×2160": "4k"}


def _hex_to_rgb(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def _rgb_to_hex(r: float, g: float, b: float) -> str:
    return "#%02x%02x%02x" % (max(0, min(255, int(r))), max(0, min(255, int(g))), max(0, min(255, int(b))))


def _lerp_color(c1: str, c2: str, t: float) -> str:
    a = _hex_to_rgb(c1)
    b = _hex_to_rgb(c2)
    return _rgb_to_hex(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def _rr(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float, r: float, **kw: Any) -> int:
    r = max(0.0, min(r, abs(x2 - x1) / 2, abs(y2 - y1) / 2))
    pts = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    kw.setdefault("smooth", True)
    kw.setdefault("splinesteps", 24)
    return canvas.create_polygon(pts, **kw)


def _enable_dpi() -> None:
    # Tk lays the window out in logical pixels.  Leaving DPI awareness to the
    # manifest/default keeps fonts and canvas geometry consistent on scaled
    # desktops; Windows DWM scales the finished window as one bitmap.
    return


def open_path(path: str) -> None:
    if os.name == "nt":
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


# --------------------------------------------------------------------------- #
# Custom widgets
# --------------------------------------------------------------------------- #
class RoundButton(tk.Canvas):
    def __init__(self, master: tk.Misc, text: str = "", command=None, width: int = 120, height: int = 38,
                 kind: str = "secondary", parent_bg: str = CARD, font_spec: Optional[tuple] = None):
        super().__init__(master, width=width, height=height, bg=parent_bg, highlightthickness=0, bd=0,
                         cursor="hand2", takefocus=1)
        self._text = text
        self._command = command
        self._kind = kind
        self._parent_bg = parent_bg
        self._font = font_spec or fnt(10, "bold")
        self._design_w = width
        self._design_h = height
        self._enabled = True
        self._hover = False
        self._armed = False
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Button-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Return>", lambda e: self._invoke())
        self.bind("<space>", lambda e: self._invoke())
        self._draw()

    def set_enabled(self, flag: bool) -> None:
        self._enabled = bool(flag)
        self._armed = False
        self._hover = False
        self.configure(cursor="hand2" if flag else "arrow")
        self._draw()

    def set_text(self, text: str) -> None:
        self._text = text
        self._draw()

    def _on_press(self, event: tk.Event) -> None:
        if not self._enabled:
            return
        self._armed = True
        self._draw()

    def _on_release(self, event: tk.Event) -> None:
        if not self._enabled:
            return
        was = self._armed
        self._armed = False
        self._draw()
        if was and 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height():
            self._invoke()

    def _on_enter(self, event=None) -> None:
        self._hover = True
        if self._enabled:
            self._draw()

    def _on_leave(self, event=None) -> None:
        self._hover = False
        self._armed = False
        if self._enabled:
            self._draw()

    def _invoke(self) -> None:
        if self._enabled and self._command is not None:
            self._command()

    def _draw(self) -> None:
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 1:
            w = self._design_w
        if h <= 1:
            h = self._design_h
        self.delete("all")
        if not self._enabled:
            fill = "#1B2740"
            outline = "#263554"
            fg = "#637490"
        elif self._kind == "primary":
            fill = "#78F0DE" if self._hover else "#56E0CE"
            if self._armed:
                fill = "#3FCAB9"
            outline = "#A7FAEE" if self._hover else "#8BF3E5"
            fg = "#051520"
        elif self._kind == "ghost":
            fill = "#1A2946" if self._hover else self._parent_bg
            outline = "#2A4168" if self._hover else ""
            fg = ACCENT if self._hover else "#8BD9D0"
        else:
            fill = "#22345A" if self._hover else "#17233F"
            if self._armed:
                fill = "#101A30"
            outline = "#3A5488" if self._hover else "#2B3E66"
            fg = TEXT
        r = max(4.0, min(h / 2 - 1, 16))
        _rr(self, 1, 1, w - 1, h - 1, r, fill=fill, outline=outline, width=1)
        self.create_text(w / 2, h / 2 - 0.5, text=self._text, fill=fg, font=self._font)


class CheckItem(tk.Canvas):
    def __init__(self, master: tk.Misc, text: str, var: tk.BooleanVar, bg: str = CARD,
                 font_spec: Optional[tuple] = None, command=None, height: int = 26):
        f = tkfont.Font(font=font_spec or fnt(10))
        width = int(f.measure(text)) + 36
        super().__init__(master, width=width, height=height, bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self._text = text
        self.var = var
        self._font = font_spec or fnt(10)
        self._bg = bg
        self._command = command
        self._enabled = True
        self._hover = False
        self._h = height
        self.bind("<Button-1>", self._toggle)
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self._draw()

    def set_enabled(self, flag: bool) -> None:
        self._enabled = bool(flag)
        self._hover = False
        self.configure(cursor="hand2" if flag else "arrow")
        self._draw()

    def _enter(self, event=None) -> None:
        if self._enabled:
            self._hover = True
            self._draw()

    def _leave(self, event=None) -> None:
        self._hover = False
        self._draw()

    def _toggle(self, event=None) -> None:
        if not self._enabled:
            return
        self.var.set(not self.var.get())
        self._draw()
        if self._command is not None:
            self._command()

    def _draw(self) -> None:
        self.delete("all")
        h = self._h
        size = 18
        y = (h - size) / 2
        checked = bool(self.var.get())
        if not self._enabled:
            outline = "#2A3958"
            box_fill = "#1B2740"
            text_col = "#5F6E90"
        elif checked:
            outline = "#7BF0E1" if self._hover else ACCENT
            box_fill = ACCENT
            text_col = TEXT
        else:
            outline = "#4A6797" if self._hover else "#3A517B"
            box_fill = "#0B1428"
            text_col = TEXT
        _rr(self, 1, y, 1 + size, y + size, 5, fill=box_fill, outline=outline, width=1)
        if checked and self._enabled:
            self.create_line(5, y + 9.5, 8.5, y + 13, 14.5, y + 5.5, fill="#04141C", width=2.2,
                             capstyle="round", joinstyle="round")
        self.create_text(26, h / 2 - 0.5, text=self._text, anchor="w", fill=text_col, font=self._font)


class CycleSelect(tk.Canvas):
    """Compact dark drop-down replacement: click to cycle through fixed choices."""

    def __init__(self, master: tk.Misc, values: list[str], var: tk.StringVar, bg: str = CARD,
                 width: int = 100, height: int = 26, font_spec: Optional[tuple] = None):
        super().__init__(master, width=width, height=height, bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self._values = list(values)
        self.var = var
        self._bg = bg
        self._font = font_spec or fnt(9)
        self._design_w = width
        self._design_h = height
        self._enabled = True
        self._hover = False
        self.bind("<Button-1>", self._click)
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self._draw()

    def set_enabled(self, flag: bool) -> None:
        self._enabled = bool(flag)
        self._hover = False
        self.configure(cursor="hand2" if flag else "arrow")
        self._draw()

    def _enter(self, event=None) -> None:
        if self._enabled:
            self._hover = True
            self._draw()

    def _leave(self, event=None) -> None:
        self._hover = False
        self._draw()

    def _click(self, event=None) -> None:
        if not self._enabled or not self._values:
            return
        cur = self.var.get()
        try:
            idx = self._values.index(cur)
        except ValueError:
            idx = -1
        self.var.set(self._values[(idx + 1) % len(self._values)])
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 1:
            w = self._design_w
        if h <= 1:
            h = self._design_h
        if not self._enabled:
            fill, outline, fg = "#0D1628", "#21304C", "#5F6E90"
        elif self._hover:
            fill, outline, fg = "#172A4A", "#4A6AA5", TEXT
        else:
            fill, outline, fg = "#0A1428", "#2B3E66", TEXT
        _rr(self, 1, 1, w - 1, h - 1, 6, fill=fill, outline=outline, width=1)
        self.create_text(10, h / 2 - 0.5, text=self.var.get(), anchor="w", fill=fg, font=self._font)
        ax, ay = w - 17, h / 2 - 2
        self.create_line(ax - 4, ay, ax, ay + 4, ax + 4, ay, fill=fg if self._enabled else DIM, width=1.6,
                         capstyle="round", joinstyle="round")


# --------------------------------------------------------------------------- #
# App
# --------------------------------------------------------------------------- #
def _config_candidates() -> list[Path]:
    out = [app_dir() / "config.json"]
    appdata = os.environ.get("APPDATA")
    if appdata:
        out.append(Path(appdata) / "WallpaperConverter" / "config.json")
    return out


BADGE_COLORS: dict[str, tuple[str, str]] = {
    "场景壁纸": ("#173B4C", "#7DE8E0"),
    "场景包": ("#173B4C", "#7DE8E0"),
    "纹理视频": ("#173B4C", "#7DE8E0"),
    "视频壁纸": ("#252F61", "#AEB8FF"),
    "视频文件": ("#252F61", "#AEB8FF"),
    "动图": ("#252F61", "#AEB8FF"),
    "网页壁纸": ("#35275A", "#D6B5FF"),
    "应用壁纸": ("#35275A", "#D6B5FF"),
    "预设壁纸": ("#35275A", "#D6B5FF"),
    "音频文件": ("#3B294F", "#FFA9DC"),
    "文件夹": ("#243152", "#B8C8FF"),
}


class WallpaperApp:
    def __init__(self, initial_paths: Optional[list[str]] = None):
        _enable_dpi()
        if HAVE_DND and TkinterDnD is not None:
            self.root = TkinterDnD.Tk()
        else:
            self.root = tk.Tk()
        self.root.title("Wallpaper 转换器 · MP4 / MP3")
        self.root.configure(bg=BG)
        self.root.resizable(False, False)
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = max(0, (sw - WIN_W) // 2)
        y = max(0, (sh - WIN_H) // 2 - 8)
        self.root.geometry(f"{WIN_W}x{WIN_H}+{x}+{y}")
        try:
            self.root.iconbitmap(str(asset_dir() / "app.ico"))
        except Exception:  # noqa: BLE001
            pass
        self._apply_dark_titlebar()

        self.items: list[dict[str, Any]] = []
        self.ui_queue: "queue.Queue[tuple[str, dict]]" = queue.Queue()
        self.worker: Optional[threading.Thread] = None
        self.cancel_event = threading.Event()
        self.running = False
        self._progress = 0.0
        self._progress_color = ACCENT
        self._placeholder_item: Optional[int] = None
        self._logo_raw = None
        self._logo_img = None
        self._header_bg = None
        self._drop_hover = False

        cfg = self._load_settings()
        out_default = str(default_output_dir())
        self.out_var = tk.StringVar(value=str(cfg.get("out_dir") or out_default))
        self.want_mp4 = tk.BooleanVar(value=bool(cfg.get("want_mp4", True)))
        self.want_mp3 = tk.BooleanVar(value=bool(cfg.get("want_mp3", True)))
        self.open_after = tk.BooleanVar(value=bool(cfg.get("open_after", True)))
        fps_cfg = str(cfg.get("render_fps", "60"))
        if fps_cfg not in ("30", "60"):
            fps_cfg = "60"
        res_cfg = str(cfg.get("render_res", "1920×1080"))
        if res_cfg not in RENDER_RES_MAP:
            res_cfg = "1920×1080"
        secs_cfg = str(cfg.get("render_seconds", "10"))
        try:
            float(secs_cfg)
        except ValueError:
            secs_cfg = "10"
        self.render_enabled = tk.BooleanVar(value=bool(cfg.get("render_enabled", True)))
        self.render_seconds_var = tk.StringVar(value=secs_cfg)
        self.render_fps_var = tk.StringVar(value=f"{fps_cfg} fps")
        self.render_res_var = tk.StringVar(value=res_cfg)
        self._out_default = out_default

        self._build_ui()
        self._register_dnd()
        self._logging_init()

        if initial_paths:
            self.add_paths(initial_paths)

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(80, self._poll)
        if os.environ.get("WPCONV_AUTOSTART") == "1":
            self.root.after(1000, self.start_conversion)

    def _apply_dark_titlebar(self) -> None:
        """Use the dark Windows 11 titlebar so it matches the app surface."""
        if os.name != "nt":
            return
        try:
            self.root.update_idletasks()
            child = self.root.winfo_id()
            hwnd = ctypes.windll.user32.GetParent(child) or child
            dwm = ctypes.windll.dwmapi
            dark = ctypes.c_int(1)
            for attr in (20, 19):
                if dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(dark), ctypes.sizeof(dark)) == 0:
                    break
            caption = ctypes.c_int(0x0033180E)  # COLORREF 0x00BBGGRR = #0E1833
            dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(caption), ctypes.sizeof(caption))
            border = ctypes.c_int(0x00663626)  # #263666
            dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(border), ctypes.sizeof(border))
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        self._build_header()
        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True, padx=BODY_PAD, pady=(15, 12))
        self._build_dropzone(body)
        self._build_queue(body)
        self._build_options(body)
        self._build_action(body)
        self._build_log(body)

    def _build_header(self) -> None:
        hc = tk.Canvas(self.root, width=WIN_W, height=116, bg=BG, highlightthickness=0, bd=0)
        hc.pack(fill="x")
        self.header_canvas = hc
        img = tk.PhotoImage(width=WIN_W, height=116)
        left, right = "#0E1833", "#231A52"
        for x in range(WIN_W):
            img.put(_lerp_color(left, right, x / (WIN_W - 1)), to=(x, 0, x + 1, 116))
        self._header_bg = img
        hc.create_image(0, 0, image=img, anchor="nw")
        # decorative rings
        for cx, cy, r, col in [(930, 34, 112, "#2C2C6E"), (930, 34, 142, "#262761"), (990, -10, 74, "#30327A")]:
            hc.create_oval(cx - r, cy - r, cx + r, cy + r, outline=col, width=2)
        hc.create_line(0, 115, WIN_W, 115, fill="#263666")
        try:
            raw = tk.PhotoImage(file=str(asset_dir() / "app.png"))
            self._logo_raw = raw
            self._logo_img = raw.subsample(16)  # 1024 -> 64
            hc.create_image(30, 58, image=self._logo_img, anchor="w")
        except Exception:  # noqa: BLE001
            pass
        hc.create_text(112, 43, text="Wallpaper 转换器", anchor="w", fill=TEXT, font=fnt(22, "bold"))
        hc.create_text(113, 77, text="Wallpaper Engine 壁纸  →  MP4 / MP3　·　本地离线，一键转换", anchor="w",
                       fill="#A9B8DA", font=fnt(10))
        # right pill
        _rr(hc, WIN_W - 28 - 196, 35, WIN_W - 28, 71, 18, fill="#1A2452", outline="#3B509E", width=1)
        hc.create_text(WIN_W - 28 - 98, 53, text="本地离线 · 免上传", fill="#9FEFE3", font=fnt(9, "bold"))
        hc.create_text(WIN_W - 30, 92, text=f"v{__version__}  ·  ffmpeg 内核", anchor="e", fill="#8B99C2", font=fnt(8))

    def _build_dropzone(self, body: tk.Frame) -> None:
        dc = tk.Canvas(body, width=CONTENT_W, height=126, bg=BG, highlightthickness=0, bd=0)
        dc.pack(fill="x")
        self.drop_canvas = dc
        dc.bind("<Configure>", lambda e: self._draw_drop(self._drop_hover))
        dc.bind("<Button-1>", lambda e: self.pick_files())
        self.btn_pick_folder = RoundButton(dc, text="选择文件夹", command=self.pick_folder, width=118, height=38,
                                           kind="secondary", parent_bg=DROP_BG)
        self.btn_pick_folder.place(relx=1.0, x=-(22 + 118 + 10), y=63, anchor="e")
        self.btn_pick_file = RoundButton(dc, text="选择文件", command=self.pick_files, width=118, height=38,
                                         kind="secondary", parent_bg=DROP_BG)
        self.btn_pick_file.place(relx=1.0, x=-22, y=63, anchor="e")
        self._draw_drop(False)

    def _draw_drop(self, hover: bool) -> None:
        c = self.drop_canvas
        w = c.winfo_width()
        if w <= 1:
            w = CONTENT_W
        c.delete("shape")
        outline = ACCENT if hover else "#2D4475"
        fill = "#12203E" if hover else DROP_BG
        _rr(c, 1, 1, w - 1, 124, 18, fill=fill, outline=outline, width=2, tags="shape")
        c.tag_lower("shape")
        c.delete("deco")
        # upload icon
        c.create_oval(34, 38, 86, 90, fill="#162C52", outline="#2E538E", width=2, tags="deco")
        arrow_col = ACCENT if hover else "#7FE9DC"
        c.create_line(60, 73, 60, 52, fill=arrow_col, width=3, capstyle="round", tags="deco")
        c.create_line(51, 61, 60, 52, 69, 61, fill=arrow_col, width=3, capstyle="round", joinstyle="round", tags="deco")
        c.create_line(49, 76, 71, 76, fill=arrow_col, width=3, capstyle="round", tags="deco")
        c.create_text(104, 46, text="把壁纸拖到这里，或点击选择", anchor="w", fill=TEXT, font=fnt(15, "bold"), tags="deco")
        c.create_text(105, 77, text="文件夹 · project.json · scene.pkg · .tex · 视频 · 音频　｜　支持一次导入多个",
                      anchor="w", fill=MUTED, font=fnt(9), tags="deco")

    def _build_queue(self, body: tk.Frame) -> None:
        head = tk.Frame(body, bg=BG)
        head.pack(fill="x", pady=(14, 0))
        tk.Label(head, text="待转换列表", bg=BG, fg=TEXT, font=fnt(12, "bold")).pack(side="left")
        self.count_label = tk.Label(head, text="0", bg="#1A2C4E", fg=ACCENT, font=fnt(8, "bold"), padx=8, pady=1)
        self.count_label.pack(side="left", padx=(8, 0))
        self.clear_label = tk.Label(head, text="清空列表", bg=BG, fg=MUTED, font=fnt(9), cursor="hand2")
        self.clear_label.pack(side="right")
        self.clear_label.bind("<Button-1>", lambda e: self.clear_items())
        self.clear_label.bind("<Enter>", lambda e: self.clear_label.config(fg=DANGER) if not self.running else None)
        self.clear_label.bind("<Leave>", lambda e: self.clear_label.config(fg=MUTED))
        tk.Label(head, text="按壁纸名自动创建子文件夹保存　·　可拖入多个", bg=BG, fg=DIM, font=fnt(8)).pack(
            side="right", padx=(0, 16))

        wrap = tk.Frame(body, bg=CARD, highlightbackground=STROKE, highlightthickness=1)
        wrap.pack(fill="x", pady=(7, 0))
        self.queue_canvas = tk.Canvas(wrap, width=CONTENT_W - 2, height=196, bg=CARD, highlightthickness=0, bd=0)
        self.queue_canvas.pack(side="left", fill="both", expand=True)
        self.queue_scroll = tk.Scrollbar(wrap, orient="vertical", command=self.queue_canvas.yview, width=10,
                                         bg="#263A66", troughcolor=CARD, activebackground="#46629B",
                                         highlightthickness=0, bd=0, relief="flat")
        self.queue_canvas.configure(yscrollcommand=self._on_queue_yscroll)
        self.queue_inner = tk.Frame(self.queue_canvas, bg=CARD)
        self.queue_window = self.queue_canvas.create_window((0, 0), window=self.queue_inner, anchor="nw", width=CONTENT_W - 2)
        self.queue_inner.bind("<Configure>", lambda e: self._on_queue_inner_configure())
        self.queue_canvas.bind("<Configure>", self._on_queue_canvas_configure)
        self.queue_canvas.bind("<Enter>", lambda e: self.root.bind_all("<MouseWheel>", self._on_mousewheel))
        self.queue_canvas.bind("<Leave>", lambda e: self.root.unbind_all("<MouseWheel>"))
        self._placeholder_item = None
        self._queue_scroll_visible = False
        self._rebuild_queue()

    def _build_options(self, body: tk.Frame) -> None:
        opt = tk.Frame(body, bg=CARD, highlightbackground=STROKE, highlightthickness=1)
        opt.pack(fill="x", pady=(13, 0))
        row1 = tk.Frame(opt, bg=CARD)
        row1.pack(fill="x", padx=18, pady=(12, 6))
        tk.Label(row1, text="输出到", bg=CARD, fg="#9DB1D8", font=fnt(10, "bold")).pack(side="left", padx=(0, 12))
        self.btn_open_out = RoundButton(row1, text="打开", command=self.open_output, width=70, height=32,
                                        kind="ghost", parent_bg=CARD)
        self.btn_open_out.pack(side="right")
        self.btn_browse_out = RoundButton(row1, text="浏览", command=self.browse_output, width=70, height=32,
                                          kind="secondary", parent_bg=CARD)
        self.btn_browse_out.pack(side="right", padx=(0, 6))
        self.out_entry = tk.Entry(row1, textvariable=self.out_var, bg="#0A1428", fg=TEXT, insertbackground=ACCENT,
                                  relief="flat", highlightthickness=1, highlightbackground="#26385D",
                                  highlightcolor=ACCENT, font=fnt(10), disabledbackground="#0A1428",
                                  disabledforeground="#8091B5")
        self.out_entry.pack(side="left", fill="x", expand=True, ipady=5, padx=(0, 10))
        row2 = tk.Frame(opt, bg=CARD)
        row2.pack(fill="x", padx=18, pady=(1, 11))
        self.chk_mp4 = CheckItem(row2, "MP4 视频", self.want_mp4, bg=CARD, font_spec=fnt(10))
        self.chk_mp4.pack(side="left")
        self.chk_mp3 = CheckItem(row2, "MP3 音频", self.want_mp3, bg=CARD, font_spec=fnt(10))
        self.chk_mp3.pack(side="left", padx=(16, 0))
        self.chk_open = CheckItem(row2, "完成后打开输出文件夹", self.open_after, bg=CARD, font_spec=fnt(10))
        self.chk_open.pack(side="left", padx=(24, 0))
        tk.Label(row2, text="MP4 优先无损提取 · 其他格式自动转 H.264", bg=CARD, fg=DIM, font=fnt(8)).pack(side="right")

        row3 = tk.Frame(opt, bg=CARD)
        row3.pack(fill="x", padx=18, pady=(0, 11))
        self.chk_render = CheckItem(row3, "粒子 / 着色器 Scene 实时渲染", self.render_enabled, bg=CARD, font_spec=fnt(10))
        self.chk_render.pack(side="left")
        tk.Label(row3, text="时长", bg=CARD, fg="#9DB1D8", font=fnt(9)).pack(side="left", padx=(18, 5))
        self.spin_seconds = tk.Spinbox(row3, from_=2, to=120, increment=1, textvariable=self.render_seconds_var,
                                       width=4, justify="center", bg="#0A1428", fg=TEXT, insertbackground=ACCENT,
                                       buttonbackground="#17233F", relief="flat", highlightthickness=1,
                                       highlightbackground="#2B3E66", highlightcolor=ACCENT, font=fnt(9),
                                       disabledbackground="#0A1428", disabledforeground="#8091B5")
        self.spin_seconds.pack(side="left", ipady=3)
        tk.Label(row3, text="秒", bg=CARD, fg="#9DB1D8", font=fnt(9)).pack(side="left", padx=(4, 0))
        tk.Label(row3, text="帧率", bg=CARD, fg="#9DB1D8", font=fnt(9)).pack(side="left", padx=(14, 5))
        self.sel_fps = CycleSelect(row3, RENDER_FPS_VALUES, self.render_fps_var, bg=CARD, width=78)
        self.sel_fps.pack(side="left")
        tk.Label(row3, text="分辨率", bg=CARD, fg="#9DB1D8", font=fnt(9)).pack(side="left", padx=(14, 5))
        self.sel_res = CycleSelect(row3, RENDER_RES_VALUES, self.render_res_var, bg=CARD, width=112)
        self.sel_res.pack(side="left")
        tk.Label(row3, text="实时渲染需本机装有 Wallpaper Engine", bg=CARD, fg=DIM, font=fnt(8)).pack(side="right")

    def _build_action(self, body: tk.Frame) -> None:
        action = tk.Frame(body, bg=BG)
        action.pack(fill="x", pady=(14, 0))
        right = tk.Frame(action, bg=BG)
        right.pack(side="right", padx=(12, 0))
        self.btn_start = RoundButton(right, text="开始转换", command=self.start_conversion, width=178, height=47,
                                     kind="primary", parent_bg=BG, font_spec=fnt(11, "bold"))
        self.btn_start.pack(side="right")
        self.btn_cancel = RoundButton(right, text="取消", command=self.cancel_conversion, width=90, height=47,
                                      kind="secondary", parent_bg=BG)
        self.btn_cancel.pack(side="right", padx=(0, 10))
        self.btn_cancel.set_enabled(False)

        leftf = tk.Frame(action, bg=BG)
        leftf.pack(side="left", fill="both", expand=True)
        topf = tk.Frame(leftf, bg=BG)
        topf.pack(fill="x")
        self.status_label = tk.Label(topf, text="就绪 · 导入壁纸后点击「开始转换」", bg=BG, fg=TEXT,
                                     font=fnt(11, "bold"), anchor="w")
        self.status_label.pack(side="left")
        self.percent_label = tk.Label(topf, text="0%", bg=BG, fg=ACCENT, font=fnt(10, "bold"))
        self.percent_label.pack(side="right", padx=(0, 8))
        self.progress_canvas = tk.Canvas(leftf, height=12, bg=BG, highlightthickness=0, bd=0)
        self.progress_canvas.pack(fill="x", pady=(11, 0))
        self.progress_canvas.bind("<Configure>", lambda e: self._draw_progress())

    def _build_log(self, body: tk.Frame) -> None:
        wrap = tk.Frame(body, bg=LOG_BG, highlightbackground=STROKE, highlightthickness=1)
        wrap.pack(fill="both", expand=True, pady=(13, 0))
        top = tk.Frame(wrap, bg=LOG_BG)
        top.pack(fill="x")
        tk.Label(top, text="运行日志", bg=LOG_BG, fg="#7C8DB3", font=fnt(8, "bold")).pack(side="left", padx=12, pady=(6, 2))
        tk.Label(top, text="日志同步保存到 输出目录\\转换日志.txt", bg=LOG_BG, fg="#4E5E80", font=fnt(8)).pack(
            side="right", padx=12, pady=(6, 2))
        self.log_text = tk.Text(wrap, height=4, bg=LOG_BG, fg="#9DB0D4", insertbackground=ACCENT, relief="flat",
                                bd=0, highlightthickness=0, font=(FONT_MONO, 9), wrap="word", padx=12, pady=2,
                                state="disabled", selectbackground="#263B66", spacing1=1, spacing3=1)
        self.log_text.pack(fill="both", expand=True, padx=(0, 2), pady=(0, 4))
        self.log_text.tag_configure("ok", foreground="#7CE7BB")
        self.log_text.tag_configure("err", foreground="#FF8FA4")
        self.log_text.tag_configure("warn", foreground="#FFD07A")
        self.log_text.tag_configure("dim", foreground="#6F80A5")

    # ------------------------------------------------------------ queue view
    def _on_queue_yscroll(self, first: str, last: str) -> None:
        if self._queue_scroll_visible:
            self.queue_scroll.set(first, last)

    def _on_queue_inner_configure(self) -> None:
        self.queue_canvas.configure(scrollregion=self.queue_canvas.bbox("all"))
        self._update_scrollbar()

    def _on_queue_canvas_configure(self, event: tk.Event) -> None:
        self.queue_canvas.itemconfigure(self.queue_window, width=event.width)
        if self._placeholder_item is not None:
            self.queue_canvas.coords(self._placeholder_item, event.width / 2, event.height / 2)

    def _update_scrollbar(self) -> None:
        if not self.items:
            need = False
        else:
            need = self.queue_inner.winfo_reqheight() > self.queue_canvas.winfo_height()
        if need and not self._queue_scroll_visible:
            self.queue_scroll.pack(side="right", fill="y")
            self._queue_scroll_visible = True
        elif not need and self._queue_scroll_visible:
            self.queue_scroll.pack_forget()
            self._queue_scroll_visible = False

    def _on_mousewheel(self, event: tk.Event) -> None:
        try:
            self.queue_canvas.yview_scroll(int(-event.delta / 120), "units")
        except Exception:  # noqa: BLE001
            pass

    def _scroll_queue_to_end_if_needed(self) -> None:
        self.queue_canvas.update_idletasks()
        self._update_scrollbar()
        try:
            if self.queue_inner.winfo_reqheight() > self.queue_canvas.winfo_height():
                self.queue_canvas.yview_moveto(1.0)
            else:
                self.queue_canvas.yview_moveto(0.0)
        except tk.TclError:
            pass

    def _rebuild_queue(self) -> None:
        for child in self.queue_inner.winfo_children():
            child.destroy()
        self.queue_canvas.delete("placeholder")
        self._placeholder_item = None
        self.count_label.config(text=str(len(self.items)))
        if not self.items:
            self._placeholder_item = self.queue_canvas.create_text(
                CONTENT_W / 2, 84, text="还没有导入壁纸\n把文件或文件夹拖到上方，或点击「选择文件夹 / 选择文件」",
                fill=DIM, font=fnt(10), justify="center", tags="placeholder")
            self.queue_canvas.yview_moveto(0)
            self._update_scrollbar()
            return
        for idx, item in enumerate(self.items):
            row = tk.Frame(self.queue_inner, bg=CARD)
            row.pack(fill="x")
            bgc, fgc = BADGE_COLORS.get(item["badge"], ("#24345A", "#B8C8FF"))
            tk.Label(row, text=item["badge"], bg=bgc, fg=fgc, font=fnt(8, "bold"), padx=8, pady=3).pack(
                side="left", padx=(16, 10), pady=13)
            textf = tk.Frame(row, bg=CARD)
            textf.pack(side="left", fill="x", expand=True)
            title = item["title"]
            if len(title) > 46:
                title = title[:44] + "…"
            tk.Label(textf, text=title, bg=CARD, fg=TEXT, font=fnt(10, "bold"), anchor="w").pack(anchor="w", pady=(8, 0))
            p = item["path"]
            if len(p) > 92:
                p = p[:38] + " … " + p[-48:]
            tk.Label(textf, text=p, bg=CARD, fg=DIM, font=fnt(8), anchor="w").pack(anchor="w", pady=(1, 8))
            right = tk.Frame(row, bg=CARD)
            right.pack(side="right", padx=(8, 12))
            rem = tk.Label(right, text="✕", bg=CARD, fg="#43557C", font=fnt(9), cursor="hand2")
            rem.pack(side="right", padx=(12, 4))
            rem.bind("<Button-1>", lambda e, i=idx: self.remove_item(i))
            rem.bind("<Enter>", lambda e, w=rem: w.config(fg=DANGER) if not self.running else None)
            rem.bind("<Leave>", lambda e, w=rem: w.config(fg="#43557C"))
            status = tk.Label(right, text=item.get("state_text", "等待转换"), bg=CARD,
                              fg=self._state_color(item.get("state", "pending")), font=fnt(9, "bold"))
            status.pack(side="right")
            sep = tk.Frame(self.queue_inner, height=1, bg="#1B2945")
            sep.pack(fill="x")
            item["row"] = row
            item["status_label"] = status
            item["remove_label"] = rem
        self.queue_canvas.update_idletasks()
        self.queue_canvas.configure(scrollregion=self.queue_canvas.bbox("all"))
        self._update_scrollbar()

    @staticmethod
    def _state_color(state: str) -> str:
        return {"pending": MUTED, "queued": MUTED, "working": ACCENT, "done": SUCCESS,
                "failed": DANGER, "skipped": WARN, "cancelled": DIM}.get(state, MUTED)

    def _update_item_widget(self, idx: int) -> None:
        if not (0 <= idx < len(self.items)):
            return
        item = self.items[idx]
        lbl = item.get("status_label")
        if lbl is not None:
            try:
                lbl.config(text=item.get("state_text", ""), fg=self._state_color(item.get("state", "pending")))
            except tk.TclError:
                pass

    # ------------------------------------------------------------ progress
    def _draw_progress(self) -> None:
        c = self.progress_canvas
        w = c.winfo_width()
        if w <= 1:
            return
        c.delete("all")
        _rr(c, 0, 1, w, 11, 5, fill="#1A2948", outline="")
        if self._progress > 0:
            fw = max(10.0, w * max(0.0, min(1.0, self._progress)))
            _rr(c, 0, 1, fw, 11, min(5, fw / 2), fill=self._progress_color, outline="")

    def set_progress(self, frac: float, color: Optional[str] = None) -> None:
        self._progress = max(0.0, min(1.0, frac))
        if color:
            self._progress_color = color
            self.percent_label.config(fg=color)
        self._draw_progress()
        self.percent_label.config(text=f"{int(round(self._progress * 100))}%")

    def set_status(self, text: str, color: str = TEXT) -> None:
        self.status_label.config(text=text, fg=color)

    # ---------------------------------------------------------------- logging
    def _logging_init(self) -> None:
        self.append_log(f"欢迎使用 Wallpaper 转换器 v{__version__} · 内置 FFmpeg 内核", "dim")
        self.append_log("支持：Scene 场景包（视频纹理提取 + 粒子/着色器实时渲染）/ Video 壁纸 / Web 媒体 / .tex / 常见视频与音频", "dim")

    def append_log(self, text: str, tag: Optional[str] = None) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        if tag is None:
            if "处理完成" in text or "全部完成" in text or "已取消：" in text:
                if "已取消" in text:
                    tag = "warn"
                elif "失败 0 项" in text or "失败" not in text:
                    tag = "ok"
                else:
                    tag = "err"
            elif "✗" in text or "失败" in text or "错误" in text:
                tag = "err"
            elif "✓" in text:
                tag = "ok"
            elif "跳过" in text or "取消" in text:
                tag = "warn"
            else:
                tag = ""
        try:
            self.log_text.configure(state="normal")
            for ln in str(text).splitlines() or [""]:
                self.log_text.insert("end", f"[{stamp}] {ln}\n", (tag,) if tag else ())
            # keep the widget light over very long batches
            lines = int(self.log_text.index("end-1c").split(".")[0])
            if lines > 2500:
                self.log_text.delete("1.0", f"{lines - 2000}.0")
            self.log_text.configure(state="disabled")
            self.log_text.see("end")
        except tk.TclError:
            pass

    # ------------------------------------------------------------- settings
    def _load_settings(self) -> dict:
        for p in _config_candidates():
            try:
                if p.is_file():
                    j = json.loads(p.read_text(encoding="utf-8"))
                    if isinstance(j, dict):
                        return j
            except Exception:  # noqa: BLE001
                pass
        return {}

    def _save_settings(self) -> None:
        data = {
            "out_dir": self.out_var.get().strip(),
            "want_mp4": bool(self.want_mp4.get()),
            "want_mp3": bool(self.want_mp3.get()),
            "open_after": bool(self.open_after.get()),
            "render_enabled": bool(self.render_enabled.get()),
            "render_seconds": self.render_seconds_var.get().strip(),
            "render_fps": self.render_fps_var.get().split()[0],
            "render_res": self.render_res_var.get(),
        }
        for p in _config_candidates():
            try:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                return
            except OSError:
                continue

    # --------------------------------------------------------------- import
    def _register_dnd(self) -> None:
        if not (HAVE_DND and hasattr(self.root, "drop_target_register")):
            return
        try:
            self.root.drop_target_register(DND_FILES)
            self.root.dnd_bind("<<Drop>>", self._on_drop)
            self.root.dnd_bind("<<DropEnter>>", self._on_drop_enter)
            self.root.dnd_bind("<<DropLeave>>", self._on_drop_leave)
        except Exception:  # noqa: BLE001
            pass

    def _on_drop_enter(self, event=None):
        if not self.running:
            self._drop_hover = True
            self._draw_drop(True)
        return getattr(event, "action", None)

    def _on_drop_leave(self, event=None):
        self._drop_hover = False
        self._draw_drop(False)
        return getattr(event, "action", None)

    def _on_drop(self, event):
        self._drop_hover = False
        self._draw_drop(False)
        raw = getattr(event, "data", "")
        try:
            paths = list(self.root.tk.splitlist(raw))
        except Exception:  # noqa: BLE001
            paths = [raw]
        self.add_paths(paths)
        return getattr(event, "action", None)

    def pick_files(self) -> None:
        if self.running:
            return
        patterns = ("*.json", "*.pkg", "*.tex", "*.mp4", "*.m4v", "*.mov", "*.mkv", "*.webm", "*.avi", "*.flv",
                    "*.wmv", "*.ts", "*.mp3", "*.wav", "*.flac", "*.m4a", "*.aac", "*.ogg", "*.opus", "*.gif")
        paths = filedialog.askopenfilenames(parent=self.root, title="选择 Wallpaper 文件或媒体文件",
                                             filetypes=[("Wallpaper 壁纸 / 媒体文件", " ".join(patterns)), ("所有文件", "*.*")])
        if paths:
            self.add_paths(list(paths))

    def pick_folder(self) -> None:
        if self.running:
            return
        d = filedialog.askdirectory(parent=self.root, title="选择 Wallpaper Engine 壁纸文件夹（含 project.json 或 scene.pkg）",
                                    mustexist=True)
        if d:
            self.add_paths([d])

    def add_paths(self, paths: list[str]) -> None:
        if self.running:
            self.set_status("正在转换中，完成或取消后可继续导入", WARN)
            return
        added = 0
        for raw in paths:
            if not raw:
                continue
            for item in expand_input(raw):
                key = os.path.normcase(os.path.abspath(item))
                if any(os.path.normcase(os.path.abspath(it["path"])) == key for it in self.items):
                    continue
                info = quick_info(item)
                self.items.append({
                    "path": item, "title": info["title"], "badge": info["badge"],
                    "state": "pending", "state_text": "等待转换",
                })
                added += 1
        if added:
            self._rebuild_queue()
            self._scroll_queue_to_end_if_needed()
            self.set_progress(0.0, ACCENT)
            self.set_status(f"已导入 {len(self.items)} 项 · 点击「开始转换」", TEXT)
            self.append_log(f"已导入 {added} 项，列表共 {len(self.items)} 项")
        else:
            self.append_log("没有新增项目（文件已在列表中）", "dim")

    def remove_item(self, idx: int) -> None:
        if self.running or not (0 <= idx < len(self.items)):
            return
        removed = self.items.pop(idx)
        self._rebuild_queue()
        self.append_log(f"已移除：{removed['title']}", "dim")
        if not self.items:
            self.set_status("就绪 · 导入壁纸后点击「开始转换」", TEXT)
            self.set_progress(0.0, ACCENT)
        else:
            self.set_status(f"已导入 {len(self.items)} 项 · 点击「开始转换」", TEXT)

    def clear_items(self) -> None:
        if self.running or not self.items:
            return
        self.items.clear()
        self._rebuild_queue()
        self.set_progress(0.0, ACCENT)
        self.set_status("就绪 · 导入壁纸后点击「开始转换」", TEXT)
        self.append_log("已清空列表", "dim")

    # ------------------------------------------------------------- output
    def browse_output(self) -> None:
        if self.running:
            return
        cur = self.out_var.get().strip()
        init = cur if cur and os.path.isdir(cur) else str(default_output_dir())
        d = filedialog.askdirectory(parent=self.root, title="选择输出文件夹", initialdir=init, mustexist=False)
        if d:
            self.out_var.set(d)

    def open_output(self) -> None:
        p = Path(self.out_var.get().strip().strip('"'))
        try:
            p.mkdir(parents=True, exist_ok=True)
            open_path(str(p))
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("打开失败", str(e), parent=self.root)

    # -------------------------------------------------------------- convert
    def _set_controls_running(self, running: bool) -> None:
        self.out_entry.config(state="disabled" if running else "normal")
        self.btn_pick_folder.set_enabled(not running)
        self.btn_pick_file.set_enabled(not running)
        self.btn_browse_out.set_enabled(not running)
        self.btn_open_out.set_enabled(not running)
        self.btn_start.set_enabled(not running)
        self.btn_cancel.set_enabled(running)
        self.chk_mp4.set_enabled(not running)
        self.chk_mp3.set_enabled(not running)
        self.chk_open.set_enabled(not running)
        self.chk_render.set_enabled(not running)
        self.spin_seconds.config(state="disabled" if running else "normal")
        self.sel_fps.set_enabled(not running)
        self.sel_res.set_enabled(not running)
        self.clear_label.config(cursor="arrow" if running else "hand2", fg=DIM if running else MUTED)
        for it in self.items:
            rem = it.get("remove_label")
            if rem is not None:
                try:
                    rem.config(cursor="arrow" if running else "hand2", fg="#32405F" if running else "#43557C")
                except tk.TclError:
                    pass

    def start_conversion(self) -> None:
        if self.running:
            return
        if not self.items:
            messagebox.showinfo("还没有导入壁纸", "请先点击「选择文件夹」或「选择文件」，也可以把壁纸拖进窗口喵～", parent=self.root)
            return
        want_mp4 = bool(self.want_mp4.get())
        want_mp3 = bool(self.want_mp3.get())
        if not want_mp4 and not want_mp3:
            messagebox.showwarning("请选择输出格式", "至少要勾选 MP4 视频或 MP3 音频其中一项。", parent=self.root)
            return
        try:
            render_seconds = float(self.render_seconds_var.get().strip())
            if not (2.0 <= render_seconds <= 120.0):
                raise ValueError
        except ValueError:
            messagebox.showwarning("渲染时长无效", "实时渲染时长请输入 2 ~ 120 之间的秒数。", parent=self.root)
            return
        try:
            render_fps = int(self.render_fps_var.get().split()[0])
        except (ValueError, IndexError):
            render_fps = 60
        render_res = RENDER_RES_MAP.get(self.render_res_var.get(), "1080p")
        render_options = RenderOptions(duration=render_seconds, fps=render_fps, resolution=render_res,
                                       enabled=bool(self.render_enabled.get()))
        out_str = self.out_var.get().strip().strip('"')
        if not out_str:
            messagebox.showwarning("请选择输出目录", "请填写或浏览选择一个输出文件夹。", parent=self.root)
            return
        outroot = Path(out_str).expanduser()
        try:
            outroot.mkdir(parents=True, exist_ok=True)
            probe = outroot / ".wpconv_write_test"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("输出目录不可写", f"无法写入输出目录：\n{outroot}\n\n{e}", parent=self.root)
            return
        pending = [i for i, it in enumerate(self.items) if it.get("state") != "done"]
        if not pending:
            messagebox.showinfo("已全部完成", "列表中的项目都已转换完成。可以「清空列表」后重新导入，或调整选项再试。", parent=self.root)
            return
        self._save_settings()
        self.running = True
        self.cancel_event = threading.Event()
        self._progress_color = ACCENT
        self.set_progress(0.0)
        self.percent_label.config(fg=ACCENT)
        for i in pending:
            self.items[i]["state"] = "queued"
            self.items[i]["state_text"] = "排队中"
            self._update_item_widget(i)
        self._set_controls_running(True)
        self.set_status(f"正在准备转换 {len(pending)} 项 …", ACCENT)
        self.append_log(f"开始转换：{len(pending)} 项 → {outroot}")

        mapping = list(pending)

        def emit(kind: str, payload: dict) -> None:
            payload = dict(payload)
            if kind in ("item", "progress") and "index" in payload:
                ri = payload.get("index", 0)
                if isinstance(ri, int) and 0 <= ri < len(mapping):
                    payload["index"] = mapping[ri]
            self.ui_queue.put((kind, payload))

        def work() -> None:
            report = None
            try:
                report = run_batch([self.items[i]["path"] for i in mapping], str(outroot),
                                   want_mp4=want_mp4, want_mp3=want_mp3, emit=emit, cancel_event=self.cancel_event,
                                   render_options=render_options)
            except Exception as e:  # noqa: BLE001
                self.ui_queue.put(("fatal", {"error": str(e)}))
            finally:
                self.ui_queue.put(("finished", {"report": report, "mapping": mapping, "outroot": str(outroot)}))

        self.worker = threading.Thread(target=work, daemon=True, name="wpconv-worker")
        self.worker.start()

    def cancel_conversion(self) -> None:
        if not self.running:
            return
        self.cancel_event.set()
        self.btn_cancel.set_enabled(False)
        self.set_status("正在取消，请稍候…", WARN)
        self.append_log("已请求取消，正在结束当前 ffmpeg 任务…", "warn")

    # -------------------------------------------------------------- polling
    def _poll(self) -> None:
        try:
            while True:
                kind, payload = self.ui_queue.get_nowait()
                try:
                    self._handle_event(kind, payload)
                except Exception as e:  # noqa: BLE001
                    self.append_log(f"界面事件处理出错：{e}", "err")
        except queue.Empty:
            pass
        try:
            self.root.after(80, self._poll)
        except tk.TclError:
            pass

    def _handle_event(self, kind: str, payload: dict) -> None:
        if kind == "log":
            self.append_log(payload.get("text", ""))
        elif kind == "item":
            idx = payload.get("index", -1)
            if isinstance(idx, int) and 0 <= idx < len(self.items):
                it = self.items[idx]
                it["state"] = payload.get("state", it.get("state"))
                it["state_text"] = payload.get("text", it.get("state_text"))
                self._update_item_widget(idx)
        elif kind == "progress":
            overall = float(payload.get("overall", 0.0))
            if self.running:
                self.set_progress(overall, ACCENT)
                self.set_status("正在转换…", ACCENT)
        elif kind == "fatal":
            self.append_log(f"发生错误：{payload.get('error', '未知错误')}", "err")
        elif kind == "finished":
            self._handle_finished(payload)

    def _handle_finished(self, payload: dict) -> None:
        report = payload.get("report")
        self.running = False
        self.worker = None
        self._set_controls_running(False)
        if report:
            s = report["summary"]
            if s.get("cancelled"):
                self.set_status(f"已取消 · 成功 {s['success']} 项，生成 {s['mp4']} 个 MP4 / {s['mp3']} 个 MP3", WARN)
                self.set_progress(max(self._progress, 0.0), WARN)
                for i, it in enumerate(self.items):
                    if it.get("state") in ("queued", "working"):
                        it["state"] = "cancelled"
                        it["state_text"] = "已取消"
                        self._update_item_widget(i)
            elif s["failed"] > 0:
                self.set_status(f"完成，但有 {s['failed']} 项失败 · 成功 {s['success']} 项，请查看日志", DANGER)
                self.set_progress(1.0, DANGER)
            elif s["success"] > 0:
                extra = f"（{s['rendered']} 个实时渲染）" if s.get("rendered") else ""
                self.set_status(f"全部完成 · 成功 {s['success']} 项，生成 {s['mp4']} 个 MP4{extra}、{s['mp3']} 个 MP3", SUCCESS)
                self.set_progress(1.0, SUCCESS)
            else:
                self.set_status("处理完成，但没有生成文件 · 请查看日志", WARN)
                self.set_progress(1.0, WARN)
            if (s["success"] > 0 and not s.get("cancelled") and self.open_after.get()
                    and os.environ.get("WPCONV_AUTOCLOSE") != "1"):
                outdir = report["output_dir"]
                self.root.after(350, lambda: self._safe_open(outdir))
        else:
            self.set_status("转换失败 · 请查看日志", DANGER)
            self.set_progress(0.0, DANGER)
        if os.environ.get("WPCONV_AUTOCLOSE") == "1":
            self.root.after(450, self._force_close)

    def _safe_open(self, path: str) -> None:
        try:
            open_path(path)
        except Exception:  # noqa: BLE001
            pass

    # ---------------------------------------------------------------- close
    def _force_close(self) -> None:
        try:
            self._save_settings()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def on_close(self) -> None:
        if self.running:
            if not messagebox.askyesno("退出转换器", "正在转换中，确定要取消并退出吗？", parent=self.root):
                return
            self.cancel_event.set()
            if self.worker is not None:
                self.worker.join(timeout=4.0)
        self._save_settings()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def run(self) -> None:
        self.root.mainloop()


def main(argv: Optional[list[str]] = None) -> None:
    initial = []
    for a in (argv if argv is not None else sys.argv[1:]):
        if a and not a.startswith("-"):
            initial.append(a)
    app = WallpaperApp(initial_paths=initial or None)
    app.run()


if __name__ == "__main__":
    main()
