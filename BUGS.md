# BUGS.md

## Resolved Defects (Stage 2)

### BUG-001: `PermissionChecker.check()` checked permissions before handler implementation status
- **Component:** `backend/app/bridge_language/planner.py`
- **Severity:** Medium
- **Reproduction:** Execute `DERIVE "Euler-Lagrange"` with standard `ai:generate` permissions (missing `math:compute`).
- **Expected:** `UnsupportedOperationError` (`DERIVE` is not implemented).
- **Actual:** `PermissionDeniedError` (`Missing required permission(s): math:compute`).
- **Root Cause:** `PermissionChecker.check()` validated `plan.required_permissions` before calling `registry.get_handler()`.
- **Correction:** Reordered `PermissionChecker.check()` to verify `registry.get_handler()` for every step first.
- **Regression Test:** `scripts/blol_health_check.py` + `test_permission_checker_enforces_implemented_perms_and_caps`
- **Status:** RESOLVED & VERIFIED

### BUG-002: `DOTDOT` terminal ordering in `range_lit` AST transformer
- **Component:** `backend/app/bridge_language/parser.py`
- **Severity:** Medium
- **Reproduction:** Parse `pages: 12..15` after naming `DOTDOT: ".."` in `lexer.py`.
- **Expected:** `RangeNode(start=12, end=15)`.
- **Actual:** `ValueError: invalid literal for int() with base 10: '..'`.
- **Root Cause:** Named terminal `DOTDOT` was included as `items[1]` in `range_lit`.
- **Correction:** Updated `range_lit` to read `items[0]` and `items[-1]`.
- **Regression Test:** `test_parser_canonical_twelve_examples_parse_cleanly`
- **Status:** RESOLVED & VERIFIED

### BUG-003: `update_task_status` did not enforce task lifecycle state transitions
- **Component:** `backend/app/bridge_language/models.py`, `storage.py`
- **Severity:** Medium
- **Reproduction:** Transition a `completed` task back to `running` or an invalid status string.
- **Expected:** `StorageError` (`BLOL-X007`) rejecting invalid state transitions.
- **Actual:** Status was overwritten unconditionally.
- **Root Cause:** No `VALID_TASK_TRANSITIONS` state machine existed.
- **Correction:** Added `VALID_TASK_TRANSITIONS` (`pending -> running/failed/cancelled`, `running -> completed/failed/cancelled`, terminal states immutable) and enforced it in `update_task_status`.
- **Regression Test:** `test_phase_f_bug_003_task_lifecycle_transitions`
- **Status:** RESOLVED & VERIFIED

### BUG-004: Unknown options and symbolic targets in `RefExpr` were silently accepted
- **Component:** `backend/app/bridge_language/validator.py`
- **Severity:** Medium
- **Reproduction:** Validate `material("m1", secret_flag: true)` or `material(current)`.
- **Expected:** `InvalidPropertyError` for unknown options and `SemanticError` for non-string IDs on `material`/`concept`/`assessment`/`artifact`.
- **Actual:** Unknown options were silently resolved without schema checking.
- **Root Cause:** `RefNode` validation only special-cased `pages` on `material`.
- **Correction:** Added `VALID_REF_OPTIONS` schema map and enforced symbolic-target rules per reference kind.
- **Regression Test:** `test_phase_c_bug_004_ref_options_and_symbolic_targets_rejected`
- **Status:** RESOLVED & VERIFIED

### BUG-005: Runtime `ArtifactHandle` resolution did not verify stored artifact type compatibility
- **Component:** `backend/app/bridge_language/handlers.py`
- **Severity:** High
- **Reproduction:** Pass `artifact("<definition_id>")` to `QUIZ` (which only accepts `ExplanationArtifact` or `SummaryArtifact`).
- **Expected:** `TypeMismatchError` (`BLOL-T004`).
- **Actual:** `_resolve_target_label` loaded the `DefinitionArtifact` without checking `allowed_artifact_types`.
- **Root Cause:** `artifact("id")` statically types as `ArtifactHandle<AnyArtifact>`, requiring a runtime type check on load.
- **Correction:** Added `allowed_artifact_types` enforcement in `_resolve_target_label` for `EXPLAIN` and `QUIZ`.
- **Regression Test:** `test_phase_c_bug_005_runtime_artifact_handle_type_mismatch`
- **Status:** RESOLVED & VERIFIED

## Open Defects
None (0 Critical, 0 High, 0 Medium).
