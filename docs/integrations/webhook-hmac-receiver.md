# Webhook 接收端最小示例（HMAC-SHA256 校验）

AI-SOP 的 `SOP_WEBHOOK_URL` 会把 SOP 事件以 JSON POST 到接收端，并附带
`X-AI-SOP-Event` 与 `X-AI-SOP-Signature` 请求头。本文提供一个仅依赖 Python
标准库的最小接收端示例，可直接运行并用于联调。

> **非安全联锁**：该示例仅用于事件通知与集成演示，不构成安全联锁，不能替代
> PLC 安全回路、急停或经过认证的安全控制。生产网络请通过 HTTPS 反向代理暴露
> 接收端。

## 协议约定

与 `backend/integrations/events.py` 中的 `WebhookSink` 保持一致：

| 项目 | 约定 |
|---|---|
| 方法/内容 | `POST`，`Content-Type: application/json` |
| 签名密钥 | `SOP_WEBHOOK_SECRET`（与接收端共享） |
| 签名算法 | `HMAC-SHA256(secret, 原始请求体字节)` |
| 签名请求头 | `X-AI-SOP-Signature: sha256=<hex>` |
| 事件类型头 | `X-AI-SOP-Event: <event_type>` |
| 请求体信封 | `{"event_id","event_type","source","timestamp","payload"}` |

注意：

- 必须对**原始请求体字节**计算 HMAC，不要先重新序列化 JSON。
- 校验失败返回 `401`，校验成功返回 `2xx`；返回 `4xx/5xx` 会触发 AI-SOP 的
  指数退避重试，超过次数后进入死信（dead letter）。
- 重试可能复用同一个 `event_id`，接收端应把 `event_id` 当作幂等键去重。

## 最小接收端（`receiver.py`）

```python
#!/usr/bin/env python3
"""Minimal AI-SOP webhook receiver with HMAC-SHA256 verification (stdlib only)."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_BODY_BYTES = 1 * 1024 * 1024


def _secret() -> bytes:
    value = os.environ.get("SOP_WEBHOOK_SECRET", "")
    if not value:
        sys.exit("SOP_WEBHOOK_SECRET must be set")
    return value.encode("utf-8")


SECRET = _secret()


class WebhookHandler(BaseHTTPRequestHandler):
    server_version = "AI-SOP-Webhook-Receiver/1.0"

    def _respond(self, status: int, body: dict) -> None:
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self) -> None:  # noqa: N802
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if length < 0 or length > MAX_BODY_BYTES:
            self._respond(400, {"error": "invalid content length"})
            return

        body = self.rfile.read(length)
        supplied = self.headers.get("X-AI-SOP-Signature", "")
        # 对原始请求体计算 HMAC-SHA256，并使用常量时间比较，避免时序侧信道。
        expected = (
            "sha256="
            + hmac.new(SECRET, body, hashlib.sha256).hexdigest()
        )
        if not hmac.compare_digest(supplied, expected):
            self._respond(401, {"error": "invalid signature"})
            return

        try:
            envelope = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._respond(400, {"error": "invalid json"})
            return

        event_header = self.headers.get("X-AI-SOP-Event", "")
        payload = envelope.get("payload") or {}
        print(
            f"[webhook] event={event_header} "
            f"event_id={envelope.get('event_id', '')} "
            f"type={envelope.get('event_type', '')} "
            f"sop={payload.get('sop_id', '')} "
            f"step={payload.get('step_id', '')} "
            f"status={payload.get('status', '')}",
            flush=True,
        )
        self._respond(200, {"status": "ok", "event_id": envelope.get("event_id")})

    def log_message(self, fmt: str, *args) -> None:
        return


if __name__ == "__main__":
    host = os.environ.get("WEBHOOK_HOST", "127.0.0.1")
    port = int(os.environ.get("WEBHOOK_PORT", "9000"))
    print(f"listening on http://{host}:{port}/webhook", flush=True)
    ThreadingHTTPServer((host, port), WebhookHandler).serve_forever()
```

## 启动与配置

1. 保存示例代码为 `receiver.py`，启动接收端：

   ```bash
   export SOP_WEBHOOK_SECRET='change-me-shared-secret'
   export WEBHOOK_HOST=0.0.0.0
   export WEBHOOK_PORT=9000
   python3 receiver.py
   ```

   密钥仅用于本地联调；请替换为随机强密钥，不要提交到仓库或写入日志。

2. 在 AI-SOP 侧配置同一个地址与密钥（然后重启服务）：

   ```bash
   export SOP_WEBHOOK_URL=http://127.0.0.1:9000/webhook
   export SOP_WEBHOOK_SECRET='change-me-shared-secret'
   ```

   如果 AI-SOP 运行在 Docker Compose 内，接收端在宿主机上时通常使用
   `SOP_WEBHOOK_URL=http://host.docker.internal:9000/webhook`，并让接收端监听
   `0.0.0.0` 且在防火墙/网络策略中只允许监控服务访问。

## 使用 `curl` 自测

以下 `BODY` 与请求头格式与 `WebhookSink` 发送的信封一致；`openssl dgst` 对原始
字符串计算 HMAC，请保证 `BODY` 在签名与发送之间逐字节一致：

```bash
BODY='{"event_id":"test-1","event_type":"sop_event","source":"ai-sop-monitor","timestamp":"2026-01-01T00:00:00+00:00","payload":{"event_id":"test-1","sop_id":"cable_assembly","step_id":"pick_harness","step_name":"取线束","status":"completed","confidence":0.95}}'
SIG=$(printf '%s' "$BODY" | openssl dgst -sha256 -hmac "$SOP_WEBHOOK_SECRET" -hex | sed 's/^.* //')

curl -i -X POST http://127.0.0.1:9000/webhook \
  -H 'Content-Type: application/json' \
  -H 'X-AI-SOP-Event: sop_event' \
  -H "X-AI-SOP-Signature: sha256=$SIG" \
  --data-raw "$BODY"
```

预期响应：`HTTP/1.0 200 OK`，响应体 `{"status": "ok", "event_id": "test-1"}`，
接收端终端打印 `[webhook] event=sop_event event_id=test-1 ...`。

用错误签名自测（应返回 `401`）：

```bash
curl -i -X POST http://127.0.0.1:9000/webhook \
  -H 'Content-Type: application/json' \
  -H 'X-AI-SOP-Event: sop_event' \
  -H 'X-AI-SOP-Signature: sha256=deadbeef' \
  --data-raw "$BODY"
```

## 接入检查清单

- [ ] 接收端与 AI-SOP 使用同一个 `SOP_WEBHOOK_SECRET`（不同环境使用不同密钥）。
- [ ] 校验失败返回 `401`，成功返回 `2xx`，并对 5xx 有重试/告警。
- [ ] 使用 `event_id` 做幂等去重，避免重试造成重复业务动作。
- [ ] 接收端不把密钥写入日志；对外暴露时启用 HTTPS 与访问控制。
- [ ] 明确这只是事件通知链路，不承担安全联锁职责。
