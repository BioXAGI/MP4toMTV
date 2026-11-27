from pathlib import Path

import create_mtv


def test_run_batch_builds_title_scoped_command(monkeypatch):
    observed = {}

    def fake_run(command, cwd):
        observed["command"] = command
        observed["cwd"] = cwd
        return type("Result", (), {"returncode": 0})()

    monkeypatch.setattr(create_mtv.subprocess, "run", fake_run)

    assert create_mtv.run_batch("逆风北伐", ["--reuse-subtitles"]) == 0
    assert observed["command"][-3:] == ["--title", "逆风北伐", "--reuse-subtitles"]
    assert observed["command"][1] == str(create_mtv.ROOT / "batch_sync.py")
    assert observed["cwd"] == create_mtv.ROOT
