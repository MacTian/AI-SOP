"""Camera source parsing and display-safe labels."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse, urlunparse


_STREAM_SCHEMES = {"http", "https", "rtsp", "rtsps"}


@dataclass(frozen=True)
class CameraSource:
    """Normalized camera input for OpenCV VideoCapture."""

    raw: str
    kind: str
    open_value: int | str
    label: str

    @classmethod
    def parse(cls, value: int | str | "CameraSource") -> "CameraSource":
        """Parse a device index, stream URL, or video path."""
        if isinstance(value, cls):
            return value

        raw = str(value).strip()
        if not raw:
            raise ValueError("Camera source cannot be empty")

        try:
            device_index = int(raw)
        except ValueError:
            device_index = None

        if device_index is not None:
            if device_index < 0:
                raise ValueError("Camera device index must be non-negative")
            return cls(
                raw=raw,
                kind="device",
                open_value=device_index,
                label=f"device:{device_index}",
            )

        parsed = urlparse(raw)
        if parsed.scheme.lower() in _STREAM_SCHEMES:
            return cls(
                raw=raw,
                kind="stream",
                open_value=raw,
                label=f"stream:{_safe_url(raw)}",
            )

        return cls(
            raw=raw,
            kind="file",
            open_value=str(Path(raw)),
            label=f"file:{raw}",
        )


def _safe_url(raw: str) -> str:
    """Remove user info from a URL before using it in logs or API labels."""
    parsed = urlparse(raw)
    host = parsed.hostname or ""
    if parsed.port:
        host = f"{host}:{parsed.port}"
    return urlunparse(parsed._replace(netloc=host))
