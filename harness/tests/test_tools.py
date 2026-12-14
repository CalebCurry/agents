import json

import pytest

from agent import tools


def test_edit_file_replaces_unique_text_and_prints_unified_diff(tmp_path, capsys):
    file = tmp_path / "shopping.md"
    file.write_text("Shopping list\n- milk\n- rice\n")

    result = tools.edit_file(str(file), "- milk", "- oat milk")

    assert file.read_text() == "Shopping list\n- oat milk\n- rice\n"
    assert isinstance(result, str) and result
    output = capsys.readouterr().out
    assert result == f"edited {file}\n{output}"
    lines = output.splitlines()
    assert any(line.startswith("--- ") for line in lines)
    assert any(line.startswith("+++ ") for line in lines)
    assert any(line.startswith("@@ ") for line in lines)
    assert "-- milk" in lines
    assert "+- oat milk" in lines
    assert " Shopping list" in lines
    assert file.name in output


@pytest.mark.parametrize(
    ("original", "old_text", "new_text", "expected"),
    [
        ("one\ntwo\nthree\n", "one\ntwo", "first\nsecond", "first\nsecond\nthree\n"),
        ("a.*[b] and axb", "a.*[b]", "literal", "literal and axb"),
        ("café and 茶\n", "café", "抹茶", "抹茶 and 茶\n"),
        ("keep remove tail\n", "remove ", "", "keep tail\n"),
        ("no final newline", "final", "trailing", "no trailing newline"),
    ],
    ids=["multiline", "literal-not-regex", "unicode", "deletion", "no-final-newline"],
)
def test_edit_file_exact_replacements(tmp_path, original, old_text, new_text, expected):
    file = tmp_path / "text.txt"
    file.write_text(original)

    result = tools.edit_file(str(file), old_text, new_text)

    assert file.read_text() == expected
    assert isinstance(result, str) and result


@pytest.mark.parametrize(
    ("original", "old_text", "new_text", "expected"),
    [
        (b"milk\r\nrice\r\n", "milk", "oats", b"oats\r\nrice\r\n"),
        (b"milk\r\nrice\nend", "milk\r\n", "oats\r\n", b"oats\r\nrice\nend"),
    ],
    ids=["crlf", "mixed-newlines"],
)
def test_edit_file_preserves_unaffected_newline_bytes(
    tmp_path, original, old_text, new_text, expected
):
    file = tmp_path / "text.txt"
    file.write_bytes(original)

    result = tools.edit_file(str(file), old_text, new_text)

    assert file.read_bytes() == expected
    assert isinstance(result, str) and result


@pytest.mark.parametrize(
    ("original", "old_text", "new_text"),
    [
        (b"milk\r\nrice\r\n", "bread", "oats"),
        (b"milk\r\nmilk\r\n", "milk", "oats"),
        (b"Milk\r\n", "milk", "oats"),
        (b"  milk\r\n", " milk ", "oats"),
        (b"milk\r\n", "", "oats"),
        (b"", "", "oats"),
        (b"milk milk\r\n", "milk", "milk"),
        (b"aaa\r\n", "aa", "new"),
        (b"milk\r\n", "milk\n", "oats\n"),
    ],
    ids=[
        "missing", "multiple", "case", "whitespace", "empty-old", "empty-file",
        "ambiguous-no-op", "overlapping", "literal-newlines",
    ],
)
def test_edit_file_rejects_invalid_match_without_changing_bytes(
    tmp_path, capsys, original, old_text, new_text
):
    file = tmp_path / "text.txt"
    file.write_bytes(original)

    result = tools.edit_file(str(file), old_text, new_text)

    assert file.read_bytes() == original
    assert isinstance(result, str) and result
    assert any(word in result.lower() for word in ("match", "found", "empty", "once", "occurr"))
    assert "@@ " not in capsys.readouterr().out


def test_edit_file_missing_file_returns_string_without_creating_file(tmp_path, capsys):
    file = tmp_path / "missing.txt"

    result = tools.edit_file(str(file), "old", "new")

    assert isinstance(result, str) and result
    assert "exist" in result.lower() or "found" in result.lower()
    assert not file.exists()
    assert "@@ " not in capsys.readouterr().out


def test_edit_file_unique_identical_replacement_keeps_content(tmp_path):
    file = tmp_path / "text.txt"
    file.write_text("milk\n")

    result = tools.edit_file(str(file), "milk", "milk")

    assert file.read_bytes() == b"milk\n"
    assert isinstance(result, str) and result


def test_edit_file_diff_shows_a_newline_only_change(tmp_path, capsys):
    file = tmp_path / "text.txt"
    file.write_bytes(b"milk")

    result = tools.edit_file(str(file), "milk", "milk\n")

    assert file.read_bytes() == b"milk\n"
    assert isinstance(result, str) and result
    output = capsys.readouterr().out
    assert "-milk\n\\ No newline at end of file\n+milk\n" in output


def test_edit_file_unencodable_replacement_preserves_original_bytes(tmp_path, capsys):
    file = tmp_path / "text.txt"
    original = b"Shopping list\r\n- milk\r\n"
    file.write_bytes(original)

    result = tools.edit_file(str(file), "- milk", json.loads(r'"- milk \ud83d"'))

    assert "could not edit" in result
    assert file.read_bytes() == original
    assert "@@ " not in capsys.readouterr().out


@pytest.mark.parametrize(
    "separator",
    ["\f", "\v", "\r", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"],
)
def test_edit_file_diff_only_splits_lf_lines(tmp_path, capsys, separator):
    file = tmp_path / "text.txt"
    file.write_bytes(f"a{separator}b\nc\n".encode("utf-8"))

    result = tools.edit_file(str(file), "c", "d")

    assert file.read_bytes() == f"a{separator}b\nd\n".encode("utf-8")
    output = capsys.readouterr().out
    assert f"@@ -1,2 +1,2 @@\n a{separator}b\n-c\n+d\n" in output
    assert "\\ No newline at end of file" not in output
    assert output in result


def test_edit_file_diff_with_only_cr_has_one_line_per_side(tmp_path, capsys):
    file = tmp_path / "text.txt"
    file.write_bytes(b"a\rb\rc\r")

    result = tools.edit_file(str(file), "c", "d")

    assert file.read_bytes() == b"a\rb\rd\r"
    output = capsys.readouterr().out
    assert "@@ -1 +1 @@\n" in output
    assert "-a\rb\rc\r\n\\ No newline at end of file\n" in output
    assert "+a\rb\rd\r\n\\ No newline at end of file\n" in output
    assert output.count("\\ No newline at end of file") == 2
    assert output in result


def test_edit_file_is_registered_with_required_arguments(monkeypatch):
    monkeypatch.setattr(tools, "MCP_SERVERS", {})

    model, function = tools.TOOLS["edit_file"]
    assert function is tools.edit_file
    assert set(model.model_fields) == {"path", "old_text", "new_text"}
    assert all(field.is_required() for field in model.model_fields.values())
    schema = next(
        item["function"] for item in tools.schemas()
        if item["function"]["name"] == "edit_file"
    )
    assert set(schema["parameters"]["required"]) == {"path", "old_text", "new_text"}


@pytest.mark.parametrize("answer", ["", "n", "no", "do not edit"])
def test_run_tool_denied_edit_leaves_file_unchanged(tmp_path, monkeypatch, capsys, answer):
    file = tmp_path / "text.txt"
    file.write_bytes(b"old\r\n")
    monkeypatch.setattr("builtins.input", lambda prompt: answer)
    assert "edit_file" not in tools.NO_APPROVAL_NEEDED

    result = tools.run_tool(
        "edit_file", json.dumps({"path": str(file), "old_text": "old", "new_text": "new"})
    )

    assert "denied" in result.lower()
    assert file.read_bytes() == b"old\r\n"
    assert "@@ " not in capsys.readouterr().out
    if answer == "do not edit":
        assert answer in result


@pytest.mark.parametrize("answer", ["y", "yes"])
def test_run_tool_approved_edit_replaces_text(tmp_path, monkeypatch, capsys, answer):
    file = tmp_path / "text.txt"
    file.write_text("old\n")
    monkeypatch.setattr("builtins.input", lambda prompt: answer)

    result = tools.run_tool(
        "edit_file", json.dumps({"path": str(file), "old_text": "old", "new_text": "new"})
    )

    assert file.read_text() == "new\n"
    assert isinstance(result, str) and result
    assert f"--- {file}\n+++ {file}\n" in result
    assert "-old\n+new\n" in result
    assert "@@ " in capsys.readouterr().out


def test_existing_approval_exemption_is_unchanged():
    assert tools.NO_APPROVAL_NEEDED == {"read_file"}
