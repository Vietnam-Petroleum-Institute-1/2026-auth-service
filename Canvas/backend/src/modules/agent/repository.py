"""Agent run log: one DB row per run plus a JSONL line in logs/planner/agent_runs.jsonl."""

import asyncio
import json
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import get_settings
from src.models.agent_run import AgentRunModel

_write_lock = asyncio.Lock()


def _append_line(path: Path, line: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


class AgentRunRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, run: AgentRunModel) -> AgentRunModel:
        self._session.add(run)
        await self._session.commit()
        await self._session.refresh(run)
        return run

    async def append_jsonl(self, record: dict[str, Any]) -> None:
        path = get_settings().log_dir / "planner" / "agent_runs.jsonl"
        line = json.dumps(record, default=str, ensure_ascii=False)
        async with _write_lock:
            await asyncio.to_thread(_append_line, path, line)

    async def list_for_app(
        self, app_id: str, limit: int, offset: int, user_id: str
    ) -> tuple[list[AgentRunModel], int]:
        base = select(AgentRunModel).where(
            AgentRunModel.app_id == app_id, AgentRunModel.user_id == user_id
        )
        total = await self._session.scalar(select(func.count()).select_from(base.subquery()))
        rows = await self._session.scalars(
            base.order_by(AgentRunModel.created_at.desc()).limit(limit).offset(offset)
        )
        return list(rows), int(total or 0)

    async def get(self, run_id: str, app_id: str, user_id: str) -> AgentRunModel | None:
        model: AgentRunModel | None = await self._session.scalar(
            select(AgentRunModel).where(
                AgentRunModel.id == run_id,
                AgentRunModel.app_id == app_id,
                AgentRunModel.user_id == user_id,
            )
        )
        return model
