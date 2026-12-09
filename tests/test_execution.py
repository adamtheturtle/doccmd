"""Tests for running prepared examples."""

import sys

import pytest

from doccmd.execution import ExampleCommand, verify_example


def test_verify_example_runs_commands_in_order() -> None:
    """Build and run an example using a shared temporary directory."""
    verify_example(
        name="example",
        files={
            "example.py": (
                'print(\'{"second": true, "first": 1}\')\nprint("ok")\n'
            )
        },
        commands=[
            ExampleCommand(
                args=[sys.executable, "-m", "py_compile", "example.py"]
            ),
            ExampleCommand(
                args=[sys.executable, "example.py"], reject_stderr=True
            ),
        ],
        expected_json_line='{"first": 1, "second": true}',
        expected_stdout="ok\n",
    )


def test_verify_example_allows_stderr_and_unchecked_output() -> None:
    """Keep diagnostics on stderr when the example permits them."""
    verify_example(
        name="example",
        files={},
        commands=[
            ExampleCommand(
                args=[
                    sys.executable,
                    "-c",
                    "import sys; sys.stderr.write('warning')",
                ]
            ),
        ],
    )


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
    """Include the example name and the reason the check failed."""
    with pytest.raises(
        expected_exception=RuntimeError,
        match=f"example: .*{message}",
    ):
        verify_example(
            name="example",
            files={},
            commands=[
                ExampleCommand(
                    args=[sys.executable, "-c", source], reject_stderr=True
                ),
            ],
            expected_json_line=expected_json_line,
            expected_stdout=expected_stdout,
        )


def test_verify_example_reports_start_failure() -> None:
    """Report the failed attempt to launch a command."""
    with pytest.raises(
        expected_exception=RuntimeError, match="missing executable"
    ):
        verify_example(
            name="example",
            files={},
            commands=[ExampleCommand(args=["./missing executable"])],
        )


@pytest.mark.parametrize(
    argnames=("files", "commands", "message"),
    argvalues=[
        ({}, [], "at least one command"),
        (
            {"../outside": "outside"},
            [ExampleCommand(args=[sys.executable])],
            "plain filename",
        ),
        (
            {"..": "outside"},
            [ExampleCommand(args=[sys.executable])],
            "plain filename",
        ),
        ({}, [ExampleCommand(args=[])], "arguments cannot be empty"),
    ],
)
def test_verify_example_rejects_invalid_preparation(
    *, files: dict[str, str], commands: list[ExampleCommand], message: str
) -> None:
    """Reject invalid filenames and command sequences."""
    with pytest.raises(expected_exception=ValueError, match=message):
        verify_example(name="example", files=files, commands=commands)
