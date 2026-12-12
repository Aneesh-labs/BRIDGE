"""User-scoped persistence repository for AI Provider & Model Hub."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..ai.credentials.encryption import EncryptedCredentialBlob
from ..db.models import (
    AIAuditEvent,
    AICredential,
    AIModelPreference,
    AIProviderConnection,
    AIRoutingPreference,
    AIUsageEvent,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AIHubRepository:
    """Async repository enforcing strict user ownership on all BYOK & preference records."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_connections(self, user_id: uuid.UUID) -> list[AIProviderConnection]:
        stmt = (
            select(AIProviderConnection)
            .where(AIProviderConnection.user_id == user_id)
            .order_by(AIProviderConnection.provider_id.asc())
        )
        res = await self._session.execute(stmt)
        return list(res.scalars().all())

    async def get_connection(
        self, user_id: uuid.UUID, connection_id: uuid.UUID
    ) -> AIProviderConnection | None:
        stmt = (
            select(AIProviderConnection)
            .options(selectinload(AIProviderConnection.credential))
            .where(
                AIProviderConnection.id == connection_id,
                AIProviderConnection.user_id == user_id,
            )
        )
        res = await self._session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_connection_by_provider(
        self, user_id: uuid.UUID, provider_id: str
    ) -> AIProviderConnection | None:
        stmt = (
            select(AIProviderConnection)
            .options(selectinload(AIProviderConnection.credential))
            .where(
                AIProviderConnection.user_id == user_id,
                AIProviderConnection.provider_id == provider_id,
            )
        )
        res = await self._session.execute(stmt)
        return res.scalar_one_or_none()

    async def upsert_connection_with_credential(
        self,
        *,
        connection_id: uuid.UUID,
        user_id: uuid.UUID,
        provider_id: str,
        display_name: str,
        status: str,
        blob: EncryptedCredentialBlob,
    ) -> AIProviderConnection:
        existing = await self.get_connection_by_provider(user_id, provider_id)
        now = _utcnow()
        if existing is None:
            conn = AIProviderConnection(
                id=connection_id,
                user_id=user_id,
                provider_id=provider_id,
                display_name=display_name,
                status=status,
                last_validated_at=now,
            )
            cred = AICredential(
                connection_id=conn.id,
                ciphertext=blob.ciphertext_b64,
                nonce=blob.nonce_b64,
                wrapped_dek=blob.wrapped_dek_b64,
                algorithm=blob.algorithm,
                key_version=blob.key_version,
                key_id=blob.key_id,
            )
            conn.credential = cred
            self._session.add(conn)
            await self._session.flush()
            return conn

        existing.display_name = display_name
        existing.status = status
        existing.last_validated_at = now
        if existing.credential is None:
            existing.credential = AICredential(
                connection_id=existing.id,
                ciphertext=blob.ciphertext_b64,
                nonce=blob.nonce_b64,
                wrapped_dek=blob.wrapped_dek_b64,
                algorithm=blob.algorithm,
                key_version=blob.key_version,
                key_id=blob.key_id,
            )
        else:
            existing.credential.ciphertext = blob.ciphertext_b64
            existing.credential.nonce = blob.nonce_b64
            existing.credential.wrapped_dek = blob.wrapped_dek_b64
            existing.credential.algorithm = blob.algorithm
            existing.credential.key_version = blob.key_version
            existing.credential.key_id = blob.key_id
            existing.credential.rotated_at = now
        await self._session.flush()
        return existing

    async def delete_connection(
        self, user_id: uuid.UUID, connection_id: uuid.UUID
    ) -> str | None:
        conn = await self.get_connection(user_id, connection_id)
        if conn is None:
            return None
        provider_id = conn.provider_id
        await self._session.delete(conn)
        await self._session.flush()
        return provider_id

    async def list_model_preferences(self, user_id: uuid.UUID) -> list[AIModelPreference]:
        stmt = select(AIModelPreference).where(AIModelPreference.user_id == user_id)
        res = await self._session.execute(stmt)
        return list(res.scalars().all())

    async def upsert_model_preference(
        self,
        *,
        user_id: uuid.UUID,
        scope: str,
        task_id: str,
        provider_id: str | None,
        model_id: str | None,
        selection_mode: str,
    ) -> AIModelPreference:
        stmt = select(AIModelPreference).where(
            AIModelPreference.user_id == user_id,
            AIModelPreference.scope == scope,
            AIModelPreference.task_id == task_id,
        )
        existing = (await self._session.execute(stmt)).scalar_one_or_none()
        if existing is None:
            pref = AIModelPreference(
                user_id=user_id,
                scope=scope,
                task_id=task_id,
                provider_id=provider_id,
                model_id=model_id,
                selection_mode=selection_mode,
            )
            self._session.add(pref)
            await self._session.flush()
            return pref
        existing.provider_id = provider_id
        existing.model_id = model_id
        existing.selection_mode = selection_mode
        await self._session.flush()
        return existing

    async def delete_task_preference(self, user_id: uuid.UUID, task_id: str) -> None:
        stmt = delete(AIModelPreference).where(
            AIModelPreference.user_id == user_id,
            AIModelPreference.scope == "task",
            AIModelPreference.task_id == task_id,
        )
        await self._session.execute(stmt)
        await self._session.flush()

    async def get_or_create_routing_preference(
        self, user_id: uuid.UUID
    ) -> AIRoutingPreference:
        stmt = select(AIRoutingPreference).where(AIRoutingPreference.user_id == user_id)
        existing = (await self._session.execute(stmt)).scalar_one_or_none()
        if existing is not None:
            return existing
        pref = AIRoutingPreference(
            user_id=user_id,
            routing_mode="default",
            fallback_policy="none",
            provider_priority=["gemini", "anthropic", "openrouter"],
            prefer_free=True,
            allow_paid=True,
            unknown_price_policy="allow",
            automatic_selection_enabled=False,
        )
        self._session.add(pref)
        await self._session.flush()
        return pref

    async def record_usage_event(
        self,
        *,
        user_id: uuid.UUID,
        request_id: str,
        task_id: str,
        provider_id: str,
        model_id: str,
        input_tokens: int | None,
        output_tokens: int | None,
        total_tokens: int | None,
        estimated_cost_usd: float | None,
        provider_reported_cost_usd: float | None,
        cost_source: str,
        duration_ms: float,
        status: str,
        retry_count: int = 0,
        fallback_used: bool = False,
    ) -> AIUsageEvent:
        ev = AIUsageEvent(
            user_id=user_id,
            request_id=request_id,
            task_id=task_id,
            provider_id=provider_id,
            model_id=model_id,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            estimated_cost_usd=estimated_cost_usd,
            provider_reported_cost_usd=provider_reported_cost_usd,
            cost_source=cost_source,
            duration_ms=duration_ms,
            status=status,
            retry_count=retry_count,
            fallback_used=fallback_used,
        )
        self._session.add(ev)
        await self._session.flush()
        return ev

    async def list_usage_events(
        self,
        user_id: uuid.UUID,
        *,
        provider_id: str | None = None,
        task_id: str | None = None,
        status: str | None = None,
        limit: int = 100,
    ) -> list[AIUsageEvent]:
        stmt = select(AIUsageEvent).where(AIUsageEvent.user_id == user_id)
        if provider_id:
            stmt = stmt.where(AIUsageEvent.provider_id == provider_id)
        if task_id:
            stmt = stmt.where(AIUsageEvent.task_id == task_id)
        if status:
            stmt = stmt.where(AIUsageEvent.status == status)
        stmt = stmt.order_by(desc(AIUsageEvent.created_at)).limit(max(1, min(limit, 500)))
        res = await self._session.execute(stmt)
        return list(res.scalars().all())

    async def record_audit_event(
        self,
        *,
        user_id: uuid.UUID,
        event_type: str,
        provider_id: str | None = None,
        connection_id: uuid.UUID | None = None,
        details: dict[str, Any] | None = None,
    ) -> AIAuditEvent:
        ev = AIAuditEvent(
            user_id=user_id,
            event_type=event_type,
            provider_id=provider_id,
            connection_id=connection_id,
            details=details or {},
        )
        self._session.add(ev)
        await self._session.flush()
        return ev
