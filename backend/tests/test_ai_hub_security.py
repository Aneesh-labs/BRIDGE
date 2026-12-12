"""Security tests for AES-256-GCM envelope encryption, AAD binding, rotation, and missing config."""

from __future__ import annotations

import pytest

from app.ai.credentials import EncryptedCredentialBlob, EnvelopeEncryptionService
from app.ai.domain.errors import AIHubError


def test_envelope_encryption_roundtrip_and_aad_isolation() -> None:
    svc = EnvelopeEncryptionService(master_key="test-master-secret-32-bytes-long!!", key_version=1)
    assert svc.is_configured is True

    blob = svc.encrypt(
        "sk-ant-api03-super-secret",
        user_id="user-1",
        connection_id="conn-1",
        provider="anthropic",
    )
    assert "sk-ant-api03-super-secret" not in blob.ciphertext_b64
    assert "sk-ant-api03-super-secret" not in blob.wrapped_dek_b64

    decrypted = svc.decrypt(
        blob,
        user_id="user-1",
        connection_id="conn-1",
        provider="anthropic",
    )
    assert decrypted == "sk-ant-api03-super-secret"

    # Cross-user AAD tampering must fail
    with pytest.raises(AIHubError):
        svc.decrypt(blob, user_id="user-2", connection_id="conn-1", provider="anthropic")

    # Cross-provider AAD tampering must fail
    with pytest.raises(AIHubError):
        svc.decrypt(blob, user_id="user-1", connection_id="conn-1", provider="openrouter")

    # Ciphertext tampering must fail authentication tag
    tampered = EncryptedCredentialBlob(
        ciphertext_b64="AAAA" + blob.ciphertext_b64[4:],
        nonce_b64=blob.nonce_b64,
        wrapped_dek_b64=blob.wrapped_dek_b64,
        algorithm=blob.algorithm,
        key_version=blob.key_version,
        key_id=blob.key_id,
    )
    with pytest.raises(AIHubError):
        svc.decrypt(tampered, user_id="user-1", connection_id="conn-1", provider="anthropic")


def test_wrong_master_key_and_key_rotation() -> None:
    v1 = EnvelopeEncryptionService(master_key="old-master-key-v1", key_version=1)
    blob_v1 = v1.encrypt(
        "sk-or-v1-secret",
        user_id="user-1",
        connection_id="conn-1",
        provider="openrouter",
    )

    wrong = EnvelopeEncryptionService(master_key="completely-wrong-key", key_version=1)
    with pytest.raises(AIHubError):
        wrong.decrypt(blob_v1, user_id="user-1", connection_id="conn-1", provider="openrouter")

    v2 = EnvelopeEncryptionService(
        master_key="new-master-key-v2",
        key_version=2,
        previous_keys={1: "old-master-key-v1"},
    )
    # Can still decrypt v1
    assert v2.decrypt(blob_v1, user_id="user-1", connection_id="conn-1", provider="openrouter") == "sk-or-v1-secret"
    # Can rotate to v2
    blob_v2 = v2.rewrap(blob_v1, user_id="user-1", connection_id="conn-1", provider="openrouter")
    assert blob_v2.key_version == 2
    assert v2.decrypt(blob_v2, user_id="user-1", connection_id="conn-1", provider="openrouter") == "sk-or-v1-secret"


def test_missing_master_key_fails_safely_without_plaintext_fallback() -> None:
    svc = EnvelopeEncryptionService(master_key=None, key_version=1)
    assert svc.is_configured is False
    with pytest.raises(AIHubError) as exc_info:
        svc.encrypt("sk-secret", user_id="u1", connection_id="c1", provider="gemini")
    assert exc_info.value.status_code == 503
    assert "sk-secret" not in exc_info.value.message
