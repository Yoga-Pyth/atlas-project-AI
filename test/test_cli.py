import pytest

from atlas_project_ai.cli import main


def test_version(capsys, monkeypatch):
    monkeypatch.setattr("sys.argv", ["atlas", "--version"])

    with pytest.raises(SystemExit) as exc:
        main()

    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == "atlas 0.1.0"
