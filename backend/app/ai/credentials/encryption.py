"""Envelope encryption service (AES-256-GCM) for BYOK provider credentials."""

from __future__ import annotations

import base64
import hashlib
import os
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from ..domain.errors import AIErrorCategory, AIHubError


@dataclass(frozen=True)
class EncryptedCredentialBlob:
    ciphertext_b64: str
    nonce_b64: str
    wrapped_dek_b64: str
    algorithm: str
    key_version: int
    key_id: str


def _derive_256bit_key(master_secret: str) -> bytes:
    """Derive a 32-byte AES-256 key-encryption key from the configured runtime secret."""
    raw = master_secret.strip()
    try:
        decoded = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
        if len(decoded) == 32:
            return decoded
    except Exception:
        pass
    return hashlib.sha256(raw.encode("utf-8")).digest()


def _build_aad(*, user_id: str, connection_id: str, provider: str, key_version: int) -> bytes:
    return f"{user_id}|{connection_id}|{provider}|v{key_version}".encode("utf-8")


class EnvelopeEncryptionService:
    """AES-256-GCM envelope encryption with per-credential random DEK and AAD binding."""

    ALGORITHM = "AES-256-GCM-DEK-WRAP-V1"

    def __init__(
        self,
        *,
        master_key: str | None,
        key_version: int = 1,
        previous_keys: dict[int, str] | None = None,
    ) -> None:
        self._key_version = key_version
        self._keys: dict[int, bytes] = {}
        if master_key and master_key.strip():
            self._keys[key_version] = _derive_256bit_key(master_key)
        for ver, sec in (previous_keys or {}).items():
            if sec and sec.strip():
                self._keys[ver] = _derive_256bit_key(sec)

    @property
    def is_configured(self) -> bool:
        return self._key_version in self._keys

    @property
    def current_key_version(self) -> int:
        return self._key_version

    def _get_kek(self, version: int) -> bytes:
        kek = self._keys.get(version)
        if kek is None:
            raise AIHubError(
                "BYOK credential encryption key is not configured for this key version.",
                category=AIErrorCategory.INVALID_REQUEST,
                status_code=503,
                retryable=False,
            )
        return kek

    def encrypt(
        self,
        plaintext_api_key: str,
        *,
        user_id: str,
        connection_id: str,
        provider: str,
    ) -> EncryptedCredentialBlob:
        if not self.is_configured:
            raise AIHubError(
                "BYOK credential storage is unavailable: encryption master key is not configured.",
                category=AIErrorCategory.INVALID_REQUEST,
                status_code=503,
                retryable=False,
            )
        secret_bytes = bytearray(plaintext_api_key.encode("utf-8"))
        dek = bytearray(os.urandom(32))
        try:
            data_nonce = os.urandom(12)
            wrap_nonce = os.urandom(12)
            aad = _build_aad(
                user_id=user_id,
                connection_id=connection_id,
                provider=provider,
                key_version=self._key_version,
            )
            ciphertext = AESGCM(bytes(dek)).encrypt(data_nonce, bytes(secret_bytes), aad)
            kek = self._get_kek(self._key_version)
            wrapped_dek = AESGCM(kek).encrypt(wrap_nonce, bytes(dek), aad)
            packed_wrapped = wrap_nonce + wrapped_dek
            return EncryptedCredentialBlob(
                ciphertext_b64=base64.b64encode(ciphertext).decode("ascii"),
                nonce_b64=base64.b64encode(data_nonce).decode("ascii"),
                wrapped_dek_b64=base64.b64encode(packed_wrapped).decode("ascii"),
                algorithm=self.ALGORITHM,
                key_version=self._key_version,
                key_id=f"bridge-master-v{self._key_version}",
            )
        finally:
            for i in range(len(secret_bytes)):
                secret_bytes[i] = 0
            for i in range(len(dek)):
                dek[i] = 0

    def decrypt(
        self,
        blob: EncryptedCredentialBlob,
        *,
        user_id: str,
        connection_id: str,
        provider: str,
    ) -> str:
        kek = self._get_kek(blob.key_version)
        aad = _build_aad(
            user_id=user_id,
            connection_id=connection_id,
            provider=provider,
            key_version=blob.key_version,
        )
        try:
            packed_wrapped = base64.b64decode(blob.wrapped_dek_b64)
            wrap_nonce, wrapped_dek = packed_wrapped[:12], packed_wrapped[12:]
            dek = AESGCM(kek).decrypt(wrap_nonce, wrapped_dek, aad)
            data_nonce = base64.b64decode(blob.nonce_b64)
            ciphertext = base64.b64decode(blob.ciphertext_b64)
            plaintext_bytes = AESGCM(dek).decrypt(data_nonce, ciphertext, aad)
            return plaintext_bytes.decode("utf-8")
        except (InvalidTag, ValueError, KeyError) as exc:
            raise AIHubError(
                "Credential decryption failed authentication check.",
                category=AIErrorCategory.INVALID_API_KEY,
                provider=provider,
                status_code=500,
                retryable=False,
            ) from exc

    def rewrap(
        self,
        blob: EncryptedCredentialBlob,
        *,
        user_id: str,
        connection_id: str,
        provider: str,
    ) -> EncryptedCredentialBlob:
        """Rotate an existing credential blob to the current key_version."""
        plaintext = self.decrypt(
            blob,
            user_id=user_id,
            connection_id=connection_id,
            provider=provider,
        )
        return self.encrypt(
            plaintext,
            user_id=user_id,
            connection_id=connection_id,
            provider=provider,
        )
