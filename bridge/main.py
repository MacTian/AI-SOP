"""MQTT → OPC UA / Modbus bridge entry point."""

from __future__ import annotations

import json
import logging
import time
import urllib.request

from bridge.clients import ModbusTagClient, OpcUaTagClient
from bridge.config import load_config
from bridge.core import BridgeProcessor, required_transports
from bridge.notifier import HttpAckNotifier
from bridge.state import BridgeStateStore

logger = logging.getLogger(__name__)


def build_processor(config) -> BridgeProcessor:
    clients: dict[str, object] = {}
    required = required_transports(config.rules)

    if "opcua" in required and not config.opcua_endpoint:
        raise ValueError(
            "An OPC UA mapping is configured but opcua.endpoint is empty"
        )
    if "modbus" in required and not config.modbus_host:
        raise ValueError(
            "A Modbus mapping is configured but modbus.host is empty"
        )

    if "opcua" in required:
        opcua = OpcUaTagClient(config.opcua_endpoint)
        opcua.connect()
        clients["opcua"] = opcua

    if "modbus" in required:
        modbus = ModbusTagClient(
            config.modbus_host,
            port=config.modbus_port,
            unit=config.modbus_unit,
        )
        modbus.connect()
        clients["modbus"] = modbus

    notifier = HttpAckNotifier(
        config.backend_url,
        token=config.ack_token,
    )
    state_store = BridgeStateStore(config.state_path)
    return BridgeProcessor(
        config.rules,
        clients,
        notifier,
        ack_timeout_seconds=config.ack_timeout_seconds,
        max_write_attempts=config.max_write_attempts,
        state_store=state_store,
    )


def is_sop_event_envelope(envelope: object) -> bool:
    """Accept only SOP events, not alerts sharing the monitor topic."""
    return bool(
        isinstance(envelope, dict)
        and envelope.get("event_type") == "sop_event"
        and isinstance(envelope.get("payload"), dict)
    )


def create_mqtt_client(config):
    """Create a paho-mqtt v2 client with explicit callback API version."""
    import paho.mqtt.client as mqtt

    return mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=config.mqtt_client_id,
        clean_session=config.mqtt_clean_session,
    )


def send_bridge_heartbeat(config, opener=None):
    """Best-effort liveness callback to the monitor's integration API."""
    opener = opener or urllib.request.urlopen
    body = json.dumps({
        "consumer_id": config.mqtt_client_id,
        "role": "sop_event",
        "mqtt_topic": config.mqtt_topic,
        "mappings": len(config.rules),
    }).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if config.ack_token:
        headers["X-AI-SOP-Ack-Token"] = config.ack_token
    request = urllib.request.Request(
        f"{config.backend_url.rstrip('/')}/api/integrations/bridge/heartbeat",
        data=body,
        headers=headers,
        method="POST",
    )
    with opener(request, timeout=3) as response:
        return 200 <= int(getattr(response, "status", 0)) < 300


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    config = load_config()
    processor = build_processor(config)

    client = create_mqtt_client(config)
    if config.mqtt_username:
        client.username_pw_set(
            config.mqtt_username, config.mqtt_password or ""
        )

    def on_message(_client, _userdata, message):
        try:
            envelope = json.loads(message.payload.decode("utf-8"))
            if not is_sop_event_envelope(envelope):
                logger.debug("Ignoring non-SOP event on shared MQTT topic")
                return
            payload = envelope.get("payload")
            accepted = processor.handle_event(payload)
            if accepted:
                logger.info(
                    f"Wrote tag for event {payload.get('event_id')}"
                )
        except Exception:
            logger.exception("Failed to process bridge event")

    client.on_message = on_message
    client.connect(config.mqtt_host, config.mqtt_port)
    client.subscribe(config.mqtt_topic, qos=1)
    client.loop_start()

    logger.info(
        f"Bridge listening on {config.mqtt_host}:{config.mqtt_port} "
        f"topic={config.mqtt_topic}"
    )
    last_heartbeat = 0.0
    try:
        while True:
            now = time.monotonic()
            if now - last_heartbeat >= 10.0:
                try:
                    send_bridge_heartbeat(config)
                    last_heartbeat = now
                except Exception as exc:
                    logger.warning("Bridge heartbeat failed: %s", exc)
            processor.tick()
            time.sleep(1.0)
    except KeyboardInterrupt:
        logger.info("Bridge stopping")
    finally:
        client.loop_stop()
        client.disconnect()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
