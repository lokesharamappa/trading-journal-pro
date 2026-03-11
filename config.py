"""
Configuration management for Trading Journal.
Stores and loads API credentials securely using a local YAML file.
"""

import os

import yaml

CONFIG_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(CONFIG_DIR, "credentials.yaml")

DEFAULT_CONFIG = {
    "zerodha": {
        "api_key": "",
        "api_secret": "",
        "access_token": "",
        "user_id": "",
        "password": "",
        "totp_secret": "",
        "enabled": False,
    },
    "dhan": {
        "client_id": "",
        "access_token": "",
        "enabled": False,
    },
    "settings": {
        "default_capital": 2500000,
        "default_broker": "zerodha",
        "theme": "dark",
    },
}


def load_config() -> dict:
    """Load config from YAML file, or return defaults."""
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE) as f:
            cfg = yaml.safe_load(f) or {}
        # Merge with defaults for any missing keys
        for section, defaults in DEFAULT_CONFIG.items():
            if section not in cfg:
                cfg[section] = defaults
            elif isinstance(defaults, dict):
                for k, v in defaults.items():
                    if k not in cfg[section]:
                        cfg[section][k] = v
        return cfg
    return DEFAULT_CONFIG.copy()


def save_config(cfg: dict) -> None:
    """Save config to YAML file."""
    with open(CONFIG_FILE, "w") as f:
        yaml.dump(cfg, f, default_flow_style=False)


def get_zerodha_creds(cfg: dict | None = None) -> dict:
    cfg = cfg or load_config()
    return cfg.get("zerodha", {})


def get_dhan_creds(cfg: dict | None = None) -> dict:
    cfg = cfg or load_config()
    return cfg.get("dhan", {})


def is_zerodha_configured(cfg: dict | None = None) -> bool:
    creds = get_zerodha_creds(cfg)
    return bool(creds.get("api_key") and creds.get("access_token") and creds.get("enabled"))


def is_dhan_configured(cfg: dict | None = None) -> bool:
    creds = get_dhan_creds(cfg)
    return bool(creds.get("client_id") and creds.get("access_token") and creds.get("enabled"))
