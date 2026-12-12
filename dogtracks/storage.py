"""本地存档：单文件 JSON、原子写入、版本迁移。"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

from . import config

SCHEMA_VERSION = 2

DEFAULT_META = {"created_at": 0.0, "last_seen": 0.0, "last_challenge_check": 0.0}


def default_state() -> Dict[str, Any]:
    now = time.time()
    return {
        "version": SCHEMA_VERSION,
        "profile": None,
        "urine": {"lots": []},
        "territories": [],
        "duels": [],
        "dogs": [],
        "dogs_meta": {},
        "incoming": None,
        "meta": dict(DEFAULT_META, created_at=now, last_seen=now),
    }


class Store:
    """线程安全的存档读写。"""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path) if path else config.data_dir() / "state.json"
        self._lock = threading.RLock()
        self.data: Dict[str, Any] = default_state()
        self.load_error: Optional[str] = None

    # ------------------------------------------------------------ 读写
    def load(self) -> Dict[str, Any]:
        with self._lock:
            if not self.path.exists():
                self.data = default_state()
                return self.data
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
            except Exception as exc:  # 存档损坏时保留现场，从备份或空档继续
                self.load_error = f"{type(exc).__name__}: {exc}"
                broken = self.path.with_suffix(".broken.json")
                try:
                    shutil.copyfile(self.path, broken)
                except Exception:
                    pass
                self.data = default_state()
                return self.data
            self.data = self._migrate(raw)
            return self.data

    def _migrate(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        data = default_state()
        for key, value in raw.items():
            if key in data:
                data[key] = value
        version = int(raw.get("version", 1))
        if version < 2:
            # v1 没有 dogs_meta / incoming，直接沿用默认值即可
            pass
        data["version"] = SCHEMA_VERSION
        meta = dict(DEFAULT_META)
        meta.update(data.get("meta") or {})
        data["meta"] = meta
        if not isinstance(data.get("duels"), list):
            data["duels"] = []
        if not isinstance(data.get("territories"), list):
            data["territories"] = []
        if not isinstance(data.get("urine"), dict):
            data["urine"] = {"lots": []}
        return data

    def save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.data["version"] = SCHEMA_VERSION
            payload = json.dumps(self.data, ensure_ascii=False, indent=1)
            fd, tmp_name = tempfile.mkstemp(prefix=".state-", suffix=".json", dir=str(self.path.parent))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(payload)
                    fh.flush()
                    os.fsync(fh.fileno())
                if self.path.exists():
                    try:
                        shutil.copyfile(self.path, self.path.with_suffix(".bak.json"))
                    except Exception:
                        pass
                os.replace(tmp_name, self.path)
            finally:
                if os.path.exists(tmp_name):
                    try:
                        os.unlink(tmp_name)
                    except Exception:
                        pass

    # ------------------------------------------------------------ 便捷访问
    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value

    def reset(self) -> None:
        with self._lock:
            self.data = default_state()
            self.save()
