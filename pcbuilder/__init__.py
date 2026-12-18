"""Reads private settings from .env (never committed) into the environment."""
import os
from pathlib import Path

_env = Path(__file__).resolve().parent.parent / ".env"
if _env.exists():
    for _line in _env.read_text(encoding="utf-8").splitlines():
        _name, _equals, _value = _line.partition("=")
        if _equals and not _name.strip().startswith("#"):
            os.environ.setdefault(_name.strip(), _value.strip().strip("'\""))
