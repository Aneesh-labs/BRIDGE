# BLOL Language Specification v0.1

## 1. Purpose & Non-Goals
BLOL (BRIDGE Learning Operations Language) is a declarative, statically validated, typed, capability-scoped dataflow DSL for educational operations.
**Non-goals:** BLOL is not a general-purpose language (no loops, conditionals, user-defined functions, arithmetic expressions, mutable variables, or arbitrary code execution).

## 2. Syntax & Grammar Consistency Rules (Audit Resolution)
1. **Version Declaration:** Mandatory at top of every BLOL unit: `blol "0.1"` (optional `;`). Unsupported versions raise `VersionCompatibilityError`.
2. **Positional vs. Named Arguments:** An operation takes zero or more positional primary arguments (`ArgList`), followed by an optional property block (`{ key: value }`). Named properties cannot duplicate positional argument slots; unknown properties raise `InvalidPropertyError`.
3. **Supported Primary Arguments:** `String`, `ConceptRef`, `MaterialRef`, `ArtifactHandle`, `List`, or a local `let` binding identifier (`LOWER_IDENT`).
4. **Local `let` Bindings:** `let name = OP ...` creates an immutable binding. Only backward references to previously declared `let` names are allowed. Forward references, undefined names, and duplicate `let` names are rejected statically.
5. **Property Values:** May reference earlier `let` bindings, literals, typed references, lists, ranges, enum identifiers, or nested property blocks.
6. **Enums vs. Strings vs. Identifiers:** Bare `LOWER_IDENT` inside `ArgList` or `Value` is a `let` binding reference if declared in scope; otherwise in property `Value` position it is an `Enum` symbol literal (validated against the property's enum schema). Strings use double quotes `"..."`.
7. **Ranges:** `Int..Int` (e.g., `12..15`, `-10..10`), validated statically that `start <= end`.
8. **Typed Reference Constructors:** `material("id", pages: 1..5)`, `concept("ulr:id")`, `learner(current)`, `session(current)`, `assessment("id")`, `artifact("id")`. Nesting constructors inside constructors is disallowed in v0.1 unless inside an option property.
9. **Lists:** `[a, b, c]`. Empty lists `[]` are syntactically valid (semantic rules may require non-empty lists, e.g., `COMPARE`). Trailing commas are allowed.
10. **Empty Blocks:** `{}` is syntactically valid; semantic validation checks required properties.
11. **Case Sensitivity:** Operation names are `UPPER_IDENT` (`EXPLAIN`, `QUIZ`); keys, enum values, `let` names, and reference kinds are `LOWER_IDENT`. Case-sensitive.
12. **Comments & Whitespace:** `//` line comments and `/* ... */` block comments. Newlines are whitespace; `;` is optional.
13. **Source Spans:** Every token and AST node retains `(line, column, end_line, end_col)` for deterministic error reporting.
