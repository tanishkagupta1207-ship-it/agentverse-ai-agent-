# agentverse-ai-agent-
AI-powered agent project developed for HackIndia AgentVerse 2026.


## Setup

1. **Clone and install**
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
2. **Create `.env` in the repo root** (not in a subfolder). Copy `.env.example` and fill it in:
   - `LLM_API_KEY` (or `OPENAI_API_KEY`): the model API key (never commit it)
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
- For why questions, the agent may sometimes select the wrong function even when relevant history is available.
- Our unanswerable test questions are all missing-feature cases. We found no function whose history provably explains nothing.

## Architecture

```text
User
 |
 v
Streamlit UI
 |
 v
Agent / Question Handler
 |
 +----> Code Retrieval (ChromaDB)
 |
 +----> Evidence and Claim Verification
 |
 +----> Why-Trace / Git History
 |
 v
Answer with citations or abstention
```

3. Immediately after the closing triple backticks, add:

```markdown
![AgentVerse Architecture](docs/architecture.png)

## Baseline Evaluation

Evaluation repository: psf/requests
Evaluation commit: See `EVAL_COMMIT.txt`
Test set: 30 questions (17 architecture, 5 why, 8 unanswerable)

| Metric | Baseline |
|---|---:|
| Correct abstentions | 8/8 (100%) |
| False abstentions | 3/22 (13.6%) |
| Total questions | 30 |

Note: Baseline metrics cover abstention only. The final oracle run produced 78 claims across 30 questions. The human verifier sheet contains 40 labelled claims (32 Y, 7 P, 1 N), but only 2 claims match the oracle output exactly. Verifier claim IDs are also inconsistent with the saved claim lists. Therefore, a reliable claim-level human–verifier agreement score could not be calculated and is not reported.

## Competitor Comparison

We have not yet completed a source-verified competitor comparison. We therefore make no claims that competing tools lack these capabilities.

## Your Idea

AgentVerse helps developers understand not only what a codebase does, but why important implementation decisions were made. It connects code evidence with Git history and issue discussions, presents traceable explanations, and abstains when evidence is insufficient.
