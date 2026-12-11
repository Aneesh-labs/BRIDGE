# BRIDGE Architecture Overview (Stage 2)

BRIDGE is an AI-native adaptive educational environment structured around three conceptual layers:

1. **Layer 1 — Original Material Layer:** Stores immutable user-uploaded documents, images, audio, metadata, and ownership.
2. **Layer 2 — Universal Learning Representation (ULR):** Stores format-independent structured concepts, definitions, equations, relationships, prerequisites, and source provenance.
3. **Layer 3 — Learning Experience Layer:** Delivers grounded explanations, derivations, assessments, revision plans, and personalized learning.

## BLOL Role in BRIDGE
**BLOL (BRIDGE Learning Operations Language)** is the declarative, statically typed, capability-scoped DSL that orchestrates operations across these three layers without exposing arbitrary code execution or provider-specific details.

```text
BLOL Source -> Lexer -> Parser -> AST -> Semantic Validator -> Type Resolver -> Typed AST
  -> Execution Planner -> Immutable Execution Plan -> Permission & Capability Checks
  -> Execution Engine -> Registered Handlers -> Provider / Deterministic Tool Adapters
  -> Output Validation -> Artifact & Event Storage Interfaces
```
