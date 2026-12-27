# -*- coding: utf-8 -*-
"""Wallpaper Engine 包 (.pkg / .tex) 解析与输入识别。

支持的壁纸形态：
  * Video 壁纸（project.json -> file 指向 mp4/webm/mkv...）
  * Scene 壁纸（scene.pkg 或散装工程目录）
      - 嵌在 TEXB 纹理容器里的 MP4 视频纹理（如「【初音】虚与实」的 虚 / 实 两套动画）
      - scene.json 的声音对象引用的音频（mp3/wav/ogg...）
  * Web / Application 等文件夹壁纸：扫描其中被引用的视频、音频媒体
  * 直接导入的媒体文件（视频转 MP4 / 提取 MP3，音频转 MP3）与 .tex 文件
"""
from __future__ import annotations

import atexit
import itertools
import json
import os
import re
import shutil
import struct
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

# --------------------------------------------------------------------------- #
# File-type tables
# --------------------------------------------------------------------------- #
VIDEO_EXTS = {
    ".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".flv", ".wmv",
    ".ts", ".m2ts", ".mpg", ".mpeg", ".3gp", ".ogv",
}
DIRECT_VIDEO_EXTS = VIDEO_EXTS | {".gif"}
AUDIO_EXTS = {
    ".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma",
    ".aiff", ".aif", ".ape",
}
ALL_MEDIA_EXTS = DIRECT_VIDEO_EXTS | AUDIO_EXTS

TEX_HEADER_MAGIC = b"TEXV0005\x00"

# --------------------------------------------------------------------------- #
# Session temp store (extracted video / audio payloads)
# --------------------------------------------------------------------------- #
_tmp_root: Optional[Path] = None
_tmp_counter = itertools.count(1)
_tmp_lock = threading.Lock()


def _temp_root() -> Path:
    global _tmp_root
    with _tmp_lock:
        if _tmp_root is None:
            _tmp_root = Path(tempfile.mkdtemp(prefix="wpconv_"))
            atexit.register(shutil.rmtree, str(_tmp_root), True)
        return _tmp_root


def new_temp_file(suffix: str) -> str:
    _temp_root()  # make sure the directory exists
    name = f"asset_{next(_tmp_counter):05d}{suffix}"
    return str(_temp_root() / name)


# --------------------------------------------------------------------------- #
# Data model
# --------------------------------------------------------------------------- #
@dataclass
class Asset:
    media: str                 # "video" | "audio"
    path: str                  # real file path on disk that ffmpeg can read
    label: str = ""            # variant / scene object name or original stem
    default: Optional[bool] = None
    origin: str = ""           # where it came from (pkg entry, original path, ...)


@dataclass
class TaskSpec:
    input_path: str
    kind: str = "unknown"
    title: str = ""
    output_mode: str = "folder"     # "folder" -> <outroot>/<title>/ ; "flat" -> directly in outroot
    videos: list[Asset] = field(default_factory=list)
    audios: list[Asset] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    error: Optional[str] = None
    temp_files: list[str] = field(default_factory=list)
    # ---- real-time scene rendering (particles / shaders / scripts), requires Wallpaper Engine ----
    render_folder: Optional[str] = None   # wallpaper folder containing project.json
    render_kind: str = ""                 # "scene"
    needs_render: bool = False            # scene relies on runtime rendering instead of embedded video textures


def cleanup_temp_files(task: Optional[TaskSpec]) -> None:
    if not task:
        return
    for p in task.temp_files:
        try:
            os.unlink(p)
        except OSError:
            pass
    task.temp_files.clear()


def _cleanup_list(files: list[str]) -> None:
    for p in files:
        try:
            os.unlink(p)
        except OSError:
            pass
    files.clear()


# --------------------------------------------------------------------------- #
# PKG reader (PKGV0009 .. PKGV0023 verified against real packages)
# --------------------------------------------------------------------------- #
@dataclass
class PkgEntry:
    path: str
    offset: int
    size: int


def _norm_rel(p: str) -> str:
    p = str(p).replace("\\", "/")
    p = re.sub(r"/+", "/", p)
    while p.startswith("./"):
        p = p[2:]
    return p.lstrip("/")


def _key(p: str) -> str:
    return _norm_rel(p).lower()


class PkgFile:
    """Wallpaper Engine scene.pkg reader."""

    def __init__(self, path: str | os.PathLike):
        self.path = Path(path)
        self.entries: list[PkgEntry] = []
        self._map: dict[str, PkgEntry] = {}
        self.file_size = self.path.stat().st_size
        with open(self.path, "rb") as f:
            def read_exact(n: int) -> bytes:
                b = f.read(n)
                if len(b) != n:
                    raise ValueError("scene.pkg 头部不完整")
                return b

            def read_u32() -> int:
                return struct.unpack("<I", read_exact(4))[0]

            def read_str() -> str:
                n = read_u32()
                if n > 4_000_000:
                    raise ValueError("scene.pkg 字符串长度异常，文件可能不是 Wallpaper Engine 包")
                return read_exact(n).decode("utf-8", "replace")

            magic = read_str()
            if not magic.startswith("PKGV"):
                raise ValueError(f"不支持的包格式: {magic!r}")
            self.magic = magic
            try:
                ver = int(magic[4:])
            except ValueError:
                ver = 0
            self.version = ver
            count = read_u32()
            if count > 500_000:
                raise ValueError("scene.pkg 条目数量异常，文件可能已损坏")
            for _ in range(count):
                p = read_str()
                off, size = struct.unpack("<II", read_exact(8))
                e = PkgEntry(p, off, size)
                self.entries.append(e)
                self._map[_key(p)] = e
            self.data_start = f.tell()

        # sanity: allow a little slack but reject clearly truncated files
        for e in self.entries:
            if self.data_start + e.offset + e.size > self.file_size:
                raise ValueError(f"scene.pkg 条目越界: {e.path}")

    def find(self, rel: str) -> Optional[PkgEntry]:
        return self._map.get(_key(rel))

    def read(self, entry_or_rel: PkgEntry | str, limit: Optional[int] = None) -> Optional[bytes]:
        e = entry_or_rel if isinstance(entry_or_rel, PkgEntry) else self.find(entry_or_rel)
        if e is None:
            return None
        n = e.size if limit is None else min(e.size, limit)
        with open(self.path, "rb") as f:
            f.seek(self.data_start + e.offset)
            return f.read(n)


# --------------------------------------------------------------------------- #
# MP4 extraction from TEX containers
# --------------------------------------------------------------------------- #
def _be32(b: bytes, o: int) -> int:
    return struct.unpack_from(">I", b, o)[0]


def _be64(b: bytes, o: int) -> int:
    return struct.unpack_from(">Q", b, o)[0]


def _mp4_chain_end(blob: bytes, start: int) -> Optional[int]:
    """Walk top-level ISO-BMFF boxes from start; return end offset of the valid chain or None."""
    n = len(blob)
    pos = start
    boxes = 0
    good = start
    seen_moov = False
    while pos + 8 <= n:
        size = _be32(blob, pos)
        typ = blob[pos + 4:pos + 8]
        hdr = 8
        if size == 1:
            if pos + 16 > n:
                break
            size = _be64(blob, pos + 8)
            hdr = 16
        elif size == 0:
            size = n - pos
        if size < hdr or pos + size > n:
            break
        if not all(32 <= c < 127 for c in typ):
            break
        if boxes == 0 and typ != b"ftyp":
            return None
        if typ == b"moov":
            seen_moov = True
        pos += size
        boxes += 1
        good = pos
    if boxes >= 1 and seen_moov:
        return good
    return None


def _find_mp4_in(blob: bytes, search_limit: int = 512 * 1024) -> Optional[bytes]:
    """Find the first embedded MP4 (ftyp + box chain with moov) inside a byte blob."""
    limit = min(len(blob), search_limit)
    idx = 0
    while True:
        j = blob.find(b"ftyp", idx, limit)
        if j < 0:
            return None
        if j >= 4:
            start = j - 4
            size = _be32(blob, start)
            if 12 <= size <= 1_000_000:
                end = _mp4_chain_end(blob, start)
                if end and end > start:
                    return bytes(blob[start:end])
        idx = j + 4


def _prefix_looks_like_mp4(prefix: bytes) -> bool:
    """Cheap check on the beginning of a .tex payload for an embedded MP4."""
    lim = min(len(prefix), 4096)
    idx = 4
    while True:
        j = prefix.find(b"ftyp", idx, lim)
        if j < 0:
            return False
        if j >= 4:
            size = _be32(prefix, j - 4)
            if 12 <= size <= 4096:
                brands = prefix[j + 4:j + 8]
                if all(32 <= c < 127 for c in brands):
                    return True
        idx = j + 4


def extract_mp4_from_tex_bytes(blob: bytes) -> Optional[bytes]:
    if not blob:
        return None
    return _find_mp4_in(blob)


# --------------------------------------------------------------------------- #
# JSON / scene helpers
# --------------------------------------------------------------------------- #
def _json_from_bytes(b: Optional[bytes]) -> Any:
    if not b:
        return None
    try:
        return json.loads(b.decode("utf-8-sig", errors="replace"))
    except Exception:
        return None


def _read_json_file(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig", errors="replace"))
    except Exception:
        return None


def _props_from_project(project: Optional[dict]) -> Optional[dict]:
    if not isinstance(project, dict):
        return None
    general = project.get("general")
    if isinstance(general, dict):
        props = general.get("properties")
        if isinstance(props, dict):
            return props
    return None


def _object_default_visible(obj: dict, props: Optional[dict]) -> Optional[bool]:
    vis = obj.get("visible", True)
    if isinstance(vis, bool):
        return vis
    if not isinstance(vis, dict):
        return None
    if "user" in vis:
        user = vis.get("user")
        want = vis.get("value", True)
        if isinstance(user, dict) and isinstance(props, dict):
            pname = user.get("name")
            prop = props.get(pname) if pname is not None else None
            if isinstance(prop, dict) and "value" in prop:
                pv = prop.get("value")
                if user.get("condition") is not None:
                    return str(pv).strip().lower() == str(user.get("condition")).strip().lower()
                return bool(pv) == bool(want)
            return None
        if isinstance(user, str) and isinstance(props, dict):
            prop = props.get(user)
            if isinstance(prop, dict) and "value" in prop:
                pv = bool(prop.get("value"))
                return pv if want is None else (pv == bool(want))
            return None
        return None
    if "value" in vis and isinstance(vis.get("value"), bool):
        return bool(vis["value"])
    return None


def _resolve_tex_candidates(texture: str) -> list[str]:
    p = _norm_rel(str(texture)).strip()
    if not p:
        return []
    low = p.lower()
    base = p if low.endswith(".tex") else p + ".tex"
    cands: list[str] = []
    if base.lower().startswith("materials/"):
        cands.append(base)
    else:
        cands.append("materials/" + base)
        if "/" in base:
            cands.append(base)
    return [_key(c) for c in cands]


def _build_label_map(scene: Any, load_json: Callable[[str], Any], props: Optional[dict]) -> dict[str, tuple[str, Optional[bool]]]:
    """Map normalized texture paths -> (scene object name, default_visible)."""
    labels: dict[str, tuple[str, Optional[bool]]] = {}
    if not isinstance(scene, dict):
        return labels
    for obj in scene.get("objects") or []:
        if not isinstance(obj, dict):
            continue
        image = obj.get("image")
        if not isinstance(image, str) or not image.strip():
            continue
        name = str(obj.get("name") or "").strip()
        default = _object_default_visible(obj, props)
        model = load_json(image)
        if not isinstance(model, dict):
            continue
        mats: list[str] = []
        for mk in ("material", "materials"):
            v = model.get(mk)
            if isinstance(v, str) and v:
                mats.append(v)
            elif isinstance(v, list):
                for it in v:
                    if isinstance(it, str) and it:
                        mats.append(it)
                    elif isinstance(it, dict):
                        mm = it.get("material") or it.get("path") or it.get("name")
                        if isinstance(mm, str):
                            mats.append(mm)
        for mp in mats:
            mat = load_json(mp)
            if not isinstance(mat, dict):
                continue
            for pas in mat.get("passes") or []:
                if not isinstance(pas, dict):
                    continue
                textures = pas.get("textures") or []
                if isinstance(textures, dict):
                    textures = list(textures.values())
                if not isinstance(textures, list):
                    continue
                for tex in textures:
                    if isinstance(tex, dict):
                        tex = tex.get("path") or tex.get("texture") or tex.get("name") or ""
                    if not isinstance(tex, str) or not tex.strip():
                        continue
                    for cand in _resolve_tex_candidates(tex):
                        prev = labels.get(cand)
                        if prev is None or (not prev[0] and name):
                            labels[cand] = (name, default)
    return labels


def _collect_sound_refs(scene: Any) -> list[str]:
    refs: list[str] = []
    seen: set[str] = set()
    if not isinstance(scene, dict):
        return refs
    for obj in scene.get("objects") or []:
        if not isinstance(obj, dict):
            continue
        snd = obj.get("sound")
        if isinstance(snd, str):
            snd = [snd]
        if isinstance(snd, list):
            for it in snd:
                if isinstance(it, str) and it.strip():
                    k = _key(it)
                    if k not in seen:
                        seen.add(k)
                        refs.append(_norm_rel(it))
    return refs


def _count_particle_objects(scene: Any) -> int:
    if not isinstance(scene, dict):
        return 0
    n = 0
    for obj in scene.get("objects") or []:
        if isinstance(obj, dict) and isinstance(obj.get("particle"), str) and obj.get("particle").strip():
            n += 1
    return n


def _annotate_scene_render(task: TaskSpec, scene: Any, videos: list[Asset], folder: Optional[Path]) -> None:
    """Decide whether the scene needs Wallpaper Engine's real-time renderer for video export."""
    particles = _count_particle_objects(scene)
    task.render_kind = "scene"
    if folder is not None and (folder / "project.json").is_file():
        task.render_folder = str(folder)
    task.needs_render = (not videos) or particles > 0
    if particles > 0:
        task.notes.append(f"检测到 {particles} 个粒子图层：可使用 Wallpaper Engine 实时渲染录制为 MP4")
    elif not videos:
        task.notes.append("未发现内嵌视频纹理：可使用 Wallpaper Engine 实时渲染录制为 MP4")


# --------------------------------------------------------------------------- #
# Package / scene analysis
# --------------------------------------------------------------------------- #
def _title_from_project(project: Optional[dict], fallback: str) -> str:
    if isinstance(project, dict) and project.get("title"):
        return str(project["title"])
    return fallback or "壁纸"


def _load_sibling_project(folder: Path) -> Optional[dict]:
    pj = folder / "project.json"
    if pj.is_file():
        j = _read_json_file(pj)
        if isinstance(j, dict):
            return j
    return None


def _pkg_title(pkg_path: Path, project: Optional[dict]) -> str:
    if isinstance(project, dict) and project.get("title"):
        return str(project["title"])
    if pkg_path.stem.lower() == "scene" and pkg_path.parent.name:
        return pkg_path.parent.name
    return pkg_path.stem


def analyze_pkg(pkg_path: Path, title: str, project: Optional[dict] = None) -> TaskSpec:
    tmp_files: list[str] = []
    task = TaskSpec(input_path=str(pkg_path), kind="scene_pkg", title=title, output_mode="folder")
    notes: list[str] = []
    try:
        pkg = PkgFile(pkg_path)
    except Exception as e:  # noqa: BLE001
        task.error = f"scene.pkg 解析失败：{e}"
        return task

    def load_bytes(rel: str) -> Optional[bytes]:
        return pkg.read(rel)

    def load_json(rel: str) -> Any:
        return _json_from_bytes(pkg.read(rel))

    try:
        scene_rel = "scene.json"
        if isinstance(project, dict):
            f = project.get("file")
            if isinstance(f, str) and f.lower().endswith(".json"):
                scene_rel = _norm_rel(f)
        scene_entry = pkg.find(scene_rel) or pkg.find("scene.json")
        scene = _json_from_bytes(pkg.read(scene_entry)) if scene_entry else None
        if scene is None:
            notes.append("包内未找到可解析的 scene.json")
        props = _props_from_project(project)
        labels = _build_label_map(scene, load_json, props)

        # ---- 1) video textures embedded inside .tex entries -----------------
        videos: list[Asset] = []
        for e in pkg.entries:
            low = e.path.lower()
            if low.endswith(".tex"):
                prefix = pkg.read(e, limit=8192) or b""
                if not _prefix_looks_like_mp4(prefix):
                    continue
                blob = pkg.read(e)
                mp4 = extract_mp4_from_tex_bytes(blob or b"")
                if not mp4:
                    continue
                tmp = new_temp_file(".mp4")
                Path(tmp).write_bytes(mp4)
                tmp_files.append(tmp)
                info = labels.get(_key(e.path))
                if info and info[0]:
                    label = info[0]
                    default = info[1]
                else:
                    label = Path(e.path).stem
                    default = None
                videos.append(Asset("video", tmp, label=label, default=default, origin=e.path))
            elif low.endswith(tuple(sorted(VIDEO_EXTS))):
                # direct video file inside the package (rare)
                blob = pkg.read(e)
                if not blob:
                    continue
                suffix = Path(e.path).suffix.lower() or ".mp4"
                tmp = new_temp_file(suffix)
                Path(tmp).write_bytes(blob)
                tmp_files.append(tmp)
                videos.append(Asset("video", tmp, label=Path(e.path).stem, origin=e.path))

        # default-visible variant first, keep original order otherwise
        videos.sort(key=lambda a: 0 if a.default else 1)

        # ---- 2) audio: sounds referenced by scene objects -------------------
        audios: list[Asset] = []
        used_audio: set[str] = set()
        refs = _collect_sound_refs(scene)
        for ref in refs:
            e = pkg.find(ref)
            if e is None:
                base = Path(ref).name.lower()
                cands = [x for x in pkg.entries if Path(x.path).name.lower() == base]
                if len(cands) == 1:
                    e = cands[0]
            if e is None:
                notes.append(f"声音引用未在包内找到：{ref}")
                continue
            if _key(e.path) in used_audio:
                continue
            used_audio.add(_key(e.path))
            suffix = Path(e.path).suffix or ".bin"
            blob = pkg.read(e)
            if not blob:
                continue
            tmp = new_temp_file(suffix)
            Path(tmp).write_bytes(blob)
            tmp_files.append(tmp)
            audios.append(Asset("audio", tmp, label=Path(e.path).stem, origin=e.path))

        # fallback: no referenced audio files -> use every audio entry in the package
        if not audios:
            for e in pkg.entries:
                low = e.path.lower()
                if not low.endswith(tuple(sorted(AUDIO_EXTS))):
                    continue
                if _key(e.path) in used_audio:
                    continue
                used_audio.add(_key(e.path))
                blob = pkg.read(e)
                if not blob:
                    continue
                suffix = Path(e.path).suffix or ".bin"
                tmp = new_temp_file(suffix)
                Path(tmp).write_bytes(blob)
                tmp_files.append(tmp)
                audios.append(Asset("audio", tmp, label=Path(e.path).stem, origin=e.path))

        task = TaskSpec(
            input_path=str(pkg_path),
            kind="scene_pkg",
            title=title,
            output_mode="folder",
            videos=videos,
            audios=audios,
            notes=notes,
            temp_files=tmp_files,
        )
        _annotate_scene_render(task, scene, videos, pkg_path.parent)
        task.notes.append(
            f"解析完成：{len(videos)} 个视频纹理，{len(audios)} 个音频（包格式 {pkg.magic}，{len(pkg.entries)} 个条目）"
        )
        return task
    except Exception as e:  # noqa: BLE001
        _cleanup_list(tmp_files)
        task.error = f"解析场景包时出错：{e}"
        return task


def _find_ci(base: Path, rel: str) -> Optional[Path]:
    """Resolve a relative path case-insensitively under base."""
    rel = _norm_rel(rel)
    cand = base / rel
    if cand.exists():
        return cand
    cur = base
    for part in rel.split("/"):
        if not part:
            continue
        nxt = cur / part
        if nxt.exists():
            cur = nxt
            continue
        if not cur.is_dir():
            return None
        hit = None
        low = part.lower()
        for child in cur.iterdir():
            if child.name.lower() == low:
                hit = child
                break
        if hit is None:
            return None
        cur = hit
    return cur


def _skip_scan_dir(name: str) -> bool:
    n = name.lower()
    return n.startswith(".") or n in {"转换输出", "wallpaper转换输出", "__pycache__", "node_modules", "build"}


def analyze_loose_scene(project_dir: Path, scene_file: Path, title: str, project: Optional[dict]) -> TaskSpec:
    tmp_files: list[str] = []
    notes: list[str] = []
    task = TaskSpec(input_path=str(project_dir), kind="scene_loose", title=title, output_mode="folder")
    def load_json(rel: str) -> Any:
        p = _find_ci(project_dir, rel)
        return _read_json_file(p) if p and p.is_file() else None
    try:
        scene = _read_json_file(scene_file)
        if scene is None:
            notes.append(f"无法解析场景文件：{scene_file.name}")
        props = _props_from_project(project)
        labels = _build_label_map(scene, load_json, props)

        # scan .tex files for MP4 payloads
        videos: list[Asset] = []
        tex_paths: list[Path] = []
        for root, dirs, files in os.walk(project_dir):
            dirs[:] = [d for d in dirs if not _skip_scan_dir(d)]
            for fn in files:
                p = Path(root) / fn
                low = fn.lower()
                if low.endswith(".tex"):
                    tex_paths.append(p)
                elif low.endswith(tuple(sorted(VIDEO_EXTS))) and low != "preview.gif":
                    # direct loose video asset (skip files in preview/other asset folders? keep it simple)
                    try:
                        v = Asset("video", str(p), label=p.stem, origin=str(p.relative_to(project_dir)))
                    except ValueError:
                        v = Asset("video", str(p), label=p.stem, origin=p.name)
                    videos.append(v)
        for tp in sorted(tex_paths):
            try:
                with open(tp, "rb") as f:
                    prefix = f.read(8192)
                if not _prefix_looks_like_mp4(prefix):
                    continue
                mp4 = extract_mp4_from_tex_bytes(tp.read_bytes())
                if not mp4:
                    continue
                tmp = new_temp_file(".mp4")
                Path(tmp).write_bytes(mp4)
                tmp_files.append(tmp)
                rel = _norm_rel(str(tp.relative_to(project_dir)))
                info = labels.get(_key(rel))
                if info and info[0]:
                    label, default = info
                else:
                    label, default = tp.stem, None
                videos.append(Asset("video", tmp, label=label, default=default, origin=rel))
            except Exception:
                continue
        videos.sort(key=lambda a: 0 if a.default else 1)

        # audio
        audios: list[Asset] = []
        used: set[str] = set()
        for ref in _collect_sound_refs(scene):
            p = _find_ci(project_dir, ref)
            if p is None or not p.is_file():
                notes.append(f"声音引用未找到：{ref}")
                continue
            rp = str(p.resolve()).lower()
            if rp in used:
                continue
            used.add(rp)
            audios.append(Asset("audio", str(p), label=p.stem, origin=_norm_rel(ref)))
        if not audios:
            for root, dirs, files in os.walk(project_dir):
                dirs[:] = [d for d in dirs if not _skip_scan_dir(d)]
                for fn in files:
                    p = Path(root) / fn
                    if fn.lower().endswith(tuple(sorted(AUDIO_EXTS))):
                        rp = str(p.resolve()).lower()
                        if rp in used:
                            continue
                        used.add(rp)
                        audios.append(Asset("audio", str(p), label=p.stem, origin=fn))
        task.videos = videos
        task.audios = audios
        task.notes = notes + [f"解析完成：{len(videos)} 个视频纹理，{len(audios)} 个音频（散装工程）"]
        _annotate_scene_render(task, scene, videos, project_dir)
        task.temp_files = tmp_files
        return task
    except Exception as e:  # noqa: BLE001
        _cleanup_list(tmp_files)
        task.error = f"解析场景工程时出错：{e}"
        return task


def _analyze_project(project_dir: Path, project_file: Path) -> TaskSpec:
    project = _read_json_file(project_file)
    if not isinstance(project, dict):
        return TaskSpec(input_path=str(project_dir), kind="project", title=project_dir.name,
                        error="project.json 解析失败（不是有效的 JSON 或文件已损坏）")
    title = _title_from_project(project, project_dir.name)
    ptype = str(project.get("type") or "").strip().lower()

    if ptype == "video":
        rel = project.get("file")
        if not isinstance(rel, str) or not rel.strip():
            return TaskSpec(input_path=str(project_dir), kind="video_wallpaper", title=title,
                            error="project.json 的 Video 壁纸缺少 file 字段")
        src = project_dir / Path(rel.replace("\\", "/"))
        if not src.is_file():
            src_ci = _find_ci(project_dir, rel)
            src = src_ci if src_ci is not None else src
        if not src.is_file():
            return TaskSpec(input_path=str(project_dir), kind="video_wallpaper", title=title,
                            error=f"找不到壁纸视频文件：{rel}")
        return TaskSpec(
            input_path=str(project_dir), kind="video_wallpaper", title=title, output_mode="folder",
            videos=[Asset("video", str(src), label="", origin=rel)],
            notes=[f"Video 壁纸主文件：{src.name}"],
        )

    if ptype == "scene":
        pkg = project_dir / "scene.pkg"
        if pkg.is_file():
            return analyze_pkg(pkg, title, project)
        rel = project.get("file") or "scene.json"
        scene_file = _find_ci(project_dir, str(rel))
        if scene_file is None or not scene_file.is_file():
            scene_file = project_dir / "scene.json"
        if scene_file.is_file():
            return analyze_loose_scene(project_dir, scene_file, title, project)
        return TaskSpec(input_path=str(project_dir), kind="scene", title=title,
                        error="找不到 scene.pkg 或 scene.json，无法解析该 Scene 壁纸")

    # Web / Application / Preset / unknown: scan the project folder for media assets
    videos: list[Asset] = []
    audios: list[Asset] = []
    for root, dirs, files in os.walk(project_dir):
        dirs[:] = sorted([d for d in dirs if not _skip_scan_dir(d)])
        for fn in sorted(files):
            low = fn.lower()
            if low == "preview.gif":
                continue
            p = Path(root) / fn
            try:
                rel = _norm_rel(str(p.relative_to(project_dir)))
            except ValueError:
                rel = fn
            label = Path(fn).stem
            if low.endswith(tuple(sorted(DIRECT_VIDEO_EXTS))):
                videos.append(Asset("video", str(p), label=label, origin=rel))
            elif low.endswith(tuple(sorted(AUDIO_EXTS))):
                audios.append(Asset("audio", str(p), label=label, origin=rel))
    notes = []
    kind = "web_wallpaper" if ptype == "web" else "folder_wallpaper"
    if not videos and not audios:
        notes.append("未在壁纸文件夹中找到可转换的视频或音频媒体（该壁纸可能为网页交互 / 静态效果类型）。")
    else:
        notes.append(f"扫描到 {len(videos)} 个视频、{len(audios)} 个音频媒体")
    return TaskSpec(input_path=str(project_dir), kind=kind, title=title, output_mode="folder",
                    videos=videos, audios=audios, notes=notes)


def _analyze_tex_file(tex: Path) -> TaskSpec:
    task = TaskSpec(input_path=str(tex), kind="tex_video", title=tex.stem, output_mode="flat")
    try:
        blob = tex.read_bytes()
        mp4 = extract_mp4_from_tex_bytes(blob)
        if not mp4:
            task.error = "该 .tex 纹理没有内嵌 MP4 视频（可能是普通贴图或精灵表）"
            return task
        tmp = new_temp_file(".mp4")
        Path(tmp).write_bytes(mp4)
        task.temp_files.append(tmp)
        task.videos.append(Asset("video", tmp, label="", origin=tex.name))
        task.notes.append(f"从 .tex 提取到内嵌 MP4（{len(mp4) / 1048576:.1f} MB）")
        return task
    except Exception as e:  # noqa: BLE001
        task.error = f"读取 .tex 失败：{e}"
        return task


def analyze_input(path: str | os.PathLike) -> TaskSpec:
    """Analyze one imported wallpaper / package / media path into a TaskSpec."""
    p = Path(path).expanduser()
    try:
        p = p.resolve()
    except OSError:
        pass
    if p.is_dir():
        if (p / "project.json").is_file():
            return _analyze_project(p, p / "project.json")
        pkg = p / "scene.pkg"
        if pkg.is_file():
            project = _load_sibling_project(p)
            return analyze_pkg(pkg, _pkg_title(pkg, project), project)
        return TaskSpec(input_path=str(p), kind="unknown", title=p.name,
                        error="文件夹内没有 project.json 或 scene.pkg，无法识别为 Wallpaper Engine 壁纸")
    if not p.is_file():
        return TaskSpec(input_path=str(p), kind="unknown", title=p.name, error="路径不存在")
    name = p.name.lower()
    ext = p.suffix.lower()
    if name == "project.json":
        return _analyze_project(p.parent, p)
    if ext == ".pkg":
        project = _load_sibling_project(p.parent)
        return analyze_pkg(p, _pkg_title(p, project), project)
    if ext == ".tex":
        return _analyze_tex_file(p)
    if ext in DIRECT_VIDEO_EXTS:
        notes = ["GIF 动图将转码为 H.264 MP4"] if ext == ".gif" else []
        return TaskSpec(input_path=str(p), kind="video_file", title=p.stem, output_mode="flat",
                        videos=[Asset("video", str(p), label="", origin=p.name)], notes=notes)
    if ext in AUDIO_EXTS:
        return TaskSpec(input_path=str(p), kind="audio_file", title=p.stem, output_mode="flat",
                        audios=[Asset("audio", str(p), label=p.stem, origin=p.name)])
    return TaskSpec(input_path=str(p), kind="unknown", title=p.stem,
                    error=f"不支持的文件类型：{ext or '(无扩展名)'}")


# --------------------------------------------------------------------------- #
# Lightweight helpers for the GUI queue
# --------------------------------------------------------------------------- #
def _type_label_for_project_type(ptype: str) -> str:
    ptype = ptype.lower()
    return {
        "scene": "场景壁纸",
        "video": "视频壁纸",
        "web": "网页壁纸",
        "application": "应用壁纸",
        "preset": "预设壁纸",
    }.get(ptype, "壁纸")


def quick_info(path: str | os.PathLike) -> dict[str, str]:
    """Return display info without extracting anything (fast, called on import)."""
    p = Path(path)
    try:
        rp = p.resolve()
    except OSError:
        rp = p
    title = p.stem if p.is_file() else (p.name or str(p))
    badge = "文件"
    try:
        if rp.is_dir():
            pj = rp / "project.json"
            if pj.is_file():
                j = _read_json_file(pj)
                if isinstance(j, dict):
                    title = str(j.get("title") or rp.name)
                    badge = _type_label_for_project_type(str(j.get("type") or ""))
                else:
                    badge = "壁纸目录"
            elif (rp / "scene.pkg").is_file():
                j = _load_sibling_project(rp)
                title = _pkg_title(rp / "scene.pkg", j)
                badge = "场景包"
            else:
                badge = "文件夹"
        else:
            name = rp.name.lower()
            ext = rp.suffix.lower()
            if name == "project.json":
                j = _read_json_file(rp)
                if isinstance(j, dict):
                    title = str(j.get("title") or rp.parent.name)
                    badge = _type_label_for_project_type(str(j.get("type") or ""))
                else:
                    title = rp.parent.name
            elif ext == ".pkg":
                j = _load_sibling_project(rp.parent)
                title = _pkg_title(rp, j)
                badge = "场景包"
            elif ext == ".tex":
                badge = "纹理视频"
            elif ext in DIRECT_VIDEO_EXTS:
                badge = "视频文件" if ext != ".gif" else "动图"
            elif ext in AUDIO_EXTS:
                badge = "音频文件"
            else:
                badge = "未知文件"
    except Exception:
        pass
    return {"title": title, "badge": badge, "path": str(rp)}


def expand_input(value: str) -> list[str]:
    """Expand a dropped path: a workshop root expands to each wallpaper project inside."""
    p = Path(value).expanduser()
    try:
        rp = p.resolve()
    except OSError:
        rp = p
    if rp.is_dir():
        if (rp / "project.json").is_file() or (rp / "scene.pkg").is_file():
            return [str(rp)]
        children: list[str] = []
        try:
            for c in sorted(rp.iterdir()):
                if c.is_dir() and ((c / "project.json").is_file() or (c / "scene.pkg").is_file()):
                    children.append(str(c))
        except OSError:
            pass
        if children:
            return children
        # otherwise: direct media files inside this folder
        media: list[str] = []
        try:
            for c in sorted(rp.iterdir()):
                if c.is_file() and c.suffix.lower() in ALL_MEDIA_EXTS and c.name.lower() != "preview.gif":
                    media.append(str(c))
        except OSError:
            pass
        if media:
            return media
        return [str(rp)]
    return [str(rp)]
