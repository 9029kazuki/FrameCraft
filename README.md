# Remuxer - 音画同步重组工具

基于 `PySide6 + FFmpeg` 的桌面批量 Remux 工具。  
它用于把**补帧视频的画面**与**原版视频的音轨**重新组合，并通过三级自动校正策略尽量减少音画漂移。

## 功能特性

- 拖拽文件或文件夹，自动递归扫描常见视频格式
- 按集数自动匹配左右两侧素材（支持多种命名规则）
- 三级自动同步校正（帧率分析 / 流时长 / 容器时长）
- 批量处理、进度显示、实时日志
- 可中途停止任务，避免继续浪费时间
- 暗色 UI，开箱即用

## 工作流说明

- 左侧：原版视频（音频来源）
- 右侧：补帧视频（画面来源）
- 输出：使用补帧视频容器后缀，文件名追加 `_remux`

> 示例：`Episode01_96fps.mkv` -> `Episode01_96fps_remux.mkv`

## 环境要求

- Python `3.10+`
- Windows / macOS / Linux（当前主要在 Windows 场景验证）

> 对于 GitHub Release 版本（方案 A），程序会优先使用包内附带的 `ffmpeg/ffprobe`，用户通常无需额外安装。

## 快速开始

### 1) 克隆项目

```bash
git clone https://github.com/9029kazuki/FrameCraft
cd tool
```

### 2) 安装依赖

```bash
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
```

### 3) 运行

```bash
python main.py
```

## 打包为可执行文件（Windows）

```bash
pip install -r requirements-dev.txt
pyinstaller Remuxer.spec
```

默认输出在 `dist/Remuxer.exe`。`Remuxer.spec` 会自动把以下路径中的 FFmpeg 二进制一起打包：

- `ffmpeg/bin/ffmpeg.exe` + `ffmpeg/bin/ffprobe.exe`
- 或 `ffmpeg*-essentials_build/bin/ffmpeg.exe` + `ffmpeg*-essentials_build/bin/ffprobe.exe`

## Release 分发建议（方案 A）

建议发布一个便携压缩包：

- `Remuxer.exe`
- `ffmpeg/ffmpeg.exe`
- `ffmpeg/ffprobe.exe`
- `ffmpeg/LICENSE`（建议一并附带）

程序查找顺序：

1. 环境变量 `REMUXER_FFMPEG` / `REMUXER_FFPROBE`
2. 程序目录下常见位置（如 `ffmpeg/bin`）
3. 系统 `PATH`

## 集数识别规则（简要）

程序会从文件名中尝试提取集数，例如：

- `[01]`
- `_01_` / `.01.` / `-01-`
- `S01E01`
- `EP01` / `E01`
- `第01集` / `第01话`

## 常见问题

### 1. 提示找不到 ffmpeg/ffprobe

请确认：

- Release 目录内存在 `ffmpeg/ffmpeg.exe` 与 `ffmpeg/ffprobe.exe`
- 如果你走系统安装，在终端执行 `ffmpeg -version`、`ffprobe -version` 均能成功
- 安装或替换后重启程序

### 2. 没有匹配到任务

通常是文件名里没有可识别的集数。请统一命名后重试。

### 3. 输出后仍感觉不同步

程序会自动校正，但源素材本身可能存在问题（可变帧率、缺帧、错误时间戳等）。建议结合播放器逐段抽查。

## 开源与分发建议

- 源码通过 GitHub 仓库发布
- 可执行文件通过 GitHub Releases 发布（不要长期提交到仓库）
- 使用 Issue 收集问题，PR 收集合并请求

## 许可证

本项目采用 `MIT` 许可证，详见 `LICENSE`。

## 第三方工具说明

本项目支持调用系统 FFmpeg/FFprobe，也支持随发布包内置二进制。  
若你分发内置 FFmpeg，请附带其许可证文件并遵循官方许可证条款。
