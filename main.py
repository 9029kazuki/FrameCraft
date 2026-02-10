"""音画同步重组工具 (Remuxer) — 基于 PySide6 + FFmpeg 的桌面批量 Remux 工具。"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import (
    QMimeData,
    QSettings,
    QSize,
    Qt,
    QThread,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QColor,
    QDragEnterEvent,
    QDragMoveEvent,
    QDropEvent,
    QFont,
    QIcon,
    QPainter,
    QPaintEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QPlainTextEdit,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

VIDEO_EXTENSIONS = {
    ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm",
    ".ts", ".m2ts", ".mpg", ".mpeg", ".vob", ".rm", ".rmvb",
}


def _runtime_base_dirs() -> List[Path]:
    """返回运行时可能放置 ffmpeg 的基础目录（按优先级）。"""
    base_dirs: List[Path] = []

    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            base_dirs.append(Path(meipass))
        base_dirs.append(Path(sys.executable).resolve().parent)

    base_dirs.append(Path(__file__).resolve().parent)

    deduped: List[Path] = []
    seen: set[str] = set()
    for path in base_dirs:
        key = str(path)
        if key not in seen:
            deduped.append(path)
            seen.add(key)
    return deduped


def _resolve_tool_path(tool_name: str, env_var: str) -> Tuple[str, bool, List[str]]:
    """
    解析外部工具可执行文件路径。
    优先级: 环境变量 > 程序目录/打包目录 > PATH。
    """
    searched: List[str] = []
    exe_name = f"{tool_name}.exe" if sys.platform == "win32" else tool_name

    env_path = os.environ.get(env_var)
    if env_path:
        env_candidate = Path(env_path).expanduser()
        searched.append(str(env_candidate))
        if env_candidate.is_file():
            return str(env_candidate), True, searched

    relative_dirs = [
        Path("ffmpeg") / "bin",
        Path("ffmpeg"),
        Path("bin"),
        Path("."),
    ]
    wildcard_patterns = [
        "ffmpeg*-essentials_build/bin",
        "ffmpeg*/bin",
    ]

    for base in _runtime_base_dirs():
        for rel_dir in relative_dirs:
            candidate = (base / rel_dir / exe_name).resolve()
            searched.append(str(candidate))
            if candidate.is_file():
                return str(candidate), True, searched

        for pattern in wildcard_patterns:
            for matched in sorted(base.glob(pattern)):
                candidate = (matched / exe_name).resolve()
                searched.append(str(candidate))
                if candidate.is_file():
                    return str(candidate), True, searched

    from_path = shutil.which(tool_name)
    if from_path:
        searched.append(from_path)
        return from_path, True, searched

    searched.append(f"PATH:{tool_name}")
    return tool_name, False, searched


def _short_search_hint(paths: List[str], max_items: int = 3) -> str:
    """压缩显示工具搜索路径，避免日志过长。"""
    if not paths:
        return ""
    shown = paths[:max_items]
    extra = len(paths) - len(shown)
    suffix = f" ... (+{extra})" if extra > 0 else ""
    return "；".join(shown) + suffix


FFMPEG_CMD = "ffmpeg"
FFPROBE_CMD = "ffprobe"
FFMPEG_FOUND = False
FFPROBE_FOUND = False
FFMPEG_SEARCHED: List[str] = []
FFPROBE_SEARCHED: List[str] = []


def refresh_ffmpeg_tools() -> None:
    """刷新 ffmpeg/ffprobe 可执行文件路径解析结果。"""
    global FFMPEG_CMD, FFPROBE_CMD
    global FFMPEG_FOUND, FFPROBE_FOUND
    global FFMPEG_SEARCHED, FFPROBE_SEARCHED

    FFMPEG_CMD, FFMPEG_FOUND, FFMPEG_SEARCHED = _resolve_tool_path(
        "ffmpeg", "REMUXER_FFMPEG"
    )
    FFPROBE_CMD, FFPROBE_FOUND, FFPROBE_SEARCHED = _resolve_tool_path(
        "ffprobe", "REMUXER_FFPROBE"
    )


refresh_ffmpeg_tools()

DARK_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #1e1e2e;
    color: #cdd6f4;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}

QListWidget {
    background-color: #181825;
    border: 2px dashed #45475a;
    border-radius: 8px;
    padding: 6px;
    outline: none;
}
QListWidget::item {
    padding: 4px 8px;
    border-radius: 4px;
}
QListWidget::item:selected {
    background-color: #45475a;
    color: #cdd6f4;
}
QListWidget::item:hover {
    background-color: #313244;
}

QPushButton {
    background-color: #45475a;
    color: #cdd6f4;
    border: none;
    border-radius: 6px;
    padding: 8px 20px;
    font-weight: bold;
    min-width: 80px;
}
QPushButton:hover {
    background-color: #585b70;
}
QPushButton:pressed {
    background-color: #6c7086;
}
QPushButton:disabled {
    background-color: #313244;
    color: #6c7086;
}
QPushButton#startButton {
    background-color: #a6e3a1;
    color: #1e1e2e;
}
QPushButton#startButton:hover {
    background-color: #94e2d5;
}
QPushButton#startButton:disabled {
    background-color: #313244;
    color: #6c7086;
}
QPushButton#stopButton {
    background-color: #f38ba8;
    color: #1e1e2e;
}
QPushButton#stopButton:hover {
    background-color: #eba0ac;
}

QPlainTextEdit {
    background-color: #11111b;
    color: #a6adc8;
    border: 1px solid #313244;
    border-radius: 6px;
    padding: 6px;
    font-family: "Cascadia Code", "Consolas", monospace;
    font-size: 12px;
}

QLineEdit {
    background-color: #11111b;
    color: #cdd6f4;
    border: 1px solid #313244;
    border-radius: 6px;
    padding: 6px 8px;
}
QLineEdit:read-only {
    color: #a6adc8;
}

QProgressBar {
    background-color: #313244;
    border: none;
    border-radius: 4px;
    height: 22px;
    text-align: center;
    color: #1e1e2e;
    font-weight: bold;
}
QProgressBar::chunk {
    background-color: #a6e3a1;
    border-radius: 4px;
}

QLabel {
    color: #bac2de;
}
QLabel#titleLabel {
    font-size: 18px;
    font-weight: bold;
    color: #cba6f7;
}
QLabel#matchLabel {
    font-size: 13px;
    color: #f9e2af;
    font-weight: bold;
}
QLabel#statusLabel {
    color: #6c7086;
    font-size: 12px;
}
QLabel#hintLabel {
    color: #585b70;
    font-size: 22px;
    font-weight: bold;
}

QSplitter::handle {
    background-color: #313244;
    width: 2px;
}

QMenu {
    background-color: #1e1e2e;
    border: 1px solid #45475a;
    border-radius: 6px;
    padding: 4px;
}
QMenu::item {
    padding: 6px 24px;
    border-radius: 4px;
}
QMenu::item:selected {
    background-color: #45475a;
}
"""

# ---------------------------------------------------------------------------
# 解析器
# ---------------------------------------------------------------------------


def _normalize_episode(ep_raw: str) -> str:
    """标准化集数文本，统一去前导 0 后至少保留两位。"""
    normalized = ep_raw.strip().lstrip("0")
    if not normalized:
        normalized = "0"
    return normalized.zfill(2)


def extract_episode(filename: str) -> Optional[str]:
    """从文件名中提取集数编号，返回标准化字符串（如 '01'），失败返回 None。"""
    name = Path(filename).stem
    patterns = [
        r"\[\s*(\d{1,4})\s*\]",                              # [01]
        r"[（(]\s*(\d{1,4})\s*[)）]",                        # (1) / （1）
        r"\{\s*(\d{1,4})\s*\}",                              # {01}
        r"\b[Ss]\d{1,2}[Ee](\d{1,4})\b",                     # S01E01
        r"\b\d{1,2}[Xx](\d{1,4})\b",                         # 1x01
        r"\b(?:EPISODE|Episode|episode|EP|Ep|ep|E)\s*[-_. ]?(\d{1,4})\b",  # EP01/E01/Episode 1
        r"第\s*(\d{1,4})\s*(?:集|话|話|回)\b",               # 第01集/第01话
        r"(?:集|话|話|回)\s*(\d{1,4})\b",                    # 集01/话01
        r"(?:^|[._\s\-])0*(\d{1,3})(?:[._\s\-vV]|$)",        # _01_ .01. -01-
    ]
    for pattern in patterns:
        matches = re.findall(pattern, name)
        if matches:
            return _normalize_episode(matches[-1])
    return None


def is_video_file(path: Path) -> bool:
    """判断是否为常见视频文件。"""
    return path.suffix.lower() in VIDEO_EXTENSIONS


def scan_paths(raw_paths: List[Path]) -> List[Path]:
    """接受文件或文件夹路径列表，返回所有视频文件（文件夹递归扫描）。"""
    result: List[Path] = []
    for p in raw_paths:
        if p.is_file() and is_video_file(p):
            result.append(p)
        elif p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_file() and is_video_file(child):
                    result.append(child)
    return result


def match_files(
    left_paths: List[Path], right_paths: List[Path]
) -> Dict[str, Tuple[Path, Path]]:
    """根据集数匹配左右两侧文件，返回 {episode: (audio_path, video_path)}。"""
    left_map: Dict[str, Path] = {}
    right_map: Dict[str, Path] = {}

    for path in left_paths:
        ep = extract_episode(path.name)
        if ep and ep not in left_map:
            left_map[ep] = path

    for path in right_paths:
        ep = extract_episode(path.name)
        if ep and ep not in right_map:
            right_map[ep] = path

    matched: Dict[str, Tuple[Path, Path]] = {}
    for ep in sorted(set(left_map.keys()) & set(right_map.keys())):
        matched[ep] = (left_map[ep], right_map[ep])

    return matched


def get_matched_episodes(
    left_paths: List[Path], right_paths: List[Path]
) -> Tuple[set, set, set]:
    """返回 (左侧已匹配集数, 右侧已匹配集数, 所有已匹配集数)。"""
    left_eps = {extract_episode(p.name) for p in left_paths} - {None}
    right_eps = {extract_episode(p.name) for p in right_paths} - {None}
    common = left_eps & right_eps
    return (
        {ep for ep in left_eps if ep in common},
        {ep for ep in right_eps if ep in common},
        common,
    )


# ---------------------------------------------------------------------------
# FFprobe 探测与帧率分析
# ---------------------------------------------------------------------------

_CREATE_NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


def _run_probe(cmd: list) -> dict:
    """执行 ffprobe 命令并返回解析后的 JSON。"""
    if not FFPROBE_FOUND:
        return {}
    try:
        result = subprocess.run(
            [FFPROBE_CMD, *cmd],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            creationflags=_CREATE_NO_WINDOW,
        )
        if result.returncode != 0:
            return {}
        return json.loads(result.stdout)
    except Exception:
        return {}


def probe_duration(filepath: Path) -> Optional[float]:
    """用 ffprobe 获取媒体文件容器时长（秒），失败返回 None。"""
    data = _run_probe([
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "json",
        str(filepath),
    ])
    try:
        return float(data["format"]["duration"])
    except (KeyError, ValueError, TypeError):
        return None


def probe_stream_details(filepath: Path) -> dict:
    """
    综合探测文件的视频流和音频流信息。
    返回:
        video_r_frame_rate: str   e.g. "24000/1001" or "96/1"
        video_avg_frame_rate: str e.g. "95904/1001"
        video_nb_frames: Optional[int]
        video_duration: Optional[float]  (流级别时长)
        audio_duration: Optional[float]  (流级别时长)
        format_duration: Optional[float] (容器级别时长)
    """
    info: dict = {}

    # --- 视频流 ---
    data_v = _run_probe([
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=r_frame_rate,avg_frame_rate,nb_frames,duration",
        "-of", "json",
        str(filepath),
    ])
    vs = (data_v.get("streams") or [{}])[0]
    info["video_r_frame_rate"] = vs.get("r_frame_rate", "")
    info["video_avg_frame_rate"] = vs.get("avg_frame_rate", "")
    nb = vs.get("nb_frames")
    info["video_nb_frames"] = int(nb) if nb and nb != "N/A" else None
    vd = vs.get("duration")
    info["video_duration"] = float(vd) if vd and vd != "N/A" else None

    # --- 音频流 ---
    data_a = _run_probe([
        "-v", "error",
        "-select_streams", "a:0",
        "-show_entries", "stream=duration",
        "-of", "json",
        str(filepath),
    ])
    aus = (data_a.get("streams") or [{}])[0]
    ad = aus.get("duration")
    info["audio_duration"] = float(ad) if ad and ad != "N/A" else None

    # --- 容器 ---
    info["format_duration"] = probe_duration(filepath)

    return info


def parse_frame_rate(rate_str: str) -> Optional[Fraction]:
    """解析 ffprobe 的帧率字符串 (如 '24000/1001' 或 '96/1') 为 Fraction。"""
    if not rate_str:
        return None
    try:
        if "/" in rate_str:
            num_s, den_s = rate_str.split("/")
            num, den = int(num_s), int(den_s)
            if den == 0 or num == 0:
                return None
            return Fraction(num, den)
        val = float(rate_str)
        if val <= 0:
            return None
        return Fraction(rate_str).limit_denominator(100000)
    except (ValueError, ZeroDivisionError):
        return None


def calc_fps_from_count(
    nb_frames: Optional[int], duration: Optional[float]
) -> Optional[Fraction]:
    """由帧数与时长估算平均帧率。"""
    if nb_frames and duration and duration > 0:
        fps = nb_frames / duration
        return Fraction(fps).limit_denominator(100000)
    return None


def fps_diff_pct(a: Optional[Fraction], b: Optional[Fraction]) -> Optional[float]:
    """计算两个帧率的百分比差异。"""
    if not a or not b or float(b) == 0:
        return None
    return abs(float(a) - float(b)) / float(b) * 100


def select_effective_fps(
    rfr: Optional[Fraction],
    afr: Optional[Fraction],
    count_fps: Optional[Fraction],
    diff_threshold_pct: float = 0.05,
) -> Tuple[Optional[Fraction], str]:
    """
    选择用于时间校正的“实际帧率”：
    - 若 nb_frames/时长 与 r_frame_rate 差异明显，优先使用它
    - 否则若 avg_frame_rate 与 r_frame_rate 差异明显，改用 avg_frame_rate
    - 其余情况使用 r_frame_rate（或可用的后备值）
    """
    if count_fps:
        diff = fps_diff_pct(count_fps, rfr)
        if (rfr is None) or (diff is not None and diff > diff_threshold_pct):
            return count_fps, "nb_frames/duration"

    if afr:
        diff = fps_diff_pct(afr, rfr)
        if (rfr is None) or (diff is not None and diff > diff_threshold_pct):
            return afr, "avg_frame_rate"

    if rfr:
        return rfr, "r_frame_rate"
    if afr:
        return afr, "avg_frame_rate"
    return count_fps, "nb_frames/duration"


def format_duration(seconds: float) -> str:
    """将秒数格式化为 HH:MM:SS.xx 形式。"""
    h = int(seconds) // 3600
    m = (int(seconds) % 3600) // 60
    s = seconds - h * 3600 - m * 60
    return f"{h:02d}:{m:02d}:{s:05.2f}"


def calculate_sync_correction(
    orig_info: dict, interp_info: dict
) -> Tuple[Optional[float], List[str]]:
    """
    三级自动对齐算法，返回 (itsscale, 日志行列表)。

    Level 1 — 帧率分析法（最精准）:
        检测补帧倍率，比较实际帧率与"原版帧率 × 倍率"是否一致。
        能捕捉 23.976→96 (而非正确的 95.904) 这类微小但致命的差异。

    Level 2 — 流时长对比法:
        比较原版音频流时长 vs 补帧视频流时长（非容器级别）。

    Level 3 — 容器时长对比法（兜底）:
        比较两个文件的容器总时长。
    """
    logs: List[str] = []

    # ── 解析帧率 ──
    orig_rfr_str = orig_info.get("video_r_frame_rate", "")
    interp_rfr_str = interp_info.get("video_r_frame_rate", "")
    orig_afr_str = orig_info.get("video_avg_frame_rate", "")
    interp_afr_str = interp_info.get("video_avg_frame_rate", "")

    orig_rfr = parse_frame_rate(orig_rfr_str)
    interp_rfr = parse_frame_rate(interp_rfr_str)
    orig_afr = parse_frame_rate(orig_afr_str)
    interp_afr = parse_frame_rate(interp_afr_str)

    # 作为帧率倍率判断的基准值（优先 r_frame_rate）
    orig_base = orig_rfr or orig_afr
    interp_base = interp_rfr or interp_afr
    orig_rate_str = orig_rfr_str if orig_rfr else orig_afr_str
    interp_rate_str = interp_rfr_str if interp_rfr else interp_afr_str

    orig_fmt = orig_info.get("format_duration")
    interp_fmt = interp_info.get("format_duration")

    if orig_fmt:
        logs.append(f"  原版: {format_duration(orig_fmt)} | 帧率 {orig_rate_str}")
    if interp_fmt:
        logs.append(f"  补帧: {format_duration(interp_fmt)} | 帧率 {interp_rate_str}")

    # ══════════════════════════════════════════════
    # Level 1: 帧率分析法（核心修复）
    # ══════════════════════════════════════════════
    if orig_base and interp_base and float(orig_base) > 0:
        orig_fps_f = float(orig_base)
        ratio = float(interp_base) / orig_fps_f
        multiplier = round(ratio)

        if multiplier >= 2:
            expected_fps = orig_base * multiplier  # 精确分数运算
            expected_fps_f = float(expected_fps)

            logs.append(f"  检测到 {multiplier}x 补帧")
            interp_nb_frames = interp_info.get("video_nb_frames")
            interp_video_dur = interp_info.get("video_duration")
            interp_count_fps = calc_fps_from_count(interp_nb_frames, interp_video_dur)
            interp_eff_fps, eff_source = select_effective_fps(
                interp_rfr, interp_afr, interp_count_fps
            )
            if interp_eff_fps is None:
                interp_eff_fps = interp_base
                eff_source = "r_frame_rate" if interp_rfr else "avg_frame_rate"

            interp_fps_f = float(interp_eff_fps)
            if eff_source == "r_frame_rate":
                logs.append(
                    f"  实际帧率: {interp_fps_f:.6f} fps  "
                    f"(r_frame_rate = {interp_rfr_str})"
                )
            elif eff_source == "avg_frame_rate":
                hint = f"avg_frame_rate = {interp_afr_str}"
                if interp_rfr_str:
                    hint += f", r_frame_rate = {interp_rfr_str}"
                logs.append(f"  实际帧率: {interp_fps_f:.6f} fps  ({hint})")
            else:
                hint_parts: List[str] = []
                if interp_nb_frames and interp_video_dur:
                    hint_parts.append(
                        f"nb_frames/duration = {interp_nb_frames}/{interp_video_dur:.3f}s"
                    )
                if interp_rfr_str:
                    hint_parts.append(f"r_frame_rate = {interp_rfr_str}")
                if interp_afr_str and not interp_rfr_str:
                    hint_parts.append(f"avg_frame_rate = {interp_afr_str}")
                hint = ", ".join(hint_parts) if hint_parts else "nb_frames/duration"
                logs.append(f"  实际帧率: {interp_fps_f:.6f} fps  ({hint})")
            logs.append(
                f"  期望帧率: {expected_fps_f:.6f} fps  "
                f"(原版 {orig_rate_str} × {multiplier})"
            )

            # itsscale = 实际帧率 / 期望帧率
            # > 1.0 → 拉伸时间戳（视频减速）
            # < 1.0 → 压缩时间戳（视频加速）
            itsscale_frac = Fraction(interp_eff_fps) / expected_fps
            itsscale = float(itsscale_frac)

            if abs(itsscale - 1.0) > 1e-6:
                drift_per_24min = abs(itsscale - 1.0) * 1440
                direction = "快" if itsscale > 1.0 else "慢"
                logs.append(
                    f"  [帧率校正] 视频播放偏{direction}，"
                    f"itsscale = {itsscale_frac} = {itsscale:.10f}\n"
                    f"  → 每24分钟可修正 {drift_per_24min:.2f} 秒的漂移"
                )
                return itsscale, logs
            else:
                logs.append("  [帧率精确匹配] 无需帧率校正")

    # ══════════════════════════════════════════════
    # Level 2: 流级别时长对比
    # ══════════════════════════════════════════════
    orig_audio_dur = orig_info.get("audio_duration")
    interp_video_dur = interp_info.get("video_duration")

    if orig_audio_dur and interp_video_dur:
        diff_pct = abs(interp_video_dur - orig_audio_dur) / orig_audio_dur * 100
        logs.append(
            f"  流时长: 原版音频 {orig_audio_dur:.3f}s  "
            f"补帧视频 {interp_video_dur:.3f}s  差异 {diff_pct:.3f}%"
        )
        if diff_pct > 0.05:
            itsscale = orig_audio_dur / interp_video_dur
            logs.append(f"  [流时长校正] itsscale = {itsscale:.10f}")
            return itsscale, logs

    # ══════════════════════════════════════════════
    # Level 3: 容器时长对比（兜底）
    # ══════════════════════════════════════════════
    if orig_fmt and interp_fmt and orig_fmt > 0:
        diff_pct = abs(interp_fmt - orig_fmt) / orig_fmt * 100
        if diff_pct > 0.5:
            itsscale = orig_fmt / interp_fmt
            logs.append(f"  [容器时长校正] 差异 {diff_pct:.1f}%, itsscale = {itsscale:.10f}")
            return itsscale, logs

    logs.append("  [全部一致] 三级检测均未发现偏差")
    return None, logs


# ---------------------------------------------------------------------------
# 拖放列表控件
# ---------------------------------------------------------------------------

COLOR_MATCHED = QColor("#a6e3a1")      # 绿色——已匹配
COLOR_UNMATCHED = QColor("#f38ba8")    # 红色——未匹配
COLOR_NO_EP = QColor("#6c7086")        # 灰色——无法识别集数
COLOR_HEADER = QColor("#cba6f7")       # 紫色——标题


class FileDropList(QListWidget):
    """支持拖放文件/文件夹的列表控件，带空状态提示和右键菜单。"""

    files_changed = Signal()

    def __init__(self, title: str, hint: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._title = title
        self._hint = hint
        self.setAcceptDrops(True)
        self.setSelectionMode(QListWidget.ExtendedSelection)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)

    # -- 绘制空状态提示 --
    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        if self.count() == 0:
            painter = QPainter(self.viewport())
            painter.setPen(QColor("#585b70"))
            font = painter.font()
            font.setPointSize(14)
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(self.viewport().rect(), Qt.AlignCenter, self._hint)
            painter.end()

    # -- 拖放 --
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        if not event.mimeData().hasUrls():
            event.ignore()
            return
        raw: List[Path] = []
        for url in event.mimeData().urls():
            raw.append(Path(url.toLocalFile()))
        paths = scan_paths(raw)
        if paths:
            self.add_files(paths)
            event.acceptProposedAction()
        else:
            event.ignore()

    # -- 文件管理 --
    def add_files(self, paths: List[Path]) -> None:
        existing = {self.item(i).data(Qt.UserRole) for i in range(self.count())}
        added = False
        for path in paths:
            key = str(path)
            if key not in existing:
                ep = extract_episode(path.name)
                label = f"[EP{ep}] {path.name}" if ep else f"[??] {path.name}"
                item = QListWidgetItem(label)
                item.setData(Qt.UserRole, key)
                item.setToolTip(key)
                self.addItem(item)
                added = True
        if added:
            self.files_changed.emit()

    def get_paths(self) -> List[Path]:
        return [Path(self.item(i).data(Qt.UserRole)) for i in range(self.count())]

    def remove_selected(self) -> None:
        for item in reversed(self.selectedItems()):
            self.takeItem(self.row(item))
        self.files_changed.emit()

    def highlight_matches(self, matched_eps: set) -> None:
        """根据匹配结果为每项着色。"""
        for i in range(self.count()):
            item = self.item(i)
            path = Path(item.data(Qt.UserRole))
            ep = extract_episode(path.name)
            if ep is None:
                item.setForeground(COLOR_NO_EP)
            elif ep in matched_eps:
                item.setForeground(COLOR_MATCHED)
            else:
                item.setForeground(COLOR_UNMATCHED)

    # -- 右键菜单 --
    def _show_context_menu(self, pos) -> None:
        menu = QMenu(self)
        if self.selectedItems():
            act_del = QAction("移除选中项", self)
            act_del.triggered.connect(self.remove_selected)
            menu.addAction(act_del)
        act_clear = QAction("清空列表", self)
        act_clear.triggered.connect(self._clear_all)
        menu.addAction(act_clear)
        menu.exec(self.mapToGlobal(pos))

    def _clear_all(self) -> None:
        self.clear()
        self.files_changed.emit()


# ---------------------------------------------------------------------------
# FFmpeg Worker
# ---------------------------------------------------------------------------


@dataclass
class RemuxTask:
    episode: str
    audio_path: Path
    video_path: Path
    output_path: Path


class FFmpegWorker(QThread):
    """在子线程中顺序执行 FFmpeg Remux 任务。"""

    log = Signal(str)
    progress = Signal(int, int)       # (当前完成数, 总数)
    task_done = Signal(str)           # episode
    task_failed = Signal(str, str)    # episode, error_msg
    all_done = Signal(int, int, float)  # (成功数, 失败数, 总耗时秒)

    def __init__(self, tasks: List[RemuxTask], parent=None) -> None:
        super().__init__(parent)
        self.tasks = tasks
        self._stop_requested = False

    def request_stop(self) -> None:
        self._stop_requested = True

    def _analyze_and_correct(self, task: RemuxTask) -> Tuple[Optional[float], Optional[float]]:
        """
        三级自动对齐分析。
        返回 (itsscale, 原版音频时长)。
        """
        self.log.emit("  正在分析文件信息...")
        orig_info = probe_stream_details(task.audio_path)
        interp_info = probe_stream_details(task.video_path)

        itsscale, log_lines = calculate_sync_correction(orig_info, interp_info)
        for line in log_lines:
            self.log.emit(line)

        audio_dur = (
            orig_info.get("audio_duration")
            or orig_info.get("format_duration")
        )
        return itsscale, audio_dur

    @staticmethod
    def _build_command(
        task: RemuxTask, itsscale: Optional[float]
    ) -> List[str]:
        """构建 ffmpeg 命令。需要时间校正时加 -itsscale。"""
        cmd = [FFMPEG_CMD, "-y", "-hide_banner"]

        if itsscale is not None:
            # -itsscale 必须放在它所作用的 -i 之前
            # 作用于补帧视频（画面源），缩放其时间戳
            cmd += ["-itsscale", f"{itsscale:.10f}"]

        cmd += ["-i", str(task.video_path)]       # 输入0: 补帧视频(取画面)
        cmd += ["-i", str(task.audio_path)]        # 输入1: 原版视频(取音频)
        cmd += ["-map", "0:v", "-map", "1:a"]
        cmd += ["-c", "copy"]
        cmd += [str(task.output_path)]
        return cmd

    def run(self) -> None:
        total = len(self.tasks)
        if total == 0:
            self.log.emit("没有匹配到可处理的任务。")
            self.all_done.emit(0, 0, 0.0)
            return

        refresh_ffmpeg_tools()
        if not FFMPEG_FOUND:
            self.log.emit(
                "  [错误] 未找到 ffmpeg。请将 ffmpeg.exe 放到程序目录的 ffmpeg/bin，或安装到 PATH。"
            )
            self.log.emit(f"  [检索] {_short_search_hint(FFMPEG_SEARCHED)}")
            self.all_done.emit(0, total, 0.0)
            return

        self.log.emit(f"  [工具] ffmpeg: {FFMPEG_CMD}")
        if FFPROBE_FOUND:
            self.log.emit(f"  [工具] ffprobe: {FFPROBE_CMD}")
        else:
            self.log.emit(
                "  [警告] 未找到 ffprobe，已跳过探测校正，建议将 ffprobe.exe 放到 ffmpeg/bin。"
            )
            self.log.emit(f"  [检索] {_short_search_hint(FFPROBE_SEARCHED)}")

        success_count = 0
        fail_count = 0
        t_start = time.time()

        for idx, task in enumerate(self.tasks):
            if self._stop_requested:
                self.log.emit("── 用户已取消，剩余任务跳过 ──")
                break

            self.log.emit(
                f"\n{'─' * 50}\n"
                f"[{idx + 1}/{total}] EP{task.episode}\n"
                f"  画面: {task.video_path.name}\n"
                f"  音频: {task.audio_path.name}\n"
                f"  输出: {task.output_path.name}"
            )

            # === 三级自动对齐分析 ===
            itsscale, audio_dur = self._analyze_and_correct(task)

            cmd = self._build_command(task, itsscale)
            self.log.emit(f"  命令: {' '.join(cmd)}")

            try:
                process = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=_CREATE_NO_WINDOW,
                )
            except FileNotFoundError:
                self.log.emit(
                    "  [错误] 启动 ffmpeg 失败，请确认可执行文件存在且可访问。"
                )
                self.log.emit(f"  [路径] {FFMPEG_CMD}")
                fail_count += 1
                self.task_failed.emit(task.episode, "ffmpeg not found")
                self.progress.emit(idx + 1, total)
                break
            except Exception as e:
                self.log.emit(f"  [错误] 启动进程失败: {e}")
                fail_count += 1
                self.task_failed.emit(task.episode, str(e))
                self.progress.emit(idx + 1, total)
                continue

            if process.stdout:
                for line in process.stdout:
                    if self._stop_requested:
                        process.kill()
                        break
                    stripped = line.strip()
                    if stripped:
                        self.log.emit(f"  {stripped}")

            exit_code = process.wait()
            if self._stop_requested:
                try:
                    task.output_path.unlink(missing_ok=True)
                except OSError:
                    pass
                break

            if exit_code == 0:
                try:
                    size_mb = task.output_path.stat().st_size / (1024 * 1024)
                    out_info = probe_stream_details(task.output_path)
                    out_fmt = out_info.get("format_duration")
                    out_video_dur = out_info.get("video_duration")
                    out_audio_dur = out_info.get("audio_duration")
                    display_dur = out_fmt or out_audio_dur or out_video_dur
                    dur_info = (
                        f"时长 {format_duration(display_dur)}" if display_dur else ""
                    )
                    self.log.emit(f"  [完成] {size_mb:.1f} MB  {dur_info}")
                    if out_audio_dur and out_video_dur:
                        av_diff = abs(out_video_dur - out_audio_dur) / out_audio_dur * 100
                        if av_diff > 0.2:
                            self.log.emit(
                                f"  [注意] 输出音频/视频时长差 {av_diff:.2f}%，"
                                "可能仍存在同步问题"
                            )
                        else:
                            self.log.emit(
                                f"  [验证] 音画同步良好 (差异 {av_diff:.2f}%)"
                            )
                    elif display_dur and audio_dur:
                        final_diff = abs(display_dur - audio_dur) / audio_dur * 100
                        if final_diff > 1.0:
                            self.log.emit(
                                f"  [注意] 输出与原版时长差 {final_diff:.1f}%，"
                                "建议人工确认同步效果"
                            )
                        else:
                            self.log.emit(
                                f"  [验证] 音画同步良好 (差异 {final_diff:.2f}%)"
                            )
                except OSError:
                    self.log.emit("  [完成]")
                success_count += 1
                self.task_done.emit(task.episode)
            else:
                self.log.emit(f"  [失败] FFmpeg 退出码 {exit_code}")
                fail_count += 1
                self.task_failed.emit(task.episode, f"exit code {exit_code}")

            self.progress.emit(idx + 1, total)

        elapsed = time.time() - t_start
        self.all_done.emit(success_count, fail_count, elapsed)


# ---------------------------------------------------------------------------
# 主窗口
# ---------------------------------------------------------------------------


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("音画同步重组工具 (Remuxer)")
        self.resize(1060, 750)
        self.setMinimumSize(700, 500)

        self.settings = QSettings("Remuxer", "RemuxerApp")
        self.worker: Optional[FFmpegWorker] = None

        self._build_ui()
        self._connect_signals()
        self._set_idle_state()

    # ---- 构建 UI ----
    def _build_ui(self) -> None:
        # 顶部标题
        title_label = QLabel("音画同步重组工具")
        title_label.setObjectName("titleLabel")
        title_label.setAlignment(Qt.AlignCenter)

        # 左右列表
        self.left_list = FileDropList(
            "原版视频", "拖入原版视频\n（含正确音轨）"
        )
        self.right_list = FileDropList(
            "补帧视频", "拖入补帧视频\n（画面流畅）"
        )

        left_box = QVBoxLayout()
        left_label = QLabel("原版视频（音频来源）")
        left_label.setAlignment(Qt.AlignCenter)
        left_label.setStyleSheet("color: #89b4fa; font-weight: bold; font-size: 14px;")
        left_box.addWidget(left_label)
        left_box.addWidget(self.left_list)

        right_box = QVBoxLayout()
        right_label = QLabel("补帧视频（画面来源）")
        right_label.setAlignment(Qt.AlignCenter)
        right_label.setStyleSheet("color: #f9e2af; font-weight: bold; font-size: 14px;")
        right_box.addWidget(right_label)
        right_box.addWidget(self.right_list)

        left_container = QWidget()
        left_container.setLayout(left_box)
        right_container = QWidget()
        right_container.setLayout(right_box)

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(left_container)
        splitter.addWidget(right_container)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)

        # 输出目录
        self.output_dir_edit = QLineEdit()
        self.output_dir_edit.setReadOnly(True)
        self.output_dir_edit.setPlaceholderText("请选择输出文件夹")
        self.output_dir_edit.setToolTip("输出目录")
        last_output_dir = str(self.settings.value("last_output_dir", str(Path.home())))
        self.output_dir_edit.setText(last_output_dir)

        self.select_output_button = QPushButton("选择输出文件夹")

        output_layout = QHBoxLayout()
        output_layout.addWidget(QLabel("输出目录"))
        output_layout.addWidget(self.output_dir_edit, stretch=1)
        output_layout.addWidget(self.select_output_button)

        # 控制区
        self.match_label = QLabel()
        self.match_label.setObjectName("matchLabel")

        self.start_button = QPushButton("开始合并")
        self.start_button.setObjectName("startButton")

        self.stop_button = QPushButton("停止")
        self.stop_button.setObjectName("stopButton")

        self.clear_button = QPushButton("清空全部")

        control_layout = QHBoxLayout()
        control_layout.addWidget(self.match_label)
        control_layout.addStretch(1)
        control_layout.addWidget(self.start_button)
        control_layout.addWidget(self.stop_button)
        control_layout.addWidget(self.clear_button)

        # 进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setFormat("%v / %m")
        self.progress_bar.hide()

        # 日志
        log_label = QLabel("运行日志")
        log_label.setStyleSheet("color: #a6adc8; font-weight: bold;")
        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumBlockCount(5000)

        # 状态栏信息
        self.status_label = QLabel("就绪")
        self.status_label.setObjectName("statusLabel")

        # 总布局
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(16, 12, 16, 12)
        main_layout.setSpacing(8)
        main_layout.addWidget(title_label)
        main_layout.addWidget(splitter, stretch=4)
        main_layout.addLayout(output_layout)
        main_layout.addLayout(control_layout)
        main_layout.addWidget(self.progress_bar)
        main_layout.addWidget(log_label)
        main_layout.addWidget(self.log_box, stretch=2)
        main_layout.addWidget(self.status_label)

        container = QWidget()
        container.setLayout(main_layout)
        self.setCentralWidget(container)

    def _connect_signals(self) -> None:
        self.left_list.files_changed.connect(self._on_files_changed)
        self.right_list.files_changed.connect(self._on_files_changed)
        self.select_output_button.clicked.connect(self.on_choose_output_dir)
        self.start_button.clicked.connect(self.on_start)
        self.stop_button.clicked.connect(self.on_stop)
        self.clear_button.clicked.connect(self.on_clear)

    # ---- 状态控制 ----
    def _set_idle_state(self) -> None:
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.clear_button.setEnabled(True)
        self.select_output_button.setEnabled(True)
        self.left_list.setAcceptDrops(True)
        self.right_list.setAcceptDrops(True)
        self._on_files_changed()

    def _set_running_state(self) -> None:
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.clear_button.setEnabled(False)
        self.select_output_button.setEnabled(False)
        self.left_list.setAcceptDrops(False)
        self.right_list.setAcceptDrops(False)

    # ---- 匹配与高亮 ----
    def _on_files_changed(self) -> None:
        left_paths = self.left_list.get_paths()
        right_paths = self.right_list.get_paths()
        matched = match_files(left_paths, right_paths)
        left_matched, right_matched, _ = get_matched_episodes(left_paths, right_paths)

        n_match = len(matched)
        n_left = len(left_paths)
        n_right = len(right_paths)
        self.match_label.setText(
            f"左 {n_left} / 右 {n_right}  |  已匹配 {n_match} 组"
        )

        self.left_list.highlight_matches(left_matched)
        self.right_list.highlight_matches(right_matched)

        self.status_label.setText(
            f"就绪 — 共 {n_match} 组可处理"
            if n_match > 0
            else (
                "就绪 — 未识别编号，开始时可选择顺序或手动对应"
                if n_left > 0 and n_right > 0
                else "等待拖入文件..."
            )
        )

    # ---- 日志 ----
    def _append_log(self, text: str) -> None:
        self.log_box.appendPlainText(text)

    @staticmethod
    def _resolve_pair_episode(audio_path: Path, video_path: Path, index: int) -> str:
        return (
            extract_episode(audio_path.name)
            or extract_episode(video_path.name)
            or str(index).zfill(2)
        )

    def _build_sequential_pairs(
        self, left_paths: List[Path], right_paths: List[Path]
    ) -> List[Tuple[str, Path, Path]]:
        pair_count = min(len(left_paths), len(right_paths))
        if pair_count == 0:
            return []

        if len(left_paths) != len(right_paths):
            ret = QMessageBox.question(
                self,
                "数量不一致",
                f"原版视频 {len(left_paths)} 个，补帧视频 {len(right_paths)} 个。\n"
                f"按顺序仅处理前 {pair_count} 对，是否继续？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if ret != QMessageBox.Yes:
                return []

        pairs: List[Tuple[str, Path, Path]] = []
        for idx in range(pair_count):
            audio_path = left_paths[idx]
            video_path = right_paths[idx]
            ep = self._resolve_pair_episode(audio_path, video_path, idx + 1)
            pairs.append((ep, audio_path, video_path))
        return pairs

    def _build_manual_pairs(
        self, left_paths: List[Path], right_paths: List[Path]
    ) -> List[Tuple[str, Path, Path]]:
        pair_count = min(len(left_paths), len(right_paths))
        if pair_count == 0:
            return []

        if len(left_paths) != len(right_paths):
            ret = QMessageBox.question(
                self,
                "数量不一致",
                f"原版视频 {len(left_paths)} 个，补帧视频 {len(right_paths)} 个。\n"
                f"手动对应仅能处理 {pair_count} 对，是否继续？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if ret != QMessageBox.Yes:
                return []

        pairs: List[Tuple[str, Path, Path]] = []
        remaining_right = right_paths.copy()
        for idx, audio_path in enumerate(left_paths[:pair_count], start=1):
            options = [f"[{i + 1}] {p.name}" for i, p in enumerate(remaining_right)]
            choice, ok = QInputDialog.getItem(
                self,
                "手动对应补帧视频",
                f"为原版视频选择补帧视频：\n{audio_path.name}",
                options,
                0,
                False,
            )
            if not ok:
                return []

            selected_index = options.index(choice)
            video_path = remaining_right.pop(selected_index)
            ep = self._resolve_pair_episode(audio_path, video_path, idx)
            pairs.append((ep, audio_path, video_path))
        return pairs

    @staticmethod
    def _format_pair_preview(pair_entries: List[Tuple[str, Path, Path]], limit: int = 12) -> str:
        lines: List[str] = []
        for idx, (ep, audio_path, video_path) in enumerate(pair_entries[:limit], start=1):
            lines.append(
                f"{idx:>2}. EP{ep}  {audio_path.name}  ->  {video_path.name}"
            )
        if len(pair_entries) > limit:
            lines.append(f"... 其余 {len(pair_entries) - limit} 组已省略")
        return "\n".join(lines)

    def _confirm_auto_pairs_for_multi_files(
        self,
        left_paths: List[Path],
        right_paths: List[Path],
        pair_entries: List[Tuple[str, Path, Path]],
    ) -> Optional[List[Tuple[str, Path, Path]]]:
        chooser = QMessageBox(self)
        chooser.setWindowTitle("确认匹配关系")
        chooser.setIcon(QMessageBox.Information)
        chooser.setText(
            f"已识别到 {len(pair_entries)} 组集数对应关系，默认将按以下关系生成：\n\n"
            f"{self._format_pair_preview(pair_entries)}"
        )
        chooser.setInformativeText("继续使用识别结果，或改为手动对应。")
        btn_auto = chooser.addButton("按识别结果生成（默认）", QMessageBox.AcceptRole)
        btn_manual = chooser.addButton("手动对应", QMessageBox.ActionRole)
        chooser.addButton("取消", QMessageBox.RejectRole)
        chooser.setDefaultButton(btn_auto)
        chooser.exec()

        clicked = chooser.clickedButton()
        if clicked == btn_auto:
            return pair_entries
        if clicked == btn_manual:
            manual_pairs = self._build_manual_pairs(left_paths, right_paths)
            return manual_pairs if manual_pairs else None
        return None

    def _build_fallback_pairs_without_episode(
        self, left_paths: List[Path], right_paths: List[Path]
    ) -> Optional[List[Tuple[str, Path, Path]]]:
        if len(left_paths) == 1 and len(right_paths) == 1:
            ep = self._resolve_pair_episode(left_paths[0], right_paths[0], 1)
            return [(ep, left_paths[0], right_paths[0])]

        chooser = QMessageBox(self)
        chooser.setWindowTitle("未识别到可匹配编号")
        chooser.setIcon(QMessageBox.Information)
        chooser.setText(
            "未找到可匹配的集数编号。\n请选择配对方式："
        )
        btn_seq = chooser.addButton("顺序对应", QMessageBox.AcceptRole)
        btn_manual = chooser.addButton("手动对应", QMessageBox.ActionRole)
        chooser.addButton("取消", QMessageBox.RejectRole)
        chooser.exec()

        clicked = chooser.clickedButton()
        if clicked == btn_seq:
            return self._build_sequential_pairs(left_paths, right_paths)
        if clicked == btn_manual:
            return self._build_manual_pairs(left_paths, right_paths)
        return None

    def on_choose_output_dir(self) -> None:
        current = self.output_dir_edit.text().strip()
        fallback = str(self.settings.value("last_output_dir", str(Path.home())))
        selected = QFileDialog.getExistingDirectory(
            self, "选择输出目录", current or fallback
        )
        if selected:
            self.output_dir_edit.setText(selected)
            self.settings.setValue("last_output_dir", selected)

    # ---- 按钮事件 ----
    def on_start(self) -> None:
        if self.worker and self.worker.isRunning():
            return

        left_paths = self.left_list.get_paths()
        right_paths = self.right_list.get_paths()
        matched = match_files(left_paths, right_paths)

        pair_entries: List[Tuple[str, Path, Path]]
        if matched:
            pair_entries = [
                (ep, audio_path, video_path)
                for ep, (audio_path, video_path) in sorted(matched.items())
            ]
            is_single_pair_input = len(left_paths) == 1 and len(right_paths) == 1
            if not is_single_pair_input and pair_entries:
                confirmed_pairs = self._confirm_auto_pairs_for_multi_files(
                    left_paths, right_paths, pair_entries
                )
                if confirmed_pairs is None:
                    return
                pair_entries = confirmed_pairs
        else:
            fallback_pairs = self._build_fallback_pairs_without_episode(left_paths, right_paths)
            if fallback_pairs is None:
                return
            pair_entries = fallback_pairs
            if not pair_entries:
                QMessageBox.warning(
                    self,
                    "提示",
                    "没有可处理的任务。请检查文件列表或编号格式，或在弹窗中选择映射方式。",
                )
                return

        output_dir = self.output_dir_edit.text().strip()
        if not output_dir or not Path(output_dir).is_dir():
            QMessageBox.warning(self, "提示", "请先选择有效的输出文件夹。")
            self.on_choose_output_dir()
            output_dir = self.output_dir_edit.text().strip()
        if not output_dir or not Path(output_dir).is_dir():
            return
        self.settings.setValue("last_output_dir", output_dir)

        tasks: List[RemuxTask] = []
        for ep, audio_path, video_path in pair_entries:
            suffix = video_path.suffix if video_path.suffix else ".mkv"
            output_name = f"{video_path.stem}_remux{suffix}"
            output_path = Path(output_dir) / output_name
            tasks.append(
                RemuxTask(
                    episode=ep,
                    audio_path=audio_path,
                    video_path=video_path,
                    output_path=output_path,
                )
            )

        # 检查是否会覆盖已有文件
        existing = [t for t in tasks if t.output_path.exists()]
        if existing:
            names = "\n".join(f"  - {t.output_path.name}" for t in existing[:5])
            extra = f"\n  ... 等共 {len(existing)} 个文件" if len(existing) > 5 else ""
            ret = QMessageBox.question(
                self,
                "文件已存在",
                f"以下输出文件已存在，是否覆盖？\n{names}{extra}",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if ret != QMessageBox.Yes:
                return

        # 启动
        self._set_running_state()
        self.progress_bar.setMaximum(len(tasks))
        self.progress_bar.setValue(0)
        self.progress_bar.show()
        self._append_log(f"\n{'═' * 50}")
        self._append_log(f"开始处理 {len(tasks)} 个任务，输出到: {output_dir}")

        self.worker = FFmpegWorker(tasks, self)
        self.worker.log.connect(self._append_log)
        self.worker.progress.connect(self._on_progress)
        self.worker.all_done.connect(self._on_all_done)
        self.worker.start()

    def on_stop(self) -> None:
        if self.worker and self.worker.isRunning():
            ret = QMessageBox.question(
                self, "确认停止", "确定要停止当前任务吗？\n正在处理的文件将被删除。",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if ret == QMessageBox.Yes:
                self.worker.request_stop()
                self.stop_button.setEnabled(False)
                self.status_label.setText("正在停止...")

    def on_clear(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        self.left_list.clear()
        self.right_list.clear()
        self.log_box.clear()
        self.progress_bar.hide()
        self.progress_bar.setValue(0)
        self._set_idle_state()

    # ---- Worker 回调 ----
    def _on_progress(self, done: int, total: int) -> None:
        self.progress_bar.setValue(done)
        self.status_label.setText(f"处理中 {done}/{total} ...")

    def _on_all_done(self, success: int, fail: int, elapsed: float) -> None:
        minutes = int(elapsed) // 60
        seconds = int(elapsed) % 60
        summary = (
            f"\n{'═' * 50}\n"
            f"全部完成  成功 {success}  失败 {fail}  耗时 {minutes}分{seconds}秒"
        )
        self._append_log(summary)
        self.status_label.setText(
            f"完成 — 成功 {success}，失败 {fail}，耗时 {minutes}分{seconds}秒"
        )
        self._set_idle_state()

    # ---- 关闭确认 ----
    def closeEvent(self, event) -> None:
        if self.worker and self.worker.isRunning():
            ret = QMessageBox.question(
                self,
                "确认退出",
                "任务正在运行中，确定要退出吗？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if ret != QMessageBox.Yes:
                event.ignore()
                return
            self.worker.request_stop()
            self.worker.wait(3000)
        event.accept()


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(DARK_STYLESHEET)

    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
