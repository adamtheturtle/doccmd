"""Tests for the prepared examples command."""

import json
import sys

import pytest
from click.testing import CliRunner, Result

from doccmd import main


def _invoke(*, record: object) -> Result:
    return CliRunner().invoke(
        cli=main,
        args=["--verify-examples", "-"],
        input=json.dumps(obj=record) + "\n",
    )


def test_verify_example_runs_commands_in_order() -> None:
    """Build and run an example using a shared temporary directory."""
    record = {
        "name": "example",
        "files": {
            "example.py": (
                'print(\'{"second": true, "first": 1}\')\nprint("ok")\n'
            )
        },
        "commands": [
            {"args": [sys.executable, "-m", "py_compile", "example.py"]},
            {"args": [sys.executable, "example.py"], "reject_stderr": True},
        ],
        "expected_json_line": '{"first": 1, "second": true}',
        "expected_stdout": "ok\n",
    }
    result = CliRunner().invoke(
        cli=main,
        args=["--verify-examples", "-"],
        input="\n".join(
            (json.dumps(obj=record), json.dumps(obj=record | {"name": "next"}))
        ),
    )
    assert result.exit_code == 0, result.output
    assert result.stdout == "example\nnext\n"


def test_verify_examples_allows_stderr() -> None:
    """Allow diagnostics on stderr by default."""
    result = _invoke(
        record={
            "name": "example",
            "files": {},
            "commands": [
                {
                    "args": [
                        sys.executable,
                        "-c",
                        "import sys; sys.stderr.write('warning')",
                    ]
                },
            ],
        }
    )
    assert result.exit_code == 0, result.output


@pytest.mark.parametrize(
    argnames=("source", "expected_json_line", "expected_stdout", "message"),
    argvalues=[
        ("print('hello')", None, "bye\n", "expected stdout"),
        ("print('not json')", "null", None, "expected a JSON report"),
        ("print('true')", "1", None, "expected JSON"),
        ("raise SystemExit(4)", None, None, "exited with status 4"),
        (
            "import sys; sys.stderr.write('warning')",
            None,
            None,
            "exited with status 0",
        ),
    ],
)
def test_verify_example_reports_failure(
    *,
    source: str,
    expected_json_line: str | None,
    expected_stdout: str | None,
    message: str,
) -> None:
    """Include the example name and failure in the CLI diagnostic."""
    result = _invoke(
        record={
            "name": "example",
            "files": {},
            "commands": [
                {
                    "args": [sys.executable, "-c", source],
                    "reject_stderr": True,
                }
            ],
            "expected_json_line": expected_json_line,
            "expected_stdout": expected_stdout,
        }
    )
    assert result.exit_code == 1
    assert "Example on line 1: example:" in result.stderr
    assert message in result.stderr


@pytest.mark.parametrize(
    argnames=("files", "commands", "message"),
    argvalues=[
        ({}, [], "at least one command"),
        (
            {"../outside": "outside"},
            [{"args": [sys.executable]}],
            "plain filename",
        ),
        (
            {"..": "outside"},
            [{"args": [sys.executable]}],
            "plain filename",
        ),
        ({}, [{"args": []}], "arguments cannot be empty"),
        ({}, [{"args": [1]}], "Expected command args"),
        ({}, [{"args": "python"}], "Expected command args"),
        ({}, ["python"], "Expected command args"),
        ({}, [{"args": [], "stderr": True}], "Expected command args"),
        ({}, [{"args": ["./missing executable"]}], "missing executable"),
        ({"example.py": 1}, [], "Expected a name, text files"),
    ],
)
def test_verify_example_rejects_invalid_preparation(
    *, files: dict[str, object], commands: list[object], message: str
) -> None:
    """Report invalid example inputs and unavailable executables."""
    result = _invoke(
        record={"name": "example", "files": files, "commands": commands}
    )
    assert result.exit_code == 1
    assert message in result.stderr


def test_verify_examples_invalid_record() -> None:
    """Identify malformed records by line number."""
    result = CliRunner().invoke(
        cli=main, args=["--verify-examples", "-"], input="{}\n"
    )
    assert result.exit_code == 1
    assert "Example on line 1: Expected a name" in result.stderr


def test_verify_examples_unknown_field() -> None:
    """Reject unsupported fields instead of skipping assertions."""
    result = _invoke(record={"unexpected_stdout": "example"})
    assert result.exit_code == 1
    assert "Expected an example object with supported fields" in result.stderr


def test_verify_examples_resilient_parsing() -> None:
    """Skip example execution when Click is only completing arguments."""
    with main.make_context(
        info_name="doccmd",
        args=["--verify-examples", "-"],
        resilient_parsing=True,
    ) as context:
        assert context.resilient_parsing
