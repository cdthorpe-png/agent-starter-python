import importlib.util
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "network_widget.py"
SPEC = importlib.util.spec_from_file_location("network_widget", SCRIPT_PATH)
assert SPEC is not None and SPEC.loader is not None
network_widget = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(network_widget)


def test_network_widget_script_loads_network_tools() -> None:
    assert network_widget.network_tools is not None


def test_network_widget_has_expected_class() -> None:
    assert hasattr(network_widget, "NetworkWidget")
