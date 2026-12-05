"""Tests for execute_tool error propagation and path confinement."""

from __future__ import annotations

import pytest

from backend.tools.registry import execute_tool, get_tool


@pytest.mark.asyncio
async def test_execute_tool_surfaces_handler_error_dict(monkeypatch, tmp_path) -> None:
    """A handler's error dict must reach the top-level result."""
    spec = get_tool("write_file_absolute")
    assert spec is not None

    async def failing_handler(**_kwargs):
        return {"error": "disk is read-only"}

    monkeypatch.setattr(spec, "handler", failing_handler)
    result = await execute_tool(
        "write_file_absolute",
        "test-session",
        {"path": str(tmp_path / "x.txt"), "content": "blocked"},
        project_path=str(tmp_path),
    )

    assert result["ok"] is False
    assert "disk is read-only" in str(result.get("error") or "")
    assert isinstance(result.get("result"), dict)
    assert result["result"].get("error") == "disk is read-only"


@pytest.mark.asyncio
async def test_execute_tool_allows_verified_write(tmp_path) -> None:
    target = tmp_path / "nexus_registry_test_ok.txt"
    result = await execute_tool(
        "write_file_absolute",
        "test-session",
        {"path": str(target), "content": "ok"},
        project_path=str(tmp_path),
    )

    assert result.get("error") is None
    assert result["ok"] is True
    assert result["result"]["written"] is True
    assert target.read_text(encoding="utf-8") == "ok"


@pytest.mark.asyncio
async def test_execute_tool_no_false_success_on_blocked_paths(tmp_path) -> None:
    """Paths outside the selected project are refused before the handler."""
    blocked_cases = [
        str(tmp_path.parent / "outside.txt"),
        "/etc/passwd",
    ]
    for path in blocked_cases:
        result = await execute_tool(
            "write_file_absolute",
            "test-session",
            {"path": path, "content": "hack"},
            project_path=str(tmp_path),
        )
        assert result["ok"] is False, path
        assert result["error_category"] == "project_scope_denied", path
        assert result["result"] is None, path

    allowed = tmp_path / "inside.txt"
    allowed_result = await execute_tool(
        "write_file_absolute",
        "test-session",
        {"path": str(allowed), "content": "X"},
        project_path=str(tmp_path),
    )
    assert allowed_result.get("error") is None
    assert allowed_result["result"]["written"] is True
    assert allowed.read_text(encoding="utf-8") == "X"
