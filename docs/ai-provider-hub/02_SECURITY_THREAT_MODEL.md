# 02 — Security Threat Model: BRIDGE AI Provider & Model Hub

| Risk | Mitigation |
|---|---|
| **API key leakage in DB** | Envelope encryption: unique 256-bit random DEK per credential, AES-256-GCM encryption, DEK wrapped with `BRIDGE_AI_ENCRYPTION_MASTER_KEY` (stored outside PostgreSQL in runtime env). |
| **Ciphertext substitution / tampering** | AES-256-GCM authenticated tag + Associated Authenticated Data (AAD) binding `user_id`, `connection_id`, and `provider_id`. |
| **Cross-user credential access** | All `/api/v1/ai/*` routes enforce `get_current_user_id` and filter queries by `user_id`. |
| **Plaintext leakage in API / logs / browser** | No endpoint returns plaintext keys; exception handlers and loggers never log `Authorization` headers or key strings; Pinia/localStorage never persist keys. |
| **Missing encryption master key** | `BRIDGE_BYOK_ENABLED` defaults to `false`; missing `BRIDGE_AI_ENCRYPTION_MASTER_KEY` refuses credential storage cleanly without plaintext fallback and without crashing BRIDGE-managed AI. |
| **Key compromise / rotation** | Versioned `key_version` + `key_id` metadata supports decrypting older versions and re-wrapping/rotating DEKs; disconnect removes/invalidates credential immediately. |
| **Silent paid fallback / unexpected billing** | Fallback across BYOK providers is disabled by default and never silently switches to BRIDGE-managed paid credits. |
| **Prompt injection in uploaded materials** | Preserve existing untrusted-content boundaries in prompt templates and `OutputValidator` checks. |
| **Runtime-secret limitation** | `BRIDGE_AI_ENCRYPTION_MASTER_KEY` on Render/env is a runtime secret, not a hardware-backed KMS/HSM; documented honestly in `15_KNOWN_LIMITATIONS.md`. |
