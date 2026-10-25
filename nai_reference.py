"""Request-local workflow selection for NAI image character references."""

from pathlib import Path
from typing import Any


def nai_reference_config(config: dict[str, Any]) -> dict[str, Any]:
    return {
        **config,
        "custom_workflow_enabled": True,
        "custom_workflow_path": str(Path(__file__).with_name("nai_reference_api.json")),
        "custom_workflow_override_parameters": False,
    }
