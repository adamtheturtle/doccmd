"""Run and verify prepared examples."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

import click

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from typing import TextIO, TypeGuard


@dataclass(frozen=True, kw_only=True)
class _ExampleCommand:
    """One command in an example's build or execution sequence."""

    args: Sequence[str]
    reject_stderr: bool


def _verify_examples_option(
    ctx: click.Context,
    _param: click.Parameter,
    input_file: TextIO | None,
    /,
) -> None:
    """Read and verify each prepared example supplied to the CLI."""
    if input_file is None or ctx.resilient_parsing:
        return
    for number, line in enumerate(iterable=input_file, start=1):
        try:
            click.echo(message=_verify_record(record=json.loads(s=line)))
        except (OSError, RuntimeError, ValueError) as error:
            message = f"Example on line {number}: {error}"
            raise click.ClickException(message=message) from error
    ctx.exit()


def _verify_record(*, record: object) -> str:
    """Validate one JSON object and return its name after a successful run."""
    if not isinstance(record, dict) or record.keys() - {
        "name",
        "files",
        "commands",
        "expected_stdout",
        "expected_json_line",
    }:
        message = "Expected an example object with supported fields"
        raise ValueError(message)
    name = record.get("name")
    files = record.get("files")
    commands = record.get("commands")
    stdout = record.get("expected_stdout")
    json_line = record.get("expected_json_line")
    if (
        not isinstance(name, str)
        or not _is_text_files(files)
        or not isinstance(commands, list)
        or not isinstance(stdout, (str, type(None)))
        or not isinstance(json_line, (str, type(None)))
    ):
        message = "Expected a name, text files, commands, and optional output"
        raise ValueError(message)
    _verify_example(
        name=name,
        files=files,
        commands=[_read_command(command=command) for command in commands],
        expected_stdout=stdout,
        expected_json_line=json_line,
    )
    return name


def _read_command(*, command: object) -> _ExampleCommand:
    """Read a command's argument list and stderr policy from JSON."""
    if isinstance(command, dict) and not command.keys() - {
        "args",
        "reject_stderr",
    }:
        args = command.get("args")
        reject_stderr = command.get("reject_stderr", False)
        if _is_text_list(args) and isinstance(reject_stderr, bool):
            return _ExampleCommand(args=args, reject_stderr=reject_stderr)
    message = "Expected command args as strings and optional reject_stderr"
    raise ValueError(message)


def _is_text_files(value: object, /) -> TypeGuard[dict[str, str]]:
    """Check that the file mapping contains text names and contents."""
    return isinstance(value, dict) and all(
        isinstance(name, str) and isinstance(content, str)
        for name, content in value.items()
    )


def _is_text_list(value: object, /) -> TypeGuard[list[str]]:
    """Check that all arguments are strings."""
    return isinstance(value, list) and all(
        isinstance(arg, str) for arg in value
    )


def _verify_example(
    *,
    name: str,
    files: Mapping[str, str],
    commands: Sequence[_ExampleCommand],
    expected_stdout: str | None,
    expected_json_line: str | None,
) -> None:
    """Write UTF-8 files, run commands in order, and check the final
    output.

    Args:
        name: Example name to include in diagnostics.
        files: File contents keyed by plain filenames in the working directory.
        commands: Build and execution commands, passed without a shell.
        expected_stdout: Exact output to check after any JSON line is consumed.
        expected_json_line: Expected JSON on the first output line.

    Raises:
        RuntimeError: A command or output check failed.
        ValueError: A filename or command sequence is invalid.
    """
    if not commands:
        message = f"{name}: at least one command is required"
        raise ValueError(message)
    with TemporaryDirectory(prefix="doccmd-example-") as temporary:
        directory = Path(temporary)
        for filename, content in files.items():
            path = directory / filename
            if path.name != filename or filename == "..":
                message = (
                    f"{name}: expected a plain filename, got {filename!r}"
                )
                raise ValueError(message)
            _ = path.write_text(data=content, encoding="utf-8")
        stdout = ""
        for command in commands:
            stdout = _run(
                name=name,
                directory=directory,
                command=command,
            )

    if expected_json_line is not None:
        report, _, stdout = stdout.partition("\n")
        try:
            actual: object = json.loads(s=report)
            expected: object = json.loads(s=expected_json_line)
        except ValueError as error:
            message = (
                f"{name}: expected a JSON report on the first output line, "
                f"got {report!r}"
            )
            raise RuntimeError(message) from error
        # Comparing encoded values preserves distinctions such as true and 1.
        if json.dumps(obj=actual, sort_keys=True) != json.dumps(
            obj=expected, sort_keys=True
        ):
            message = f"{name}: expected JSON {expected!r}, got {actual!r}"
            raise RuntimeError(message)
    if expected_stdout is not None and stdout != expected_stdout:
        message = (
            f"{name}: expected stdout {expected_stdout!r}, got {stdout!r}"
        )
        raise RuntimeError(message)


def _run(
    *,
    name: str,
    directory: Path,
    command: _ExampleCommand,
) -> str:
    """Run one stage and include its command and output in any
    diagnostic.
    """
    if not command.args:
        message = f"{name}: command arguments cannot be empty"
        raise ValueError(message)
    try:
        result = subprocess.run(  # noqa: S603
            args=command.args,
            cwd=directory,
            capture_output=True,
            check=False,
            text=True,
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        message = f"{name}: {list(command.args)!r}: {error}"
        raise RuntimeError(message) from error
    if result.returncode != 0 or (command.reject_stderr and result.stderr):
        message = (
            f"{name}: {list(command.args)!r} exited with status "
            f"{result.returncode}\n{result.stdout}{result.stderr}"
        )
        raise RuntimeError(message)
    return result.stdout
