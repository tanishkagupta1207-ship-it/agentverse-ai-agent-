# Oracle Onboard

**The Codebase Whisperer** for HackIndia AgentVerse '26 (PS-04). Oracle Onboard answers questions about an unfamiliar Python repository, and every claim comes with a label showing how well the evidence supports it.

## What it does

- **Evidence-labelled answers.** Each claim is tagged `verified` (backed by code at a file:line), `history_backed` (backed by commit/PR/issue history) or `assumption`. A verifier downgrades claims the evidence doesn't support.
- **Why-trace.** Explains why code is the way it is, using commits, PRs and issues linked to it.
- **Onboarding brief.** A short brief for a new contributor, with ranked open issues to start on.
- **Approval-gated issue creation.** The agent can draft a GitHub issue through MCP, but nothing is created until a human approves it.
- **Repo sync.** Re-indexes only added, modified, deleted or renamed files.
- **Abstention.** When the repo has no evidence, the agent says `NOT_FOUND` instead of guessing.

**Stack:** Python, Streamlit, ChromaDB (hybrid search), SQLite, OpenAI function calling, MCP.

## Evaluation

We evaluated on `psf/requests` with 30 questions: 17 architecture, 5 why, and 8 unanswerable.

| Metric | Result |
|---|---|
| Abstention accuracy (unanswerable questions) | 8/8 (100%) |
| False-abstention rate (answerable questions) | 3/22 (14%) |
| Claim labels | 43 verified, 33 assumption, 2 history_backed |
| Verifier downgrades logged | 60 |
| Non-assumption claims with no evidence | 0 |

Raw results are in `evaluation/oracle_results_final.json`. The 40-claim hand-labelled verifier sheet is `evaluation/verifier_sheet.csv`.

## Setup

1. Clone and install:
   ```powershell
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```
2. Create `.env` in the repo root (not in a subfolder). Copy `.env.example` and fill it in:
   - `LLM_API_KEY`: the model API key (never commit it)
   - `GITHUB_TOKEN`: fine-grained token limited to the test repo, with Issues read/write only
   - `TARGET_REPO`: our test repo as `owner/name`. It must never be `psf/requests`; `create_issue` refuses that.
3. Get the repo and pin the evaluation commit:
   ```powershell
   git clone https://github.com/psf/requests repos/requests
   git -C repos/requests checkout <<EVALUATION_COMMIT_HASH>>
   ```
4. Build the index (commits first, because issues are fetched from commit references):
   ```powershell
   python data_layer/ingest_commits.py
   python data_layer/fetch_issues.py
   python data_layer/sync.py run
   ```
   Four why-question issues are fetched explicitly, because their commits fall outside the 500-commit ingestion window.
5. Check it worked:
   ```powershell
   python data_layer/sync.py        # added/modified/deleted/renamed should all be 0
   python data_layer/test_approval.py
   python data_layer/test_sync.py
   ```
6. Run the app:
   ```powershell
   <<RUN_COMMAND, e.g. streamlit run app.py>>
   ```

## Known limitations

- Python repositories only.
- Large repositories index slowly.
- Issue-score weights are heuristics and need tuning.
- The why-trace rule can miss explaining commits whose messages lack our reason words.
- 3 of 22 answerable questions were wrongly abstained on (14%). Two of them were why-questions, where the explaining commit wasn't linked to the code.
- Only 2 claims in the final run were `history_backed`, so history evidence is used far less than code evidence.
- Our unanswerable test questions are all missing-feature cases. We found no function whose history provably explains nothing.

## Team

<<Member A (agent and verification), Member B (data layer), Member C (evaluation) - add names>>
