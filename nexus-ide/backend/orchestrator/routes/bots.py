"""Authenticated bot profiles. Chat itself uses the existing PRIMARY runtime."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.llm.model_catalog import PROVIDER_SPECS
from backend.middleware.auth import require_auth
from backend.persistence import bots
from backend.runtime.bot_activity import events as bot_events
from backend.runtime.bot_activity import get_state as bot_state
from backend.runtime.resource_governor import get_governor

router = APIRouter(prefix="/bots", tags=["bots"])


class BotFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=500)
    instructions: str = Field(default="", max_length=4000)
    provider: str = Field(default="", max_length=128)
    model: str = Field(default="", max_length=128)

    @field_validator("provider")
    @classmethod
    def known_provider(cls, value: str) -> str:
        value = value.lower()
        if value and value not in PROVIDER_SPECS:
            raise ValueError("Provedor não suportado pelo catálogo NEXUS")
        return value


class BotUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    instructions: str | None = Field(default=None, max_length=4000)
    provider: str | None = Field(default=None, max_length=128)
    model: str | None = Field(default=None, max_length=128)
    archived: bool | None = None

    @field_validator("provider")
    @classmethod
    def known_provider(cls, value: str | None) -> str | None:
        return BotFields.known_provider(value) if value is not None else None


def _owner(user: dict[str, Any]) -> str:
    owner = str(user.get("user_id") or "").strip()
    if not owner:
        raise HTTPException(status_code=401, detail="Authenticated user is missing an id")
    return owner


@router.get("")
async def list_bot_profiles(user: dict = Depends(require_auth)) -> dict[str, Any]:
    return {"bots": bots.list_bots(_owner(user))}


@router.post("", status_code=201)
async def create_bot_profile(body: BotFields, user: dict = Depends(require_auth)) -> dict[str, Any]:
    return bots.create_bot(_owner(user), body.model_dump())


@router.get("/activity")
async def list_bot_activity(user: dict = Depends(require_auth)) -> dict[str, Any]:
    """Current runtime state per bot plus the effective concurrency governor.

    The state is process-local and honest: after a restart every bot is IDLE
    until a real turn starts, and a missing entry is reported as IDLE, never as
    a fabricated animation.
    """
    owner = _owner(user)
    items = bots.list_bots(owner)
    return {
        "bots": [
            {
                "id": bot["id"],
                "name": bot["name"],
                **bot_state(bot["id"]),
                "events": bot_events(bot["id"]),
            }
            for bot in items
        ],
        "governor": get_governor().snapshot(),
    }


@router.get("/{bot_id}")
async def get_bot_profile(bot_id: str, user: dict = Depends(require_auth)) -> dict[str, Any]:
    bot = bots.get_bot(_owner(user), bot_id)
    if bot is None:
        raise HTTPException(status_code=404, detail="Bot não encontrado")
    return bot


@router.patch("/{bot_id}")
async def update_bot_profile(
    bot_id: str, body: BotUpdate, user: dict = Depends(require_auth),
) -> dict[str, Any]:
    bot = bots.update_bot(_owner(user), bot_id, body.model_dump(exclude_unset=True, exclude_none=True))
    if bot is None:
        raise HTTPException(status_code=404, detail="Bot não encontrado")
    return bot


@router.delete("/{bot_id}", status_code=204)
async def remove_bot_profile(bot_id: str, user: dict = Depends(require_auth)) -> None:
    if not bots.remove_bot(_owner(user), bot_id):
        raise HTTPException(status_code=404, detail="Bot não encontrado")
