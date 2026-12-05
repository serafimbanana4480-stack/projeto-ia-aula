"""Import/reconnect contracts for the MCP control plane.

The import surface accepts a standard ``mcpServers`` block written by another
product. It therefore treats every field as untrusted: the whole block is
validated before a write, credentials are encrypted, private URLs are refused,
and imported connectors stay disabled until an administrator validates them.
"""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from backend.mcp import runtime as mcp_runtime
from backend.mcp import store as store_module
from backend.mcp.store import MCPImportConflict, MCPImportError
from backend.orchestrator.routes import mcp as mcp_routes

_MASK = "••••••••"
_FAKE_KEY = "test-mcp-encryption-key-0123456789"


@pytest.fixture(autouse=True)
def _mcp_at_rest_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the test store's credentials encrypted without a real .env key."""
    monkeypatch.setenv("NEXUS_MCP_ENCRYPTION_KEY", _FAKE_KEY)


def _remote(url: str = "https://8.8.8.8/mcp") -> dict[str, object]:
    return {"url": url}


def test_import_stdio_is_disabled_encrypted_and_masked(isolated_store) -> None:
    created = isolated_store.import_connectors(
        {
            "GitHub": {
                "command": "npx",
                "args": ["-y", "@modelcontextprotocol/server-github"],
                "env": {"GITHUB_PERSONAL_ACCESS_TOKEN": "ghp_supersecret"},
            }
        }
    )

    assert len(created) == 1
    connector = created[0]
    assert connector.enabled is False
    assert connector.transport == "stdio"
    assert connector.last_test_status == "untested"
    assert connector.to_public_dict()["env"]["GITHUB_PERSONAL_ACCESS_TOKEN"] == _MASK

    persisted = store_module.MCP_STORE_FILE.read_text(encoding="utf-8")
    assert "ghp_supersecret" not in persisted
    assert "nexus-fernet:v1:" in persisted


def test_import_http_maps_bearer_headers_to_the_runtime_token(isolated_store) -> None:
    created = isolated_store.import_connectors(
        {
            "Remote": {
                "type": "streamable-http",
                "url": "https://8.8.8.8/mcp",
                "headers": {"Authorization": "Bearer remote-secret-token"},
            }
        },
        enabled=True,
    )

    connector = created[0]
    assert connector.enabled is True
    assert connector.transport == "http"
    assert connector.env["AUTH_TOKEN"] == "remote-secret-token"
    public = connector.to_public_dict()
    assert public["env"]["AUTH_TOKEN"] == _MASK
    assert "remote-secret-token" not in public["url"]


def test_import_rejects_a_private_url_and_writes_nothing(isolated_store) -> None:
    with pytest.raises(MCPImportError, match="URL"):
        isolated_store.import_connectors({"Local backend": _remote("http://127.0.0.1:8000/mcp")})

    assert isolated_store.list_connectors() == []


def test_import_is_atomic_when_one_entry_is_invalid(isolated_store) -> None:
    isolated_store.import_connectors({"First": {"command": "python"}})

    with pytest.raises(MCPImportConflict, match="Já existe"):
        isolated_store.import_connectors(
            {
                "Second": {"command": "python"},
                "first": {"command": "python"},
            }
        )

    assert [item["name"] for item in isolated_store.list_connectors()] == ["First"]


@pytest.mark.parametrize(
    ("entry", "message"),
    [
        ({"command": "python", "url": "https://8.8.8.8/mcp"}, "não ambos"),
        ({"command": "python", "type": "sse"}, "transporte"),
        ({"command": "python", "env": {"bad name": "x"}}, "variável"),
        ({"command": "python", "args": ["ok", 42]}, "argumento"),
        ({"url": "https://8.8.8.8/mcp", "headers": {"X-API-Key": "x"}}, "headers"),
        ({"command": "python", "unknown": True}, "não suportados"),
    ],
)
def test_import_rejects_malformed_entries(isolated_store, entry, message) -> None:
    with pytest.raises(MCPImportError, match=message):
        isolated_store.import_connectors({"Broken": entry})

    assert isolated_store.list_connectors() == []


def test_import_refuses_plaintext_credentials_without_a_key(
    isolated_store, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(store_module, "_secret_cipher", lambda: None)

    with pytest.raises(MCPImportError, match="NEXUS_MCP_ENCRYPTION_KEY"):
        isolated_store.import_connectors(
            {"GitHub": {"command": "npx", "env": {"GITHUB_TOKEN": "secret"}}}
        )

    assert isolated_store.list_connectors() == []


async def test_import_route_returns_a_public_payload(isolated_store) -> None:
    request = mcp_routes.MCPImportRequest(
        mcpServers={"Remote": _remote()},
    )

    response = await mcp_routes.import_connectors(request, _user={"user_id": "admin"})

    assert response["count"] == 1
    assert response["enabled"] is False
    assert response["imported"][0]["enabled"] is False
    assert response["imported"][0]["template_id"] == "http-remote"


async def test_import_route_reports_a_conflict_as_409(isolated_store) -> None:
    isolated_store.import_connectors({"Remote": _remote()})
    request = mcp_routes.MCPImportRequest(mcpServers={"remote": _remote()})

    with pytest.raises(HTTPException) as excinfo:
        await mcp_routes.import_connectors(request, _user={"user_id": "admin"})

    assert excinfo.value.status_code == 409


async def test_reconnect_closes_the_cached_session_then_tests(
    isolated_store, monkeypatch: pytest.MonkeyPatch
) -> None:
    connector = isolated_store.import_connectors({"Local": {"command": "python"}})[0]
    closed: list[str] = []

    async def fake_close(connector_id: str) -> None:
        closed.append(connector_id)

    async def fake_test(connector_id: str) -> dict[str, object]:
        return {"status": "ok", "detail": "fresh handshake", "tools": []}

    monkeypatch.setattr(mcp_runtime, "close_session", fake_close)
    monkeypatch.setattr(mcp_routes.mcp_store, "test_connector", fake_test)

    result = await mcp_routes.reconnect_connector(connector.id, _user={"user_id": "admin"})

    assert closed == [connector.id]
    assert result["reconnected"] is True
    assert result["status"] == "ok"


async def test_reconnect_reports_an_unknown_connector_as_404(isolated_store) -> None:
    with pytest.raises(HTTPException) as excinfo:
        await mcp_routes.reconnect_connector("mcp_missing", _user={"user_id": "admin"})

    assert excinfo.value.status_code == 404
