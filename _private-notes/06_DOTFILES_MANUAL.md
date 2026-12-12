# ডটফাইল: এগুলো GitHub-এ হাতে বানাতে হবে

ফোনের আপলোডে `.` দিয়ে শুরু হওয়া ফাইল (`.gitignore`, `.env.example`, `.dockerignore`) অনেক সময় বাদ পড়ে যায়।
আপনার রেপোতে এখন `.gitignore` আর `.env.example` নেই। এগুলো বানান:

1. রেপো খুলুন → **Add file** → **Create new file**।
2. নামের ঘরে ফাইলের নাম লিখুন (যেমন `.gitignore`)।
3. নিচের লেখা পুরো কপি করে বড় ঘরে পেস্ট করুন।
4. **Commit changes** চাপুন।

`.gitignore` সবচেয়ে জরুরি: এটা `.env` (আপনার গোপন key) আর ডাটাবেস ফাইল GitHub-এ যেতে দেয় না।
রেপোর রুটে থাকা `.gitkeep` ফাইলটা মুছে দিতে পারেন (Delete file)।

### `.gitignore`

```text
# Secrets - never commit these
.env
.env.*
!.env.example

# Python
__pycache__/
*.py[cod]
venv/
.venv/
env/
*.egg-info/
build/
dist/

# Tooling caches
.pytest_cache/
.mypy_cache/
.ruff_cache/

# Local data and agent state
*.db
*.db-wal
*.db-shm
data/
*_data.json
logs/

# Editors / OS
.vscode/
.idea/
.DS_Store
```

### `.env.example`

```text
# Copy this file to .env and fill it in. NEVER commit .env.

# REQUIRED. A long random phrase (12+ characters). It deterministically derives
# your agent identities, so treat it like a password. Do NOT reuse a wallet seed.
# Generate one with:  python -c "import secrets; print(secrets.token_urlsafe(32))"
AGENT_SEED=change-me-to-a-long-random-phrase

# Your Agentverse API key (agentverse.ai/profile/api-keys).
# Not needed for the basic mailbox flow in this kit. It is loaded (and kept out
# of logs) so Agentverse / Agent Launch API features can use it later.
AGENTVERSE_API_KEY=

# Optional settings (defaults shown)
BASE_PORT=8000
LOG_LEVEL=INFO
DB_PATH=data/agents.db
MEMORY_WINDOW=10
HTTP_TIMEOUT_SECONDS=10

# Price alert agent: Binance public market-data endpoint (no key needed)
PRICE_API_BASE_URL=https://data-api.binance.vision
PRICE_POLL_SECONDS=60
```

### `.dockerignore`

```text
.git
.env
.env.*
!.env.example
venv
.venv
__pycache__
*.pyc
data
*.db
*.db-wal
*.db-shm
.pytest_cache
tests
docs
```

