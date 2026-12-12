"""通过 GitHub Git Data API 推送仓库（本机 git push 到 github.com 被重置时的兜底）。

用法：python tools/_api_push.py
"""

from __future__ import annotations

import base64
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
REPO = "paolemeiqaz/dogtracks"
API = f"https://api.github.com/repos/{REPO}"

EXCLUDE_DIRS = {".git", "成品", "shots", "data", "__pycache__", ".pytest_cache",
                ".idea", ".vscode", "build", "bin", ".buildozer"}
EXCLUDE_SUFFIXES = (".pyc", ".pyo", ".lnk", ".ipa", ".bak.json", ".broken.json")
EXCLUDE_NAMES = {"要求.txt"}


def token() -> str:
    return subprocess.check_output(["gh", "auth", "token"], text=True).strip()


def collect() -> list[Path]:
    files = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames
                       if d not in EXCLUDE_DIRS and not d.startswith("不要读取")]
        for name in filenames:
            path = Path(dirpath) / name
            rel = path.relative_to(ROOT)
            if name in EXCLUDE_NAMES or name.endswith(EXCLUDE_SUFFIXES):
                continue
            files.append(path)
    return sorted(files)


def main() -> None:
    headers = {"Authorization": f"Bearer {token()}", "User-Agent": "dogtracks-build",
               "Accept": "application/vnd.github+json"}
    files = collect()
    total = sum(p.stat().st_size for p in files)
    print(f"files={len(files)} total={total / 1024 / 1024:.1f} MB")

    def upload(path: Path) -> tuple[str, str]:
        rel = path.relative_to(ROOT).as_posix()
        content = base64.b64encode(path.read_bytes()).decode("ascii")
        resp = requests.post(f"{API}/git/blobs", headers=headers,
                             json={"content": content, "encoding": "base64"}, timeout=300)
        if resp.status_code >= 300:
            raise RuntimeError(f"{rel}: {resp.status_code} {resp.text[:300]}")
        return rel, resp.json()["sha"]

    blobs: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(upload, path): path for path in files}
        for i, future in enumerate(as_completed(futures), 1):
            rel, sha = future.result()
            blobs[rel] = sha
            if i % 20 == 0 or i == len(files):
                print(f"uploaded {i}/{len(files)}")

    tree = []
    for rel, sha in blobs.items():
        mode = "100755" if rel.endswith(".sh") else "100644"
        tree.append({"path": rel, "mode": mode, "type": "blob", "sha": sha})
    resp = requests.post(f"{API}/git/trees", headers=headers, json={"tree": tree}, timeout=120)
    resp.raise_for_status()
    tree_sha = resp.json()["sha"]
    print("tree", tree_sha)

    ref = requests.get(f"{API}/git/ref/heads/main", headers=headers, timeout=30)
    ref.raise_for_status()
    parent = ref.json()["object"]["sha"]
    message = "DogTracks: full source + iOS build workflow"
    resp = requests.post(f"{API}/git/commits", headers=headers,
                         json={"message": message, "tree": tree_sha, "parents": [parent]},
                         timeout=120)
    resp.raise_for_status()
    commit_sha = resp.json()["sha"]
    print("commit", commit_sha)

    resp = requests.patch(f"{API}/git/refs/heads/main", headers=headers,
                          json={"sha": commit_sha, "force": True}, timeout=60)
    resp.raise_for_status()
    print("pushed main ->", resp.json()["object"]["sha"])
    print("https://github.com/" + REPO)


if __name__ == "__main__":
    main()
