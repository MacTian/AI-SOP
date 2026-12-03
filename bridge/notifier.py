"""HTTP acknowledgement notifier for the AI-SOP backend."""

from __future__ import annotations

import json
from urllib.request import Request, urlopen


class HttpAckNotifier:
    """POST ack/timeout results to ``/api/integrations/acks``."""

    def __init__(
        self,
        base_url: str,
        token: str = "",
        timeout: float = 5.0,
        opener=urlopen,
    ):
        self.url = base_url.rstrip("/") + "/api/integrations/acks"
        self.token = token
        self.timeout = timeout
        self._opener = opener

    def post_ack(
        self,
        event_id: str,
        sink: str,
        status: str,
        detail: dict | None = None,
    ) -> None:
        body = json.dumps({
            "event_id": event_id,
            "sink": sink,
            "status": status,
            "detail": detail or {},
        }).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["X-AI-SOP-Ack-Token"] = self.token

        request = Request(
            self.url, data=body, headers=headers, method="POST"
        )
        with self._opener(request, timeout=self.timeout) as response:
            response.read()
