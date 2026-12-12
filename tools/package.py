"""把可发布的源码整理到 成品/ 目录，并打成一个 zip。

    python tools/package.py

输出：
    成品/小狗撒尿/                                 可直接 python run.py 的项目副本
    成品/DogTracks_小狗撒尿_v0.0.1-TEST-AL-SCR.zip  发布包
"""

from __future__ import annotations

import os
import shutil
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "成品")
STAGE_NAME = "小狗撒尿"
OUT_NAME = "DogTracks_小狗撒尿_v0.0.1-TEST-AL-SCR.zip"

INCLUDE_DIRS = ("dogtracks", "assets", "docs", "tests", "tools", "server", ".github")
INCLUDE_FILES = ("run.py", "main.py", "requirements.txt", "requirements-ios.txt",
                 "buildozer.spec", "README.md", ".gitignore")
EXCLUDE_DIR_NAMES = {"__pycache__", ".git", "data", "shots", "bin", ".buildozer",
                     ".idea", ".vscode"}
EXCLUDE_SUFFIXES = (".pyc", ".pyo", ".bak.json", ".broken.json")


def should_skip(path: str) -> bool:
    parts = set(os.path.normpath(path).split(os.sep))
    if parts & EXCLUDE_DIR_NAMES:
        return True
    return path.endswith(EXCLUDE_SUFFIXES)


def collect_files():
    for name in INCLUDE_FILES:
        path = os.path.join(ROOT, name)
        if os.path.isfile(path):
            yield path
    for folder in INCLUDE_DIRS:
        base = os.path.join(ROOT, folder)
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIR_NAMES]
            for filename in filenames:
                path = os.path.join(dirpath, filename)
                rel = os.path.relpath(path, ROOT)
                if not should_skip(rel):
                    yield path


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    stage = os.path.join(OUT_DIR, STAGE_NAME)
    if os.path.isdir(stage):
        shutil.rmtree(stage)
    os.makedirs(stage, exist_ok=True)

    count = 0
    total = 0
    for path in collect_files():
        rel = os.path.relpath(path, ROOT)
        dest = os.path.join(stage, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(path, dest)
        count += 1
        total += os.path.getsize(path)

    out_path = os.path.join(OUT_DIR, OUT_NAME)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for dirpath, dirnames, filenames in os.walk(stage):
            dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIR_NAMES]
            for filename in filenames:
                path = os.path.join(dirpath, filename)
                rel = os.path.relpath(path, stage)
                zf.write(path, rel)

    print(f"已写入：{stage}")
    print(f"已打包：{out_path}")
    print(f"文件数：{count}，解压后约 {total / 1024 / 1024:.1f} MB，"
          f"压缩包 {os.path.getsize(out_path) / 1024 / 1024:.1f} MB")


if __name__ == "__main__":
    main()
