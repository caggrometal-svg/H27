# Changelog

Notable changes are recorded here. Version 2.1.1 is a proposed release represented by this audit-fix branch; it is not released until approved and merged.

## [2.1.1] — Proposed, not released

- Require evidence backing before presenting extracted claims.
- Exclude suspicious domains from claim backing.
- Require successful main-branch CI before automatic APK builds; retain manual dispatch as an emergency override.
- Document Render HTTP health-check configuration and verify production `/health`.
- Correct whitespace normalization.
- Generate a unique WebView cache key per APK build.
- Separate timestamp variations from factual contradictions.
- Preserve short exchange ticker tokens in search queries.
- Add contribution guidance, license, and dependency-audit workflow.

## [2.1.0]

- Added the dialogue-first H27 interface and on-demand source disclosure.
- Added the Capacitor Android wrapper and APK build workflow.
- Added production verification for health, CORS, rate limiting, and chat smoke tests.

## [2.0.0]

- Established the Python heuristic analysis pipeline for intent classification, search, source classification, claim extraction, contradiction detection, and confidence scoring.
- Added the FastAPI service and initial automated test suite.
