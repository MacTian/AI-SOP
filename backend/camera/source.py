"""Camera source parsing and display-safe labels."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse, urlunparse

from backend.camera.presets import VENDOR_SCHEMES, build_rtsp_url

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
        scheme = parsed.scheme.lower()
        if scheme in VENDOR_SCHEMES:
            open_value = _vendor_rtsp_url(scheme, parsed)
            return cls(
                raw=raw,
                kind="stream",
                open_value=open_value,
                label=f"stream:{_safe_url(open_value)}",
            )
        if scheme in _STREAM_SCHEMES:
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


def _vendor_rtsp_url(scheme: str, parsed) -> str:
    """Expand a vendor URI (vendor://user:pass@host/channel/profile)."""
    if parsed.query or parsed.fragment:
        raise ValueError(
            "Vendor camera URLs do not accept query strings or fragments"
        )

    segments = [segment for segment in parsed.path.split("/") if segment]
    if len(segments) > 2:
        raise ValueError("Vendor camera URL path must be /channel[/profile]")

    channel = segments[0] if segments else 1
    profile = segments[1] if len(segments) == 2 else "main"
    if segments:
        try:
            channel = int(channel)
        except ValueError as exc:
            raise ValueError(f"Invalid camera channel: {channel}") from exc

    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError(f"Invalid camera port: {parsed.port}") from exc

    return build_rtsp_url(
        scheme,
        parsed.hostname or "",
        port=port,
        channel=channel,
        profile=profile,
        username=unquote(parsed.username or ""),
        password=unquote(parsed.password or ""),
    )


def _safe_url(raw: str) -> str:
    """Remove user info from a URL before using it in logs or API labels."""
    parsed = urlparse(raw)
    host = parsed.hostname or ""
    if parsed.port:
        host = f"{host}:{parsed.port}"
    return urlunparse(parsed._replace(netloc=host))
