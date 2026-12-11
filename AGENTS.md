# AGENTS.md — PROJECT BRIDGE Engineering Rules

This repository implements **PROJECT BRIDGE**, an AI-native adaptive educational environment.

## Core Architectural Rules
1. **Three-Layer Architecture:**
   - **Layer 1 (Original Material Layer):** Immutable source documents, metadata, ownership.
   - **Layer 2 (Universal Learning Representation - ULR):** Format-independent structured educational knowledge with provenance.
   - **Layer 3 (Learning Experience Layer):** Explanations, assessments, revision, and personalization powered by ULR and BLOL.
2. **BLOL (BRIDGE Learning Operations Language):**
   - Declarative, statically typed, capability-scoped DSL (`blol "0.1"`).
   - Strict compiler pipeline: Lexer -> Parser -> AST -> Semantic Validator -> Type Resolver -> Typed AST -> Execution Planner -> Immutable Execution Plan -> Permission/Capability Checks -> Execution Engine -> Output Validation -> Storage Interfaces.
   - **Parser Isolation:** The lexer, parser, and validator MUST NEVER call AI models, access the database, read secrets, make network requests, or execute arbitrary code.
   - **No Arbitrary Execution:** Never use `eval`, `exec`, arbitrary SQL, or shell execution from BLOL.
   - **Artifact vs. Handle:** Keep actual artifacts (`ExplanationArtifact`) strictly distinct from references (`ArtifactHandle<ExplanationArtifact>`).
3. **Testing & Verification:**
   - Never claim completion without running actual tests and inspecting outputs.
   - Maintain >=90% statement coverage on the BLOL compiler, validator, registry, and planner core.
   - Use fake/deterministic providers for Stage 2 BLOL tests; never fabricate live Gemini results.
4. **Documentation & Status:**
   - Keep `CURRENT_STAGE.md`, `FEATURE_STATUS.md`, `BUGS.md`, `CHANGELOG.md`, and `docs/` synchronized with actual implementation state.
