"""Thin OPC UA and Modbus TCP tag clients.

Dependencies are imported lazily so the bridge core and tests run without the
industrial protocol packages installed.
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


class OpcUaTagClient:
    def __init__(self, endpoint: str):
        self.endpoint = endpoint
        self._client = None

    def connect(self) -> None:
        from asyncua.sync import Client

        client = Client(self.endpoint)
        client.connect()
        self._client = client
        logger.info(f"OPC UA connected: {self.endpoint}")

    def write(self, node_id: str, value: int) -> None:
        self._ensure_connected()
        self._client.get_node(node_id).write_value(int(value))

    def read(self, node_id: str) -> bool:
        self._ensure_connected()
        return bool(self._client.get_node(node_id).read_value())

    def close(self) -> None:
        if self._client is not None:
            try:
                self._client.disconnect()
            finally:
                self._client = None

    def _ensure_connected(self):
        if self._client is None:
            self.connect()


class ModbusTagClient:
    def __init__(self, host: str, port: int = 502, unit: int = 1):
        self.host = host
        self.port = port
        self.unit = unit
        self._client = None

    def connect(self) -> None:
        from pymodbus.client import ModbusTcpClient

        client = ModbusTcpClient(self.host, port=self.port)
        if not client.connect():
            raise ConnectionError(
                f"Cannot connect to Modbus server {self.host}:{self.port}"
            )
        self._client = client
        logger.info(f"Modbus TCP connected: {self.host}:{self.port}")

    def write(self, address: int, value: int) -> None:
        self._ensure_connected()
        address = int(address)
        value = int(value)
        try:
            try:
                response = self._client.write_register(
                    address,
                    value,
                    slave=self.unit,
                )
            except TypeError:
                # pymodbus >= 3.7 renamed the keyword.
                response = self._client.write_register(
                    address,
                    value,
                    device_id=self.unit,
                )
        except Exception:
            self._disconnect()
            raise
        if (
            response is not None
            and hasattr(response, "isError")
            and response.isError()
        ):
            self._disconnect()
            raise RuntimeError(
                f"Modbus write failed at address {address}"
            )

    def read(self, address: int) -> bool:
        self._ensure_connected()
        address = int(address)
        try:
            response = self._client.read_holding_registers(
                address, count=1, slave=self.unit
            )
        except TypeError:
            response = self._client.read_holding_registers(
                address, count=1, device_id=self.unit
            )
        if response.isError():
            return False
        return bool(response.registers[0])

    def close(self) -> None:
        if self._client is not None:
            try:
                self._client.close()
            finally:
                self._client = None

    def _ensure_connected(self):
        if self._client is None:
            self.connect()

    def _disconnect(self):
        client, self._client = self._client, None
        if client is not None:
            try:
                client.close()
            except Exception:
                pass
