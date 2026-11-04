import json
import tempfile
from pathlib import Path

from agent.utils import load_config


def test_config_loads():
    cfg = load_config()
    assert cfg["niche"]
    assert cfg["schedule"]["timezone"] == "Asia/Kolkata"


def test_history_roundtrip(tmp_path, monkeypatch):
    from agent import topic
    p = tmp_path / "history.json"
    monkeypatch.setattr(topic, "_history_path", lambda: p)
    topic.save_history([{"topic": "x"}])
    assert topic.load_history() == [{"topic": "x"}]
