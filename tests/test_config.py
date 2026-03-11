"""Tests for config.py — YAML credential management."""

import pytest
import yaml

from config import (
    get_dhan_creds,
    get_zerodha_creds,
    is_dhan_configured,
    is_zerodha_configured,
    load_config,
    save_config,
)


class TestLoadConfig:

    @pytest.mark.unit
    def test_returns_defaults_when_no_file(self, tmp_config):
        cfg = load_config()
        assert "zerodha" in cfg
        assert "dhan" in cfg
        assert "settings" in cfg

    @pytest.mark.unit
    def test_loads_existing_file(self, tmp_config):
        data = {"zerodha": {"api_key": "test_key", "enabled": True},
                "dhan": {"client_id": "D1", "enabled": False},
                "settings": {"default_capital": 100000}}
        with open(str(tmp_config), "w") as f:
            yaml.dump(data, f)
        cfg = load_config()
        assert cfg["zerodha"]["api_key"] == "test_key"

    @pytest.mark.unit
    def test_merges_missing_keys(self, tmp_config):
        """Existing file missing some keys should get defaults filled in."""
        data = {"zerodha": {"api_key": "test_key"}}
        with open(str(tmp_config), "w") as f:
            yaml.dump(data, f)
        cfg = load_config()
        assert "enabled" in cfg["zerodha"]  # merged from defaults
        assert "dhan" in cfg  # missing section added


class TestSaveConfig:

    @pytest.mark.unit
    def test_round_trip(self, tmp_config):
        cfg = {"zerodha": {"api_key": "roundtrip"}, "dhan": {}, "settings": {}}
        save_config(cfg)
        with open(str(tmp_config)) as f:
            loaded = yaml.safe_load(f)
        assert loaded["zerodha"]["api_key"] == "roundtrip"


class TestCredentialHelpers:

    @pytest.mark.unit
    def test_get_zerodha_creds(self):
        cfg = {"zerodha": {"api_key": "KEY1"}, "dhan": {}}
        creds = get_zerodha_creds(cfg)
        assert creds["api_key"] == "KEY1"

    @pytest.mark.unit
    def test_get_dhan_creds(self):
        cfg = {"zerodha": {}, "dhan": {"client_id": "DH1"}}
        creds = get_dhan_creds(cfg)
        assert creds["client_id"] == "DH1"


class TestIsConfigured:

    @pytest.mark.unit
    def test_zerodha_configured(self):
        cfg = {"zerodha": {"api_key": "K", "access_token": "T", "enabled": True}}
        assert is_zerodha_configured(cfg) is True

    @pytest.mark.unit
    def test_zerodha_not_configured_missing_key(self):
        cfg = {"zerodha": {"api_key": "", "access_token": "T", "enabled": True}}
        assert is_zerodha_configured(cfg) is False

    @pytest.mark.unit
    def test_zerodha_not_configured_disabled(self):
        cfg = {"zerodha": {"api_key": "K", "access_token": "T", "enabled": False}}
        assert is_zerodha_configured(cfg) is False

    @pytest.mark.unit
    def test_dhan_configured(self):
        cfg = {"dhan": {"client_id": "C", "access_token": "T", "enabled": True}}
        assert is_dhan_configured(cfg) is True

    @pytest.mark.unit
    def test_dhan_not_configured(self):
        cfg = {"dhan": {"client_id": "", "access_token": "T", "enabled": True}}
        assert is_dhan_configured(cfg) is False
