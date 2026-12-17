"""Tests against a real Home Assistant (pytest-homeassistant-custom-component)."""

from unittest.mock import patch

import pytest

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components/ from this repository."""
    return


@pytest.fixture(autouse=True)
def no_bluetooth():
    """No controllers in Bluetooth range during the config flow tests."""
    with patch(
        "custom_components.inkbird_smoker.config_flow.async_discovered_service_info",
        return_value=[],
    ):
        yield
