# BLOL Error Model

Structured error hierarchy (`BLOLError` base class) with `code`, `category`, `message`, `span`, `operation`, `field`, `hint`, and `safe_details`:
- `LexicalError` (`BLOL-L001..`)
- `SyntaxError` (`BLOL-S001..`)
- `VersionCompatibilityError` (`BLOL-V001..`)
- `SemanticError`, `UnknownIdentifierError`, `UnknownOperationError`, `MissingArgumentError`, `InvalidPropertyError` (`BLOL-M001..`)
- `TypeMismatchError` (`BLOL-T001..`)
- `PermissionDeniedError` (`BLOL-P001..`)
- `CapabilityUnavailableError` (`BLOL-C001..`)
- `UnsupportedOperationError` (`BLOL-O001..`)
- `ExecutionError`, `ProviderError`, `OutputValidationError`, `StorageError` (`BLOL-X001..`)

User-facing error payloads never include API keys, tokens, DB credentials, or internal stack traces.
