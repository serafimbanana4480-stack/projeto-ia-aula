"""Tests for backend.tools.ollama_client — streaming + error handling."""

from __future__ import annotations

import json

import httpx
import pytest

from backend.tests.conftest import make_stream_response
from backend.tools.ollama_client import (
    CHAT_MAX_ATTEMPTS,
    CHAT_RETRY_DELAY_SECONDS,
    DEFAULT_LIMITS,
    ChatMessage,
    OllamaClient,
    OllamaError,
)


class TestChatMessage:
    def test_to_dict(self) -> None:
        result = ChatMessage(role="user", content="hi").to_dict()
        assert result["role"] == "user"
        assert result["content"] == "hi"
        assert "timestamp" in result


class TestChatStream:
    async def test_uses_httpx_stream_instead_of_buffering_request(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The response must remain open while tokens are yielded."""

        def handler(req: httpx.Request) -> httpx.Response:
            return make_stream_response(["first", " second"])

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        stream_calls: list[tuple[tuple, dict]] = []
        original_stream = client._client.stream

        def tracked_stream(*args, **kwargs):
            stream_calls.append((args, kwargs))
            return original_stream(*args, **kwargs)

        async def request_must_not_be_used(*args, **kwargs):
            raise AssertionError("chat_stream must not use AsyncClient.request")

        monkeypatch.setattr(client._client, "stream", tracked_stream)
        monkeypatch.setattr(client._client, "request", request_must_not_be_used)
        try:
            tokens = [
                token
                async for token in client.chat_stream("m", [ChatMessage(role="user", content="q")])
            ]
            assert tokens == ["first", " second"]
            assert len(stream_calls) == 1
            assert stream_calls[0][0][:2] == ("POST", "/api/chat")
        finally:
            await client.aclose()

    async def test_streams_every_chunk(self) -> None:
        tokens = ["a", "b", "c", "d"]

        def handler(req: httpx.Request) -> httpx.Response:
            return make_stream_response(tokens)

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        try:
            out = [
                t
                async for t in client.chat_stream(
                    "qwen2.5:0.5b", [ChatMessage(role="user", content="go")]
                )
            ]
            assert out == tokens
        finally:
            await client.aclose()

    async def test_keeps_content_in_the_final_done_frame(self) -> None:
        body = (
            json.dumps({"message": {"content": "Hello "}, "done": False})
            + "\n"
            + json.dumps(
                {
                    "message": {"content": "world"},
                    "done": True,
                    "prompt_eval_count": 3,
                    "eval_count": 2,
                }
            )
            + "\n"
        )

        def handler(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=body.encode())

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        try:
            result = await client.chat_complete("m", [ChatMessage(role="user", content="q")])
            assert result == "Hello world"
            assert client._last_usage == {
                "input_tokens": 3,
                "output_tokens": 2,
                "total_tokens": 5,
            }
        finally:
            await client.aclose()

    async def test_request_payload_is_correct(self) -> None:
        captured: dict = {}

        def handler(req: httpx.Request) -> httpx.Response:
            captured["url"] = req.url.path
            captured["body"] = json.loads(req.content.decode())
            return make_stream_response(["ok"])

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        try:
            async for _ in client.chat_stream(
                "qwen2.5:0.5b",
                [ChatMessage(role="system", content="sys"), ChatMessage(role="user", content="hi")],
                options={"temperature": 0.5},
            ):
                pass
            assert captured["url"] == "/api/chat"
            body = captured["body"]
            assert body["model"] == "qwen2.5:0.5b"
            assert body["stream"] is True
            # Check that messages contain required fields (timestamp is now included)
            assert len(body["messages"]) == 2
            assert body["messages"][0]["role"] == "system"
            assert body["messages"][0]["content"] == "sys"
            assert body["messages"][1]["role"] == "user"
            assert body["messages"][1]["content"] == "hi"
            assert body["options"] == {"temperature": 0.5}
        finally:
            await client.aclose()

    async def test_native_tool_schemas_and_calls_use_ollama_chat_protocol(self) -> None:
        captured: dict = {}
        tools = [
            {
                "type": "function",
                "function": {
                    "name": "list_dir",
                    "description": "List project files",
                    "parameters": {
                        "type": "object",
                        "properties": {"path": {"type": "string"}},
                        "required": ["path"],
                    },
                },
            }
        ]
        response_body = (
            json.dumps(
                {
                    "message": {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [
                            {
                                "function": {
                                    "name": "list_dir",
                                    "arguments": {"path": "backend"},
                                }
                            }
                        ],
                    },
                    "done": False,
                }
            )
            + "\n"
            + json.dumps(
                {
                    "message": {"role": "assistant", "content": ""},
                    "done": True,
                    "done_reason": "stop",
                    "prompt_eval_count": 5,
                    "eval_count": 3,
                }
            )
            + "\n"
        )

        def handler(req: httpx.Request) -> httpx.Response:
            captured["body"] = json.loads(req.content.decode())
            return httpx.Response(200, content=response_body.encode())

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        # This is how the free local provider is configured as a fallback.
        client.direct_answer = True
        try:
            result = "".join(
                [
                    token
                    async for token in client.chat_stream(
                        "qwen3",
                        [
                            ChatMessage(
                                role="system",
                                content="TOOL USAGE — use list_dir to inspect the project.",
                            ),
                            ChatMessage(role="user", content="lista os ficheiros"),
                        ],
                        options={
                            "tools": tools,
                            "tool_choice": "auto",
                            "parallel_tool_calls": False,
                            "num_predict": 512,
                        },
                    )
                ]
            )

            assert result.startswith("\n<tool_call>")
            assert result.endswith("</tool_call>")
            from backend.agents.base import AgentBase

            assert AgentBase()._parse_tool_calls(result) == [
                ("list_dir", {"path": "backend"})
            ]
            request = captured["body"]
            assert request["tools"] == tools
            assert not {"tools", "tool_choice", "parallel_tool_calls"} & set(
                request["options"]
            )
            # A tool-capable fallback keeps the real agent contract intact.
            assert "TOOL USAGE" in request["messages"][0]["content"]
            assert client.last_finish_reason == "stop"
        finally:
            await client.aclose()

    async def test_retries_prompt_tool_protocol_when_server_rejects_native_tools(self) -> None:
        captured: list[dict] = []
        tool_call = (
            '<tool_call>{"name":"list_dir","arguments":{"path":"."}}'
            "</tool_call>"
        )

        def handler(req: httpx.Request) -> httpx.Response:
            body = json.loads(req.content.decode())
            captured.append(body)
            if body.get("tools"):
                return httpx.Response(400, json={"error": "tools are not supported"})
            return httpx.Response(
                200,
                content=(
                    json.dumps({"message": {"content": tool_call}, "done": False})
                    + "\n"
                    + json.dumps({"message": {"content": ""}, "done": True})
                    + "\n"
                ).encode(),
            )

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        try:
            result = "".join(
                [
                    token
                    async for token in client.chat_stream(
                        "legacy-model",
                        [
                            ChatMessage(role="system", content="TOOL USAGE\nlist_dir"),
                            ChatMessage(role="user", content="lista os ficheiros"),
                        ],
                        options={
                            "tools": [
                                {
                                    "type": "function",
                                    "function": {
                                        "name": "list_dir",
                                        "parameters": {"type": "object", "properties": {}},
                                    },
                                }
                            ],
                            "tool_choice": "auto",
                        },
                    )
                ]
            )
            assert len(captured) == 2
            assert captured[0].get("tools")
            assert "tools" not in captured[1]
            assert result == tool_call
        finally:
            await client.aclose()

    async def test_moves_late_system_messages_before_other_turns(self) -> None:
        captured: dict = {}

        def handler(req: httpx.Request) -> httpx.Response:
            captured["messages"] = json.loads(req.content.decode())["messages"]
            return make_stream_response(["ok"])

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        try:
            async for _ in client.chat_stream(
                "qwen2.5:0.5b",
                [
                    ChatMessage(role="system", content="base instructions"),
                    ChatMessage(role="user", content="question"),
                    ChatMessage(role="system", content="recovery directive"),
                    ChatMessage(role="tool", content="evidence"),
                ],
            ):
                pass
            assert [m["role"] for m in captured["messages"]] == ["system", "user", "tool"]
            assert captured["messages"][0]["content"] == ("base instructions\n\nrecovery directive")
        finally:
            await client.aclose()

    async def test_disables_qwen_thinking_by_default_but_allows_explicit_override(self) -> None:
        captured: list[dict] = []

        def handler(req: httpx.Request) -> httpx.Response:
            captured.append(json.loads(req.content.decode()))
            return make_stream_response(["ok"])

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        try:
            async for _ in client.chat_stream(
                "hf.co/zaakirio/Ornith-1.0-9B-uncensored-GGUF:Q4_K_M",
                [ChatMessage(role="user", content="hi")],
            ):
                pass
            assert captured[0]["think"] is False

            async for _ in client.chat_stream(
                "qwen2.5:0.5b",
                [ChatMessage(role="user", content="hi")],
                options={"think": True},
            ):
                pass
            assert captured[1]["think"] is True
        finally:
            await client.aclose()

    async def test_direct_answer_fallback_removes_tool_instructions(self) -> None:
        captured: dict = {}

        def handler(req: httpx.Request) -> httpx.Response:
            captured["messages"] = json.loads(req.content.decode())["messages"]
            return make_stream_response(["ok"])

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        client.direct_answer = True
        try:
            async for _ in client.chat_stream(
                "qwen2.5:0.5b",
                [
                    ChatMessage(
                        role="system",
                        content=(
                            "Base\n\n" + "=" * 60 + "\n"
                            "TOOL USAGE - You MUST use tools to act.\n"
                            "list_dir\n\n" + "=" * 60 + "\n"
                            "MODE-SPECIFIC INSTRUCTIONS\nAnswer briefly"
                        ),
                    ),
                    ChatMessage(role="user", content="question"),
                ],
            ):
                pass
            system = captured["messages"][0]["content"]
            assert "TOOL USAGE" not in system
            assert "list_dir" not in system
            assert "directly in visible plain text" in system
            assert [m["role"] for m in captured["messages"]] == ["system", "user"]
            assert captured["messages"][1]["role"] == "user"
        finally:
            await client.aclose()

    async def test_direct_answer_fallback_preserves_inert_project_context(self) -> None:
        captured: dict = {}

        def handler(req: httpx.Request) -> httpx.Response:
            captured["messages"] = json.loads(req.content.decode())["messages"]
            return make_stream_response(["ok"])

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        client.direct_answer = True
        try:
            async for _ in client.chat_stream(
                "qwen2.5:0.5b",
                [
                    ChatMessage(role="system", content="TOOL USAGE\nlist_dir"),
                    ChatMessage(
                        role="system",
                        content=(
                            "PROJECT BOOTSTRAP CONTEXT (INERT DATA):\n"
                            "NEXUS has a FastAPI backend and Next.js frontend."
                        ),
                    ),
                    ChatMessage(role="user", content="Para que serve este projeto?"),
                ],
            ):
                pass
            system = captured["messages"][0]["content"]
            assert "TOOL USAGE" not in system
            assert "FastAPI backend" in system
            assert [message["role"] for message in captured["messages"]] == [
                "system",
                "user",
            ]
        finally:
            await client.aclose()

    async def test_direct_answer_structured_request_drops_stale_partial_history(self) -> None:
        captured: dict = {}

        def handler(req: httpx.Request) -> httpx.Response:
            captured["messages"] = json.loads(req.content.decode())["messages"]
            return make_stream_response(["ok"])

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        client.direct_answer = True
        try:
            async for _ in client.chat_stream(
                "qwen2.5:0.5b",
                [
                    ChatMessage(role="user", content="old structured request"),
                    ChatMessage(role="assistant", content="1. partial old answer"),
                    ChatMessage(
                        role="user",
                        content="Responde em exatamente 4 pontos numerados: current request",
                    ),
                ],
            ):
                pass
            assert [message["role"] for message in captured["messages"]] == ["system", "user"]
            assert captured["messages"][1]["content"].endswith("current request")
        finally:
            await client.aclose()

    async def test_skips_malformed_lines(self) -> None:
        body = (
            "not json\n"
            + json.dumps({"message": {"content": "x"}, "done": False})
            + "\n"
            + json.dumps({"done": True})
            + "\n"
        )

        def handler(req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=body.encode())

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        try:
            out = [
                t async for t in client.chat_stream("m", [ChatMessage(role="user", content="q")])
            ]
            assert out == ["x"]
        finally:
            await client.aclose()

    async def test_error_payload_is_not_reported_as_an_empty_success(self) -> None:
        def handler(req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=b'{"error":"model is unavailable"}\n')

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        try:
            with pytest.raises(OllamaError, match="model is unavailable"):
                async for _ in client.chat_stream("m", [ChatMessage(role="user", content="q")]):
                    pass
        finally:
            await client.aclose()

    async def test_done_without_content_raises_instead_of_returning_blank_response(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        sleeps: list[float] = []

        async def fake_sleep(delay: float) -> None:
            sleeps.append(delay)

        def handler(req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=b'{"done":true}\n')

        monkeypatch.setattr("backend.tools.ollama_client.asyncio.sleep", fake_sleep)
        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        try:
            with pytest.raises(OllamaError, match="completed without content"):
                async for _ in client.chat_stream("m", [ChatMessage(role="user", content="q")]):
                    pass
            assert sleeps == [CHAT_RETRY_DELAY_SECONDS] * (CHAT_MAX_ATTEMPTS - 1)
        finally:
            await client.aclose()

    async def test_records_provider_token_limit_finish_reason(self) -> None:
        body = (
            json.dumps({"message": {"content": "partial"}, "done": False})
            + "\n"
            + json.dumps(
                {
                    "done": True,
                    "done_reason": "length",
                    "prompt_eval_count": 8,
                    "eval_count": 4,
                }
            )
            + "\n"
        )

        def handler(req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=body.encode())

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        try:
            output = "".join(
                [
                    token
                    async for token in client.chat_stream(
                        "m", [ChatMessage(role="user", content="q")]
                    )
                ]
            )
            assert output == "partial"
            assert client.last_finish_reason == "length"
            assert client._last_usage["total_tokens"] == 12
        finally:
            await client.aclose()

    async def test_non_200_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls = 0
        sleeps: list[float] = []

        async def fake_sleep(delay: float) -> None:
            sleeps.append(delay)

        def handler(req: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(503, text="upstream busy")

        monkeypatch.setattr("backend.tools.ollama_client.asyncio.sleep", fake_sleep)
        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        try:
            with pytest.raises(OllamaError) as excinfo:
                async for _ in client.chat_stream("m", [ChatMessage(role="user", content="q")]):
                    pass
            assert f"failed after {CHAT_MAX_ATTEMPTS} attempts" in str(excinfo.value)
            assert "503" in str(excinfo.value)
            assert calls == CHAT_MAX_ATTEMPTS
            assert sleeps == [CHAT_RETRY_DELAY_SECONDS] * (CHAT_MAX_ATTEMPTS - 1)
        finally:
            await client.aclose()


class TestChatComplete:
    async def test_concatenates_stream(self) -> None:
        def handler(req: httpx.Request) -> httpx.Response:
            return make_stream_response(["Hello ", "world"])

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        try:
            out = await client.chat_complete("m", [ChatMessage(role="user", content="hi")])
            assert out == "Hello world"
        finally:
            await client.aclose()


class TestRetryOnServerError:
    async def test_retry_on_503_then_success(self, monkeypatch: pytest.MonkeyPatch) -> None:
        sleeps: list[float] = []
        request_payloads: list[dict[str, object]] = []

        async def fake_sleep(delay: float) -> None:
            sleeps.append(delay)

        monkeypatch.setattr("backend.tools.ollama_client.asyncio.sleep", fake_sleep)

        call_count = 0

        def handler(req: httpx.Request) -> httpx.Response:
            nonlocal call_count
            call_count += 1
            request_payloads.append(json.loads(req.content))
            if call_count <= 2:
                return httpx.Response(503, text="upstream busy")
            return make_stream_response(["ok"])

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        try:
            result = await client.chat_complete("m", [ChatMessage(role="user", content="hi")])
            assert result == "ok"
            assert call_count == 3
            assert sleeps == [15.0, 15.0]
            assert request_payloads == [request_payloads[0]] * 3
            assert request_payloads[0]["messages"][-1]["content"] == "hi"
        finally:
            await client.aclose()

    async def test_retry_on_500_then_success(self, monkeypatch: pytest.MonkeyPatch) -> None:
        sleeps: list[float] = []

        async def fake_sleep(delay: float) -> None:
            sleeps.append(delay)

        monkeypatch.setattr("backend.tools.ollama_client.asyncio.sleep", fake_sleep)

        call_count = 0

        def handler(req: httpx.Request) -> httpx.Response:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return httpx.Response(500, text="internal error")
            return make_stream_response(["ok"])

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        try:
            result = await client.chat_complete("m", [ChatMessage(role="user", content="hi")])
            assert result == "ok"
            assert call_count == 2
            assert sleeps == [15.0]
        finally:
            await client.aclose()

    async def test_503_exhausted_raises_with_history(self, monkeypatch: pytest.MonkeyPatch) -> None:
        sleeps: list[float] = []

        async def fake_sleep(delay: float) -> None:
            sleeps.append(delay)

        monkeypatch.setattr("backend.tools.ollama_client.asyncio.sleep", fake_sleep)

        def handler(req: httpx.Request) -> httpx.Response:
            return httpx.Response(503, text="upstream busy")

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        try:
            with pytest.raises(OllamaError) as excinfo:
                async for _ in client.chat_stream("m", [ChatMessage(role="user", content="q")]):
                    pass
            assert f"failed after {CHAT_MAX_ATTEMPTS} attempts" in str(excinfo.value)
            assert "HTTP 503" in str(excinfo.value)
            assert sleeps == [CHAT_RETRY_DELAY_SECONDS] * (CHAT_MAX_ATTEMPTS - 1)
        finally:
            await client.aclose()


class TestHealthCheck:
    async def test_health_check_success(self) -> None:
        def handler(req: httpx.Request) -> httpx.Response:
            assert req.url.path == "/api/tags"
            return httpx.Response(200, json={"models": []})

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        try:
            assert await client.health_check() is True
        finally:
            await client.aclose()

    async def test_health_check_failure_status(self) -> None:
        def handler(req: httpx.Request) -> httpx.Response:
            return httpx.Response(503, text="busy")

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        try:
            assert await client.health_check() is False
        finally:
            await client.aclose()

    async def test_health_check_failure_exception(self) -> None:
        def handler(req: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("down")

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        try:
            assert await client.health_check() is False
        finally:
            await client.aclose()

    async def test_health_check_custom_timeout(self) -> None:
        def handler(req: httpx.Request) -> httpx.Response:
            # httpx MockTransport doesn't expose timeout directly,
            # but we can verify the method is callable with a custom timeout
            return httpx.Response(200, json={"models": []})

        client = OllamaClient("http://mock", transport=httpx.MockTransport(handler))
        try:
            # Just verify it accepts the timeout parameter without error
            assert await client.health_check(timeout=0.5) is True
        finally:
            await client.aclose()


class TestConnectionPool:
    def test_default_limits_have_50_keepalive(self) -> None:
        assert DEFAULT_LIMITS.max_keepalive_connections == 50
