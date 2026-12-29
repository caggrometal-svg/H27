# Contributing to H27

## Development principles

- Keep the engine deterministic, auditable, and explicit about uncertainty.
- Do not present an extracted claim as verified solely because a search result contains it.
- Do not add external model providers or secrets without an approved design decision.
- Keep changes scoped; do not combine unrelated refactors with a bug fix.

## Pull request process

1. Create a branch from the current `main`.
2. Describe the problem, expected behavior, and any design or trust-policy decision.
3. Add or update tests for every behavior change.
4. Run `python -m compileall -q .` and `PYTHONPATH=. pytest -q`.
5. For dependency changes, regenerate the npm lockfile where applicable and run dependency audits.
6. Open a pull request against `main`; do not merge without maintainer approval.
7. Include test evidence, known limitations, and any production configuration steps.

## Review checklist

- [ ] Tests cover the changed behavior and relevant edge cases.
- [ ] No credentials, tokens, or personal data are committed.
- [ ] Documentation reflects the actual behavior.
- [ ] Confidence and source classifications are described as heuristics, not proof.
- [ ] Production changes are not claimed as verified unless checked against production.
