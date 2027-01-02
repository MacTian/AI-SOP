"""SOP CRUD manager: load, save, list SOP definitions, and history."""

import hashlib
import logging
import re
from datetime import datetime, timezone
from pathlib import Path

import yaml

from backend.config import settings
from backend.sop.schema import SopDefinition, SopStep, StepRule

logger = logging.getLogger(__name__)

_SOP_ID_RE = re.compile(r'^[a-zA-Z0-9_-]+$')
_HISTORY_ID_RE = re.compile(r'^[0-9A-Za-z_-]+\.yaml$')


def validate_sop_id(sop_id: str):
    """Reject sop_id values that could cause path traversal."""
    if not sop_id or not _SOP_ID_RE.match(sop_id):
        raise ValueError(f"Invalid SOP ID: {sop_id!r}")


class SopManager:
    """Manages SOP definition YAML files on disk."""

    def __init__(self, sop_dir: str | None = None):
        self.sop_dir = Path(sop_dir or settings.sop_dir)
        self.sop_dir.mkdir(parents=True, exist_ok=True)

    def list_sops(self) -> list[dict]:
        """List all SOP definitions (metadata only)."""
        results = []
        for f in sorted(self.sop_dir.glob("*.yaml")):
            try:
                sop = self.load(f.stem)
                results.append({
                    "sop_id": sop.sop_id,
                    "name": sop.name,
                    "version": sop.version,
                    "step_count": len(sop.steps),
                })
            except Exception as e:
                logger.warning(f"Failed to load SOP {f}: {e}")
        return results

    def load(self, sop_id: str) -> SopDefinition:
        """Load an SOP definition from YAML file."""
        validate_sop_id(sop_id)
        path = self.sop_dir / f"{sop_id}.yaml"
        if not path.exists():
            raise FileNotFoundError(f"SOP not found: {sop_id}")

        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)

        return self._parse_definition(data)

    def save(self, sop: SopDefinition):
        """Save an SOP definition, archiving the previous version."""
        validate_sop_id(sop.sop_id)
        path = self.sop_dir / f"{sop.sop_id}.yaml"
        rendered = self._render(sop)
        if path.exists():
            try:
                existing = path.read_text(encoding="utf-8")
            except OSError:
                existing = None
            if existing != rendered:
                self._archive_file(sop.sop_id, path)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(rendered)
        logger.info(f"Saved SOP: {sop.sop_id}")

    def _render(self, sop: SopDefinition) -> str:
        data = {
            "sop_id": sop.sop_id,
            "name": sop.name,
            "version": sop.version,
            "description": sop.description,
            "max_total_duration": sop.max_total_duration,
            "steps": [
                {
                    "step_id": s.step_id,
                    "name": s.name,
                    "description": s.description,
                    "order": s.order,
                    "estimated_duration": s.estimated_duration,
                    "timeout": s.timeout,
                    "is_optional": s.is_optional,
                    "rule": {
                        "expected_objects": s.rule.expected_objects,
                        "expected_gestures": s.rule.expected_gestures,
                        "expected_actions": s.rule.expected_actions,
                        "min_confidence": s.rule.min_confidence,
                        "required_count": s.rule.required_count,
                        "confirm_frames": s.rule.confirm_frames,
                    },
                }
                for s in sop.steps
            ],
        }
        return yaml.dump(
            data,
            default_flow_style=False,
            allow_unicode=True,
            sort_keys=False,
        )

    def _history_dir(self, sop_id: str) -> Path:
        validate_sop_id(sop_id)
        return self.sop_dir / ".history" / sop_id

    def _archive_file(self, sop_id: str, path: Path) -> str | None:
        """Copy an existing SOP YAML into its history directory."""
        if not path.exists():
            return None
        try:
            content = path.read_bytes()
        except OSError as exc:
            logger.warning("Failed to archive SOP %s: %s", sop_id, exc)
            return None
        digest = hashlib.sha256(content).hexdigest()[:8]
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        history_dir = self._history_dir(sop_id)
        history_dir.mkdir(parents=True, exist_ok=True)
        dest = history_dir / f"{stamp}_{digest}.yaml"
        counter = 1
        while dest.exists():
            dest = history_dir / f"{stamp}_{counter:02d}_{digest}.yaml"
            counter += 1
        dest.write_bytes(content)
        return dest.name

    def list_history(self, sop_id: str) -> list[dict]:
        """List archived versions, newest first."""
        history_dir = self._history_dir(sop_id)
        if not history_dir.is_dir():
            return []
        entries = []
        for path in sorted(history_dir.glob("*.yaml"), reverse=True):
            if not _HISTORY_ID_RE.match(path.name):
                continue
            try:
                content = path.read_bytes()
                data = yaml.safe_load(content) or {}
                stat = path.stat()
            except (OSError, yaml.YAMLError) as exc:
                logger.warning("Skipping unreadable SOP history %s: %s", path, exc)
                continue
            entries.append({
                "history_id": path.name,
                "version": data.get("version", "1.0"),
                "name": data.get("name", ""),
                "sha256": hashlib.sha256(content).hexdigest(),
                "size": stat.st_size,
                "saved_at": datetime.fromtimestamp(
                    stat.st_mtime, tz=timezone.utc
                ).isoformat(),
            })
        return entries

    def load_history(self, sop_id: str, history_id: str) -> SopDefinition:
        """Load one archived SOP version safely."""
        if not _HISTORY_ID_RE.match(history_id):
            raise ValueError(f"Invalid history id: {history_id!r}")
        history_dir = self._history_dir(sop_id).resolve()
        path = (history_dir / history_id).resolve()
        if not path.is_relative_to(history_dir):
            raise ValueError("Invalid history path")
        if not path.is_file():
            raise FileNotFoundError(f"History version not found: {history_id}")
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        definition = self._parse_definition(data)
        if definition.sop_id != sop_id:
            raise ValueError("History entry does not match SOP id")
        return definition

    def restore(self, sop_id: str, history_id: str) -> SopDefinition:
        """Restore an archived version, archiving the current file first."""
        definition = self.load_history(sop_id, history_id)
        self.save(definition)
        logger.info("Restored SOP %s from %s", sop_id, history_id)
        return definition

    def delete(self, sop_id: str) -> bool:
        """Delete an SOP definition file, archiving it first."""
        validate_sop_id(sop_id)
        path = self.sop_dir / f"{sop_id}.yaml"
        if path.exists():
            self._archive_file(sop_id, path)
            path.unlink()
            logger.info(f"Deleted SOP: {sop_id}")
            return True
        return False

    def _parse_definition(self, data: dict) -> SopDefinition:
        """Parse raw YAML dict into SopDefinition."""
        steps = []
        for s in data.get("steps", []):
            rule_data = s.get("rule", {})
            step = SopStep(
                step_id=s["step_id"],
                name=s["name"],
                description=s.get("description", ""),
                order=s.get("order", 0),
                estimated_duration=s.get("estimated_duration", 0),
                timeout=s.get("timeout", 300),
                is_optional=s.get("is_optional", False),
                rule=StepRule(
                    expected_objects=rule_data.get("expected_objects", []),
                    expected_gestures=rule_data.get("expected_gestures", []),
                    expected_actions=rule_data.get("expected_actions", []),
                    min_confidence=rule_data.get("min_confidence", 0.5),
                    required_count=rule_data.get("required_count", 1),
                    confirm_frames=rule_data.get(
                        "confirm_frames",
                        settings.default_confirm_frames,
                    ),
                ),
            )
            steps.append(step)

        return SopDefinition(
            sop_id=data["sop_id"],
            name=data["name"],
            version=data.get("version", "1.0"),
            description=data.get("description", ""),
            steps=steps,
            max_total_duration=data.get("max_total_duration", 3600),
        )
