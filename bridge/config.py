"""Bridge configuration loaded from YAML with environment overrides."""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path

import yaml

from bridge.core import MappingRule, TagTarget


@dataclass
class BridgeConfig:
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    mqtt_topic: str = "ai-sop/events"
    mqtt_client_id: str = "ai-sop-bridge"
    mqtt_clean_session: bool = False
    mqtt_username: str = ""
    mqtt_password: str = ""
    backend_url: str = "http://localhost:8000"
    ack_token: str = ""
    ack_timeout_seconds: float = 5.0
    max_write_attempts: int = 3
    opcua_endpoint: str = ""
    opcua_write_node: str = ""
    opcua_ack_node: str = ""
    modbus_host: str = ""
    modbus_port: int = 502
    modbus_unit: int = 1
    modbus_write_register: int | None = None
    modbus_ack_register: int | None = None
    state_path: str = "bridge/bridge-state.db"
    rules: list[MappingRule] = field(default_factory=list)


def _env_or(name: str, fallback):
    value = os.environ.get(name)
    return fallback if value in (None, "") else value


def load_config(path: str | Path | None = None) -> BridgeConfig:
    """Load bridge YAML; ``BRIDGE_CONFIG`` and token env vars override."""
    config_path = Path(
        path or os.environ.get("BRIDGE_CONFIG", "bridge/config.yaml")
    )
    data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}

    mqtt = data.get("mqtt") or {}
    backend = data.get("backend") or {}
    opcua = data.get("opcua") or {}
    modbus = data.get("modbus") or {}

    config = BridgeConfig(
        mqtt_host=os.environ.get(
            "BRIDGE_MQTT_HOST",
            mqtt.get("host", "localhost"),
        ),
        mqtt_port=int(os.environ.get(
            "BRIDGE_MQTT_PORT",
            mqtt.get("port", 1883),
        )),
        mqtt_topic=os.environ.get(
            "BRIDGE_MQTT_TOPIC",
            mqtt.get("topic", "ai-sop/events"),
        ),
        mqtt_client_id=mqtt.get("client_id", "ai-sop-bridge"),
        mqtt_clean_session=bool(mqtt.get("clean_session", False)),
        mqtt_username=_env_or(
            "BRIDGE_MQTT_USERNAME",
            mqtt.get("username", ""),
        ),
        mqtt_password=_env_or(
            "BRIDGE_MQTT_PASSWORD",
            mqtt.get("password", ""),
        ),
        backend_url=os.environ.get(
            "BRIDGE_BACKEND_URL",
            backend.get("url", "http://localhost:8000"),
        ),
        ack_token=os.environ.get(
            "BRIDGE_ACK_TOKEN", backend.get("ack_token", "")
        ),
        ack_timeout_seconds=float(
            data.get("ack_timeout_seconds", 5.0)
        ),
        max_write_attempts=int(data.get("max_write_attempts", 3)),
        opcua_endpoint=_env_or(
            "BRIDGE_OPCUA_ENDPOINT",
            opcua.get("endpoint", ""),
        ),
        opcua_write_node=_env_or(
            "BRIDGE_OPCUA_WRITE_NODE",
            opcua.get("write_node", ""),
        ),
        opcua_ack_node=_env_or(
            "BRIDGE_OPCUA_ACK_NODE",
            opcua.get("ack_node", ""),
        ),
        modbus_host=_env_or("BRIDGE_MODBUS_HOST", modbus.get("host", "")),
        modbus_port=int(_env_or(
            "BRIDGE_MODBUS_PORT",
            modbus.get("port", 502),
        )),
        modbus_unit=int(_env_or(
            "BRIDGE_MODBUS_UNIT",
            modbus.get("unit", 1),
        )),
        modbus_write_register=_env_or(
            "BRIDGE_MODBUS_WRITE_REGISTER",
            modbus.get("write_register"),
        ),
        modbus_ack_register=_env_or(
            "BRIDGE_MODBUS_ACK_REGISTER",
            modbus.get("ack_register"),
        ),
        state_path=os.environ.get(
            "BRIDGE_STATE_PATH",
            data.get("state_path", "bridge/bridge-state.db"),
        ),
    )

    config.rules = [
        _build_rule(item, config)
        for item in (data.get("mappings") or [])
    ]
    return config


def _build_rule(item: dict, config: BridgeConfig) -> MappingRule:
    kind = str(item.get("target", "")).lower()
    if kind == "opcua":
        write = item.get("write") or config.opcua_write_node
        ack = item.get("ack") or config.opcua_ack_node or None
        if not write:
            raise ValueError("OPC UA mapping requires a write node")
        target = TagTarget("opcua", write, ack)
    elif kind == "modbus":
        write = item.get("write_register", config.modbus_write_register)
        ack = item.get("ack_register", config.modbus_ack_register)
        if write is None:
            raise ValueError("Modbus mapping requires a write register")
        target = TagTarget("modbus", int(write), ack)
    else:
        raise ValueError(f"Unsupported mapping target: {kind}")

    statuses = item.get("statuses")
    return MappingRule(
        sop_id=item.get("sop_id", "*"),
        step_id=item.get("step_id", "*"),
        statuses=tuple(statuses) if statuses else None,
        target=TagTarget(
            target.kind,
            target.write,
            target.ack,
            ack_mode=item.get("ack_mode", "level"),
        ),
    )
