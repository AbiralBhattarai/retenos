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
