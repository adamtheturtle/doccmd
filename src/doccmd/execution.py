"""Run and verify prepared examples."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence


@dataclass(frozen=True, kw_only=True)
class ExampleCommand:
    """One command in an example's build or execution sequence."""

    args: Sequence[str]
    reject_stderr: bool = False


def verify_example(
    *,
    name: str,
    files: Mapping[str, str],
    commands: Sequence[ExampleCommand],
    expected_stdout: str | None = None,
    expected_json_line: str | None = None,
    timeout_seconds: float = 60,
) -> None:
    """Write UTF-8 files, run commands in order, and check the final
    output.

    Args:
        name: Example name to include in diagnostics.
        files: File contents keyed by plain filenames in the working directory.
        commands: Build and execution commands, passed without a shell.
        expected_stdout: Exact output to check after any JSON line is consumed.
        expected_json_line: Expected JSON on the first output line.
        timeout_seconds: Maximum duration of each command.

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
                timeout_seconds=timeout_seconds,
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
    command: ExampleCommand,
    timeout_seconds: float,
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
            timeout=timeout_seconds,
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
