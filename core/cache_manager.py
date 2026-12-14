"""Deterministic disk cache for Gemini API stage outputs to conserve free-tier quota."""

import hashlib
import json
from pathlib import Path
from typing import Any, Optional


class CacheManager:
    """Stores and retrieves JSON-serializable stage results keyed by topic, model, and stage."""

    def __init__(self, cache_dir: Path) -> None:
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _build_key(self, namespace: str, payload: dict[str, Any]) -> str:
        raw = json.dumps({"ns": namespace, "payload": payload}, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]

    def get(self, namespace: str, payload: dict[str, Any]) -> Optional[Any]:
        key = self._build_key(namespace, payload)
        path = self.cache_dir / f"{namespace}_{key}.json"
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None

    def set(self, namespace: str, payload: dict[str, Any], value: Any) -> Path:
        key = self._build_key(namespace, payload)
        path = self.cache_dir / f"{namespace}_{key}.json"
        temp = self.cache_dir / f"{namespace}_{key}.json.tmp"
        temp.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
        temp.replace(path)
        return path