"""Vendor RTSP URL presets for common industrial cameras.

The preset table is the single source of truth for vendor-specific stream
paths. ``CameraSource`` converts a vendor URI such as
``hikvision://user:pass@host/channel/profile`` into a standard RTSP URL so the
capture layer stays vendor-agnostic.
"""

from __future__ import annotations

from urllib.parse import quote

VENDOR_SCHEMES = frozenset({"hikvision", "dahua", "hikrobot"})
DEFAULT_RTSP_PORT = 554

_VALID_PROFILES = {"main", "sub"}


def build_rtsp_url(
    vendor: str,
    host: str,
    *,
    port: int | None = None,
    channel: int = 1,
    profile: str = "main",
    username: str = "",
    password: str = "",
) -> str:
    """Build a vendor RTSP URL from structured components.

    ``channel`` is a 1-based camera/NVR channel. ``profile`` is ``main`` or
    ``sub``. Hikvision/Hikrobot use ``/Streaming/Channels/{channel}0{1|2}``;
    Dahua uses ``/cam/realmonitor?channel={channel}&subtype={0|1}``.
    """
    vendor = str(vendor).strip().lower()
    if vendor not in VENDOR_SCHEMES:
        raise ValueError(f"Unsupported camera vendor: {vendor}")

    host = str(host).strip()
    if not host:
        raise ValueError("Camera host is required")

    try:
        channel = int(channel)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Camera channel must be an integer: {channel}") from exc
    if channel < 1:
        raise ValueError(f"Camera channel must be >= 1: {channel}")

    profile = str(profile).strip().lower()
    if profile not in _VALID_PROFILES:
        raise ValueError(f"Camera profile must be 'main' or 'sub': {profile}")

    if port in (None, ""):
        port = DEFAULT_RTSP_PORT
    try:
        port = int(port)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Camera port must be an integer: {port}") from exc
    if not 1 <= port <= 65535:
        raise ValueError(f"Camera port out of range: {port}")

    if vendor in {"hikvision", "hikrobot"}:
        # Hikrobot industrial cameras commonly use the Hikvision OEM layout;
        # verify per model/firmware before deployment.
        stream = f"{channel}01" if profile == "main" else f"{channel}02"
        path = f"/Streaming/Channels/{stream}"
    else:  # dahua
        subtype = 0 if profile == "main" else 1
        path = f"/cam/realmonitor?channel={channel}&subtype={subtype}"

    userinfo = ""
    if username:
        userinfo = quote(str(username), safe="")
        if password:
            userinfo += ":" + quote(str(password), safe="")
        userinfo += "@"

    return f"rtsp://{userinfo}{host}:{port}{path}"
