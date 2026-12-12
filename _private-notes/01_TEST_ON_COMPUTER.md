# Test on a computer (run in this order)

## Option B: no computer yet? Let GitHub run the tests for you

1. Create a public GitHub repo named `agent-launch-starter-kit`.
2. Unzip the package on your phone with a file manager. Upload the files folder by folder:
   repo page -> Add file -> Upload files. To create a folder first, use Add file -> Create new file,
   type `src/placeholder.txt` as the name, commit, then upload into that folder (repeat for
   `agents`, `agents/readmes`, `scripts`, `tests`, `docs`; delete the placeholders afterwards).
3. Create the CI file by hand (hidden folders are hard to pick on Android): Add file -> Create new file,
   name it `.github/workflows/tests.yml`, and paste the contents of that file from the zip.
4. Open the repo's Actions tab. You should see "tests" running for Python 3.10, 3.11, 3.12, 3.13.
   Green = the tests pass with the real libraries. Red = open the failed job, copy the error to me.
5. Real agents still need a computer (they run continuously and need the Inspector link).


Needs Python 3.10-3.13, git, and a browser. Docker is optional.

## 0. Unzip and enter the repo

```bash
unzip agent-launch-starter-kit.zip -d agent-launch-package
cd agent-launch-package/agent-launch-starter-kit
```

## 1. Python version

```bash
python3 --version        # must be 3.10, 3.11, 3.12 or 3.13 (NOT 3.14)
```

## 2. Install and run the unit tests (no network, no account needed)

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pytest -q
```

Expected: every test passes. If something fails, copy the full output and send it to me.
Note: `test_chat_helpers.py` and `test_base_agent.py` need the real `uagents` package. They are
the first place a wrong uagents API assumption would show up.

## 3. Configure

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Edit `.env`: set `AGENT_SEED` to the printed value. Optionally set `AGENTVERSE_API_KEY`.

## 4. Check the addresses

```bash
python scripts/print_address.py
```

## 5. Run the echo agent and connect the mailbox

```bash
python scripts/run_agent.py echo
```

- Compare the "Address:" line in the log with the `print_address.py` output (they should match).
- Open the Inspector link from the log, log in to Agentverse, click Connect -> Mailbox -> Finish.
- In Agentverse, open the agent and use Chat. Send: `hello`, `hello again`, `history`, `forget`.
- Stop with Ctrl+C, run again, send `history`: it should still remember (SQLite in `data/agents.db`).

## 6. Run the other two agents (one terminal each; connect each mailbox the same way)

```bash
python scripts/run_agent.py bounty    # send: python react
python scripts/run_agent.py price     # send: price bnb  /  alert bnb above 1  /  alerts  /  remove 1
```

For the price alert, set a threshold that is already crossed (for example `alert bnb above 1`),
wait up to `PRICE_POLL_SECONDS`, and see whether the notification arrives in the chat.

## 7. Docker (optional)

```bash
docker compose build
docker compose up echo
```

## 8. Publish the repo

```bash
git init
git add .
git status          # make sure .env and data/ are NOT listed
git commit -m "Initial release: Agent Launch Starter Kit v0.1.0"
git branch -M main
git remote add origin https://github.com/<your-username>/agent-launch-starter-kit.git
git push -u origin main
```

## 9. Before you apply

- [ ] `pytest -q` passes
- [ ] All three agents answered in Agentverse chat
- [ ] README placeholders `<your-username>` replaced
- [ ] README "Status" line reflects what you really tested
- [ ] Demo video recorded (only mention it in the application if it exists)
