# agentverse-ai-agent-
AI-powered agent project developed for HackIndia AgentVerse 2026.


## Setup

1. **Clone and install**
python -m venv venv
venv\Scripts ctivate
pip install -r requirements.txt
2. **Create `.env` in the repo root** (not in a subfolder). Copy `.env.example` and fill it in:
   - `LLM_API_KEY`: the model API key (ask the team; never commit it)
   - `GITHUB_TOKEN`: fine-grained token limited to the test repo, with Issues read/write only
   - `TARGET_REPO`: our test repo as `owner/name`. It must never be `psf/requests`; `create_issue` refuses that.
3. **Get the repo and pin the evaluation commit**
git clone https://github.com/psf/requests repos/requests
git -C repos/requests checkout <SHA from EVAL_COMMIT.txt>
4. **Build the index** (commits first, because issues are fetched from commit references)
python data_layer/ingest_commits.py
python data_layer/fetch_issues.py
python data_layer/sync.py run
Four why-question issues are fetched explicitly, because their commits fall outside the 500-commit ingestion window.
5. **Check it worked**

python data_layer/sync.py # added/modified/deleted/renamed should all be 0
python data_layer/test_approval.py
python data_layer/test_sync.py


### Known limitations
- Python repositories only.
- Large repositories index slowly.
- Issue-score weights are heuristics and need tuning.
- The why-trace rule can miss explaining commits whose messages lack our reason words.
- Our unanswerable test questions are all missing-feature cases. We found no function whose history provably explains nothing.
