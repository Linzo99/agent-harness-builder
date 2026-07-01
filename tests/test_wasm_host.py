"""Tests for WasmHost using the real Rust-compiled binary."""
import os
from pathlib import Path

import pytest

from app.services.wasm.host import WasmHost

WASM_PATH = str(Path(__file__).parent / "fixtures" / "tools.wasm")


@pytest.fixture
def workspace(tmp_path):
    return str(tmp_path)


@pytest.fixture
def host(workspace):
    return WasmHost(wasm_path=WASM_PATH, workspace_path=workspace)


async def test_save_note(host, workspace):
    result = await host.call_tool("save_note", {"note": "hello world"})
    assert result["success"] is True
    assert result["result"]["saved"] is True
    assert (Path(workspace) / "notes.txt").read_text() == "hello world\n"


async def test_get_notes(host, workspace):
    (Path(workspace) / "notes.txt").write_text("line one\nline two\n")
    result = await host.call_tool("get_notes", {})
    assert result["success"] is True
    assert "line one" in result["result"]["notes"]


async def test_get_notes_empty(host):
    result = await host.call_tool("get_notes", {})
    assert result["success"] is True
    assert result["result"]["notes"] == ""


async def test_write_file(host, workspace):
    result = await host.call_tool("write_file", {"filename": "data.txt", "content": "hello"})
    assert result["success"] is True
    assert (Path(workspace) / "data.txt").read_text() == "hello"


async def test_write_file_overwrites(host, workspace):
    await host.call_tool("write_file", {"filename": "data.txt", "content": "first"})
    await host.call_tool("write_file", {"filename": "data.txt", "content": "second"})
    assert (Path(workspace) / "data.txt").read_text() == "second"


async def test_write_file_path_traversal_blocked(host):
    result = await host.call_tool("write_file", {"filename": "../escape.txt", "content": "x"})
    assert result["success"] is False


async def test_unknown_tool(host):
    result = await host.call_tool("does_not_exist", {})
    assert result["success"] is False
    assert "unknown tool" in result["error"]


async def test_workspace_isolation(tmp_path):
    """Two hosts with separate workspaces cannot see each other's files."""
    ws_a = tmp_path / "a"
    ws_b = tmp_path / "b"
    ws_a.mkdir()
    ws_b.mkdir()

    host_a = WasmHost(wasm_path=WASM_PATH, workspace_path=str(ws_a))
    host_b = WasmHost(wasm_path=WASM_PATH, workspace_path=str(ws_b))

    await host_a.call_tool("save_note", {"note": "secret from A"})

    result = await host_b.call_tool("get_notes", {})
    assert result["success"] is True
    assert result["result"]["notes"] == ""


async def test_missing_secret_errors(tmp_path):
    """fetch_auth fails cleanly (before any network) when the secret is absent."""
    host = WasmHost(wasm_path=WASM_PATH, workspace_path=str(tmp_path))
    result = await host.call_tool(
        "fetch_auth",
        {"url": "https://example.invalid", "secret_name": "NOT_SET"},
    )
    assert result["success"] is False
    assert "not configured" in result["error"]
