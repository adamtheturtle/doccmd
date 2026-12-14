"""Tests for `doccmd`."""

import re
import stat
import subprocess
import sys
import textwrap
import uuid
from collections.abc import Sequence
from pathlib import Path

import karva
from ansi.colour import fg
from ansi.colour.base import Graphic
from ansi.colour.fx import reset
from click.testing import CliRunner

from doccmd import WorkerDetection, main

PARALLELISM_EXIT_CODE = 2  # CLI exit when parallel writes are disallowed


def test_help() -> None:
    """Expected help text is shown."""
    runner = CliRunner()
    arguments = ["--help"]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    karva.assert_snapshot(value=result.output)


def test_run_command(*, tmp_path: Path) -> None:
    """
    It is possible to run a command against a code block in a
    document.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
            assert x == 4
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        # The file is padded so that any error messages relate to the correct
        # line number in the original file.
        text="""\


        x = 2 + 2
        assert x == 4
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


def test_double_language(*, tmp_path: Path) -> None:
    """Giving the same language twice does not run the command twice."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
            assert x == 4
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--language",
        "python",
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        # The file is padded so that any error messages relate to the correct
        # line number in the original file.
        text="""\


        x = 2 + 2
        assert x == 4
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


def test_file_does_not_exist() -> None:
    """An error is shown when a file does not exist."""
    runner = CliRunner()
    arguments = [
        "--language",
        "python",
        "--command",
        "cat",
        "non_existent_file.rst",
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code != 0
    assert "Path 'non_existent_file.rst' does not exist" in result.stderr


def test_not_utf_8_file_given(*, tmp_path: Path) -> None:
    """No error is given if a file is passed in which is not UTF-8."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

           print("\xc0\x80")
        """,
    )
    _ = rst_file.write_text(data=content, encoding="latin1")
    arguments = [
        "--language",
        "python",
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output_bytes = b'print("\xc0\x80")'
    expected_stderr = ""
    assert result.stdout_bytes.strip() == expected_output_bytes
    assert result.stderr == expected_stderr


@karva.tags.parametrize(
    arg_names=("fail_on_parse_error_options", "expected_exit_code"),
    arg_values=[
        (list[str](), 0),
        (["--fail-on-parse-error"], 1),
    ],
)
def test_unknown_encoding(
    *,
    tmp_path: Path,
    fail_on_parse_error_options: Sequence[str],
    expected_exit_code: int,
) -> None:
    """An error is shown when a file cannot be decoded."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    _ = rst_file.write_bytes(data=Path(sys.executable).read_bytes())
    arguments = [
        *fail_on_parse_error_options,
        "--language",
        "python",
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    expected_stderr = (
        f"{fg.red}Could not determine encoding for {rst_file}.{reset}\n"
    )
    assert result.exit_code == expected_exit_code
    assert result.stdout == ""
    assert result.stderr == expected_stderr


def test_utf_16_file_given(*, tmp_path: Path) -> None:
    """A UTF-16 document is processed and its newline is preserved.

    Newlines are detected on the decoded text rather than the raw
    bytes, so a UTF-16 document does not crash during newline
    detection.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            block_1
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-16", newline="\r\n")
    arguments = [
        "--no-pad-file",
        "--language",
        "python",
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert result.stderr == ""
    assert result.stdout_bytes.decode(encoding="utf-16") == "block_1\r\n"


def test_multiple_code_blocks(*, tmp_path: Path) -> None:
    """
    It is possible to run a command against multiple code blocks in a
    document.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
            assert x == 4

        .. code-block:: python

            y = 3 + 3
            assert y == 6
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\


        x = 2 + 2
        assert x == 4







        y = 3 + 3
        assert y == 6
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


def test_language_filters(*, tmp_path: Path) -> None:
    """Languages not specified are not run."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
            assert x == 4

        .. code-block:: javascript

            var y = 3 + 3;
            console.assert(y === 6);
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\


        x = 2 + 2
        assert x == 4
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


def test_run_command_no_pad_file(*, tmp_path: Path) -> None:
    """It is possible to not pad the file."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
            assert x == 4
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        "cat",
        "--no-pad-file",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\
        x = 2 + 2
        assert x == 4
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


def test_multiple_files(*, tmp_path: Path) -> None:
    """It is possible to run a command against multiple files."""
    runner = CliRunner()
    rst_file1 = tmp_path / "example1.rst"
    rst_file2 = tmp_path / "example2.rst"
    content1 = """\
    .. code-block:: python

        x = 2 + 2
        assert x == 4
    """
    content2 = """\
    .. code-block:: python

        y = 3 + 3
        assert y == 6
    """
    _ = rst_file1.write_text(data=content1, encoding="utf-8")
    _ = rst_file2.write_text(data=content2, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        "cat",
        str(object=rst_file1),
        str(object=rst_file2),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\


        x = 2 + 2
        assert x == 4


        y = 3 + 3
        assert y == 6
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


def test_multiple_files_multiple_types(*, tmp_path: Path) -> None:
    """
    It is possible to run a command against multiple files of multiple
    types
    (Markdown and rST).
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    md_file = tmp_path / "example.md"
    rst_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            print("In reStructuredText code-block")

        .. code:: python

            print("In reStructuredText code")
        """,
    )
    md_content = textwrap.dedent(
        text="""\
        ```python
        print("In simple markdown code block")
        ```

        ```{code-block} python
        print("In MyST code-block")
        ```

        ```{code} python
        print("In MyST code")
        ```

        ```{code-cell} python
        print("In MyST code-cell")
        ```
        """,
    )
    _ = rst_file.write_text(data=rst_content, encoding="utf-8")
    _ = md_file.write_text(data=md_content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        "cat",
        "--no-pad-file",
        str(object=rst_file),
        str(object=md_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\
        print("In reStructuredText code-block")
        print("In reStructuredText code")
        print("In simple markdown code block")
        print("In MyST code-block")
        print("In MyST code")
        print("In MyST code-cell")
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


@karva.tags.parametrize(
    arg_names=("write_to_file_options", "expected_content"),
    arg_values=[
        (
            list[str](),
            textwrap.dedent(
                text="""\
                .. code-block:: python

                    foobar
                """,
            ),
        ),
        (
            ["--no-write-to-file"],
            textwrap.dedent(
                text="""\
                .. code-block:: python

                    a = 1
                    b = 1
                    c = 1
                """,
            ),
        ),
    ],
)
def test_modify_file(
    *,
    tmp_path: Path,
    write_to_file_options: Sequence[str],
    expected_content: str,
) -> None:
    """Commands (outside of groups) can modify files when allowed."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            a = 1
            b = 1
            c = 1
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    modify_code_script = textwrap.dedent(
        text="""\
        #!/usr/bin/env python

        import sys

        with open(sys.argv[1], "w") as file:
            file.write("foobar")
        """,
    )
    modify_code_file = tmp_path / "modify_code.py"
    _ = modify_code_file.write_text(data=modify_code_script, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        f"python {modify_code_file.as_posix()}",
        *write_to_file_options,
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert rst_file.read_text(encoding="utf-8") == expected_content


def test_modify_file_pycon_code_block(*, tmp_path: Path) -> None:
    """Pycon code blocks can be formatted and written back."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: pycon

            >>> x=1+  2
            >>> x
            3
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    format_code_script = textwrap.dedent(
        text="""\
        import ast
        import sys
        from pathlib import Path

        path = Path(sys.argv[1])
        source = path.read_text(encoding="utf-8")
        ast.parse(source)
        path.write_text(
            source.replace("x=1+  2", "x = 1 + 2"),
            encoding="utf-8",
        )
        """,
    )
    format_code_file = tmp_path / "format_code.py"
    _ = format_code_file.write_text(data=format_code_script, encoding="utf-8")
    result = runner.invoke(
        cli=main,
        args=[
            "--language",
            "pycon",
            "--command",
            f"{Path(sys.executable).as_posix()} {format_code_file.as_posix()}",
            "--no-pad-file",
            str(object=rst_file),
        ],
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_content = textwrap.dedent(
        text="""\
        .. code-block:: pycon

            >>> x = 1 + 2
            >>> x
            3
        """,
    )
    assert rst_file.read_text(encoding="utf-8") == expected_content


def test_custom_pycon_language(*, tmp_path: Path) -> None:
    """The --pycon-language option allows using pycon stripping for non-
    default language names.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python-console

            >>> x=1+  2
            >>> x
            3
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    format_code_script = textwrap.dedent(
        text="""\
        import ast
        import sys
        from pathlib import Path

        path = Path(sys.argv[1])
        source = path.read_text(encoding="utf-8")
        ast.parse(source)
        path.write_text(
            source.replace("x=1+  2", "x = 1 + 2"),
            encoding="utf-8",
        )
        """,
    )
    format_code_file = tmp_path / "format_code.py"
    _ = format_code_file.write_text(data=format_code_script, encoding="utf-8")
    result = runner.invoke(
        cli=main,
        args=[
            "--language",
            "python-console",
            "--pycon-language",
            "python-console",
            "--command",
            f"{Path(sys.executable).as_posix()} {format_code_file.as_posix()}",
            "--no-pad-file",
            str(object=rst_file),
        ],
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_content = textwrap.dedent(
        text="""\
        .. code-block:: python-console

            >>> x = 1 + 2
            >>> x
            3
        """,
    )
    assert rst_file.read_text(encoding="utf-8") == expected_content


def test_detect_pycon_language_pycon_block(*, tmp_path: Path) -> None:
    """With --detect-pycon-language, a python block that looks like pycon
    gets pycon stripping applied.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            >>> x=1+  2
            >>> x
            3
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    format_code_script = textwrap.dedent(
        text="""\
        import ast
        import sys
        from pathlib import Path

        path = Path(sys.argv[1])
        source = path.read_text(encoding="utf-8")
        ast.parse(source)
        path.write_text(
            source.replace("x=1+  2", "x = 1 + 2"),
            encoding="utf-8",
        )
        """,
    )
    format_code_file = tmp_path / "format_code.py"
    _ = format_code_file.write_text(data=format_code_script, encoding="utf-8")
    result = runner.invoke(
        cli=main,
        args=[
            "--language",
            "python",
            "--detect-pycon-language",
            "python",
            "--command",
            f"{Path(sys.executable).as_posix()} {format_code_file.as_posix()}",
            "--no-pad-file",
            str(object=rst_file),
        ],
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            >>> x = 1 + 2
            >>> x
            3
        """,
    )
    assert rst_file.read_text(encoding="utf-8") == expected_content


def test_detect_pycon_language_non_pycon_block(*, tmp_path: Path) -> None:
    """With --detect-pycon-language, a python block without pycon prompts
    is processed as a regular code block (no stripping).
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x=1+  2
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    format_code_script = textwrap.dedent(
        text="""\
        import ast
        import sys
        from pathlib import Path

        path = Path(sys.argv[1])
        source = path.read_text(encoding="utf-8")
        ast.parse(source)
        path.write_text(
            source.replace("x=1+  2", "x = 1 + 2"),
            encoding="utf-8",
        )
        """,
    )
    format_code_file = tmp_path / "format_code.py"
    _ = format_code_file.write_text(data=format_code_script, encoding="utf-8")
    result = runner.invoke(
        cli=main,
        args=[
            "--language",
            "python",
            "--detect-pycon-language",
            "python",
            "--command",
            f"{Path(sys.executable).as_posix()} {format_code_file.as_posix()}",
            "--no-pad-file",
            str(object=rst_file),
        ],
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 1 + 2
        """,
    )
    assert rst_file.read_text(encoding="utf-8") == expected_content


def test_detect_pycon_language_default_python(*, tmp_path: Path) -> None:
    """The default --detect-pycon-language=python detects pycon in python
    blocks without needing an explicit flag.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            >>> x = 1
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    result = runner.invoke(
        cli=main,
        args=[
            "--language",
            "python",
            "--command",
            Path(sys.executable).as_posix(),
            "--no-pad-file",
            str(object=rst_file),
        ],
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)


def test_detect_pycon_language_disabled(*, tmp_path: Path) -> None:
    """With --detect-pycon-language=., detection is disabled and pycon
    blocks are passed to the command as-is.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            >>> x = 1
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    # A script that would fail if it receives >>> prompts (not valid Python)
    check_no_prompts_script = textwrap.dedent(
        text="""\
        import sys
        from pathlib import Path

        source = Path(sys.argv[1]).read_text(encoding="utf-8")
        if ">>>" in source:
            sys.exit(1)
        """,
    )
    check_script_file = tmp_path / "check.py"
    _ = check_script_file.write_text(
        data=check_no_prompts_script,
        encoding="utf-8",
    )
    result = runner.invoke(
        cli=main,
        args=[
            "--language",
            "python",
            "--detect-pycon-language",
            ".",
            "--command",
            (
                f"{Path(sys.executable).as_posix()} "
                f"{check_script_file.as_posix()}"
            ),
            "--no-pad-file",
            str(object=rst_file),
        ],
        catch_exceptions=False,
        color=True,
    )
    # Should fail since >>> prompts are passed through (not stripped)
    assert result.exit_code != 0, (result.stdout, result.stderr)


def test_exit_code(*, tmp_path: Path) -> None:
    """The exit code of the first failure is propagated."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    exit_code = 25
    content = textwrap.dedent(
        text=f"""\
        .. code-block:: python

            import sys
            sys.exit({exit_code})
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        Path(sys.executable).as_posix(),
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == exit_code, (result.stdout, result.stderr)
    assert result.stdout == ""
    assert result.stderr == ""


@karva.tags.parametrize(
    arg_names=("language", "expected_extension"),
    arg_values=[
        ("python", ".py"),
        ("javascript", ".js"),
    ],
)
def test_file_extension(
    *,
    tmp_path: Path,
    language: str,
    expected_extension: str,
) -> None:
    """
    The file extension of the temporary file is appropriate for the
    language.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text=f"""\
        .. code-block:: {language}

            x = 2 + 2
            assert x == 4
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        language,
        "--command",
        "echo",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    output = result.stdout
    output_path = Path(output.strip())
    assert output_path.suffix == expected_extension


def test_given_temporary_file_extension(*, tmp_path: Path) -> None:
    """
    It is possible to specify the file extension for created temporary
    files.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
            assert x == 4
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--temporary-file-extension",
        ".foobar",
        "--command",
        "echo",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    output = result.stdout
    output_path = Path(output.strip())
    assert output_path.suffixes == [".foobar"]


def test_given_temporary_file_extension_no_leading_period(
    *,
    tmp_path: Path,
) -> None:
    """
    An error is shown when a given temporary file extension is given
    with no
    leading period.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
            assert x == 4
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--temporary-file-extension",
        "foobar",
        "--command",
        "echo",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code != 0, (result.stdout, result.stderr)
    assert result.stdout == ""
    expected_stderr = textwrap.dedent(
        text="""\
        Usage: doccmd [OPTIONS] [DOCUMENT_PATHS]...
        Try 'doccmd --help' for help.

        Error: Invalid value for '--temporary-file-extension': 'foobar' does not start with a '.'.
        """,  # noqa: E501
    )
    assert result.stderr == expected_stderr


def test_temporary_root(*, tmp_path: Path) -> None:
    """Run the example from the requested temporary root and clean up."""
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    rst_file = checkout / "example.rst"
    temporary_root = tmp_path / "scratch"
    temporary_root.mkdir()
    _ = rst_file.write_text(
        data=textwrap.dedent(
            text="""\
            .. code-block:: python

                from pathlib import Path

                print(Path(__file__).resolve())
                print(Path.cwd().resolve())
            """,
        ),
        encoding="utf-8",
    )
    result = CliRunner().invoke(
        cli=main,
        args=[
            "--language",
            "python",
            "--temporary-root",
            str(object=temporary_root),
            "--command",
            f'"{Path(sys.executable).as_posix()}"',
            str(object=rst_file),
        ],
        catch_exceptions=False,
    )

    assert result.exit_code == 0, (result.stdout, result.stderr)
    file_name, working_directory = result.stdout.splitlines()
    assert Path(file_name).parent.parent == temporary_root.resolve()
    assert Path(working_directory) == Path.cwd().resolve()
    assert next(temporary_root.iterdir(), None) is None


def test_given_prefix(*, tmp_path: Path) -> None:
    """It is possible to specify a prefix for the temporary file."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
            assert x == 4
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--temporary-file-name-prefix",
        "myprefix",
        "--command",
        "echo",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    output = result.stdout
    output_path = Path(output.strip())
    assert output_path.name.startswith("myprefix_")


@karva.tags.parametrize(
    arg_names="prefix",
    arg_values=["../escape", "sub/directory", "sub\\directory", "C:escape"],
)
def test_prefix_cannot_escape_temporary_directory(
    *,
    tmp_path: Path,
    prefix: str,
) -> None:
    """The temporary-file prefix cannot add a path component."""
    rst_file = tmp_path / "example.rst"
    _ = rst_file.write_text(
        data=".. code-block:: python\n\n    pass\n",
        encoding="utf-8",
    )
    result = CliRunner().invoke(
        cli=main,
        args=[
            "--language",
            "python",
            "--temporary-file-name-prefix",
            prefix,
            "--command",
            "echo",
            str(object=rst_file),
        ],
        catch_exceptions=False,
    )

    assert result.exit_code != 0
    assert (
        "Invalid value for '--temporary-file-name-prefix': Prefix must be a "
        "single file-name component."
    ) in result.output


@karva.tags.parametrize(
    arg_names=("template", "expected_pattern"),
    arg_values=[
        karva.param(
            "{prefix}_{unique}{suffix}",
            r"^doccmd_[a-f0-9]{4}\.py$",
            id="minimal-template",
        ),
        karva.param(
            "test_{prefix}_{source}_line{line}_{unique}{suffix}",
            r"^test_doccmd_example_rst_line1_[a-f0-9]{4}\.py$",
            id="all-placeholders",
        ),
    ],
)
def test_custom_template(
    *,
    tmp_path: Path,
    template: str,
    expected_pattern: str,
) -> None:
    """Custom templates produce file names matching expected patterns."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
            assert x == 4
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--temporary-file-name-template",
        template,
        "--command",
        "echo",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    output = result.stdout
    output_path = Path(output.strip())
    assert (
        re.match(pattern=expected_pattern, string=output_path.name) is not None
    )


def test_invalid_template_placeholder(*, tmp_path: Path) -> None:
    """An error is raised for invalid placeholders in the template."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--temporary-file-name-template",
        "{prefix}_{invalid}{suffix}",
        "--command",
        "echo",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
    )
    assert result.exit_code != 0
    expected_output = (
        "Usage: doccmd [OPTIONS] [DOCUMENT_PATHS]...\n"
        "Try 'doccmd --help' for help.\n"
        "\n"
        "Error: Invalid value for '--temporary-file-name-template': "
        "Invalid placeholder in template: 'invalid'. "
        "Valid placeholders are: {line, prefix, source, suffix, unique}.\n"
    )
    assert result.output == expected_output


def test_empty_exclude_pattern(*, tmp_path: Path) -> None:
    """An error is raised for an empty ``--exclude`` pattern."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--exclude",
        "",
        "--command",
        "echo",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
    )
    assert result.exit_code != 0
    expected_output = (
        "Usage: doccmd [OPTIONS] [DOCUMENT_PATHS]...\n"
        "Try 'doccmd --help' for help.\n"
        "\n"
        "Error: Invalid value for '--exclude': "
        "This value cannot be empty.\n"
    )
    assert result.output == expected_output


@karva.tags.parametrize(
    arg_names=("command", "expected_message"),
    arg_values=[
        karva.param("", "The command cannot be empty.", id="empty"),
        karva.param(
            "'",
            "Malformed command: No closing quotation",
            id="malformed-quoting",
        ),
    ],
)
def test_invalid_command(
    *,
    tmp_path: Path,
    command: str,
    expected_message: str,
) -> None:
    """An error is raised for an empty or malformed ``--command``
    value.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        command,
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
    )
    assert result.exit_code != 0
    expected_output = (
        "Usage: doccmd [OPTIONS] [DOCUMENT_PATHS]...\n"
        "Try 'doccmd --help' for help.\n"
        "\n"
        "Error: Invalid value for '-c' / '--command': "
        f"{expected_message}\n"
    )
    assert result.output == expected_output


@karva.tags.parametrize(
    arg_names="template",
    arg_values=[
        karva.param("{prefix}_{unique}", id="missing-suffix"),
        karva.param("{prefix}_{{suffix}}", id="escaped-suffix"),
        karva.param("{prefix}_{unique}.txt", id="literal-extension"),
    ],
)
def test_template_requires_suffix_placeholder(
    *,
    tmp_path: Path,
    template: str,
) -> None:
    """An error is raised if the template does not use {suffix}."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--temporary-file-name-template",
        template,
        "--command",
        "echo",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
    )
    assert result.exit_code != 0
    expected_output = (
        "Usage: doccmd [OPTIONS] [DOCUMENT_PATHS]...\n"
        "Try 'doccmd --help' for help.\n"
        "\n"
        "Error: Invalid value for '--temporary-file-name-template': "
        "Template must contain '{suffix}' placeholder "
        "for the file extension.\n"
    )
    assert result.output == expected_output


@karva.tags.parametrize(
    arg_names="template",
    arg_values=[
        karva.param("{prefix}_{suffix", id="unclosed-brace"),
        karva.param("{prefix.foo}{suffix}", id="attribute-access"),
        karva.param("{line[0]}{suffix}", id="item-access"),
    ],
)
def test_template_malformed_raises_error(
    *,
    tmp_path: Path,
    template: str,
) -> None:
    """An error is raised for malformed templates."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--temporary-file-name-template",
        template,
        "--command",
        "echo",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
    )
    assert result.exit_code != 0
    # The exact Python error message varies, so check for the prefix
    expected_prefix = (
        "Usage: doccmd [OPTIONS] [DOCUMENT_PATHS]...\n"
        "Try 'doccmd --help' for help.\n"
        "\n"
        "Error: Invalid value for '--temporary-file-name-template': "
        "Malformed template:"
    )
    assert result.output.startswith(expected_prefix)


@karva.tags.parametrize(
    arg_names="template",
    arg_values=[
        karva.param("../victim{suffix}", id="parent-escape"),
        karva.param("sub/dir{suffix}", id="path-separator"),
        karva.param("/tmp/evil{suffix}", id="absolute-path"),  # noqa: S108
    ],
)
def test_template_escaping_directory_rejected(
    *,
    tmp_path: Path,
    template: str,
) -> None:
    """Templates that could resolve outside the temporary directory are
    rejected.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--temporary-file-name-template",
        template,
        "--command",
        "echo",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
    )
    assert result.exit_code != 0
    expected_output = (
        "Usage: doccmd [OPTIONS] [DOCUMENT_PATHS]...\n"
        "Try 'doccmd --help' for help.\n"
        "\n"
        "Error: Invalid value for '--temporary-file-name-template': "
        "Template must produce a file name within the temporary "
        "directory: it may not contain path separators, parent "
        "references, or absolute paths.\n"
    )
    assert result.output == expected_output


def test_template_within_directory_accepted(*, tmp_path: Path) -> None:
    """A normal template that stays within the temporary directory is
    accepted and works.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
            assert x == 4
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--temporary-file-name-template",
        "{prefix}_{unique}{suffix}",
        "--command",
        "echo",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)


def test_template_escape_does_not_delete_sibling(*, tmp_path: Path) -> None:
    """A template that escapes the isolation directory is rejected and
    leaves unrelated sibling files untouched.
    """
    runner = CliRunner()
    source_file = tmp_path / "source.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
        """,
    )
    _ = source_file.write_text(data=content, encoding="utf-8")
    victim_file = tmp_path / "victim.txt"
    sentinel = "do not delete me"
    _ = victim_file.write_text(data=sentinel, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--temporary-file-name-template",
        "../victim{suffix}",
        "--temporary-file-extension",
        ".txt",
        "--command",
        "true",
        str(object=source_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
    )
    assert result.exit_code != 0
    assert victim_file.exists()
    assert victim_file.read_text(encoding="utf-8") == sentinel


def test_temporary_file_includes_source_name(*, tmp_path: Path) -> None:
    """The temporary file name includes the sanitized source file name."""
    runner = CliRunner()
    # Use a filename with characters that get sanitized (dots and dashes)
    rst_file = tmp_path / "my-example.test.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
            assert x == 4
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        "echo",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    output = result.stdout
    output_path = Path(output.strip())
    # "my-example.test.rst" becomes "my_example_test_rst" in the filename,
    # along with the line number (code block at line 1)
    assert "my_example_test_rst" in output_path.name
    assert "_l1__" in output_path.name


def test_temporary_file_name_is_valid_module_name(*, tmp_path: Path) -> None:
    """
    The temporary file name is a valid Python module name even when the
    source file name is not (for example a leading digit and a space).
    """
    runner = CliRunner()
    rst_file = tmp_path / "123 bad.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
            assert x == 4
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        "echo",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    output = result.stdout
    output_path = Path(output.strip())
    stem = output_path.stem
    assert stem.isidentifier(), stem
    assert not stem[0].isdigit(), stem


def test_file_extension_unknown_language(*, tmp_path: Path) -> None:
    """
    The file extension of the temporary file is `.txt` for any unknown
    language.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: unknown

            x = 2 + 2
            assert x == 4
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "unknown",
        "--command",
        "echo",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    output = result.stdout
    output_path = Path(output.strip())
    assert output_path.suffix == ".txt"


def test_file_given_multiple_times(*, tmp_path: Path) -> None:
    """Files given multiple times are de-duplicated."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    other_rst_file = tmp_path / "other_example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            block
        """,
    )
    other_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            other_block
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    _ = other_rst_file.write_text(data=other_content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        "cat",
        str(object=rst_file),
        str(object=other_rst_file),
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\


        block


        other_block
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


@karva.tags.parametrize(
    arg_names="worker_flag",
    arg_values=["--example-workers", "--document-workers"],
)
def test_workers_requires_no_write_to_file(
    *,
    tmp_path: Path,
    worker_flag: str,
) -> None:
    """Using workers>1 without --no-write-to-file is rejected."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            print("Hello")
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    result = runner.invoke(
        cli=main,
        args=[
            "--language",
            "python",
            "--command",
            "cat",
            worker_flag,
            "2",
            str(object=rst_file),
        ],
        catch_exceptions=False,
    )
    assert result.exit_code == PARALLELISM_EXIT_CODE
    assert "--no-write-to-file" in result.stderr


@karva.tags.parametrize(
    arg_names="worker_flag",
    arg_values=["--example-workers", "--document-workers"],
)
def test_workers_runs_commands(
    *,
    tmp_path: Path,
    worker_flag: str,
) -> None:
    """
    Commands run successfully when workers>1 and --no-write-to-file is
    given.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            print("From the first block")

        .. code-block:: python

            print("From the second block")
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    result = runner.invoke(
        cli=main,
        args=[
            "--language",
            "python",
            "--command",
            "cat",
            "--no-pad-file",
            "--no-write-to-file",
            worker_flag,
            "2",
            str(object=rst_file),
        ],
        catch_exceptions=False,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert "From the first block" in result.stdout
    assert "From the second block" in result.stdout


@karva.tags.parametrize(
    arg_names="worker_flag",
    arg_values=["--example-workers", "--document-workers"],
)
def test_workers_zero_requires_no_write_when_auto_parallel(
    *,
    tmp_path: Path,
    worker_flag: str,
) -> None:
    """
    Workers=0 auto-detects CPUs and still requires --no-write-to-file
    when >1.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            print("Hello")
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    result = runner.invoke(
        obj=WorkerDetection(cpu_count=lambda: 4),
        cli=main,
        args=[
            "--language",
            "python",
            "--command",
            "cat",
            worker_flag,
            "0",
            str(object=rst_file),
        ],
        catch_exceptions=False,
    )
    assert result.exit_code == PARALLELISM_EXIT_CODE
    assert "--no-write-to-file" in result.stderr


@karva.tags.parametrize(
    arg_names="worker_flag",
    arg_values=["--example-workers", "--document-workers"],
)
def test_workers_zero_allows_running_when_cpu_is_single(
    *,
    tmp_path: Path,
    worker_flag: str,
) -> None:
    """
    Workers=0 falls back to sequential execution when only one CPU is
    detected.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            print("Only one CPU")
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    result = runner.invoke(
        obj=WorkerDetection(cpu_count=lambda: 1),
        cli=main,
        args=[
            "--language",
            "python",
            "--command",
            "cat",
            worker_flag,
            "0",
            str(object=rst_file),
        ],
        catch_exceptions=False,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert "Only one CPU" in result.stdout


def test_cpu_count_returns_none(
    *,
    tmp_path: Path,
) -> None:
    """When os.cpu_count() returns None, workers default to 1."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            print("CPU count is None")
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    result = runner.invoke(
        obj=WorkerDetection(cpu_count=lambda: None),
        cli=main,
        args=[
            "--language",
            "python",
            "--command",
            "cat",
            "--example-workers",
            "0",
            str(object=rst_file),
        ],
        catch_exceptions=False,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert "CPU count is None" in result.stdout


@karva.tags.parametrize(
    arg_names="worker_flag",
    arg_values=["--example-workers", "--document-workers"],
)
def test_parallel_execution_error(
    *,
    tmp_path: Path,
    worker_flag: str,
) -> None:
    """Errors during parallel execution are handled correctly."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            print("First block")

        .. code-block:: python

            print("Second block")

        .. code-block:: python

            print("Third block")
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    non_existent_command = uuid.uuid4().hex
    result = runner.invoke(
        cli=main,
        args=[
            "--language",
            "python",
            "--command",
            non_existent_command,
            "--no-write-to-file",
            worker_flag,
            "2",
            str(object=rst_file),
        ],
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code != 0
    assert f"Error running command '{non_existent_command}'" in result.stderr


def test_document_with_no_examples(*, tmp_path: Path) -> None:
    """Documents with no matching code blocks are handled correctly."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        This is a document with no code blocks.

        Just some text.
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    result = runner.invoke(
        cli=main,
        args=[
            "--language",
            "python",
            "--command",
            "cat",
            "--no-write-to-file",
            "--example-workers",
            "2",
            str(object=rst_file),
        ],
        catch_exceptions=False,
    )
    assert result.exit_code == 0
    assert result.stdout == ""
    assert result.stderr == ""


@karva.tags.parametrize(
    arg_names=("worker_options", "num_blocks"),
    arg_values=[
        (list[str](), 1),  # Single example, no workers
        (["--no-write-to-file", "--example-workers", "1"], 2),  # Sequential
        (
            ["--no-write-to-file", "--example-workers", "2"],
            1,
        ),  # Parallel fallback
    ],
    ids=[
        "single-no-workers",
        "sequential-multi-block",
        "parallel-single-block",
    ],
)
def test_execution_error_handling(
    *,
    tmp_path: Path,
    worker_options: list[str],
    num_blocks: int,
) -> None:
    """Errors are handled correctly across different execution modes."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"

    # Generate content with the specified number of blocks
    blocks = [f'print("Block {i}")' for i in range(1, num_blocks + 1)]
    block_text = "\n\n.. code-block:: python\n\n    ".join(blocks)
    content = f".. code-block:: python\n\n    {block_text}\n"

    _ = rst_file.write_text(data=content, encoding="utf-8")
    non_existent_command = uuid.uuid4().hex
    result = runner.invoke(
        cli=main,
        args=[
            "--language",
            "python",
            "--command",
            non_existent_command,
            *worker_options,
            str(object=rst_file),
        ],
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code != 0
    assert f"Error running command '{non_existent_command}'" in result.stderr


@karva.tags.parametrize(
    arg_names=(
        "command",
        "should_succeed",
        "expected_stdout",
        "expected_stderr",
    ),
    arg_values=[
        ("cat", True, "Only one block", ""),
        (uuid.uuid4().hex, False, "", "Error running command"),
    ],
    ids=["success", "error"],
)
def test_single_example_with_parallel_workers(
    *,
    tmp_path: Path,
    command: str,
    should_succeed: bool,
    expected_stdout: str,
    expected_stderr: str,
) -> None:
    """
    Single example with example_workers>1 falls back to sequential
    execution.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            print("Only one block")
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    result = runner.invoke(
        cli=main,
        args=[
            "--language",
            "python",
            "--command",
            command,
            "--no-pad-file",
            "--no-write-to-file",
            "--example-workers",
            "2",
            str(object=rst_file),
        ],
        catch_exceptions=False,
        color=True,
    )

    assert (result.exit_code == 0) == should_succeed
    assert expected_stdout in result.stdout
    assert expected_stderr in result.stderr


def test_verbose_running(*, tmp_path: Path) -> None:
    """``--verbose`` shows what is running."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
            assert x == 4

        .. skip doccmd[all]: next

        .. code-block:: python

            x = 3 + 3
            assert x == 6

        .. code-block:: shell

            echo 1
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        "cat",
        "--verbose",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\


        x = 2 + 2
        assert x == 4
        """,
    )
    expected_stderr = textwrap.dedent(
        text=f"""\
        {fg.green}Not using PTY for running commands.{reset}
        {fg.green}Running 'cat' on code block at {rst_file}:1{reset}
        """,
    )
    assert result.stdout == expected_output
    assert result.stderr == expected_stderr


def test_verbose_running_with_stderr(*, tmp_path: Path) -> None:
    """``--verbose`` shows what is running before any stderr output."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    # We include a group as well to ensure that the verbose output is shown
    # in the right place for groups.
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
            assert x == 4

        .. skip doccmd[all]: next

        .. code-block:: python

            x = 3 + 3
            assert x == 6

        .. code-block:: shell

            echo 1

        .. group doccmd[all]: start

        .. code-block:: python

            block_group_1

        .. group doccmd[all]: end
        """,
    )
    command = (
        f"{Path(sys.executable).as_posix()} -c "
        "'import sys; sys.stderr.write(\"error\\n\")'"
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        command,
        "--verbose",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = ""
    expected_stderr = textwrap.dedent(
        text=f"""\
        {fg.green}Not using PTY for running commands.{reset}
        {fg.green}Running '{command}' on code block at {rst_file}:1{reset}
        error
        {fg.green}Running '{command}' on code block at {rst_file}:19{reset}
        error
        """,
    )
    assert result.stdout == expected_output
    assert result.stderr == expected_stderr


def test_main_entry_point() -> None:
    """It is possible to run the main entry point."""
    result = subprocess.run(
        args=[sys.executable, "-m", "doccmd"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert "Usage:" in result.stderr


def test_command_not_found(*, tmp_path: Path) -> None:
    """An error is shown when the command is not found."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    non_existent_command = uuid.uuid4().hex
    non_existent_command_with_args = f"{non_existent_command} --help"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
            assert x == 4
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        non_existent_command_with_args,
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code != 0
    red_style_start = "\x1b[31m"
    expected_stderr = (
        f"{red_style_start}Error running command '{non_existent_command}':"
    )
    assert result.stderr.startswith(expected_stderr)


def test_not_executable(*, tmp_path: Path) -> None:
    """An error is shown when the command is a non-executable file."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    not_executable_command = tmp_path / "non_executable"
    not_executable_command.touch()
    not_executable_command_with_args = (
        f"{not_executable_command.as_posix()} --help"
    )
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
            assert x == 4
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        not_executable_command_with_args,
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code != 0
    expected_stderr = (
        f"{fg.red}Error running command '{not_executable_command.as_posix()}':"
    )
    assert result.stderr.startswith(expected_stderr)


def test_multiple_languages(*, tmp_path: Path) -> None:
    """
    It is possible to run a command against multiple code blocks in a
    document
    with different languages.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
            assert x == 4

        .. code-block:: javascript

            var y = 3 + 3;
            console.assert(y === 6);
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--no-pad-file",
        "--language",
        "python",
        "--language",
        "javascript",
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\
        x = 2 + 2
        assert x == 4
        var y = 3 + 3;
        console.assert(y === 6);
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


def test_default_skip_rst(*, tmp_path: Path) -> None:
    """
    By default, the next code block after a 'skip doccmd: next' comment
    in a
    rST document is not run.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

           block_1

        .. skip doccmd[all]: next

        .. code-block:: python

            block_2

        .. code-block:: python

            block_3
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--no-pad-file",
        "--language",
        "python",
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\
        block_1
        block_3
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


@karva.tags.parametrize(
    arg_names=("fail_on_parse_error_options", "expected_exit_code"),
    arg_values=[
        (list[str](), 0),
        (["--fail-on-parse-error"], 1),
    ],
)
def test_skip_no_arguments(
    *,
    tmp_path: Path,
    fail_on_parse_error_options: Sequence[str],
    expected_exit_code: int,
) -> None:
    """An error is shown if a skip is given with no arguments."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. skip doccmd[all]:

        .. code-block:: python

            block_2
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        *fail_on_parse_error_options,
        "--no-pad-file",
        "--language",
        "python",
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == expected_exit_code, (
        result.stdout,
        result.stderr,
    )
    expected_stderr = textwrap.dedent(
        text=f"""\
        {fg.red}Could not parse {rst_file}: missing arguments to skip doccmd[all]{reset}
        """,  # noqa: E501
    )

    assert result.stdout == ""
    assert result.stderr == expected_stderr


@karva.tags.parametrize(
    arg_names=("fail_on_parse_error_options", "expected_exit_code"),
    arg_values=[
        (list[str](), 0),
        (["--fail-on-parse-error"], 1),
    ],
)
def test_skip_bad_arguments(
    *,
    tmp_path: Path,
    fail_on_parse_error_options: Sequence[str],
    expected_exit_code: int,
) -> None:
    """An error is shown if a skip is given with bad arguments."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. skip doccmd[all]: !!!

        .. code-block:: python

            block_2
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        *fail_on_parse_error_options,
        "--no-pad-file",
        "--language",
        "python",
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == expected_exit_code, (
        result.stdout,
        result.stderr,
    )
    expected_stderr = textwrap.dedent(
        text=f"""\
        {fg.red}Could not parse {rst_file}: malformed arguments to skip doccmd[all]: '!!!'{reset}
        """,  # noqa: E501
    )

    assert result.stdout == ""
    assert result.stderr == expected_stderr


def test_custom_skip_markers_rst(*, tmp_path: Path) -> None:
    """
    The next code block after a custom skip marker comment in a rST
    document is
    not run.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    skip_marker = uuid.uuid4().hex
    content = textwrap.dedent(
        text=f"""\
        .. code-block:: python

            block_1

        .. skip doccmd[{skip_marker}]: next

        .. code-block:: python

            block_2

        .. code-block:: python

            block_3
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--no-pad-file",
        "--language",
        "python",
        "--skip-marker",
        skip_marker,
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\
        block_1
        block_3
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


def test_default_skip_myst(*, tmp_path: Path) -> None:
    """
    By default, the next code block after a 'skip doccmd: next' comment
    in a
    MyST document is not run.
    """
    runner = CliRunner()
    myst_file = tmp_path / "example.md"
    content = textwrap.dedent(
        text="""\
        Example

        ```python
        block_1
        ```

        <!--- skip doccmd[all]: next -->

        ```python
        block_2
        ```

        ```python
        block_3
        ```

        % skip doccmd[all]: next

        ```python
        block_4
        ```
        """,
    )
    _ = myst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--no-pad-file",
        "--language",
        "python",
        "--command",
        "cat",
        str(object=myst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\
        block_1
        block_3
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


def test_custom_skip_markers_myst(*, tmp_path: Path) -> None:
    """
    The next code block after a custom skip marker comment in a MyST
    document
    is not run.
    """
    runner = CliRunner()
    myst_file = tmp_path / "example.md"
    skip_marker = uuid.uuid4().hex
    content = textwrap.dedent(
        text=f"""\
        Example

        ```python
        block_1
        ```

        <!--- skip doccmd[{skip_marker}]: next -->

        ```python
        block_2
        ```

        ```python
        block_3
        ```

        % skip doccmd[{skip_marker}]: next

        ```python
        block_4
        ```
        """,
    )
    _ = myst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--no-pad-file",
        "--language",
        "python",
        "--skip-marker",
        skip_marker,
        "--command",
        "cat",
        str(object=myst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\
        block_1
        block_3
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


def test_multiple_skip_markers(*, tmp_path: Path) -> None:
    """
    All given skip markers, including the default one, are
    respected.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    skip_marker_1 = uuid.uuid4().hex
    skip_marker_2 = uuid.uuid4().hex
    content = textwrap.dedent(
        text=f"""\
        .. code-block:: python

            block_1

        .. skip doccmd[{skip_marker_1}]: next

        .. code-block:: python

            block_2

        .. skip doccmd[{skip_marker_2}]: next

        .. code-block:: python

            block_3

        .. skip doccmd[all]: next

        .. code-block:: python

            block_4
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--no-pad-file",
        "--language",
        "python",
        "--skip-marker",
        skip_marker_1,
        "--skip-marker",
        skip_marker_2,
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\
        block_1
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


def test_skip_start_end(*, tmp_path: Path) -> None:
    """Skip start and end markers are respected."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    skip_marker_1 = uuid.uuid4().hex
    skip_marker_2 = uuid.uuid4().hex
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            block_1

        .. skip doccmd[all]: start

        .. code-block:: python

            block_2

        .. code-block:: python

            block_3

        .. skip doccmd[all]: end

        .. code-block:: python

            block_4
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--no-pad-file",
        "--language",
        "python",
        "--skip-marker",
        skip_marker_1,
        "--skip-marker",
        skip_marker_2,
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\
        block_1
        block_4
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


def test_duplicate_skip_marker(*, tmp_path: Path) -> None:
    """Duplicate skip markers are respected."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    skip_marker = uuid.uuid4().hex
    content = textwrap.dedent(
        text=f"""\
        .. code-block:: python

            block_1

        .. skip doccmd[{skip_marker}]: next

        .. code-block:: python

            block_2

        .. skip doccmd[{skip_marker}]: next

        .. code-block:: python

            block_3
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--no-pad-file",
        "--language",
        "python",
        "--skip-marker",
        skip_marker,
        "--skip-marker",
        skip_marker,
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\
        block_1
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


def test_default_skip_marker_given(*, tmp_path: Path) -> None:
    """No error is shown when the default skip marker is given."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    skip_marker = "all"
    content = textwrap.dedent(
        text=f"""\
        .. code-block:: python

            block_1

        .. skip doccmd[{skip_marker}]: next

        .. code-block:: python

            block_2

        .. skip doccmd[{skip_marker}]: next

        .. code-block:: python

            block_3
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--no-pad-file",
        "--language",
        "python",
        "--skip-marker",
        skip_marker,
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\
        block_1
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


def test_skip_multiple(*, tmp_path: Path) -> None:
    """
    It is possible to mark a code block as to be skipped by multiple
    markers.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    skip_marker_1 = uuid.uuid4().hex
    skip_marker_2 = uuid.uuid4().hex
    content = textwrap.dedent(
        text=f"""\
        .. code-block:: python

            block_1

        .. skip doccmd[{skip_marker_1}]: next
        .. skip doccmd[{skip_marker_2}]: next

        .. code-block:: python

            block_2
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--no-pad-file",
        "--language",
        "python",
        "--skip-marker",
        skip_marker_1,
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\
        block_1
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""

    arguments = [
        "--no-pad-file",
        "--language",
        "python",
        "--skip-marker",
        skip_marker_2,
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\
        block_1
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


def test_skip_with_parallel_workers(*, tmp_path: Path) -> None:
    """Skip directives are honored under concurrent example evaluation.

    Exercises sybil-extras' ``ThreadSafeSkipParser``: a single document
    with many code blocks, ``skip: next`` directives, and a ``skip:
    start``/``skip: end`` interval is evaluated with
    ``--example-workers`` greater than one. The exact set of non-skipped
    blocks must execute on every iteration. Each block creates its own
    marker file so interleaved command output cannot affect the result.
    The loop shakes out skip-state races such as simplistix/sybil#166.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    markers = tmp_path / "markers"
    markers.mkdir()
    block_lines: list[str] = []
    expected_run: set[str] = set()

    def _block(*, name: str) -> str:
        """Return an rST code block that creates a marker."""
        marker = markers / name
        return textwrap.dedent(
            text=f"""\
            .. code-block:: python

                from pathlib import Path
                Path({str(object=marker)!r}).touch()

            """,
        )

    skip_next_indices = {3, 7, 11, 15}
    skip_start_index = 5
    skip_end_index = 6
    for index in range(20):
        name = f"block_{index}"
        if index in skip_next_indices:
            block_lines.append(".. skip doccmd[all]: next\n\n")
            block_lines.append(_block(name=name))
        elif index == skip_start_index:
            block_lines.append(".. skip doccmd[all]: start\n\n")
            block_lines.append(_block(name=name))
        elif index == skip_end_index:
            block_lines.append(_block(name=name))
            block_lines.append(".. skip doccmd[all]: end\n\n")
        else:
            block_lines.append(_block(name=name))
            expected_run.add(name)

    _ = rst_file.write_text(data="".join(block_lines), encoding="utf-8")

    for _ in range(5):
        result = runner.invoke(
            cli=main,
            args=[
                "--no-pad-file",
                "--no-write-to-file",
                "--language",
                "python",
                "--command",
                "python",
                "--example-workers",
                "8",
                str(object=rst_file),
            ],
            catch_exceptions=False,
        )
        assert result.exit_code == 0, (result.stdout, result.stderr)
        observed = list(markers.iterdir())
        assert {marker.name for marker in observed} == expected_run
        for marker in observed:
            marker.unlink()


def test_bad_skips(*, tmp_path: Path) -> None:
    """Bad skip orders are flagged."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    skip_marker_1 = uuid.uuid4().hex
    content = textwrap.dedent(
        text=f"""\
        .. skip doccmd[{skip_marker_1}]: end

        .. code-block:: python

            block_2
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--no-pad-file",
        "--language",
        "python",
        "--skip-marker",
        skip_marker_1,
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code != 0, (result.stdout, result.stderr)
    expected_stderr = textwrap.dedent(
        text=f"""\
        {fg.red}Error running command 'cat': 'skip doccmd[{skip_marker_1}]: end' must follow 'skip doccmd[{skip_marker_1}]: start'{reset}
        """,  # noqa: E501
    )

    assert result.stdout == ""
    assert result.stderr == expected_stderr


def test_empty_file(*, tmp_path: Path) -> None:
    """No error is shown when an empty file is given."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    rst_file.touch()
    arguments = [
        "--no-pad-file",
        "--language",
        "python",
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert result.stdout == ""
    assert result.stderr == ""


@karva.tags.parametrize(
    arg_names=("source_newline", "expect_crlf", "expect_cr", "expect_lf"),
    arg_values=[
        ("\n", False, False, True),
        ("\r\n", True, True, True),
        ("\r", False, True, False),
    ],
)
def test_detect_line_endings(
    *,
    tmp_path: Path,
    source_newline: str,
    expect_crlf: bool,
    expect_cr: bool,
    expect_lf: bool,
) -> None:
    """The line endings of the original file are used in the new file."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            block_1
        """,
    )
    _ = rst_file.write_text(
        data=content,
        encoding="utf-8",
        newline=source_newline,
    )
    arguments = [
        "--no-pad-file",
        "--language",
        "python",
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert result.stderr == ""
    assert (b"\r\n" in result.stdout_bytes) == expect_crlf
    assert (b"\r" in result.stdout_bytes) == expect_cr
    assert (b"\n" in result.stdout_bytes) == expect_lf


def test_one_supported_markup_in_another_extension(*, tmp_path: Path) -> None:
    """
    Code blocks in a supported markup language in a file with an
    extension
    which matches another extension are not run.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        ```python
        print("In simple markdown code block")
        ```

        ```{code-block} python
        print("In MyST code-block")
        ```
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    # Empty because the Markdown-style code block is not run in.
    expected_output = ""
    assert result.stdout == expected_output
    assert result.stderr == ""


@karva.tags.parametrize(arg_names="extension", arg_values=[".unknown", ""])
def test_unknown_file_suffix(*, extension: str, tmp_path: Path) -> None:
    """An error is shown when the file suffix is not known."""
    runner = CliRunner()
    document_file = tmp_path / ("example" + extension)
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
            assert x == 4
        """,
    )
    _ = document_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        "cat",
        str(object=document_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code != 0, (result.stdout, result.stderr)
    expected_stderr = textwrap.dedent(
        text=f"""\
            Usage: doccmd [OPTIONS] [DOCUMENT_PATHS]...
            Try 'doccmd --help' for help.

            Error: Markup language not known for {document_file}.
            """,
    )

    assert result.stdout == ""
    assert result.stderr == expected_stderr


def test_custom_rst_file_suffixes(*, tmp_path: Path) -> None:
    """ReStructuredText files with custom suffixes are recognized."""
    runner = CliRunner()
    rst_file = tmp_path / "example.customrst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 1
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    rst_file_2 = tmp_path / "example.customrst2"
    content_2 = """\
    .. code-block:: python

        x = 2
    """
    _ = rst_file_2.write_text(data=content_2, encoding="utf-8")
    arguments = [
        "--no-pad-file",
        "--language",
        "python",
        "--command",
        "cat",
        "--rst-extension",
        ".customrst",
        "--rst-extension",
        ".customrst2",
        str(object=rst_file),
        str(object=rst_file_2),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    expected_output = textwrap.dedent(
        text="""\
        x = 1
        x = 2
        """,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert result.stdout == expected_output


def test_multi_part_rst_extension_direct_file(*, tmp_path: Path) -> None:
    """A direct file with a multi-dot configured suffix is processed.

    This is a regression test for a bug where a direct file ending in a
    configured multi-dot suffix (e.g. ``.test.rst``) was rejected with
    "Markup language not known".
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.test.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            multi_part_block
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--no-pad-file",
        "--language",
        "python",
        "--command",
        "cat",
        "--rst-extension",
        ".test.rst",
        "--myst-extension",
        ".",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert "multi_part_block" in result.stdout


def test_multi_part_rst_extension_in_directory(*, tmp_path: Path) -> None:
    """A multi-dot configured suffix is discovered in a directory.

    This is a regression test for a bug where directory discovery found a
    file ending in a configured multi-dot suffix (e.g. ``.test.rst``) but
    then crashed with ``KeyError`` when processing it.
    """
    runner = CliRunner()
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    rst_file = docs_dir / "example.test.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            multi_part_block
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--no-pad-file",
        "--language",
        "python",
        "--command",
        "cat",
        "--rst-extension",
        ".test.rst",
        "--myst-extension",
        ".",
        str(object=tmp_path),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert "multi_part_block" in result.stdout


def test_markdown_code_block_line_number(*, tmp_path: Path) -> None:
    """Line numbers in error messages for Markdown code blocks are correct.

    When a command reports an error with a line number from a padded
    temporary file, that line number should correspond to the correct
    line in the original Markdown source file.

    This is a regression test for a bug where Markdown code blocks
    had an off-by-one error in their reported line numbers. The padding
    was incorrect, causing error messages to point to the wrong line.

    For example, in a Markdown file:
        Line 1: Example
        Line 2: (empty)
        Line 3: ```python
        Line 4: syntax error here
        Line 5: ```

    An error on line 4 should be reported as line 4, not line 5.
    """
    runner = CliRunner()
    md_file = tmp_path / "example.md"
    # Line 1: "Example"
    # Line 2: empty
    # Line 3: ```python
    # Line 4: syntax error here
    # Line 5: ```
    content = textwrap.dedent(
        text="""\
        Example

        ```python
        syntax error here
        ```
        """,
    )
    _ = md_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        f"{Path(sys.executable).as_posix()}",
        str(object=md_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code != 0
    # The syntax error is on line 4 of the original file.
    # The error message should report line 4, not line 5.
    assert "line 4" in result.stderr


def test_norg(*, tmp_path: Path) -> None:
    """It is possible to run a command against a Norg file."""
    runner = CliRunner()
    source_file = tmp_path / "example.norg"
    content = textwrap.dedent(
        text="""\
        * Heading

        @code python
        x = 1
        @end

        @code python
        x = 2
        @end

        @code python
        x = 3
        @end
        """,
    )
    _ = source_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--command",
        "cat",
        str(object=source_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\
        x = 1
        x = 2
        x = 3
        """,
    )
    assert result.stdout == expected_output
    assert result.stderr == ""


def test_norg_in_directory(*, tmp_path: Path) -> None:
    """Norg files in a directory are discovered and processed."""
    runner = CliRunner()
    norg_file = tmp_path / "example.norg"
    norg_content = textwrap.dedent(
        text="""\
        @code python
        norg_block
        @end
        """,
    )
    _ = norg_file.write_text(data=norg_content, encoding="utf-8")

    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--command",
        "cat",
        str(object=tmp_path),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert "norg_block" in result.stdout


def test_custom_norg_extension(*, tmp_path: Path) -> None:
    """It is possible to use a custom extension for Norg files."""
    runner = CliRunner()
    source_file = tmp_path / "example.custom_norg"
    content = textwrap.dedent(
        text="""\
        @code python
        custom_extension_block
        @end
        """,
    )
    _ = source_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--norg-extension",
        ".custom_norg",
        "--no-pad-file",
        "--command",
        "cat",
        str(object=source_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\
        custom_extension_block
        """,
    )
    assert result.stdout == expected_output
    assert result.stderr == ""


@karva.tags.parametrize(
    arg_names=("group_padding_options", "expect_padding"),
    arg_values=[
        karva.param(["--pad-groups"], True, id="pad-groups"),
        karva.param(["--no-pad-groups"], False, id="no-pad-groups"),
    ],
)
def test_group_mdx_by_attribute(
    *,
    tmp_path: Path,
    group_padding_options: Sequence[str],
    expect_padding: bool,
) -> None:
    """MDX code blocks with matching attribute values are grouped together.

    Blocks with the same attribute value are combined into a single
    temporary file and passed to the command once, rather than being
    processed individually.
    """
    runner = CliRunner()
    mdx_file = tmp_path / "example.mdx"
    script = tmp_path / "print_underlined.py"
    content = textwrap.dedent(
        text="""\
        ```python group="example1"
        block_1
        ```

        ```python group="example2"
        block_2
        ```

        ```python group="example1"
        block_3
        ```

        ```python
        block_no_group
        ```
        """,
    )
    _ = mdx_file.write_text(data=content, encoding="utf-8")

    print_underlined_script = textwrap.dedent(
        text="""\
        import sys
        import pathlib

        # We strip here so that we don't have to worry about
        # the file padding.
        print(pathlib.Path(sys.argv[1]).read_text().strip())
        print("-------")
        """,
    )
    _ = script.write_text(data=print_underlined_script, encoding="utf-8")

    arguments = [
        "--no-pad-file",
        *group_padding_options,
        "--group-mdx-by-attribute",
        "group",
        "--language",
        "python",
        "--command",
        f"{Path(sys.executable).as_posix()} {script.as_posix()}",
        str(object=mdx_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
    )

    # Blocks with same "group" attribute value are grouped together
    # block_1 and block_3 have group="example1", so they are grouped
    # block_2 has group="example2", so it is separate
    # block_no_group has no group attribute, so it is processed normally
    if expect_padding:
        expected_output = textwrap.dedent(
            text="""\
            block_1







            block_3
            -------
            block_2
            -------
            block_no_group
            -------
            """,
        )
    else:
        expected_output = textwrap.dedent(
            text="""\
            block_1

            block_3
            -------
            block_2
            -------
            block_no_group
            -------
            """,
        )

    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert result.stdout == expected_output


def test_group_mdx_by_attribute_no_matches(
    *,
    tmp_path: Path,
) -> None:
    """Code blocks without the grouping attribute are processed
    individually.

    This ensures the grouping feature degrades gracefully when blocks
    don't have the specified attribute.
    """
    runner = CliRunner()
    mdx_file = tmp_path / "example.mdx"
    content = textwrap.dedent(
        text="""\
        ```python
        block_1
        ```

        ```python
        block_2
        ```
        """,
    )
    _ = mdx_file.write_text(data=content, encoding="utf-8")

    arguments = [
        "--no-pad-file",
        "--group-mdx-by-attribute",
        "group",
        "--language",
        "python",
        "--command",
        "cat",
        str(object=mdx_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
    )

    expected_output = textwrap.dedent(
        text="""\
        block_1
        block_2
        """,
    )

    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert result.stdout == expected_output


def test_group_mdx_by_attribute_custom_attribute_name(
    *,
    tmp_path: Path,
) -> None:
    """Any attribute name can be used for grouping.

    This flexibility allows grouping by attributes like 'file',
    'session', or any other custom attribute in MDX code blocks.
    """
    runner = CliRunner()
    mdx_file = tmp_path / "example.mdx"
    script = tmp_path / "print_underlined.py"
    content = textwrap.dedent(
        text="""\
        ```python file="example1.py"
        block_1
        ```

        ```python file="example1.py"
        block_2
        ```

        ```python file="example2.py"
        block_3
        ```
        """,
    )
    _ = mdx_file.write_text(data=content, encoding="utf-8")

    print_underlined_script = textwrap.dedent(
        text="""\
        import sys
        import pathlib

        print(pathlib.Path(sys.argv[1]).read_text().strip())
        print("-------")
        """,
    )
    _ = script.write_text(data=print_underlined_script, encoding="utf-8")

    arguments = [
        "--no-pad-file",
        "--no-pad-groups",
        "--group-mdx-by-attribute",
        "file",
        "--language",
        "python",
        "--command",
        f"{Path(sys.executable).as_posix()} {script.as_posix()}",
        str(object=mdx_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
    )

    # Blocks with file="example1.py" are grouped together
    expected_output = textwrap.dedent(
        text="""\
        block_1

        block_2
        -------
        block_3
        -------
        """,
    )

    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert result.stdout == expected_output


def test_group_mdx_by_attribute_only_mdx_files(
    *,
    tmp_path: Path,
) -> None:
    """Attribute-based grouping only applies to MDX files.

    RST and other file formats are processed normally even when
    attribute grouping is enabled.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    mdx_file = tmp_path / "example.mdx"

    rst_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            rst_block
        """,
    )
    _ = rst_file.write_text(data=rst_content, encoding="utf-8")

    mdx_content = textwrap.dedent(
        text="""\
        ```python group="example1"
        mdx_block_1
        ```

        ```python group="example1"
        mdx_block_2
        ```
        """,
    )
    _ = mdx_file.write_text(data=mdx_content, encoding="utf-8")

    script = tmp_path / "print_underlined.py"
    print_underlined_script = textwrap.dedent(
        text="""\
        import sys
        import pathlib

        print(pathlib.Path(sys.argv[1]).read_text().strip())
        print("-------")
        """,
    )
    _ = script.write_text(data=print_underlined_script, encoding="utf-8")

    arguments = [
        "--no-pad-file",
        "--no-pad-groups",
        "--group-mdx-by-attribute",
        "group",
        "--language",
        "python",
        "--command",
        f"{Path(sys.executable).as_posix()} {script.as_posix()}",
        str(object=rst_file),
        str(object=mdx_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
    )

    # RST block is processed normally, MDX blocks are grouped
    expected_output = textwrap.dedent(
        text="""\
        rst_block
        -------
        mdx_block_1

        mdx_block_2
        -------
        """,
    )

    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert result.stdout == expected_output


@karva.tags.parametrize(
    arg_names=(
        "fail_on_group_write_options",
        "expected_exit_code",
        "message_colour",
    ),
    arg_values=[
        (list[str](), 1, fg.red),
        (["--fail-on-group-write"], 1, fg.red),
        (["--no-fail-on-group-write"], 0, fg.yellow),
    ],
)
def test_group_mdx_by_attribute_modify_file(
    *,
    tmp_path: Path,
    fail_on_group_write_options: Sequence[str],
    expected_exit_code: int,
    message_colour: Graphic,
) -> None:
    """File modifications are blocked for grouped MDX code blocks.

    Since grouped blocks are combined into a single temporary file,
    writing back to the original source would be ambiguous. The tool
    detects this and reports which group was modified.
    """
    runner = CliRunner()
    mdx_file = tmp_path / "example.mdx"
    content = textwrap.dedent(
        text="""\
        ```python group="example1"
        a = 1
        b = 1
        c = 1
        ```
        """,
    )
    _ = mdx_file.write_text(data=content, encoding="utf-8")
    modify_code_script = textwrap.dedent(
        text="""\
        #!/usr/bin/env python

        import sys

        with open(sys.argv[1], "w") as file:
            file.write("foobar")
        """,
    )
    modify_code_file = tmp_path / "modify_code.py"
    _ = modify_code_file.write_text(data=modify_code_script, encoding="utf-8")
    arguments = [
        *fail_on_group_write_options,
        "--group-mdx-by-attribute",
        "group",
        "--language",
        "python",
        "--command",
        f"{Path(sys.executable).as_posix()} {modify_code_file.as_posix()}",
        str(object=mdx_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == expected_exit_code, (
        result.stdout,
        result.stderr,
    )
    new_content = mdx_file.read_text(encoding="utf-8")
    expected_content = content
    assert new_content == expected_content

    expected_stderr = textwrap.dedent(
        text=f"""\
            {message_colour}Writing to a group is not supported.

            A command modified the contents of examples in the group ending on line 1 in {mdx_file.as_posix()}.

            Diff:

            --- original

            +++ modified

            @@ -1,3 +1 @@

            -a = 1
            -b = 1
            -c = 1
            +foobar{reset}
            """,  # noqa: E501
    )
    assert result.stderr == expected_stderr


def test_group_mdx_by_attribute_no_default_markers_in_mdx(
    *,
    tmp_path: Path,
) -> None:
    """Default group markers are not applied to MDX files with attribute
    grouping.

    When using ``--group-mdx-by-attribute``, the default "all" marker should
    not be added to the default_group_markers set. This means MDX files
    should not process 'group doccmd[all]' directives, as attribute
    grouping is mutually exclusive with marker-based grouping. Blocks
    within those directives should be processed normally based on their
    attributes.
    """
    runner = CliRunner()
    mdx_file = tmp_path / "example.mdx"
    content = textwrap.dedent(
        text="""\
        <!--- group doccmd[all]: start -->

        ```python
        block_without_attribute
        ```

        ```python group="example1"
        block_1
        ```

        <!--- group doccmd[all]: end -->

        ```python group="example1"
        block_2
        ```
        """,
    )
    _ = mdx_file.write_text(data=content, encoding="utf-8")

    script = tmp_path / "print_underlined.py"
    print_underlined_script = textwrap.dedent(
        text="""\
        import sys
        import pathlib

        print(pathlib.Path(sys.argv[1]).read_text().strip())
        print("-------")
        """,
    )
    _ = script.write_text(data=print_underlined_script, encoding="utf-8")

    arguments = [
        "--no-pad-file",
        "--no-pad-groups",
        "--group-mdx-by-attribute",
        "group",
        "--language",
        "python",
        "--command",
        f"{Path(sys.executable).as_posix()} {script.as_posix()}",
        str(object=mdx_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
    )

    # The 'group doccmd[all]' directive should be ignored in MDX files.
    # Blocks are processed based on their attributes:
    # - block_without_attribute is processed individually (no group attribute)
    # - block_1 and block_2 are grouped together (both have group="example1")
    expected_output = textwrap.dedent(
        text="""\
        block_without_attribute
        -------
        block_1

        block_2
        -------
        """,
    )

    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert result.stdout == expected_output


def test_group_mdx_by_attribute_default_markers_in_rst(
    *,
    tmp_path: Path,
) -> None:
    """Default group markers still work in RST files with MDX attribute
    grouping.

    When using ``--group-mdx-by-attribute``, non-MDX files (like RST) should
    still support the default 'group doccmd[all]' directive. The default
    marker should only be excluded for MDX files, not for all file
    types.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    mdx_file = tmp_path / "example.mdx"

    rst_content = textwrap.dedent(
        text="""\
        .. group doccmd[all]: start

        .. code-block:: python

            rst_group_block_1

        .. code-block:: python

            rst_group_block_2

        .. group doccmd[all]: end

        .. code-block:: python

            rst_single_block
        """,
    )
    _ = rst_file.write_text(data=rst_content, encoding="utf-8")

    mdx_content = textwrap.dedent(
        text="""\
        ```python group="example1"
        mdx_block_1
        ```

        ```python group="example1"
        mdx_block_2
        ```
        """,
    )
    _ = mdx_file.write_text(data=mdx_content, encoding="utf-8")

    script = tmp_path / "print_underlined.py"
    print_underlined_script = textwrap.dedent(
        text="""\
        import sys
        import pathlib

        print(pathlib.Path(sys.argv[1]).read_text().strip())
        print("-------")
        """,
    )
    _ = script.write_text(data=print_underlined_script, encoding="utf-8")

    arguments = [
        "--no-pad-file",
        "--no-pad-groups",
        "--group-mdx-by-attribute",
        "group",
        "--language",
        "python",
        "--command",
        f"{Path(sys.executable).as_posix()} {script.as_posix()}",
        str(object=rst_file),
        str(object=mdx_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
    )

    # RST file should have its 'group doccmd[all]' directive respected,
    # grouping the two blocks together. MDX blocks should be grouped
    # by their attribute value.
    expected_output = textwrap.dedent(
        text="""\
        rst_group_block_1

        rst_group_block_2
        -------
        rst_single_block
        -------
        mdx_block_1

        mdx_block_2
        -------
        """,
    )

    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert result.stdout == expected_output


@karva.tags.parametrize(
    arg_names=("fail_on_parse_error_options", "expected_exit_code"),
    arg_values=[
        (list[str](), 0),
        (["--fail-on-parse-error"], 1),
    ],
)
def test_group_start_without_end(
    *,
    tmp_path: Path,
    fail_on_parse_error_options: Sequence[str],
    expected_exit_code: int,
) -> None:
    """Error if a group is started but not ended."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. group doccmd[all]: start

        .. code-block:: python

            print("Hello")
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")

    arguments = [
        *fail_on_parse_error_options,
        "--language",
        "python",
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == expected_exit_code, (
        result.stdout,
        result.stderr,
    )
    expected_error = (
        f"{fg.red}Could not parse {rst_file}: "
        "'group doccmd[all]: start' must be followed by "
        f"'group doccmd[all]: end'{reset}"
    )
    assert result.stderr == expected_error + "\n"


def test_group_nested_start_without_end(*, tmp_path: Path) -> None:
    """Error if nested group start directives are not properly closed."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. group doccmd[all]: start

        .. code-block:: python

            print("First")

        .. group doccmd[all]: start

        .. code-block:: python

            print("Second")

        .. group doccmd[all]: end
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")

    arguments = [
        "--fail-on-parse-error",
        "--language",
        "python",
        "--command",
        "cat",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 1, (
        result.stdout,
        result.stderr,
    )
    expected_error = (
        f"{fg.red}Could not parse {rst_file}: "
        "'group doccmd[all]: start' must be followed by "
        f"'group doccmd[all]: end'{reset}"
    )
    assert result.stderr == expected_error + "\n"


def test_group_file_with_manual_group_directive(
    *,
    tmp_path: Path,
) -> None:
    """Test that manual group directives don't conflict with --group-file.

    When --group-file is enabled, manual group directives (like 'group
    doccmd[all]: start/end') should be ignored to avoid conflicts. This
    test verifies that files with manual group directives can still be
    processed correctly when --group-file is enabled.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    script = tmp_path / "print_underlined.py"
    content = textwrap.dedent(
        text="""\
        .. group doccmd[all]: start

        .. code-block:: python

            block_1

        .. code-block:: python

            block_2

        .. group doccmd[all]: end

        .. code-block:: python

            block_3
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")

    print_underlined_script = textwrap.dedent(
        text="""\
        import sys
        import pathlib

        print(pathlib.Path(sys.argv[1]).read_text().strip())
        print("-------")
        """,
    )
    _ = script.write_text(data=print_underlined_script, encoding="utf-8")

    arguments = [
        "--no-pad-file",
        "--no-pad-groups",
        "--group-file",
        "--language",
        "python",
        "--command",
        f"{Path(sys.executable).as_posix()} {script.as_posix()}",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
    )

    # All blocks should be grouped at the file level, ignoring manual
    # directives
    expected_output = textwrap.dedent(
        text="""\
        block_1

        block_2

        block_3
        -------
        """,
    )

    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert result.stdout == expected_output


def test_group_file_with_sphinx_jinja2_no_language(
    *,
    tmp_path: Path,
) -> None:
    """Test --group-file with --sphinx-jinja2 but no --language.

    When --group-file is enabled with --sphinx-jinja2 but without any
    --language options, GroupAllParser should not be created since there
    are no code block languages to process. The sphinx-jinja2 blocks should
    still be processed individually (not grouped) since they use a different
    parser.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    script = tmp_path / "print_underlined.py"
    content = textwrap.dedent(
        text="""\
        Some text.

        .. jinja::

            {% set x = 1 %}
            {{ x }}

        More text.

        .. jinja::

            {% set y = 2 %}
            {{ y }}
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")

    print_underlined_script = textwrap.dedent(
        text="""\
        import sys
        import pathlib

        print(pathlib.Path(sys.argv[1]).read_text().strip())
        print("-------")
        """,
    )
    _ = script.write_text(data=print_underlined_script, encoding="utf-8")

    arguments = [
        "--no-pad-file",
        "--no-pad-groups",
        "--group-file",
        "--sphinx-jinja2",
        "--command",
        f"{Path(sys.executable).as_posix()} {script.as_posix()}",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
    )

    # Jinja2 blocks should be processed individually, not grouped
    # because --group-file only groups code blocks of specified languages
    expected_output = textwrap.dedent(
        text="""\
        {% set x = 1 %}
        {{ x }}
        -------
        {% set y = 2 %}
        {{ y }}
        -------
        """,
    )

    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert result.stdout == expected_output


def test_custom_myst_file_suffixes(*, tmp_path: Path) -> None:
    """MyST files with custom suffixes are recognized."""
    runner = CliRunner()
    myst_file = tmp_path / "example.custommyst"
    content = textwrap.dedent(
        text="""\
        ```python
        x = 1
        ```
        """,
    )
    _ = myst_file.write_text(data=content, encoding="utf-8")
    myst_file_2 = tmp_path / "example.custommyst2"
    content_2 = """\
    ```python
    x = 2
    ```
    """
    _ = myst_file_2.write_text(data=content_2, encoding="utf-8")
    arguments = [
        "--no-pad-file",
        "--language",
        "python",
        "--command",
        "cat",
        "--myst-extension",
        ".custommyst",
        "--myst-extension",
        ".custommyst2",
        str(object=myst_file),
        str(object=myst_file_2),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    expected_output = textwrap.dedent(
        text="""\
        x = 1
        x = 2
        """,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert result.stdout == expected_output
    assert result.stderr == ""


@karva.tags.parametrize(
    arg_names=("options", "expected_output"),
    arg_values=[
        # We cannot test the actual behavior of using a pseudo-terminal,
        # as CI (e.g. GitHub Actions) does not support it.
        # Therefore we do not test the `--use-pty yes` option.
        (["--use-pty", "no"], "stdout is not a terminal."),
        # We are not really testing the detection mechanism.
        (["--use-pty", "detect"], "stdout is not a terminal."),
    ],
    ids=["use-pty-no", "use-pty-detect"],
)
def test_pty(
    *,
    tmp_path: Path,
    options: Sequence[str],
    expected_output: str,
) -> None:
    """Test options for using pseudo-terminal."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    tty_test = textwrap.dedent(
        text="""\
        import sys

        if sys.stdout.isatty():
            print("stdout is a terminal.")
        else:
            print("stdout is not a terminal.")
        """,
    )
    script = tmp_path / "my_script.py"
    _ = script.write_text(data=tty_test)
    script.chmod(mode=stat.S_IRUSR | stat.S_IWUSR | stat.S_IXUSR)
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            block_1
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        *options,
        "--no-pad-file",
        "--language",
        "python",
        "--command",
        f"{Path(sys.executable).as_posix()} {script.as_posix()}",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert result.stderr == ""
    assert result.stdout.strip() == expected_output


@karva.tags.parametrize(
    arg_names="option",
    arg_values=[
        "--rst-extension",
        "--myst-extension",
        "--markdown-extension",
        "--mdx-extension",
        "--djot-extension",
    ],
)
def test_source_given_extension_no_leading_period(
    *,
    tmp_path: Path,
    option: str,
) -> None:
    """
    An error is shown when a given source file extension is given with
    no
    leading period.
    """
    runner = CliRunner()
    source_file = tmp_path / "example.rst"
    content = "Hello world"
    _ = source_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        "cat",
        option,
        "customrst",
        str(object=source_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code != 0, (result.stdout, result.stderr)
    expected_stderr = textwrap.dedent(
        text=f"""\
            Usage: doccmd [OPTIONS] [DOCUMENT_PATHS]...
            Try 'doccmd --help' for help.

            Error: Invalid value for '{option}': 'customrst' does not start with a '.'.
            """,  # noqa: E501
    )
    assert result.stdout == ""
    assert result.stderr == expected_stderr


def test_overlapping_extensions(*, tmp_path: Path) -> None:
    """
    An error is shown if there are overlapping extensions between --rst-
    extension and --myst-extension.
    """
    runner = CliRunner()
    source_file = tmp_path / "example.custom"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 1
        """,
    )
    _ = source_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        "cat",
        "--rst-extension",
        ".custom",
        "--myst-extension",
        ".custom",
        "--rst-extension",
        ".custom2",
        "--myst-extension",
        ".custom2",
        str(object=source_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code != 0, (result.stdout, result.stderr)
    expected_stderr = textwrap.dedent(
        text="""\
            Usage: doccmd [OPTIONS] [DOCUMENT_PATHS]...
            Try 'doccmd --help' for help.

            Error: Overlapping suffixes between MyST and reStructuredText: .custom, .custom2.
            """,  # noqa: E501
    )
    assert result.stdout == ""
    assert result.stderr == expected_stderr


def test_overlapping_markdown_mdx_extensions(*, tmp_path: Path) -> None:
    """
    An error is shown if there are overlapping extensions for Markdown
    and MDX.
    """
    runner = CliRunner()
    source_file = tmp_path / "example.shared"
    content = textwrap.dedent(
        text="""\
        ```python
        y = 1
        ```
        """,
    )
    _ = source_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        "cat",
        "--markdown-extension",
        ".shared",
        "--mdx-extension",
        ".shared",
        str(object=source_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code != 0, (result.stdout, result.stderr)
    expected_stderr = textwrap.dedent(
        text="""\
            Usage: doccmd [OPTIONS] [DOCUMENT_PATHS]...
            Try 'doccmd --help' for help.

            Error: Overlapping suffixes between Markdown and MDX: .shared.
            """,
    )
    assert result.stdout == ""
    assert result.stderr == expected_stderr


def test_overlapping_markdown_djot_extensions(*, tmp_path: Path) -> None:
    """
    An error is shown if there are overlapping extensions for Markdown
    and
    Djot.
    """
    runner = CliRunner()
    source_file = tmp_path / "example.shared"
    content = textwrap.dedent(
        text="""\
        ```python
        y = 1
        ```
        """,
    )
    _ = source_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--command",
        "cat",
        "--markdown-extension",
        ".shared",
        "--djot-extension",
        ".shared",
        str(object=source_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code != 0, (result.stdout, result.stderr)
    expected_stderr = textwrap.dedent(
        text="""\
            Usage: doccmd [OPTIONS] [DOCUMENT_PATHS]...
            Try 'doccmd --help' for help.

            Error: Overlapping suffixes between Markdown and Djot: .shared.
            """,
    )
    assert result.stdout == ""
    assert result.stderr == expected_stderr


def test_overlapping_extensions_dot(*, tmp_path: Path) -> None:
    """No error is shown if multiple extension types are '.'."""
    runner = CliRunner()
    source_file = tmp_path / "example.custom"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 1
        """,
    )
    _ = source_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--command",
        "cat",
        "--rst-extension",
        ".",
        "--myst-extension",
        ".",
        "--rst-extension",
        ".custom",
        str(object=source_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\
        x = 1
        """,
    )
    assert result.stdout == expected_output
    assert result.stderr == ""


def test_markdown(*, tmp_path: Path) -> None:
    """It is possible to run a command against a Markdown file."""
    runner = CliRunner()
    source_file = tmp_path / "example.md"
    content = textwrap.dedent(
        text="""\
        % skip doccmd[all]: next

        ```python
            x = 1
        ```

        <!--- skip doccmd[all]: next -->

        ```python
            x = 2
        ```

        ```python
            x = 3
        ```

        - ```python
          import asyncio
          ```

        - ```python
          import asyncio
          ```python
          import httpx
          ```

        ````python
        \"\"\"
        ```python
        import asyncio
        ```
        \"\"\"
        `````
        """,
    )
    _ = source_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--command",
        "cat",
        "--rst-extension",
        ".",
        "--myst-extension",
        ".",
        "--markdown-extension",
        ".md",
        str(object=source_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\
        {indent}x = 1
        {indent}x = 3
        import asyncio
        import asyncio
        ```python
        import httpx
        \"\"\"
        ```python
        import asyncio
        ```
        \"\"\"
        """,
    ).format(indent="    ")
    # The first skip directive is not run as "%" is not a valid comment in
    # Markdown.
    #
    # The second skip directive is run as `<!--- skip doccmd[all]:
    # next -->` is a valid comment in Markdown.
    #
    # A fenced code block indented inside a list item is detected.
    #
    # A closing fence with an info string is not a valid closing fence
    # (CommonMark spec section 4.5), so the content is part of one block.
    #
    # A code block opened with 4+ backticks can contain triple backticks
    # as literal text.
    assert result.stdout == expected_output
    assert result.stderr == ""


def test_djot(*, tmp_path: Path) -> None:
    """It is possible to run a command against a Djot file."""
    runner = CliRunner()
    source_file = tmp_path / "example.djot"
    content = textwrap.dedent(
        text="""\
        {% skip doccmd[all]: next %}

        ```python
            x = 1
        ```

        {% skip doccmd[all]: next %}

        ```python
            x = 2
        ```

        ```python
            x = 3
        ```
        """,
    )
    _ = source_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--command",
        "cat",
        str(object=source_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\
        x = 3
        """,
    )
    assert result.stdout == expected_output
    assert result.stderr == ""


def test_djot_implicit_code_block_closure(*, tmp_path: Path) -> None:
    """Djot code blocks are correctly parsed when implicitly closed."""
    runner = CliRunner()
    source_file = tmp_path / "example.djot"
    # Code block inside a blockquote without an explicit closing fence
    content = textwrap.dedent(
        text="""\
        > ```python
        > code in a
        > block quote

        Paragraph.
        """,
    )
    _ = source_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--no-write-to-file",
        "--command",
        "cat",
        str(object=source_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    # The code block should be parsed correctly despite lacking a closing fence
    expected_output = textwrap.dedent(
        text="""\
        code in a
        block quote
        """,
    )
    assert result.stdout == expected_output
    assert result.stderr == ""


def test_mdx(*, tmp_path: Path) -> None:
    """It is possible to run a command against an MDX file."""
    runner = CliRunner()
    source_file = tmp_path / "example.mdx"
    content = textwrap.dedent(
        text="""\
        <!--- skip doccmd[all]: next -->

        ```python
            y = 1
        ```

        ```python
            y = 2
        ```
        """,
    )
    _ = source_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--command",
        "cat",
        str(object=source_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\
        y = 2
        """,
    )
    assert result.stdout == expected_output
    assert result.stderr == ""


def test_mdx_parametrized_code_blocks(*, tmp_path: Path) -> None:
    """
    MDX code blocks with parameters (like title) are correctly
    parsed.
    """
    runner = CliRunner()
    source_file = tmp_path / "example.mdx"
    content = textwrap.dedent(
        text="""\
        ```python showLineNumbers title="world.py"
        print("hello from python")
        ```

        ```js title="script.js"
        console.log("javascript");
        ```
        """,
    )
    _ = source_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--command",
        "cat",
        str(object=source_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\
        print("hello from python")
        """,
    )
    assert result.stdout == expected_output
    assert result.stderr == ""


def test_directory(*, tmp_path: Path) -> None:
    """All source files in a given directory are worked on."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    rst_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            rst_1_block
        """,
    )
    _ = rst_file.write_text(data=rst_content, encoding="utf-8")
    md_file = tmp_path / "example.md"
    md_content = textwrap.dedent(
        text="""\
        ```python
        md_1_block
        ```
        """,
    )
    _ = md_file.write_text(data=md_content, encoding="utf-8")
    sub_directory = tmp_path / "subdir"
    sub_directory.mkdir()
    rst_file_in_sub_directory = sub_directory / "subdir_example.rst"
    subdir_rst_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            rst_subdir_1_block
        """,
    )
    _ = rst_file_in_sub_directory.write_text(
        data=subdir_rst_content,
        encoding="utf-8",
    )

    sub_directory_with_known_file_extension = sub_directory / "subdir.rst"
    sub_directory_with_known_file_extension.mkdir()

    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--command",
        "cat",
        str(object=tmp_path),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, result.stderr
    expected_output = textwrap.dedent(
        text="""\
        md_1_block
        rst_1_block
        rst_subdir_1_block
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


def test_de_duplication_source_files_and_dirs(*, tmp_path: Path) -> None:
    """
    If a file is given which is within a directory that is also given,
    the file
    is de-duplicated.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    rst_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            rst_1_block
        """,
    )
    _ = rst_file.write_text(data=rst_content, encoding="utf-8")
    sub_directory = tmp_path / "subdir"
    sub_directory.mkdir()
    rst_file_in_sub_directory = sub_directory / "subdir_example.rst"
    subdir_rst_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            rst_subdir_1_block
        """,
    )
    _ = rst_file_in_sub_directory.write_text(
        data=subdir_rst_content,
        encoding="utf-8",
    )

    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--command",
        "cat",
        str(object=tmp_path),
        str(object=sub_directory),
        str(object=rst_file_in_sub_directory),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, result.stderr
    expected_output = textwrap.dedent(
        text="""\
        rst_1_block
        rst_subdir_1_block
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


def test_max_depth(*, tmp_path: Path) -> None:
    """
    The --max-depth option limits the depth of directories to search for
    files.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    rst_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            rst_1_block
        """,
    )
    _ = rst_file.write_text(data=rst_content, encoding="utf-8")

    sub_directory = tmp_path / "subdir"
    sub_directory.mkdir()
    rst_file_in_sub_directory = sub_directory / "subdir_example.rst"
    subdir_rst_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            rst_subdir_1_block
        """,
    )
    _ = rst_file_in_sub_directory.write_text(
        data=subdir_rst_content,
        encoding="utf-8",
    )

    sub_sub_directory = sub_directory / "subsubdir"
    sub_sub_directory.mkdir()
    rst_file_in_sub_sub_directory = sub_sub_directory / "subsubdir_example.rst"
    subsubdir_rst_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            rst_subsubdir_1_block
        """,
    )
    _ = rst_file_in_sub_sub_directory.write_text(
        data=subsubdir_rst_content,
        encoding="utf-8",
    )

    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--command",
        "cat",
        "--max-depth",
        "1",
        str(object=tmp_path),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, result.stderr
    expected_output = textwrap.dedent(
        text="""\
        rst_1_block
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""

    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--command",
        "cat",
        "--max-depth",
        "2",
        str(object=tmp_path),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, result.stderr
    expected_output = textwrap.dedent(
        text="""\
        rst_1_block
        rst_subdir_1_block
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""

    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--command",
        "cat",
        "--max-depth",
        "3",
        str(object=tmp_path),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, result.stderr
    expected_output = textwrap.dedent(
        text="""\
        rst_1_block
        rst_subdir_1_block
        rst_subsubdir_1_block
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


def test_exclude_files_from_recursed_directories(*, tmp_path: Path) -> None:
    """
    Files with names matching the exclude pattern are not processed when
    recursing directories.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    rst_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            rst_1_block
        """,
    )
    _ = rst_file.write_text(data=rst_content, encoding="utf-8")

    sub_directory = tmp_path / "subdir"
    sub_directory.mkdir()
    rst_file_in_sub_directory = sub_directory / "subdir_example.rst"
    subdir_rst_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            rst_subdir_1_block
        """,
    )
    _ = rst_file_in_sub_directory.write_text(
        data=subdir_rst_content,
        encoding="utf-8",
    )

    excluded_file = sub_directory / "exclude_me.rst"
    excluded_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            excluded_block
        """,
    )
    _ = excluded_file.write_text(data=excluded_content, encoding="utf-8")

    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--command",
        "cat",
        "--exclude",
        "exclude_*e.*",
        str(object=tmp_path),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, result.stderr
    expected_output = textwrap.dedent(
        text="""\
        rst_1_block
        rst_subdir_1_block
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


def test_multiple_exclude_patterns(*, tmp_path: Path) -> None:
    """
    Files matching any of the exclude patterns are not processed when
    recursing
    directories.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    rst_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            rst_1_block
        """,
    )
    _ = rst_file.write_text(data=rst_content, encoding="utf-8")

    sub_directory = tmp_path / "subdir"
    sub_directory.mkdir()
    rst_file_in_sub_directory = sub_directory / "subdir_example.rst"
    subdir_rst_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            rst_subdir_1_block
        """,
    )
    _ = rst_file_in_sub_directory.write_text(
        data=subdir_rst_content,
        encoding="utf-8",
    )

    excluded_file_1 = sub_directory / "exclude_me.rst"
    excluded_content_1 = """\
    .. code-block:: python

        excluded_block_1
    """
    _ = excluded_file_1.write_text(data=excluded_content_1, encoding="utf-8")

    excluded_file_2 = sub_directory / "ignore_me.rst"
    excluded_content_2 = """\
    .. code-block:: python

        excluded_block_2
    """
    _ = excluded_file_2.write_text(data=excluded_content_2, encoding="utf-8")

    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--command",
        "cat",
        "--exclude",
        "exclude_*e.*",
        "--exclude",
        "ignore_*e.*",
        str(object=tmp_path),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, result.stderr
    expected_output = textwrap.dedent(
        text="""\
        rst_1_block
        rst_subdir_1_block
        """,
    )

    assert result.stdout == expected_output
    assert result.stderr == ""


@karva.tags.parametrize(
    arg_names=("fail_on_parse_error_options", "expected_exit_code"),
    arg_values=[
        (list[str](), 0),
        (["--fail-on-parse-error"], 1),
    ],
)
def test_lexing_exception(
    *,
    tmp_path: Path,
    fail_on_parse_error_options: Sequence[str],
    expected_exit_code: int,
) -> None:
    """
    Lexing exceptions are handled when an invalid source file is
    given.
    """
    runner = CliRunner()
    source_file = tmp_path / "invalid_example.md"
    invalid_content = textwrap.dedent(
        text="""\
        % skip doccmd[all]:

        ```python
        print("Hello")
        ```
        """,
    )
    _ = source_file.write_text(data=invalid_content, encoding="utf-8")
    arguments = [
        *fail_on_parse_error_options,
        "--language",
        "python",
        "--command",
        "cat",
        str(object=source_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == expected_exit_code, (
        result.stdout,
        result.stderr,
    )
    expected_stderr = (
        f"{fg.red}Could not parse {source_file}: "
        f"malformed arguments to skip doccmd[all]: ''{reset}\n"
    )
    assert result.stderr == expected_stderr


@karva.tags.parametrize(
    arg_names="file_padding_options",
    arg_values=[
        list[str](),
        ["--no-pad-file"],
    ],
)
@karva.tags.parametrize(
    arg_names=("group_marker", "group_marker_options"),
    arg_values=[
        ("all", list[str]()),
        ("custom-marker", ["--group-marker", "custom-marker"]),
    ],
)
@karva.tags.parametrize(
    arg_names=("group_padding_options", "expect_padding"),
    arg_values=[
        (list[str](), True),
        (["--no-pad-groups"], False),
    ],
)
def test_group_blocks(
    *,
    tmp_path: Path,
    file_padding_options: Sequence[str],
    group_marker: str,
    group_marker_options: Sequence[str],
    group_padding_options: Sequence[str],
    expect_padding: bool,
) -> None:
    """It is possible to group some blocks together.

    Code blocks between a group start and end marker are concatenated
    and passed as a single input to the command.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    script = tmp_path / "print_underlined.py"
    content = textwrap.dedent(
        text=f"""\
        .. code-block:: python

            block_1

        .. group doccmd[{group_marker}]: start

        .. code-block:: python

            block_group_1

        .. code-block:: python

            block_group_2

        .. group doccmd[{group_marker}]: end

        .. code-block:: python

            block_3
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")

    print_underlined_script = textwrap.dedent(
        text="""\
        import sys
        import pathlib

        # We strip here so that we don't have to worry about
        # the file padding.
        print(pathlib.Path(sys.argv[1]).read_text().strip())
        print("-------")
        """,
    )
    _ = script.write_text(data=print_underlined_script, encoding="utf-8")

    arguments = [
        *file_padding_options,
        *group_padding_options,
        *group_marker_options,
        "--language",
        "python",
        "--command",
        f"{Path(sys.executable).as_posix()} {script.as_posix()}",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
    )
    # The expected output is that the content outside the group remains
    # unchanged, while the contents inside the group are merged.
    if expect_padding:
        expected_output = textwrap.dedent(
            text="""\
            block_1
            -------
            block_group_1



            block_group_2
            -------
            block_3
            -------
            """,
        )
    else:
        expected_output = textwrap.dedent(
            text="""\
            block_1
            -------
            block_group_1

            block_group_2
            -------
            block_3
            -------
            """,
        )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert result.stdout == expected_output
    assert result.stderr == ""


@karva.tags.parametrize(
    arg_names=(
        "fail_on_group_write_options",
        "expected_exit_code",
        "message_colour",
    ),
    arg_values=[
        (list[str](), 1, fg.red),
        (["--fail-on-group-write"], 1, fg.red),
        (["--no-fail-on-group-write"], 0, fg.yellow),
    ],
)
def test_modify_file_single_group_block(
    *,
    tmp_path: Path,
    fail_on_group_write_options: Sequence[str],
    expected_exit_code: int,
    message_colour: Graphic,
) -> None:
    """Commands in groups cannot modify files in single grouped blocks."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. group doccmd[all]: start

        .. code-block:: python

            a = 1
            b = 1
            c = 1

        .. group doccmd[all]: end
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    modify_code_script = textwrap.dedent(
        text="""\
        #!/usr/bin/env python

        import sys

        with open(sys.argv[1], "w") as file:
            file.write("foobar")
        """,
    )
    modify_code_file = tmp_path / "modify_code.py"
    _ = modify_code_file.write_text(data=modify_code_script, encoding="utf-8")
    arguments = [
        *fail_on_group_write_options,
        "--language",
        "python",
        "--command",
        f"{Path(sys.executable).as_posix()} {modify_code_file.as_posix()}",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == expected_exit_code, (
        result.stdout,
        result.stderr,
    )
    new_content = rst_file.read_text(encoding="utf-8")
    expected_content = content
    assert new_content == expected_content

    expected_stderr = textwrap.dedent(
        text=f"""\
            {message_colour}Writing to a group is not supported.

            A command modified the contents of examples in the group ending on line 3 in {rst_file.as_posix()}.

            Diff:

            --- original

            +++ modified

            @@ -1,3 +1 @@

            -a = 1
            -b = 1
            -c = 1
            +foobar{reset}
            """,  # noqa: E501
    )
    assert result.stderr == expected_stderr


@karva.tags.parametrize(
    arg_names=(
        "fail_on_group_write_options",
        "expected_exit_code",
        "message_colour",
    ),
    arg_values=[
        (list[str](), 1, fg.red),
        (["--fail-on-group-write"], 1, fg.red),
        (["--no-fail-on-group-write"], 0, fg.yellow),
    ],
)
def test_modify_file_multiple_group_blocks(
    *,
    tmp_path: Path,
    fail_on_group_write_options: Sequence[str],
    expected_exit_code: int,
    message_colour: Graphic,
) -> None:
    """Commands in groups cannot modify files in multiple grouped commands."""
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. group doccmd[all]: start

        .. code-block:: python

            a = 1
            b = 1

        .. code-block:: python

            c = 1

        .. group doccmd[all]: end
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    modify_code_script = textwrap.dedent(
        text="""\
        #!/usr/bin/env python

        import sys

        with open(sys.argv[1], "w") as file:
            file.write("foobar")
        """,
    )
    modify_code_file = tmp_path / "modify_code.py"
    _ = modify_code_file.write_text(data=modify_code_script, encoding="utf-8")
    arguments = [
        *fail_on_group_write_options,
        "--language",
        "python",
        "--command",
        f"{Path(sys.executable).as_posix()} {modify_code_file.as_posix()}",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == expected_exit_code, (
        result.stdout,
        result.stderr,
    )
    new_content = rst_file.read_text(encoding="utf-8")
    expected_content = content
    assert new_content == expected_content

    expected_stderr = textwrap.dedent(
        text=f"""\
            {message_colour}Writing to a group is not supported.

            A command modified the contents of examples in the group ending on line 3 in {rst_file.as_posix()}.

            Diff:

            --- original

            +++ modified

            @@ -1,6 +1 @@

            -a = 1
            -b = 1
            -
            -
            -
            -c = 1
            +foobar{reset}
            """,  # noqa: E501
    )
    assert result.stderr == expected_stderr


def test_jinja2(*, tmp_path: Path) -> None:
    """It is possible to run commands against sphinx-jinja2 blocks."""
    runner = CliRunner()
    source_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. jinja::

            {% set x = 1 %}
            {{ x }}

            .. Nested code block

            .. code-block:: python

               x = 2
               print(x)
        """,
    )
    _ = source_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--sphinx-jinja2",
        "--command",
        "cat",
        str(object=source_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, (result.stdout, result.stderr)
    expected_output = textwrap.dedent(
        text="""\


        {% set x = 1 %}
        {{ x }}

        .. Nested code block

        .. code-block:: python

           x = 2
           print(x)
        """
    )
    assert result.stdout == expected_output
    assert result.stderr == ""


def test_empty_language_given(*, tmp_path: Path) -> None:
    """An error is shown when an empty language is given."""
    runner = CliRunner()
    source_file = tmp_path / "example.rst"
    content = ""
    _ = source_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--command",
        "cat",
        "--language",
        "",
        str(object=source_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code != 0, (result.stdout, result.stderr)
    expected_stderr = textwrap.dedent(
        text="""\
            Usage: doccmd [OPTIONS] [DOCUMENT_PATHS]...
            Try 'doccmd --help' for help.

            Error: Invalid value for '-l' / '--language': This value cannot be empty.
            """,  # noqa: E501
    )
    assert result.stdout == ""
    assert result.stderr == expected_stderr


def test_continue_on_error_multiple_files(*, tmp_path: Path) -> None:
    """With --continue-on-error, execution continues across files when
    errors
    occur.

    The tool collects all errors and exits with the highest error code.
    """
    runner = CliRunner()
    highest_exit_code = 42
    lowest_exit_code = 7

    rst_file1 = tmp_path / "example1.rst"
    content1 = textwrap.dedent(
        text=f"""\
        .. code-block:: python

            import sys
            sys.exit({highest_exit_code})
        """,
    )
    _ = rst_file1.write_text(data=content1, encoding="utf-8")

    rst_file2 = tmp_path / "example2.rst"
    content2 = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 2 + 2
            assert x == 4
        """,
    )
    _ = rst_file2.write_text(data=content2, encoding="utf-8")

    rst_file3 = tmp_path / "example3.rst"
    content3 = textwrap.dedent(
        text=f"""\
        .. code-block:: python

            import sys
            sys.exit({lowest_exit_code})
        """,
    )
    _ = rst_file3.write_text(data=content3, encoding="utf-8")

    arguments = [
        "--language",
        "python",
        "--command",
        Path(sys.executable).as_posix(),
        "--continue-on-error",
        str(object=rst_file1),
        str(object=rst_file2),
        str(object=rst_file3),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == highest_exit_code, (
        result.stdout,
        result.stderr,
    )


def test_continue_on_error_encoding_error(*, tmp_path: Path) -> None:
    """
    With --continue-on-error and --fail-on-parse-error, encoding errors
    are
    collected and execution continues.
    """
    runner = CliRunner()

    rst_file1 = tmp_path / "bad_encoding.rst"
    _ = rst_file1.write_bytes(data=Path(sys.executable).read_bytes())

    rst_file2 = tmp_path / "valid.rst"
    content2 = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 1 + 1
        """,
    )
    _ = rst_file2.write_text(data=content2, encoding="utf-8")

    arguments = [
        "--fail-on-parse-error",
        "--continue-on-error",
        "--language",
        "python",
        "--command",
        "cat",
        str(object=rst_file1),
        str(object=rst_file2),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 1, (result.stdout, result.stderr)
    expected_stderr = (
        f"{fg.red}Could not determine encoding for {rst_file1}.{reset}\n"
    )
    assert result.stderr == expected_stderr


def test_continue_on_error_parse_error(*, tmp_path: Path) -> None:
    """
    With --continue-on-error and --fail-on-parse-error, parse errors are
    collected and execution continues.
    """
    runner = CliRunner()

    source_file1 = tmp_path / "invalid_example.md"
    invalid_content = textwrap.dedent(
        text="""\
        % skip doccmd[all]:

        ```python
        print("Hello")
        ```
        """,
    )
    _ = source_file1.write_text(data=invalid_content, encoding="utf-8")

    source_file2 = tmp_path / "valid.rst"
    content2 = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 1 + 1
        """,
    )
    _ = source_file2.write_text(data=content2, encoding="utf-8")

    arguments = [
        "--fail-on-parse-error",
        "--continue-on-error",
        "--language",
        "python",
        "--command",
        "cat",
        str(object=source_file1),
        str(object=source_file2),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 1, (result.stdout, result.stderr)
    expected_stderr = (
        f"{fg.red}Could not parse {source_file1}: "
        f"malformed arguments to skip doccmd[all]: ''{reset}\n"
    )
    assert result.stderr == expected_stderr


def test_continue_on_error_group_write_error(*, tmp_path: Path) -> None:
    """
    With --continue-on-error and --fail-on-group-write, group write
    errors are
    collected and execution continues.
    """
    runner = CliRunner()

    rst_file1 = tmp_path / "group_modified.rst"
    content1 = textwrap.dedent(
        text="""\
        .. group doccmd[all]: start

        .. code-block:: python

            print("Hello")

        .. group doccmd[all]: end
        """,
    )
    _ = rst_file1.write_text(data=content1, encoding="utf-8")

    rst_file2 = tmp_path / "valid.rst"
    content2 = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 1 + 1
        """,
    )
    _ = rst_file2.write_text(data=content2, encoding="utf-8")

    modify_code_script = textwrap.dedent(
        text="""\
        #!/usr/bin/env python

        import sys

        with open(sys.argv[1], "w") as file:
            file.write("modified")
        """,
    )
    modify_code_file = tmp_path / "modify_code.py"
    _ = modify_code_file.write_text(data=modify_code_script, encoding="utf-8")

    arguments = [
        "--fail-on-group-write",
        "--continue-on-error",
        "--language",
        "python",
        "--command",
        f"{Path(sys.executable).as_posix()} {modify_code_file.as_posix()}",
        str(object=rst_file1),
        str(object=rst_file2),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 1, (result.stdout, result.stderr)


def test_continue_on_error_command_not_found(*, tmp_path: Path) -> None:
    """With --continue-on-error, OSError (command not found) is collected
    and
    execution continues.

    This covers the case where _EvaluateError is raised with a reason.
    """
    runner = CliRunner()

    rst_file1 = tmp_path / "bad_command.rst"
    non_existent_command = uuid.uuid4().hex
    content1 = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 1 + 1
        """,
    )
    _ = rst_file1.write_text(data=content1, encoding="utf-8")

    rst_file2 = tmp_path / "valid.rst"
    content2 = textwrap.dedent(
        text="""\
        .. code-block:: python

            y = 2 + 2
        """,
    )
    _ = rst_file2.write_text(data=content2, encoding="utf-8")

    arguments = [
        "--continue-on-error",
        "--language",
        "python",
        "--command",
        non_existent_command,
        str(object=rst_file1),
        str(object=rst_file2),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code != 0, (result.stdout, result.stderr)
    assert f"Error running command '{non_existent_command}'" in result.stderr


def test_continue_on_error_vs_default_behavior(*, tmp_path: Path) -> None:
    """Without --continue-on-error, execution stops at first error.

    With --continue-on-error, it continues.
    """
    runner = CliRunner()
    exit_code_42 = 42
    exit_code_7 = 7

    rst_file1 = tmp_path / "example1.rst"
    content1 = textwrap.dedent(
        text=f"""\
        .. code-block:: python

            import sys
            sys.exit({exit_code_42})
        """,
    )
    _ = rst_file1.write_text(data=content1, encoding="utf-8")

    rst_file2 = tmp_path / "example2.rst"
    content2 = textwrap.dedent(
        text=f"""\
        .. code-block:: python

            import sys
            sys.exit({exit_code_7})
        """,
    )
    _ = rst_file2.write_text(data=content2, encoding="utf-8")

    arguments_without_continue = [
        "--language",
        "python",
        "--command",
        Path(sys.executable).as_posix(),
        str(object=rst_file1),
        str(object=rst_file2),
    ]
    result_without_continue = runner.invoke(
        cli=main,
        args=arguments_without_continue,
        catch_exceptions=False,
        color=True,
    )
    assert result_without_continue.exit_code == exit_code_42, (
        result_without_continue.stdout,
        result_without_continue.stderr,
    )

    arguments_with_continue = [
        "--language",
        "python",
        "--command",
        Path(sys.executable).as_posix(),
        "--continue-on-error",
        str(object=rst_file1),
        str(object=rst_file2),
    ]
    result_with_continue = runner.invoke(
        cli=main,
        args=arguments_with_continue,
        catch_exceptions=False,
        color=True,
    )
    assert result_with_continue.exit_code == exit_code_42, (
        result_with_continue.stdout,
        result_with_continue.stderr,
    )


@karva.tags.parametrize(
    arg_names=("group_file_options", "expect_grouped"),
    arg_values=[
        karva.param(["--group-file"], True, id="group-file"),
        karva.param(["--no-group-file"], False, id="no-group-file"),
    ],
)
@karva.tags.parametrize(
    arg_names=("group_padding_options", "expect_padding"),
    arg_values=[
        karva.param(["--pad-groups"], True, id="pad-groups"),
        karva.param(["--no-pad-groups"], False, id="no-pad-groups"),
    ],
)
def test_group_file(
    *,
    tmp_path: Path,
    group_file_options: Sequence[str],
    expect_grouped: bool,
    group_padding_options: Sequence[str],
    expect_padding: bool,
) -> None:
    """Test --group-file option groups all code blocks in a file.

    When --group-file is enabled, all code blocks of the same language
    in a file are automatically grouped together without requiring
    explicit group directives.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    script = tmp_path / "print_underlined.py"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            block_1

        .. code-block:: python

            block_2

        .. code-block:: python

            block_3
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")

    print_underlined_script = textwrap.dedent(
        text="""\
        import sys
        import pathlib

        # We strip here so that we don't have to worry about
        # the file padding.
        print(pathlib.Path(sys.argv[1]).read_text().strip())
        print("-------")
        """,
    )
    _ = script.write_text(data=print_underlined_script, encoding="utf-8")

    arguments = [
        "--no-pad-file",
        *group_padding_options,
        *group_file_options,
        "--language",
        "python",
        "--command",
        f"{Path(sys.executable).as_posix()} {script.as_posix()}",
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
    )

    if expect_grouped:
        # All blocks should be grouped together
        if expect_padding:
            expected_output = textwrap.dedent(
                text="""\
                block_1



                block_2



                block_3
                -------
                """,
            )
        else:
            expected_output = textwrap.dedent(
                text="""\
                block_1

                block_2

                block_3
                -------
                """,
            )
    else:
        # Each block should be processed separately
        expected_output = textwrap.dedent(
            text="""\
            block_1
            -------
            block_2
            -------
            block_3
            -------
            """,
        )

    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert result.stdout == expected_output


def test_respect_gitignore_default(*, tmp_path: Path) -> None:
    """
    By default, files matching .gitignore patterns are not processed
    when
    recursively discovering files in directories.
    """
    runner = CliRunner()

    # Initialize a git repository
    _ = subprocess.run(
        args=["git", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )

    # Create a .gitignore file
    gitignore_file = tmp_path / ".gitignore"
    _ = gitignore_file.write_text(data="ignored/\n", encoding="utf-8")

    # Create a non-ignored file
    included_file = tmp_path / "included.rst"
    included_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            included_block
        """,
    )
    _ = included_file.write_text(data=included_content, encoding="utf-8")

    # Create an ignored directory with a file
    ignored_dir = tmp_path / "ignored"
    ignored_dir.mkdir()
    ignored_file = ignored_dir / "ignored.rst"
    ignored_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            ignored_block
        """,
    )
    _ = ignored_file.write_text(data=ignored_content, encoding="utf-8")

    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--command",
        "cat",
        str(object=tmp_path),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, result.stderr
    # Only the included file should be processed
    expected_output = "included_block\n"
    assert result.stdout == expected_output
    assert result.stderr == ""


def test_no_respect_gitignore(*, tmp_path: Path) -> None:
    """
    When --no-respect-gitignore is given, files matching .gitignore
    patterns
    are processed when recursively discovering files in directories.
    """
    runner = CliRunner()

    # Initialize a git repository
    _ = subprocess.run(
        args=["git", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )

    # Create a .gitignore file
    gitignore_file = tmp_path / ".gitignore"
    _ = gitignore_file.write_text(data="ignored/\n", encoding="utf-8")

    # Create a non-ignored file
    included_file = tmp_path / "included.rst"
    included_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            included_block
        """,
    )
    _ = included_file.write_text(data=included_content, encoding="utf-8")

    # Create an ignored directory with a file
    ignored_dir = tmp_path / "ignored"
    ignored_dir.mkdir()
    ignored_file = ignored_dir / "ignored.rst"
    ignored_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            ignored_block
        """,
    )
    _ = ignored_file.write_text(data=ignored_content, encoding="utf-8")

    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--no-respect-gitignore",
        "--command",
        "cat",
        str(object=tmp_path),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, result.stderr
    # Both files should be processed (order may vary)
    assert "included_block" in result.stdout
    assert "ignored_block" in result.stdout
    assert result.stderr == ""


def test_respect_gitignore_direct_file_not_affected(*, tmp_path: Path) -> None:
    """
    Files passed directly are not affected by .gitignore filtering,
    even when --respect-gitignore is enabled.
    """
    runner = CliRunner()

    # Initialize a git repository
    _ = subprocess.run(
        args=["git", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )

    # Create a .gitignore file
    gitignore_file = tmp_path / ".gitignore"
    _ = gitignore_file.write_text(data="ignored/\n", encoding="utf-8")

    # Create an ignored directory with a file
    ignored_dir = tmp_path / "ignored"
    ignored_dir.mkdir()
    ignored_file = ignored_dir / "ignored.rst"
    ignored_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            ignored_but_direct_block
        """,
    )
    _ = ignored_file.write_text(data=ignored_content, encoding="utf-8")

    # Pass the ignored file directly
    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--command",
        "cat",
        str(object=ignored_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, result.stderr
    # The directly passed file should be processed
    expected_output = "ignored_but_direct_block\n"
    assert result.stdout == expected_output
    assert result.stderr == ""


def test_respect_gitignore_no_git_repo(*, tmp_path: Path) -> None:
    """When no git repository is found, all files are processed."""
    runner = CliRunner()

    # Create a file (no git repo)
    rst_file = tmp_path / "example.rst"
    rst_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            block_in_non_git
        """,
    )
    _ = rst_file.write_text(data=rst_content, encoding="utf-8")

    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--command",
        "cat",
        str(object=tmp_path),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, result.stderr
    expected_output = "block_in_non_git\n"
    assert result.stdout == expected_output
    assert result.stderr == ""


def test_respect_gitignore_nested_gitignore(*, tmp_path: Path) -> None:
    """Nested .gitignore files are respected."""
    runner = CliRunner()

    # Initialize a git repository
    _ = subprocess.run(
        args=["git", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )

    # Create a root file
    root_file = tmp_path / "root.rst"
    root_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            root_block
        """,
    )
    _ = root_file.write_text(data=root_content, encoding="utf-8")

    # Create a subdirectory with its own .gitignore
    sub_dir = tmp_path / "subdir"
    sub_dir.mkdir()

    sub_gitignore = sub_dir / ".gitignore"
    # Include a comment and empty line to exercise those code paths
    _ = sub_gitignore.write_text(
        data="# This is a comment\n\nlocal_ignored.rst\n",
        encoding="utf-8",
    )

    # Create a file that should be ignored by the nested .gitignore
    ignored_file = sub_dir / "local_ignored.rst"
    ignored_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            locally_ignored_block
        """,
    )
    _ = ignored_file.write_text(data=ignored_content, encoding="utf-8")

    # Create a file that should not be ignored
    included_file = sub_dir / "included.rst"
    included_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            subdir_included_block
        """,
    )
    _ = included_file.write_text(data=included_content, encoding="utf-8")

    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--command",
        "cat",
        str(object=tmp_path),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, result.stderr
    # The locally ignored file should not be processed
    assert "locally_ignored_block" not in result.stdout
    # The other files should be processed
    assert "root_block" in result.stdout
    assert "subdir_included_block" in result.stdout
    assert result.stderr == ""


def test_respect_gitignore_caching(*, tmp_path: Path) -> None:
    """
    When the same directory is passed via different paths that resolve
    to the same location, the gitignore spec is cached and reused.
    """
    runner = CliRunner()

    # Initialize a git repository
    _ = subprocess.run(
        args=["git", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )

    # Create a .gitignore file
    gitignore_file = tmp_path / ".gitignore"
    _ = gitignore_file.write_text(data="ignored/\n", encoding="utf-8")

    # Create a file to process
    rst_file = tmp_path / "example.rst"
    rst_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            cached_test_block
        """,
    )
    _ = rst_file.write_text(data=rst_content, encoding="utf-8")

    # Create a symlink to the same directory to exercise the caching code path
    symlink_path = tmp_path.parent / "symlink_to_dir"
    symlink_path.symlink_to(target=tmp_path)

    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--command",
        "cat",
        str(object=tmp_path),
        str(object=symlink_path),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, result.stderr
    # The file should be processed (de-duplicated at the file level)
    assert "cached_test_block" in result.stdout
    assert result.stderr == ""


def test_respect_gitignore_symlink_outside_repo(*, tmp_path: Path) -> None:
    """
    Symlinks pointing outside the git repository are processed normally,
    even when --respect-gitignore is enabled.
    """
    runner = CliRunner()

    # Create a git repository
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    _ = subprocess.run(
        args=["git", "init"],
        cwd=repo_dir,
        check=True,
        capture_output=True,
    )

    # Create a .gitignore file
    gitignore_file = repo_dir / ".gitignore"
    _ = gitignore_file.write_text(data="ignored/\n", encoding="utf-8")

    # Create a directory outside the repo with a file
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    outside_file = outside_dir / "outside.rst"
    outside_content = textwrap.dedent(
        text="""\
        .. code-block:: python

            outside_block
        """,
    )
    _ = outside_file.write_text(data=outside_content, encoding="utf-8")

    # Create a symlink inside the repo pointing to the file outside
    symlink_in_repo = repo_dir / "link_to_outside.rst"
    symlink_in_repo.symlink_to(target=outside_file)

    arguments = [
        "--language",
        "python",
        "--no-pad-file",
        "--command",
        "cat",
        str(object=repo_dir),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 0, result.stderr
    # The symlinked file outside the repo should be processed
    assert "outside_block" in result.stdout
    assert result.stderr == ""


def test_invalid_pycon_code_block(*, tmp_path: Path) -> None:
    """An error is shown when a pycon code block has lines before the
    first ``>>>`` prompt.
    """
    runner = CliRunner()
    rst_file = tmp_path / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: pycon

            not a prompt
            >>> x = 1
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")
    arguments = [
        "--language",
        "pycon",
        "--command",
        Path(sys.executable).as_posix(),
        str(object=rst_file),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 1, (result.stdout, result.stderr)
    expected_stderr = f"{fg.red}Invalid pycon code block in {rst_file}:"
    assert result.stderr.startswith(expected_stderr)


def test_continue_on_error_invalid_pycon(*, tmp_path: Path) -> None:
    """With --continue-on-error, InvalidPyconError is collected and
    execution continues.
    """
    runner = CliRunner()

    rst_file1 = tmp_path / "invalid_pycon.rst"
    content1 = textwrap.dedent(
        text="""\
        .. code-block:: pycon

            not a prompt
            >>> x = 1
        """,
    )
    _ = rst_file1.write_text(data=content1, encoding="utf-8")

    rst_file2 = tmp_path / "valid.rst"
    content2 = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 1 + 1
        """,
    )
    _ = rst_file2.write_text(data=content2, encoding="utf-8")

    arguments = [
        "--continue-on-error",
        "--language",
        "pycon",
        "--language",
        "python",
        "--command",
        Path(sys.executable).as_posix(),
        str(object=rst_file1),
        str(object=rst_file2),
    ]
    result = runner.invoke(
        cli=main,
        args=arguments,
        catch_exceptions=False,
        color=True,
    )
    assert result.exit_code == 1, (result.stdout, result.stderr)
    assert f"Invalid pycon code block in {rst_file1}:" in result.stderr


def test_parallel_no_write_to_file_directory_scanning_command_succeeds(
    *,
    tmp_path: Path,
) -> None:
    """Directory-scanning commands do not fail with "does not exist".

    A command that does project/directory-wide file discovery (e.g.
    ``pyright`` with no ``include``) enumerates the source files in the
    directory it is pointed at and then reads each one. Under
    ``--no-write-to-file`` with parallel workers it must never enumerate
    a file that disappears before it can read it: doing so makes the
    command fail with e.g.::

        File or directory "..." does not exist

    even though the user's code is fine.

    See https://github.com/adamtheturtle/doccmd/issues/1041.

    The command modeled here knows nothing about doccmd internals: it
    globs the source directory it was handed a file in and reads what it
    finds. The test is deterministic and edge-triggered (no sleeps): a
    handshake via marker files makes the enumerate-then-read window
    elapse deterministically so that, if a foreign file is ever visible,
    the symptom is reproduced every time.
    """
    runner = CliRunner()
    coord_dir = tmp_path / "coord"
    coord_dir.mkdir()
    source_dir = tmp_path / "src"
    source_dir.mkdir()
    rst_file = source_dir / "example.rst"
    script = tmp_path / "scanner.py"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            FAST

        .. code-block:: python

            SLOW
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")

    scanner_script = textwrap.dedent(
        text="""\
        import os
        import pathlib
        import sys
        import time

        COORD = pathlib.Path({coord_dir!r})
        FAST_READY = COORD / "fast_ready"
        SLOW_RELEASE = COORD / "slow_release"

        TIMEOUT_SECONDS = 60


        def wait_until(predicate):
            deadline = time.monotonic() + TIMEOUT_SECONDS
            while time.monotonic() < deadline:
                if predicate():
                    return True
            return False


        def stat_state(path):
            # True if the path exists, False if it definitely does not,
            # or None if a transient error (e.g. a Windows file-sharing
            # violation while another process is creating, replacing or
            # deleting the file) prevents a determination. Callers keep
            # polling on None so the handshake stays deterministic.
            try:
                path.stat()
            except FileNotFoundError:
                return False
            except OSError:
                return None
            return True


        def announced_fast_file():
            # The announcement is written atomically (write + rename), so
            # any successful read sees the complete path. Only trust it
            # once it names a file that currently exists, which rules out
            # reading a not-yet-populated marker. On Windows, reading the
            # marker while it is being replaced raises ``PermissionError``
            # (an ``OSError``); treat that as "not ready yet".
            try:
                text = FAST_READY.read_text(encoding="utf-8")
            except OSError:
                return None
            if not text:
                return None
            candidate = pathlib.Path(text).resolve()
            return candidate if stat_state(candidate) is True else None


        temp_file = pathlib.Path(sys.argv[1]).resolve()
        block_content = temp_file.read_text(encoding="utf-8")

        if "SLOW" in block_content:
            # Model a project/directory-scanning command: wait until the
            # other worker is in flight, then enumerate the source files
            # in the directory we were pointed at -- exactly what a tool
            # with no explicit ``include`` does.
            if not wait_until(lambda: announced_fast_file() is not None):
                raise AssertionError("FAST worker never announced itself.")
            fast_file = announced_fast_file()

            discovered = [
                path
                for path in temp_file.parent.glob("*.py")
                if path.resolve() != temp_file
            ]

            SLOW_RELEASE.write_text(data="release", encoding="utf-8")

            # The enumerate-then-read window is forced to elapse
            # deterministically by waiting for the FAST worker's normal
            # cleanup to unlink its file; a real tool hits this window
            # intermittently. Then read every discovered source file, as
            # a scanning tool would: if the directory scan enumerated the
            # other worker's now-deleted file, the read fails -- the
            # exact symptom from the issue.
            if not wait_until(lambda: stat_state(fast_file) is False):
                raise AssertionError("FAST worker's file never went away.")
            for path in discovered:
                try:
                    with path.open(encoding="utf-8") as handle:
                        handle.read()
                except FileNotFoundError:
                    print(
                        'File or directory "' + str(path) +
                        '" does not exist',
                        file=sys.stderr,
                    )
                    sys.exit(4)
            sys.exit(0)

        # FAST worker: announce that our temp file exists, then keep it
        # alive until the SLOW worker has scanned the directory. The
        # announcement is written to a sibling and atomically renamed so
        # the SLOW worker can never read a half-written path. Exiting
        # triggers the normal per-worker cleanup that unlinks our file.
        announcement = FAST_READY.with_suffix(".tmp")
        announcement.write_text(data=str(temp_file), encoding="utf-8")
        os.replace(announcement, FAST_READY)
        if not wait_until(lambda: stat_state(SLOW_RELEASE) is True):
            raise AssertionError("SLOW worker never released us.")
        sys.exit(0)
        """,
    ).format(coord_dir=coord_dir.as_posix())
    _ = script.write_text(data=scanner_script, encoding="utf-8")

    result = runner.invoke(
        cli=main,
        args=[
            "--language",
            "python",
            "--no-pad-file",
            "--no-write-to-file",
            "--example-workers",
            "2",
            "--command",
            f"{Path(sys.executable).as_posix()} {script.as_posix()}",
            str(object=rst_file),
        ],
        catch_exceptions=False,
        color=True,
    )

    # The directory-scanning command must not have failed with a
    # "does not exist" error caused by a vanished foreign temp file.
    assert result.exit_code == 0, (result.stdout, result.stderr)


def test_temp_file_directories_are_cleaned_up(*, tmp_path: Path) -> None:
    """The per-example temp-file directories do not leak.

    Each example's temporary file is isolated in its own directory
    alongside the source file. Those directories must be removed once
    evaluation finishes so that they do not accumulate in the user's
    source tree.
    """
    runner = CliRunner()
    source_dir = tmp_path / "src"
    source_dir.mkdir()
    rst_file = source_dir / "example.rst"
    content = textwrap.dedent(
        text="""\
        .. code-block:: python

            x = 1

        .. code-block:: python

            y = 2
        """,
    )
    _ = rst_file.write_text(data=content, encoding="utf-8")

    result = runner.invoke(
        cli=main,
        args=[
            "--language",
            "python",
            "--no-pad-file",
            "--no-write-to-file",
            "--command",
            "true",
            str(object=rst_file),
        ],
        catch_exceptions=False,
        color=True,
    )

    assert result.exit_code == 0, (result.stdout, result.stderr)
    # Only the original source file remains; no temp-file directories.
    assert sorted(path.name for path in source_dir.iterdir()) == [
        "example.rst",
    ]


@karva.tags.parametrize(
    arg_names="timeout",
    arg_values=["0", "-1", "nan", "inf", "1e30"],
)
def test_invalid_timeout(*, timeout: str) -> None:
    """Reject invalid deadlines before starting a command."""
    result = CliRunner().invoke(
        cli=main,
        args=[
            "--language",
            "python",
            "--command",
            "cat",
            "--timeout",
            timeout,
        ],
        catch_exceptions=False,
    )
    usage_error = 2
    assert result.exit_code == usage_error
    assert "--timeout" in result.stderr


@karva.tags.parametrize(
    arg_names=("options", "prompt"),
    arg_values=[
        karva.param([], "", id="regular"),
        karva.param(["--group-file"], "", id="group"),
        karva.param([], ">>> ", id="pycon"),
    ],
)
def test_command_timeout(
    *, tmp_path: Path, options: list[str], prompt: str
) -> None:
    """Discard edits from a timed-out command and continue to the next
    file.
    """
    slow = tmp_path / "first.rst"
    fast = tmp_path / "second.rst"
    content = textwrap.dedent(
        text=f"""\
        .. code-block:: python

            {prompt}from pathlib import Path
            {prompt}import time
            {prompt}Path(__file__).write_text("changed", encoding="utf-8")
            {prompt}time.sleep(10)
        """
    )
    _ = slow.write_text(data=content, encoding="utf-8")
    _ = fast.write_text(
        data=".. code-block:: python\n\n    print('finished')\n",
        encoding="utf-8",
    )
    command = Path(sys.executable).as_posix()
    result = CliRunner().invoke(
        cli=main,
        args=[
            "--language",
            "python",
            "--command",
            command,
            "--timeout",
            "1.5",
            "--continue-on-error",
            *options,
            str(object=slow),
            str(object=fast),
        ],
        catch_exceptions=False,
    )
    assert result.exit_code == 1, result.output
    assert f"Command '{command}' timed out after 1.5 seconds" in result.stderr
    assert slow.name in result.stderr
    assert "finished" in result.stdout
    assert slow.read_text(encoding="utf-8") == content
    assert set(tmp_path.iterdir()) == {slow, fast}
