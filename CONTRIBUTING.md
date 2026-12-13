# Contributing

Thanks for helping! This kit is small on purpose, so contributions that keep it simple are the best ones.

## Set up

```bash
git clone https://github.com/mdemranhossain3515-create/agent-launch-starter-kit.git
cd agent-launch-starter-kit
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q
```

Use Python 3.10 to 3.13 (not 3.14).

## Where things live

- Agent logic that understands messages and writes replies: `src/*_core.py` (pure Python, no network).
- HTTP clients and storage: `src/github_issues.py`, `src/prices.py`, `src/kvstore.py`, `src/memory.py`.
- The reusable agent base class: `src/base_agent.py`.
- Hosted (single-file) agents: generated into `hosted/` by `python scripts/build_hosted.py`. Never edit them
  by hand; the tests fail if they are stale.

## Pull requests

1. Add or update tests for what you change (`tests/`). Network calls must be mocked.
2. Run `pytest -q` and `python scripts/build_hosted.py --check`.
3. Keep functions small, typed and documented. Never log secrets and never require a wallet private key.
4. Describe what changed and why in the pull request.

## Reporting problems

Open an issue with what you did, what you expected, and what happened. Do not paste API keys or seed phrases.
