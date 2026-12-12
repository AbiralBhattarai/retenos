import sys

from retenos import __version__
from retenos.cli import main


def test_convert_command(md_file, capsys):
    assert main(["convert", str(md_file), "pdf"]) == 0
    out = capsys.readouterr().out.strip()
    assert out.endswith("notes.pdf")


def test_convert_command_reports_errors(md_file, capsys):
    assert main(["convert", str(md_file), "epub"]) == 1
    assert "Cannot convert" in capsys.readouterr().err


def test_version(capsys):
    try:
        main(["--version"])
    except SystemExit as exc:
        assert exc.code == 0
    assert __version__ in capsys.readouterr().out


def test_serve_prints_hint_in_terminal(monkeypatch, capsys):
    import retenos.server

    monkeypatch.setattr(retenos.server, "run_stdio", lambda: None)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    assert main([]) == 0
    out, err = capsys.readouterr()
    assert out == ""
    assert "waiting for a client" in err


def test_serve_is_silent_for_clients(monkeypatch, capsys):
    import retenos.server

    monkeypatch.setattr(retenos.server, "run_stdio", lambda: None)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False, raising=False)
    assert main(["serve"]) == 0
    assert capsys.readouterr() == ("", "")
