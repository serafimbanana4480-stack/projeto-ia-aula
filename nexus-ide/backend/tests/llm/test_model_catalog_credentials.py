"""Provider discovery errors must never echo credentials.

Gemini carries the API key in the query string (``?key=...``). A 404 used to
include the full request URL, and that text is persisted by the AULA health
check and shown in the UI. The explanation must keep the endpoint but drop the
query.
"""

from __future__ import annotations

import httpx

from backend.llm.model_catalog import _explain_http_error


def _status_error(url: str, status: int = 404) -> httpx.HTTPStatusError:
    request = httpx.Request("GET", url)
    response = httpx.Response(status, request=request, json={"error": {"message": "not found"}})
    return httpx.HTTPStatusError("provider rejected the request", request=request, response=response)


def test_404_explanation_drops_the_query_string() -> None:
    secret = "AIzaSyFAKE-not-a-real-key-000000"
    error = _status_error(
        f"https://generativelanguage.googleapis.com/v1beta/models?key={secret}&pageSize=200"
    )

    message = _explain_http_error("gemini", error)

    assert secret not in message
    assert "pageSize" not in message
    assert "generativelanguage.googleapis.com/v1beta/models" in message


def test_other_http_errors_stay_actionable() -> None:
    assert "Chave API" in _explain_http_error("gemini", _status_error("https://x/models", 401))
    assert "Rate limit" in _explain_http_error("gemini", _status_error("https://x/models", 429))
