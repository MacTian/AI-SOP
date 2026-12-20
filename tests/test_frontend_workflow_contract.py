"""Operator workflow and dev-ergonomics contracts for the Vue shell."""

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend" / "src"


def _read(relative):
    return (FRONTEND / relative).read_text(encoding="utf-8")


def test_websocket_connection_is_owned_by_app_shell_only():
    app = _read("App.vue")
    dashboard = _read("views/Dashboard.vue")
    composable = _read("composables/useWebSocket.js")

    assert "useWebSocket()" in app
    assert "useWebSocket" not in dashboard
    assert "store.handleWsMessage(msg)" in app
    assert "function reconnect()" in composable
    assert "onUnmounted(disconnect)" in composable


def test_live_alert_toast_uses_live_event_signal_and_cleans_resources():
    store = _read("stores/monitor.js")
    toast = _read("components/AlertToast.vue")

    assert "lastIncomingAlert" in store
    assert "alerts.value = [msg.payload, ...alerts.value]" in store
    assert "store.lastIncomingAlert" in toast
    assert "store.alerts" not in toast
    assert "deep: true" not in toast
    assert "dismissTimers" in toast
    assert "removeEventListener('pointerdown', unlockAudio)" in toast
    assert 'aria-live="polite"' in toast


def test_model_download_uses_authenticated_blob_request():
    source = _read("views/ModelTraining.vue")

    assert "window.open('/api/training/yolo/download'" not in source
    assert "responseType: 'blob'" in source
    assert "URL.createObjectURL(response.data)" in source
    assert "URL.revokeObjectURL(url)" in source


def test_history_surfaces_load_errors_and_labeling_warns_before_unload():
    history = _read("views/History.vue")
    labeling = _read("views/Labeling.vue")

    assert "fetchError" in history
    assert 'role="alert"' in history
    assert "records.value = []\n  }\n}" not in history
    assert "path.split(/[\\\\/]/)" in history
    assert "handleBeforeUnload" in labeling
    assert "addEventListener('beforeunload',handleBeforeUnload)" in labeling
    assert "removeEventListener('beforeunload',handleBeforeUnload)" in labeling
    assert "addEventListener('resize',handleResize)" in labeling


def test_training_views_restore_state_and_clear_timers():
    training = _read("views/Training.vue")
    model_training = _read("views/ModelTraining.vue")

    assert "trainingStatus.value.status === 'recording'" in training
    assert "trainingStatus.value.status === 'ready'" in training
    assert "clearTrainingTimers()" in training
    assert "await pollStatus()" in model_training
    assert "if (!pollInterval) startPolling()" in model_training
    assert "isTraining.value = false\n    stopPolling()" in model_training


def test_dev_scripts_use_repo_root_and_configurable_proxy():
    run_dev = (ROOT / "scripts" / "run_dev.sh").read_text(encoding="utf-8")
    run_all = (ROOT / "scripts" / "run_all.sh").read_text(encoding="utf-8")
    vite = (ROOT / "frontend" / "vite.config.js").read_text(encoding="utf-8")

    assert '$SCRIPT_DIR/....' not in run_dev
    assert '$SCRIPT_DIR/...' not in run_all
    assert '"$SCRIPT_DIR/.."' in run_dev
    assert '"$SCRIPT_DIR/.."' in run_all
    assert "VITE_API_PROXY_TARGET" in vite
    assert "172.28.16.1" not in vite


def test_bridge_env_overrides_credentials_and_endpoints(
    tmp_path,
    monkeypatch,
):
    from bridge.config import load_config

    config_path = tmp_path / "bridge.yaml"
    config_path.write_text(
        "\n".join([
            "mqtt:",
            "  host: localhost",
            "  username: yaml-user",
            "  password: yaml-pass",
            "backend:",
            "  url: http://localhost:8000",
            "opcua:",
            "  endpoint: opc.tcp://yaml:4840",
            "  write_node: ns=2;s=YAML_WRITE",
            "  ack_node: ns=2;s=YAML_ACK",
            "modbus:",
            "  host: ''",
            "  write_register: 100",
            "mappings: []",
        ]),
        encoding="utf-8",
    )
    monkeypatch.setenv("BRIDGE_MQTT_USERNAME", "env-user")
    monkeypatch.setenv("BRIDGE_MQTT_PASSWORD", "env-pass")
    monkeypatch.setenv("BRIDGE_OPCUA_ENDPOINT", "opc.tcp://plc:4840")
    monkeypatch.setenv("BRIDGE_MODBUS_WRITE_REGISTER", "250")

    config = load_config(config_path)

    assert config.mqtt_username == "env-user"
    assert config.mqtt_password == "env-pass"
    assert config.opcua_endpoint == "opc.tcp://plc:4840"
    assert config.modbus_write_register == "250"


def test_compose_bridge_uses_read_only_example_and_env_wiring():
    import yaml

    compose = yaml.safe_load(
        (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    )
    bridge = compose["services"]["sop-bridge"]
    env = bridge["environment"]

    assert env["BRIDGE_CONFIG"] == "/app/bridge/config.example.yaml"
    assert "BRIDGE_MQTT_USERNAME" in env
    assert "BRIDGE_OPCUA_ENDPOINT" in env
    assert "BRIDGE_MODBUS_WRITE_REGISTER" in env
    assert (
        "./bridge/config.example.yaml:/app/bridge/config.example.yaml:ro"
        in bridge["volumes"]
    )
