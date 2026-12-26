import importlib

import pytest

LAYERS = ["adapters", "api", "apps", "core", "observability", "ports", "runtime"]


@pytest.mark.parametrize("layer", LAYERS)
def test_layer_imports_and_states_its_job(layer: str) -> None:
    module = importlib.import_module(f"agentcloud.{layer}")

    assert module.__doc__, f"{layer} needs a one-line docstring"
