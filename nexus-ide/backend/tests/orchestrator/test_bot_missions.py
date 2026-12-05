"""Grouped missions: DAG planning, bounded parallelism, handoff and recovery."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import httpx
import pytest

from backend.middleware.auth import create_access_token
from backend.orchestrator.main import app
from backend.orchestrator.routes import bot_missions
from backend.persistence import bot_group_runs
from backend.runtime.bot_activity import BotState, get_state, reset, set_state
from backend.runtime.primary import AgentSignal, AgentSignalKind
from backend.runtime.resource_governor import ResourceGovernor


def auth(user: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token({'sub': user, 'email': user + '@test.local'})}"}


async def _wait_status(
    group_id: str, run_id: str, expected: set[str], *, timeout: float = 5.0,
) -> dict[str, Any]:
    for _ in range(int(timeout / 0.02)):
        run = bot_group_runs.get("alice", group_id, run_id, worker=True)
        if run is not None and run["status"] in expected:
            return run
        await asyncio.sleep(0.02)
    raise AssertionError(f"mission {run_id} did not reach {expected}")


def _install_fake_stream(
    monkeypatch: pytest.MonkeyPatch, *, delay: float = 0.03, fail_models: set[str] | None = None,
) -> dict[str, Any]:
    state: dict[str, Any] = {
        "active": 0, "peak": 0, "calls": [], "order": [],
    }
    fail_models = fail_models or set()

    async def fake_stream(
        profile: dict[str, Any], messages: list[dict[str, str]], _llm_client: Any,
        *, owner: str, group_id: str, message_id: str, project_path: str,
        max_output_tokens: int | None = None,
    ):
        state["active"] += 1
        state["peak"] = max(state["peak"], state["active"])
        state["order"].append(profile["model"])
        state["calls"].append({
            "model": profile["model"], "prompt": messages[-1]["content"],
            "owner": owner, "group_id": group_id, "task_id": message_id,
            "max_output_tokens": max_output_tokens,
        })
        try:
            await asyncio.sleep(delay)
            if profile["model"] in fail_models:
                raise RuntimeError("provider down")
            yield AgentSignal(AgentSignalKind.TOKEN, text=f"OUT:{profile['model']}")
        finally:
            state["active"] -= 1

    monkeypatch.setattr(bot_missions, "_group_agent_stream", fake_stream)
    return state


async def _create_group(
    client: httpx.AsyncClient, models: list[str], provider: str = "lmstudio",
) -> tuple[str, list[str]]:
    ids = []
    for index, model in enumerate(models):
        response = await client.post("/api/bots", headers=auth("alice"), json={
            "name": f"Bot {index}", "provider": provider, "model": model,
        })
        assert response.status_code == 201, response.text
        ids.append(response.json()["id"])
    group = await client.post("/api/bot-groups", headers=auth("alice"), json={
        "name": "Equipa", "bot_ids": ids,
    })
    assert group.status_code == 201, group.text
    return group.json()["id"], ids


@pytest.mark.asyncio
async def test_parallel_mission_respects_max_parallel_and_keeps_results(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = _install_fake_stream(monkeypatch)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        group_id, _ = await _create_group(client, ["m1", "m2", "m3"], provider="openai")
        response = await client.post(
            f"/api/bot-groups/{group_id}/missions", headers=auth("alice"),
            json={"objective": "Analisa o problema", "mode": "parallel", "max_parallel": 2},
        )
        assert response.status_code == 202, response.text
        body = response.json()
        assert body["mode"] == "parallel" and body["max_parallel"] == 2
        run = await _wait_status(group_id, body["id"], {"completed"})
        assert [task["status"] for task in run["tasks"]] == ["completed"] * 3
        assert [task["result"] for task in run["tasks"]] == ["OUT:m1", "OUT:m2", "OUT:m3"]
        assert state["peak"] == 2
        assert len(state["calls"]) == 3
        assert all(call["owner"] == "alice" for call in state["calls"])
        assert all(call["max_output_tokens"] == bot_missions._MISSION_OUTPUT_TOKENS for call in state["calls"])


@pytest.mark.asyncio
async def test_sequential_mission_passes_previous_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = _install_fake_stream(monkeypatch, delay=0.01)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        group_id, _ = await _create_group(client, ["s1", "s2", "s3"])
        response = await client.post(
            f"/api/bot-groups/{group_id}/missions", headers=auth("alice"),
            json={"objective": "Pipeline", "mode": "sequential"},
        )
        assert response.status_code == 202, response.text
        run = await _wait_status(group_id, response.json()["id"], {"completed"})
        assert state["order"] == ["s1", "s2", "s3"]
        assert run["tasks"][0]["depends_on"] == []
        assert run["tasks"][1]["depends_on"] == [run["tasks"][0]["id"]]
        assert run["tasks"][2]["depends_on"] == [run["tasks"][1]["id"]]
        assert "OUT:s1" in state["calls"][1]["prompt"]
        assert "OUT:s2" in state["calls"][2]["prompt"]


@pytest.mark.asyncio
async def test_debate_has_peer_round_and_synthesis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = _install_fake_stream(monkeypatch, delay=0.01)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        group_id, _ = await _create_group(client, ["d1", "d2"])
        response = await client.post(
            f"/api/bot-groups/{group_id}/missions", headers=auth("alice"),
            json={"objective": "Debate", "mode": "debate", "rounds": 2},
        )
        assert response.status_code == 202, response.text
        run = await _wait_status(group_id, response.json()["id"], {"completed"})
        assert len(run["tasks"]) == 5  # 2 bots x 2 rounds + synthesis
        assert [task["round"] for task in run["tasks"]] == [1, 1, 2, 2, 3]
        assert run["tasks"][4]["kind"] == "synthesis"
        synthesis_prompt = state["calls"][-1]["prompt"]
        assert "OUT:d1" in synthesis_prompt and "OUT:d2" in synthesis_prompt
        # Round 2 sees the other bot's round-1 output.
        round_two_prompt = state["calls"][2]["prompt"]
        assert "OUT:d1" in round_two_prompt or "OUT:d2" in round_two_prompt


@pytest.mark.asyncio
async def test_mission_failure_can_resume_without_repeating_completed_tasks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = _install_fake_stream(monkeypatch, delay=0.01, fail_models={"f2"})
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        group_id, _ = await _create_group(client, ["f1", "f2"])
        response = await client.post(
            f"/api/bot-groups/{group_id}/missions", headers=auth("alice"),
            json={"objective": "Falha recuperável", "mode": "parallel", "max_parallel": 1},
        )
        run_id = response.json()["id"]
        run = await _wait_status(group_id, run_id, {"failed", "partial"})
        assert run["status"] == "partial"
        assert [task["status"] for task in run["tasks"]] == ["completed", "failed"]
        completed_id = run["tasks"][0]["id"]

        state["calls"].clear()
        monkeypatch.setattr(bot_missions, "_group_agent_stream", _recovering_stream(state))
        resumed = await client.post(
            f"/api/bot-groups/{group_id}/missions/{run_id}/resume", headers=auth("alice"),
        )
        assert resumed.status_code == 202, resumed.text
        recovered = await _wait_status(group_id, run_id, {"completed"})
        assert [task["status"] for task in recovered["tasks"]] == ["completed", "completed"]
        assert recovered["tasks"][0]["id"] == completed_id
        assert [call["model"] for call in state["calls"]] == ["f2"]


def _recovering_stream(state: dict[str, Any]):
    async def stream(
        profile: dict[str, Any], messages: list[dict[str, str]], _llm_client: Any, **_: Any,
    ):
        state["calls"].append({"model": profile["model"], "prompt": messages[-1]["content"]})
        yield AgentSignal(AgentSignalKind.TOKEN, text="RECOVERED")

    return stream


@pytest.mark.asyncio
async def test_cancel_mission_interrupts_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    async def slow_stream(profile: dict[str, Any], messages: list[dict[str, str]], *_args: Any, **_: Any):
        await asyncio.sleep(30)
        yield AgentSignal(AgentSignalKind.TOKEN, text="late")

    monkeypatch.setattr(bot_missions, "_group_agent_stream", slow_stream)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        group_id, _ = await _create_group(client, ["c1", "c2"])
        response = await client.post(
            f"/api/bot-groups/{group_id}/missions", headers=auth("alice"),
            json={"objective": "Cancelar", "mode": "parallel", "max_parallel": 1},
        )
        run_id = response.json()["id"]
        for _ in range(100):
            run = bot_group_runs.get("alice", group_id, run_id, worker=True)
            if run and run["tasks"][0]["status"] == "running":
                break
            await asyncio.sleep(0.02)
        cancel = await client.post(
            f"/api/bot-groups/{group_id}/missions/{run_id}/cancel", headers=auth("alice"),
        )
        assert cancel.status_code == 202
        run = await _wait_status(group_id, run_id, {"interrupted", "failed"})
        assert run["status"] == "interrupted"


@pytest.mark.asyncio
async def test_settings_validation_and_owner_isolation() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        group_id, ids = await _create_group(client, ["g1", "g2"])
        settings = await client.get(f"/api/bot-groups/{group_id}/settings", headers=auth("alice"))
        assert settings.json()["default_mode"] == "parallel"
        assert settings.json()["max_parallel"] == 2
        changed = await client.patch(
            f"/api/bot-groups/{group_id}/settings", headers=auth("alice"),
            json={"default_mode": "coordinator", "max_parallel": 3, "local_only": True},
        )
        assert changed.status_code == 200, changed.text
        assert changed.json()["default_mode"] == "coordinator"
        assert changed.json()["coordinator_id"] == ids[0]
        assert (await client.get(f"/api/bot-groups/{group_id}/settings", headers=auth("bob"))).status_code == 404
        bad = await client.patch(
            f"/api/bot-groups/{group_id}/settings", headers=auth("alice"),
            json={"coordinator_id": "not-a-member"},
        )
        assert bad.status_code == 400
        # Local Only blocks a cloud provider at mission creation.
        cloud_bot = await client.post("/api/bots", headers=auth("alice"), json={
            "name": "Cloud", "provider": "openai", "model": "gpt-x",
        })
        cloud_group = await client.post("/api/bot-groups", headers=auth("alice"), json={
            "name": "Cloud team", "bot_ids": [ids[0], cloud_bot.json()["id"]],
        })
        blocked = await client.post(
            f"/api/bot-groups/{cloud_group.json()['id']}/missions", headers=auth("alice"),
            json={"objective": "Nuvem", "mode": "parallel"},
        )
        # The new group has default settings (local_only false), so this is allowed;
        # enabling Local Only then blocks it.
        assert blocked.status_code == 202
        await _wait_status(cloud_group.json()["id"], blocked.json()["id"], {"completed", "failed", "partial"})
        await client.patch(
            f"/api/bot-groups/{cloud_group.json()['id']}/settings", headers=auth("alice"),
            json={"local_only": True},
        )
        blocked = await client.post(
            f"/api/bot-groups/{cloud_group.json()['id']}/missions", headers=auth("alice"),
            json={"objective": "Nuvem outra vez", "mode": "parallel"},
        )
        assert blocked.status_code == 400


def test_bot_activity_transitions_are_validated_and_audited() -> None:
    reset()
    assert get_state("bot-1")["state"] == "IDLE"
    sequence = [
        BotState.QUEUED, BotState.STARTING, BotState.GENERATING,
        BotState.TOOL_RUNNING, BotState.GENERATING, BotState.COMPLETED,
        BotState.IDLE,
    ]
    for state in sequence:
        set_state("bot-1", state, detail=state.value)
    assert get_state("bot-1")["state"] == "IDLE"
    from backend.runtime.bot_activity import events

    assert [event["state"] for event in events("bot-1")] == [state.value for state in sequence]
    with pytest.raises(ValueError):
        set_state("bot-2", BotState.GENERATING)  # IDLE -> GENERATING skips STARTING
    reset()


@pytest.mark.asyncio
async def test_governor_serializes_local_provider_and_reports_queue() -> None:
    governor = ResourceGovernor("balanced")
    active = 0
    peak = 0
    gate = asyncio.Event()

    async def work() -> None:
        nonlocal active, peak
        async with governor.slot("lmstudio"):
            active += 1
            peak = max(peak, active)
            await gate.wait()
            active -= 1

    tasks = [asyncio.create_task(work()) for _ in range(3)]
    for _ in range(100):
        snapshot = governor.snapshot()
        if snapshot["active"] == 1 and snapshot["waiting"] == 2:
            break
        await asyncio.sleep(0.01)
    snapshot = governor.snapshot()
    assert snapshot["active"] == 1
    assert snapshot["waiting"] == 2
    gate.set()
    await asyncio.gather(*tasks)
    assert peak == 1
    assert governor.snapshot()["active"] == 0


@pytest.mark.asyncio
async def test_plan_builder_covers_all_modes() -> None:
    profiles = {
        f"id{i}": {
            "id": f"id{i}", "name": f"B{i}", "provider": "lmstudio",
            "model": f"m{i}", "instructions": "",
        }
        for i in range(3)
    }
    group = {"bot_ids": ["id0", "id1", "id2"]}
    for mode in bot_missions.MISSION_MODES:
        plan = bot_missions.build_plan(
            group, profiles, mode=mode, rounds=2, coordinator_id="id0",
        )
        keys = {entry["key"] for entry in plan}
        assert plan, mode
        for entry in plan:
            assert set(entry["depends_on"]) <= keys
        if mode == "sequential":
            assert [entry["depends_on"] for entry in plan] == [[], ["t0"], ["t1"]]
        if mode == "parallel":
            assert all(not entry["depends_on"] for entry in plan)
        if mode in {"coordinator", "review", "debate", "hybrid"}:
            assert plan[-1]["kind"] in {"synthesis", "reviewer"}
