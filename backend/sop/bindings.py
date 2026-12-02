"""Persistent camera-to-SOP bindings."""

from __future__ import annotations

import re
from pathlib import Path

import yaml
from pydantic import BaseModel, field_validator

from backend.sop.sop_manager import validate_sop_id

_CAMERA_ID_RE = re.compile(r"^[a-zA-Z0-9_.:-]+$")


class SopBinding(BaseModel):
    """One explicit camera/SOP association."""

    camera_id: str
    sop_id: str

    @field_validator("camera_id")
    @classmethod
    def validate_camera_id(cls, value: str) -> str:
        value = value.strip()
        if not value or not _CAMERA_ID_RE.match(value):
            raise ValueError(f"Invalid camera ID: {value!r}")
        return value

    @field_validator("sop_id")
    @classmethod
    def validate_sop(cls, value: str) -> str:
        validate_sop_id(value)
        return value


class BindingManager:
    """Read and write camera/SOP bindings in YAML."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def list_bindings(self) -> list[SopBinding]:
        if not self.path.exists():
            return []
        data = yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}
        return [
            SopBinding.model_validate(item)
            for item in data.get("bindings", [])
        ]

    def upsert(self, binding: SopBinding) -> None:
        bindings = self.list_bindings()
        key = (binding.camera_id, binding.sop_id)
        by_key = {
            (item.camera_id, item.sop_id): item
            for item in bindings
        }
        by_key[key] = binding
        self._write(sorted(
            by_key.values(),
            key=lambda item: (item.camera_id, item.sop_id),
        ))

    def delete(self, camera_id: str, sop_id: str) -> bool:
        bindings = self.list_bindings()
        remaining = [
            item for item in bindings
            if (item.camera_id, item.sop_id) != (camera_id, sop_id)
        ]
        if len(remaining) == len(bindings):
            return False
        self._write(remaining)
        return True

    def _write(self, bindings: list[SopBinding]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "bindings": [
                item.model_dump()
                for item in bindings
            ]
        }
        self.path.write_text(
            yaml.safe_dump(
                payload,
                sort_keys=False,
                allow_unicode=True,
            ),
            encoding="utf-8",
        )
