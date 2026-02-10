# -*- mode: python ; coding: utf-8 -*-


from pathlib import Path


def _collect_ffmpeg_datas() -> list[tuple[str, str]]:
    """
    将 ffmpeg/ffprobe 打包到发布产物中（方案 A）。
    目标目录统一为运行目录下的 ffmpeg/。
    """
    spec_file = globals().get("__file__")
    project_root = Path(spec_file).resolve().parent if spec_file else Path(SPECPATH).resolve()
    candidates = [project_root / "ffmpeg" / "bin"]
    candidates.extend(sorted(project_root.glob("ffmpeg*-essentials_build/bin")))

    datas: list[tuple[str, str]] = []
    for bin_dir in candidates:
        ffmpeg_exe = bin_dir / "ffmpeg.exe"
        ffprobe_exe = bin_dir / "ffprobe.exe"
        if ffmpeg_exe.exists() and ffprobe_exe.exists():
            datas.append((str(ffmpeg_exe), "ffmpeg"))
            datas.append((str(ffprobe_exe), "ffmpeg"))

            license_file = bin_dir.parent / "LICENSE"
            if license_file.exists():
                datas.append((str(license_file), "ffmpeg"))
            break
    return datas


ffmpeg_datas = _collect_ffmpeg_datas()


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=ffmpeg_datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Remuxer',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
