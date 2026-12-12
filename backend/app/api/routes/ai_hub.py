"""AI Provider & Model Hub FastAPI routes (/api/v1/ai/*)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from ...ai.credentials.encryption import EncryptedCredentialBlob
from ...ai.domain import (
    AIHubError,
    AIMessage,
    DEFAULT_TASK_REGISTRY,
    FreeStatus,
    LifecycleStatus,
    NormalizedAIRequest,
    NormalizedModel,
    ProviderCredentials,
    ProviderId,
)
from ...ai.gateway import AIGatewayService
from ...ai.routing import (
    ModelPreferenceSpec,
    RoutingPolicySpec,
    check_model_compatibility,
)
from ...core.config import Settings
from ...core.exceptions import AppException
from ...db.session import get_db_session
from ...repositories.ai_hub import AIHubRepository
from ..deps import get_app_settings, get_current_user_id

router = APIRouter(prefix="/ai", tags=["ai-hub"])

_PROVIDER_LABELS: dict[str, str] = {
    "gemini": "Google AI (Gemini)",
    "anthropic": "Anthropic (Claude)",
    "openrouter": "OpenRouter",
}


def get_ai_gateway(
    request: Request,
    settings: Settings = Depends(get_app_settings),
) -> AIGatewayService:
    gw = getattr(request.app.state, "ai_gateway", None)
    if gw is None:
        gw = AIGatewayService(settings=settings)
        request.app.state.ai_gateway = gw
    return gw


# --- Schemas ---

class HubStatusResponse(BaseModel):
    byok_enabled: bool
    encryption_configured: bool
    connected_count: int
    bridge_managed_available: bool


class ConnectionCreateRequest(BaseModel):
    provider_id: ProviderId
    api_key: str = Field(min_length=6, max_length=512)
    display_name: str | None = Field(default=None, max_length=128)


class CredentialReplaceRequest(BaseModel):
    api_key: str = Field(min_length=6, max_length=512)


class ConnectionOut(BaseModel):
    id: str
    provider_id: str
    display_name: str
    status: str
    last_validated_at: datetime | None = None
    last_used_at: datetime | None = None
    created_at: datetime


class ConnectionTestResponse(BaseModel):
    connection_id: str
    provider_id: str
    valid: bool
    status: str
    message: str


class ModelListResponse(BaseModel):
    items: list[NormalizedModel]
    total: int
    page: int
    page_size: int


class RefreshRequest(BaseModel):
    provider: ProviderId | None = None


class ModelTestRequest(BaseModel):
    provider: ProviderId
    model_id: str = Field(min_length=1, max_length=255)


class ModelTestResponse(BaseModel):
    provider: ProviderId
    model_id: str
    credential_valid: bool
    generation_succeeded: bool
    latency_ms: float
    sample_output: str | None = None
    error: str | None = None


class DefaultPrefUpdate(BaseModel):
    provider_id: ProviderId | None = None
    model_id: str | None = Field(default=None, max_length=255)
    selection_mode: Literal["specific", "auto", "bridge_managed"] = "specific"


class TaskPrefUpdate(BaseModel):
    provider_id: ProviderId | None = None
    model_id: str | None = Field(default=None, max_length=255)
    selection_mode: Literal["inherit", "specific", "auto"] = "inherit"


class ModelPrefOut(BaseModel):
    scope: str
    task_id: str
    provider_id: str | None = None
    model_id: str | None = None
    selection_mode: str


class PreferencesBundleResponse(BaseModel):
    default_preference: ModelPrefOut | None = None
    task_preferences: list[ModelPrefOut] = Field(default_factory=list)


class CompatibilityCheckRequest(BaseModel):
    provider: ProviderId
    model_id: str
    task_id: str


class CompatibilityCheckResponse(BaseModel):
    compatible: bool
    reasons: list[str]
    warnings: list[str]


class RoutingPrefSchema(BaseModel):
    routing_mode: Literal["default", "auto"] = "default"
    fallback_policy: Literal["none", "byok_only"] = "none"
    provider_priority: list[ProviderId] = Field(default_factory=lambda: ["gemini", "anthropic", "openrouter"])
    prefer_free: bool = True
    allow_paid: bool = True
    unknown_price_policy: Literal["allow", "reject"] = "allow"
    max_estimated_cost_usd: float | None = Field(default=None, ge=0.0)
    automatic_selection_enabled: bool = False


class RoutingPreviewRequest(BaseModel):
    task_id: str
    explicit_provider: ProviderId | None = None
    explicit_model_id: str | None = None


class RoutingPreviewResponse(BaseModel):
    selected_provider: str | None = None
    selected_model_id: str | None = None
    mode_used: str
    reason: str
    requires_bridge_managed: bool = False
    warnings: list[str] = Field(default_factory=list)


class UsageEventOut(BaseModel):
    id: str
    request_id: str
    task_id: str
    provider_id: str
    model_id: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    estimated_cost_usd: float | None = None
    provider_reported_cost_usd: float | None = None
    cost_source: str
    duration_ms: float
    status: str
    fallback_used: bool
    created_at: datetime


class UsageSummaryResponse(BaseModel):
    total_requests: int
    failed_requests: int
    fallback_events: int
    total_input_tokens: int
    total_output_tokens: int
    estimated_cost_usd: float
    provider_reported_cost_usd: float


def _require_byok_ready(settings: Settings, gw: AIGatewayService) -> None:
    if not settings.byok_enabled:
        raise AppException(
            "BYOK is disabled on this server (BRIDGE_BYOK_ENABLED=false).",
            error_code="BYOK_DISABLED",
            status_code=503,
        )
    if not gw.encryption.is_configured:
        raise AppException(
            "BYOK encryption master key is not configured on the backend.",
            error_code="BYOK_ENCRYPTION_UNCONFIGURED",
            status_code=503,
        )


def _to_conn_out(c: Any) -> ConnectionOut:
    return ConnectionOut(
        id=str(c.id),
        provider_id=c.provider_id,
        display_name=c.display_name,
        status=c.status,
        last_validated_at=c.last_validated_at,
        last_used_at=c.last_used_at,
        created_at=c.created_at,
    )


# --- Routes ---

@router.get("/hub-status", response_model=HubStatusResponse)
async def get_hub_status(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
    gw: AIGatewayService = Depends(get_ai_gateway),
) -> HubStatusResponse:
    repo = AIHubRepository(session)
    conns = await repo.list_connections(user_id)
    return HubStatusResponse(
        byok_enabled=settings.byok_enabled,
        encryption_configured=gw.encryption.is_configured,
        connected_count=sum(1 for c in conns if c.status == "connected"),
        bridge_managed_available=settings.gemini_api_key is not None,
    )


@router.get("/connections", response_model=list[ConnectionOut])
async def list_connections(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> list[ConnectionOut]:
    repo = AIHubRepository(session)
    conns = await repo.list_connections(user_id)
    return [_to_conn_out(c) for c in conns]


@router.post("/connections", response_model=ConnectionOut, status_code=201)
async def create_connection(
    payload: ConnectionCreateRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
    gw: AIGatewayService = Depends(get_ai_gateway),
) -> ConnectionOut:
    _require_byok_ready(settings, gw)
    adapter = gw.adapters.get(payload.provider_id)
    if adapter is None:
        raise AppException("Unsupported provider.", error_code="UNSUPPORTED_PROVIDER", status_code=400)

    creds = ProviderCredentials(provider=payload.provider_id, api_key=SecretStr(payload.api_key.strip()))
    validation = await adapter.validate_credentials(creds)
    if not validation.valid:
        raise AppException(validation.message, error_code="INVALID_PROVIDER_KEY", status_code=400)

    repo = AIHubRepository(session)
    existing = await repo.get_connection_by_provider(user_id, payload.provider_id)
    conn_id = existing.id if existing else uuid.uuid4()
    blob = gw.encryption.encrypt(
        payload.api_key.strip(),
        user_id=str(user_id),
        connection_id=str(conn_id),
        provider=payload.provider_id,
    )
    conn = await repo.upsert_connection_with_credential(
        connection_id=conn_id,
        user_id=user_id,
        provider_id=payload.provider_id,
        display_name=payload.display_name or _PROVIDER_LABELS[payload.provider_id],
        status="connected",
        blob=blob,
    )
    await repo.record_audit_event(
        user_id=user_id,
        event_type="connection_created",
        provider_id=payload.provider_id,
        connection_id=conn.id,
        details={"status": "connected"},
    )
    await session.commit()
    await gw.catalogue.refresh_provider(payload.provider_id, creds)
    return _to_conn_out(conn)


@router.post("/connections/{connection_id}/test", response_model=ConnectionTestResponse)
async def test_connection(
    connection_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
    gw: AIGatewayService = Depends(get_ai_gateway),
) -> ConnectionTestResponse:
    repo = AIHubRepository(session)
    conn = await repo.get_connection(user_id, connection_id)
    if conn is None or conn.credential is None:
        raise AppException("Connection not found.", error_code="NOT_FOUND", status_code=404)

    blob = EncryptedCredentialBlob(
        ciphertext_b64=conn.credential.ciphertext,
        nonce_b64=conn.credential.nonce,
        wrapped_dek_b64=conn.credential.wrapped_dek,
        algorithm=conn.credential.algorithm,
        key_version=conn.credential.key_version,
        key_id=conn.credential.key_id,
    )
    plaintext = gw.encryption.decrypt(
        blob,
        user_id=str(user_id),
        connection_id=str(conn.id),
        provider=conn.provider_id,
    )
    adapter = gw.adapters.get(conn.provider_id)  # type: ignore[arg-type]
    if adapter is None:
        raise AppException("Unsupported provider.", error_code="UNSUPPORTED_PROVIDER", status_code=400)

    res = await adapter.validate_credentials(
        ProviderCredentials(provider=conn.provider_id, api_key=SecretStr(plaintext))  # type: ignore[arg-type]
    )
    conn.status = res.status
    await repo.record_audit_event(
        user_id=user_id,
        event_type="credential_validated",
        provider_id=conn.provider_id,
        connection_id=conn.id,
        details={"valid": res.valid, "status": res.status},
    )
    await session.commit()
    return ConnectionTestResponse(
        connection_id=str(conn.id),
        provider_id=conn.provider_id,
        valid=res.valid,
        status=res.status,
        message=res.message,
    )


@router.put("/connections/{connection_id}/credential", response_model=ConnectionOut)
async def replace_credential(
    connection_id: uuid.UUID,
    payload: CredentialReplaceRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
    gw: AIGatewayService = Depends(get_ai_gateway),
) -> ConnectionOut:
    _require_byok_ready(settings, gw)
    repo = AIHubRepository(session)
    conn = await repo.get_connection(user_id, connection_id)
    if conn is None:
        raise AppException("Connection not found.", error_code="NOT_FOUND", status_code=404)

    adapter = gw.adapters.get(conn.provider_id)  # type: ignore[arg-type]
    if adapter is None:
        raise AppException("Unsupported provider.", error_code="UNSUPPORTED_PROVIDER", status_code=400)

    creds = ProviderCredentials(provider=conn.provider_id, api_key=SecretStr(payload.api_key.strip()))  # type: ignore[arg-type]
    validation = await adapter.validate_credentials(creds)
    if not validation.valid:
        raise AppException(validation.message, error_code="INVALID_PROVIDER_KEY", status_code=400)

    blob = gw.encryption.encrypt(
        payload.api_key.strip(),
        user_id=str(user_id),
        connection_id=str(conn.id),
        provider=conn.provider_id,
    )
    updated = await repo.upsert_connection_with_credential(
        connection_id=conn.id,
        user_id=user_id,
        provider_id=conn.provider_id,
        display_name=conn.display_name,
        status="connected",
        blob=blob,
    )
    await repo.record_audit_event(
        user_id=user_id,
        event_type="credential_replaced",
        provider_id=conn.provider_id,
        connection_id=conn.id,
    )
    await session.commit()
    return _to_conn_out(updated)


@router.delete("/connections/{connection_id}", status_code=204)
async def disconnect_provider(
    connection_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> None:
    repo = AIHubRepository(session)
    provider_id = await repo.delete_connection(user_id, connection_id)
    if provider_id is None:
        raise AppException("Connection not found.", error_code="NOT_FOUND", status_code=404)
    await repo.record_audit_event(
        user_id=user_id,
        event_type="connection_disconnected",
        provider_id=provider_id,
        connection_id=connection_id,
    )
    await session.commit()


# --- Model Catalogue ---

@router.get("/models", response_model=ModelListResponse)
async def list_models(
    provider: ProviderId | None = None,
    search: str | None = None,
    free_only: bool | None = None,
    free_status: FreeStatus | None = None,
    input_modality: str | None = None,
    output_modality: str | None = None,
    capability: str | None = None,
    min_context: int | None = None,
    max_input_price: float | None = None,
    lifecycle: LifecycleStatus | None = None,
    sort_by: str = "name",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=40, ge=1, le=200),
    _user_id: uuid.UUID = Depends(get_current_user_id),
    gw: AIGatewayService = Depends(get_ai_gateway),
) -> ModelListResponse:
    items, total = gw.catalogue.query_models(
        provider=provider,
        search=search,
        free_only=free_only,
        free_status=free_status,
        input_modality=input_modality,
        output_modality=output_modality,
        capability=capability,
        min_context=min_context,
        max_input_price=max_input_price,
        lifecycle=lifecycle,
        sort_by=sort_by,
        page=page,
        page_size=page_size,
    )
    return ModelListResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/models/refresh-status")
async def get_refresh_status(
    _user_id: uuid.UUID = Depends(get_current_user_id),
    gw: AIGatewayService = Depends(get_ai_gateway),
) -> dict[str, Any]:
    statuses = gw.catalogue.get_refresh_status()
    return {
        k: {
            "provider": v.provider,
            "last_attempt_at": v.last_attempt_at,
            "last_success_at": v.last_success_at,
            "last_error": v.last_error,
            "model_count": v.model_count,
            "is_stale": v.is_stale,
        }
        for k, v in statuses.items()
    }


@router.post("/models/refresh")
async def refresh_models(
    payload: RefreshRequest | None = None,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
    gw: AIGatewayService = Depends(get_ai_gateway),
) -> dict[str, Any]:
    repo = AIHubRepository(session)
    targets: list[ProviderId] = (
        [payload.provider] if payload and payload.provider else ["gemini", "anthropic", "openrouter"]
    )
    results: dict[str, Any] = {}
    for p in targets:
        conn = await repo.get_connection_by_provider(user_id, p)
        creds: ProviderCredentials | None = None
        if conn is not None and conn.credential is not None and conn.status == "connected":
            blob = EncryptedCredentialBlob(
                ciphertext_b64=conn.credential.ciphertext,
                nonce_b64=conn.credential.nonce,
                wrapped_dek_b64=conn.credential.wrapped_dek,
                algorithm=conn.credential.algorithm,
                key_version=conn.credential.key_version,
                key_id=conn.credential.key_id,
            )
            plaintext = gw.encryption.decrypt(
                blob,
                user_id=str(user_id),
                connection_id=str(conn.id),
                provider=p,
            )
            creds = ProviderCredentials(provider=p, api_key=SecretStr(plaintext))
        # OpenRouter public catalogue works even without credentials
        if creds is None and p != "openrouter":
            continue
        st = await gw.catalogue.refresh_provider(p, creds)
        results[p] = {
            "model_count": st.model_count,
            "last_error": st.last_error,
            "is_stale": st.is_stale,
        }
    return results


@router.post("/models/test", response_model=ModelTestResponse)
async def test_model(
    payload: ModelTestRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
    gw: AIGatewayService = Depends(get_ai_gateway),
) -> ModelTestResponse:
    req = NormalizedAIRequest(
        task_id="general_explanation",
        request_id=str(uuid.uuid4()),
        messages=[AIMessage(role="user", content="Reply with the single word: OK")],
        response_format="text",
        max_output_tokens=16,
        preferred_provider=payload.provider,
        preferred_model_id=payload.model_id,
    )
    try:
        resp = await gw.execute_for_user(session=session, user_id=user_id, request=req)
        await session.commit()
        return ModelTestResponse(
            provider=resp.provider,
            model_id=resp.model_id,
            credential_valid=True,
            generation_succeeded=True,
            latency_ms=resp.duration_ms,
            sample_output=resp.content[:80],
        )
    except AIHubError as exc:
        await session.commit()
        return ModelTestResponse(
            provider=payload.provider,
            model_id=payload.model_id,
            credential_valid=exc.category.value not in ("invalid_api_key", "revoked_api_key"),
            generation_succeeded=False,
            latency_ms=0.0,
            error=exc.message,
        )


@router.get("/models/{provider}/{model_id:path}", response_model=NormalizedModel)
async def get_model_detail(
    provider: ProviderId,
    model_id: str,
    _user_id: uuid.UUID = Depends(get_current_user_id),
    gw: AIGatewayService = Depends(get_ai_gateway),
) -> NormalizedModel:
    model = gw.catalogue.get_model(provider, model_id)
    if model is None:
        raise AppException("Model not found in catalogue.", error_code="MODEL_NOT_FOUND", status_code=404)
    return model


# --- Preferences & Compatibility ---

@router.get("/preferences", response_model=PreferencesBundleResponse)
async def get_preferences(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> PreferencesBundleResponse:
    repo = AIHubRepository(session)
    prefs = await repo.list_model_preferences(user_id)
    default_out: ModelPrefOut | None = None
    tasks_out: list[ModelPrefOut] = []
    for p in prefs:
        item = ModelPrefOut(
            scope=p.scope,
            task_id=p.task_id,
            provider_id=p.provider_id,
            model_id=p.model_id,
            selection_mode=p.selection_mode,
        )
        if p.scope == "default":
            default_out = item
        else:
            tasks_out.append(item)
    return PreferencesBundleResponse(default_preference=default_out, task_preferences=tasks_out)


@router.put("/preferences/default", response_model=ModelPrefOut)
async def set_default_preference(
    payload: DefaultPrefUpdate,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> ModelPrefOut:
    repo = AIHubRepository(session)
    pref = await repo.upsert_model_preference(
        user_id=user_id,
        scope="default",
        task_id="__default__",
        provider_id=payload.provider_id,
        model_id=payload.model_id,
        selection_mode=payload.selection_mode,
    )
    await repo.record_audit_event(
        user_id=user_id,
        event_type="default_model_changed",
        provider_id=payload.provider_id,
        details={"model_id": payload.model_id, "selection_mode": payload.selection_mode},
    )
    await session.commit()
    return ModelPrefOut(
        scope=pref.scope,
        task_id=pref.task_id,
        provider_id=pref.provider_id,
        model_id=pref.model_id,
        selection_mode=pref.selection_mode,
    )


@router.put("/preferences/tasks/{task_id}", response_model=ModelPrefOut)
async def set_task_preference(
    task_id: str,
    payload: TaskPrefUpdate,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> ModelPrefOut:
    if not DEFAULT_TASK_REGISTRY.has(task_id):
        raise AppException("Unknown learning task.", error_code="UNKNOWN_TASK", status_code=404)
    repo = AIHubRepository(session)
    pref = await repo.upsert_model_preference(
        user_id=user_id,
        scope="task",
        task_id=task_id,
        provider_id=payload.provider_id,
        model_id=payload.model_id,
        selection_mode=payload.selection_mode,
    )
    await repo.record_audit_event(
        user_id=user_id,
        event_type="task_model_changed",
        provider_id=payload.provider_id,
        details={"task_id": task_id, "model_id": payload.model_id, "selection_mode": payload.selection_mode},
    )
    await session.commit()
    return ModelPrefOut(
        scope=pref.scope,
        task_id=pref.task_id,
        provider_id=pref.provider_id,
        model_id=pref.model_id,
        selection_mode=pref.selection_mode,
    )


@router.delete("/preferences/tasks/{task_id}", status_code=204)
async def delete_task_preference(
    task_id: str,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> None:
    repo = AIHubRepository(session)
    await repo.delete_task_preference(user_id, task_id)
    await session.commit()


@router.get("/tasks")
async def list_tasks(_user_id: uuid.UUID = Depends(get_current_user_id)) -> list[dict[str, Any]]:
    return [t.model_dump() for t in DEFAULT_TASK_REGISTRY.list_tasks()]


@router.get("/tasks/{task_id}")
async def get_task(task_id: str, _user_id: uuid.UUID = Depends(get_current_user_id)) -> dict[str, Any]:
    task = DEFAULT_TASK_REGISTRY.get(task_id)
    if task is None:
        raise AppException("Unknown learning task.", error_code="UNKNOWN_TASK", status_code=404)
    return task.model_dump()


@router.post("/compatibility/check", response_model=CompatibilityCheckResponse)
async def check_compatibility(
    payload: CompatibilityCheckRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
    gw: AIGatewayService = Depends(get_ai_gateway),
) -> CompatibilityCheckResponse:
    task = DEFAULT_TASK_REGISTRY.get(payload.task_id)
    if task is None:
        raise AppException("Unknown learning task.", error_code="UNKNOWN_TASK", status_code=404)
    model = gw.catalogue.get_model(payload.provider, payload.model_id)
    if model is None:
        return CompatibilityCheckResponse(
            compatible=False,
            reasons=["Model not found in catalogue cache. Refresh catalogue first."],
            warnings=[],
        )
    repo = AIHubRepository(session)
    conns = await repo.list_connections(user_id)
    connected = {c.provider_id for c in conns if c.status == "connected"}
    res = check_model_compatibility(model, task, connected_providers=connected)
    return CompatibilityCheckResponse(compatible=res.compatible, reasons=res.reasons, warnings=res.warnings)


# --- Routing ---

@router.get("/routing/preferences", response_model=RoutingPrefSchema)
async def get_routing_preferences(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> RoutingPrefSchema:
    repo = AIHubRepository(session)
    rp = await repo.get_or_create_routing_preference(user_id)
    await session.commit()
    return RoutingPrefSchema(
        routing_mode=rp.routing_mode,  # type: ignore[arg-type]
        fallback_policy=rp.fallback_policy,  # type: ignore[arg-type]
        provider_priority=rp.provider_priority or ["gemini", "anthropic", "openrouter"],  # type: ignore[arg-type]
        prefer_free=rp.prefer_free,
        allow_paid=rp.allow_paid,
        unknown_price_policy=rp.unknown_price_policy,  # type: ignore[arg-type]
        max_estimated_cost_usd=rp.max_estimated_cost_usd,
        automatic_selection_enabled=rp.automatic_selection_enabled,
    )


@router.put("/routing/preferences", response_model=RoutingPrefSchema)
async def update_routing_preferences(
    payload: RoutingPrefSchema,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> RoutingPrefSchema:
    repo = AIHubRepository(session)
    rp = await repo.get_or_create_routing_preference(user_id)
    rp.routing_mode = payload.routing_mode
    rp.fallback_policy = payload.fallback_policy
    rp.provider_priority = list(payload.provider_priority)
    rp.prefer_free = payload.prefer_free
    rp.allow_paid = payload.allow_paid
    rp.unknown_price_policy = payload.unknown_price_policy
    rp.max_estimated_cost_usd = payload.max_estimated_cost_usd
    rp.automatic_selection_enabled = payload.automatic_selection_enabled
    await repo.record_audit_event(
        user_id=user_id,
        event_type="routing_preferences_changed",
        details={"fallback_policy": payload.fallback_policy, "routing_mode": payload.routing_mode},
    )
    await session.commit()
    return payload


@router.post("/routing/preview", response_model=RoutingPreviewResponse)
async def preview_routing(
    payload: RoutingPreviewRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
    gw: AIGatewayService = Depends(get_ai_gateway),
) -> RoutingPreviewResponse:
    task = DEFAULT_TASK_REGISTRY.get(payload.task_id)
    if task is None:
        raise AppException("Unknown learning task.", error_code="UNKNOWN_TASK", status_code=404)
    repo = AIHubRepository(session)
    conns = await repo.list_connections(user_id)
    connected = {c.provider_id for c in conns if c.status == "connected"}
    prefs = await repo.list_model_preferences(user_id)
    default_pref = next(
        (
            ModelPreferenceSpec(
                provider_id=p.provider_id,  # type: ignore[arg-type]
                model_id=p.model_id,
                selection_mode=p.selection_mode,
            )
            for p in prefs
            if p.scope == "default"
        ),
        None,
    )
    task_pref = next(
        (
            ModelPreferenceSpec(
                provider_id=p.provider_id,  # type: ignore[arg-type]
                model_id=p.model_id,
                selection_mode=p.selection_mode,
            )
            for p in prefs
            if p.scope == "task" and p.task_id == payload.task_id
        ),
        None,
    )
    rp = await repo.get_or_create_routing_preference(user_id)
    policy = RoutingPolicySpec(
        routing_mode=rp.routing_mode,
        fallback_policy=rp.fallback_policy,
        provider_priority=tuple(rp.provider_priority or ["gemini", "anthropic", "openrouter"]),  # type: ignore[arg-type]
        prefer_free=rp.prefer_free,
        allow_paid=rp.allow_paid,
        unknown_price_policy=rp.unknown_price_policy,
        max_estimated_cost_usd=rp.max_estimated_cost_usd,
        automatic_selection_enabled=rp.automatic_selection_enabled,
    )
    models, _ = gw.catalogue.query_models(page=1, page_size=200)
    decision = gw.router.select_model(
        task=task,
        catalogue_models=models,
        connected_providers=connected,
        policy=policy,
        default_pref=default_pref,
        task_pref=task_pref,
        explicit_provider=payload.explicit_provider,
        explicit_model_id=payload.explicit_model_id,
        unhealthy_providers=gw.health.unhealthy_set(),
    )
    return RoutingPreviewResponse(
        selected_provider=decision.selected_provider,
        selected_model_id=decision.selected_model_id,
        mode_used=decision.mode_used,
        reason=decision.reason,
        requires_bridge_managed=decision.requires_bridge_managed,
        warnings=decision.warnings,
    )


# --- Usage & Cost ---

@router.get("/usage/summary", response_model=UsageSummaryResponse)
async def get_usage_summary(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> UsageSummaryResponse:
    repo = AIHubRepository(session)
    events = await repo.list_usage_events(user_id, limit=500)
    return UsageSummaryResponse(
        total_requests=len(events),
        failed_requests=sum(1 for e in events if e.status != "succeeded"),
        fallback_events=sum(1 for e in events if e.fallback_used),
        total_input_tokens=sum(e.input_tokens or 0 for e in events),
        total_output_tokens=sum(e.output_tokens or 0 for e in events),
        estimated_cost_usd=round(sum(e.estimated_cost_usd or 0.0 for e in events), 6),
        provider_reported_cost_usd=round(sum(e.provider_reported_cost_usd or 0.0 for e in events), 6),
    )


@router.get("/usage/events", response_model=list[UsageEventOut])
async def list_usage_events(
    provider: str | None = None,
    task_id: str | None = None,
    status: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> list[UsageEventOut]:
    repo = AIHubRepository(session)
    events = await repo.list_usage_events(
        user_id, provider_id=provider, task_id=task_id, status=status, limit=limit
    )
    return [
        UsageEventOut(
            id=str(e.id),
            request_id=e.request_id,
            task_id=e.task_id,
            provider_id=e.provider_id,
            model_id=e.model_id,
            input_tokens=e.input_tokens,
            output_tokens=e.output_tokens,
            total_tokens=e.total_tokens,
            estimated_cost_usd=e.estimated_cost_usd,
            provider_reported_cost_usd=e.provider_reported_cost_usd,
            cost_source=e.cost_source,
            duration_ms=e.duration_ms,
            status=e.status,
            fallback_used=e.fallback_used,
            created_at=e.created_at,
        )
        for e in events
    ]


@router.get("/usage/by-provider")
async def get_usage_by_provider(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    repo = AIHubRepository(session)
    events = await repo.list_usage_events(user_id, limit=500)
    agg: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"requests": 0, "input_tokens": 0, "output_tokens": 0, "estimated_cost_usd": 0.0}
    )
    for e in events:
        b = agg[e.provider_id]
        b["requests"] += 1
        b["input_tokens"] += e.input_tokens or 0
        b["output_tokens"] += e.output_tokens or 0
        b["estimated_cost_usd"] = round(b["estimated_cost_usd"] + (e.estimated_cost_usd or 0.0), 6)
    return [{"provider_id": k, **v} for k, v in agg.items()]


@router.get("/usage/by-task")
async def get_usage_by_task(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    repo = AIHubRepository(session)
    events = await repo.list_usage_events(user_id, limit=500)
    agg: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"requests": 0, "input_tokens": 0, "output_tokens": 0, "estimated_cost_usd": 0.0}
    )
    for e in events:
        b = agg[e.task_id]
        b["requests"] += 1
        b["input_tokens"] += e.input_tokens or 0
        b["output_tokens"] += e.output_tokens or 0
        b["estimated_cost_usd"] = round(b["estimated_cost_usd"] + (e.estimated_cost_usd or 0.0), 6)
    return [{"task_id": k, **v} for k, v in agg.items()]
