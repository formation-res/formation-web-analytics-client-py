# Contributing

## Goals

- Keep the event wire format compatible with the JavaScript reference client.
- Prefer small, obvious APIs over feature growth.
- Document Python-specific behavior whenever exact browser parity is not possible.

## Local Setup

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

## Contribution Rules

1. Add or update tests with every behavior change.
2. Keep the public API aligned with the JavaScript reference client unless we explicitly document a Python adaptation.
3. Avoid adding runtime dependencies unless they remove real complexity or unlock required functionality.
4. Keep delivery best-effort: invalid config should fail fast, but tracking calls should report transport problems through `on_error` instead of raising.
