from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace

import agent_run


def test_build_command_minimal():
    assert agent_run.build_command("daily-review") == ["opencode", "run", "--command", "daily-review"]


def test_build_command_with_model_and_title():
    cmd = agent_run.build_command("research-hypothesis", model="p/m", title="t")
    assert cmd == ["opencode", "run", "--command", "research-hypothesis", "--model", "p/m", "--title", "t"]


def test_run_agent_logs_output(tmp_path):
    def fake_runner(cmd, **kwargs):
        assert cmd[0] == "opencode"
        return SimpleNamespace(returncode=0, stdout="ok\n", stderr="")

    result = agent_run.run_agent("daily-review", log_dir=tmp_path, runner=fake_runner)
    assert result["exit"] == 0
    log = Path(result["log"])
    assert log.is_file()
    assert log.parent == tmp_path
    text = log.read_text(encoding="utf-8")
    assert "exit: 0" in text
    assert "ok" in text


def test_run_agent_handles_missing_binary(tmp_path):
    def fake_runner(cmd, **kwargs):
        raise FileNotFoundError("opencode")

    result = agent_run.run_agent("daily-review", log_dir=tmp_path, runner=fake_runner)
    assert result["exit"] == 127
    assert "no está instalado" in result["stderr"]


def test_run_agent_handles_timeout(tmp_path):
    def fake_runner(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, 1)

    result = agent_run.run_agent("daily-review", log_dir=tmp_path, timeout=1, runner=fake_runner)
    assert result["exit"] == 124
    assert "timeout" in result["stderr"]
