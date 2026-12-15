# Supplier Risk Dashboard

**Newton School · Agentic AI Phase 2 · Option 7**
A purchasing analyst reviews a supplier’s delivery record, batch inspections and backup manufacturer before deciding whether to release an order. All data is synthetic. Run locally with Docker Desktop, Ollama and Python 3.13. The included compiled DSPy program lets reviewers skip training.

![Cedar supplier review](docs/review.png)

## Run the submitted version

Start Docker Desktop and Ollama. Open PowerShell in the extracted repository and run these commands. The Neo4j container is an isolated local demo with authentication disabled and a loopback-only port. Use a dedicated instance for the generated project data.

    python -m venv .venv
    .\.venv\Scripts\python -m pip install -r requirements.txt
    docker run -d --name supplier-risk-neo4j -p 127.0.0.1:17687:7687 -e NEO4J_AUTH=none neo4j:5-community
    ollama pull qwen2.5:1.5b
    .\.venv\Scripts\python engines.py
    .\.venv\Scripts\streamlit run app.py

For a previously created container use docker start supplier-risk-neo4j in place of docker run. Wait for “Started” in docker logs supplier-risk-neo4j before generating. Initial downloads and model loading depend on network speed and hardware. The generator replaces the demo receipts table. The optional .env.example gives connection settings. The teacher model is required for retraining and natural-language SQL.

## Reviewer walkthrough

1. Select Cedar and search AX-17. Inspect 3 late deliveries out of 8 and 8 defective units out of 1,100. Follow the two sourcing paths to Works-0. Click **Run AI review** and compare the proposal with the displayed decision.
2. Open **Compare suppliers** and choose Rowan (SUP-013) and Yew (SUP-014). Each has one late delivery in eight and zero defects. Rowan shares its upstream manufacturer with its backup. Yew has a separate backup source. The shared dependency triggers extra review after a delay.
3. Select Birch. Its inspection is closed and it has no delays. Check how an approval differs from the Cedar review.
4. For **Ask about deliveries**, first run ollama pull qwen3:4b-instruct. Ask how many Cedar deliveries arrived late. Check the generated SQL and count against the receipt table.
5. Stop only the demo container with docker stop supplier-risk-neo4j and click **Run AI review**. SQL and complaint evidence remain available. Restart it with docker start supplier-risk-neo4j and rerun the review.

![Side-by-side supplier comparison](docs/comparison.png)

## Architecture

    Selected supplier ID
      ├── SQLite → shipment counts and defective units
      ├── FAISS + BM25 → reciprocal rank fusion → supplier reports
      └── Neo4j → primary and backup manufacturers
              ↓ concurrent evidence with timings
    Evidence + explicit policy findings → compiled DSPy prediction
              ↓ citation and policy checks
    Streamlit decision, underlying evidence and raw proposal

| Component | Implementation |
|---|---|
| Data | 24 suppliers, 303 weekly receipts, 96 passages and 12 manufacturers. Seeded volumes, delays, lot identifiers and inspection outcomes. |
| Retrieval | SQLite parameter binding, normalized dense latent semantic vectors from TF-IDF and truncated SVD, FAISS inner products, BM25 with hyphenated terms, RRF with k=60. The inspection is always included alongside the top two hits when absent. |
| Relationships | Cypher follows BACKUP_FOR and SOURCES_FROM paths to compare actual manufacturer nodes. |
| Execution | ThreadPoolExecutor isolates errors. Per-source timings and an unreachable-graph example are in [retrieval checks](data/retrieval-check.json). |
| Synthesis | DSPy Predict and BootstrapFewShot using local Ollama models. The student sees all three contexts and the explicit policy findings. |
| Text-to-SQL | A separate DSPy call generates SQL for a temporary supplier-scoped table with read-only execution. |

## Decision policy

A buyer reviews an order if any units were defective, at least two deliveries were late, an incident is open, or a delay coincides with a shared backup manufacturer. Missing evidence and invalid citations also require review. These thresholds illustrate a purchasing policy. Shared sourcing alone does not establish fault. The original model proposal remains visible.

## Reproduce the evaluation

    ollama pull qwen3:4b-instruct
    .\.venv\Scripts\python synthesis.py
    .\.venv\Scripts\python evaluate_review.py

Training uses SUP-001 through SUP-008. The teacher is Qwen3 4B Instruct and the student is Qwen2.5 1.5B. The optimizer retains accepted demonstrations in [compiled state](data/compiled.json). The judge checks the expected label, exact supplier inspection citation and nonempty rationale. A fabricated citation is rejected. To evaluate the shipped state directly, run only the evaluation command after setup.

The [case report](data/evaluation.json) contains both predictions and the evidence supplied for each of sixteen suppliers excluded from training. The [summary](data/review-evaluation.json) separates model output quality from final decision accuracy. Both programs receive the same policy findings. The experiment measures how well the model follows those findings on a small synthetic dataset. It cannot establish real-world predictive accuracy.

## Learning materials

Open project-handbook.html locally for the guided lessons. dashboard.py and delivery_lesson.py are the introductory exercises with three Cedar receipts. The submission runs through app.py.



## Results from the included run

| Group | Baseline judge passes | Compiled judge passes | Final decisions matching policy |
|---|---:|---:|---:|
| 12 development suppliers | 6 | 10 | 12 |
| 4 additional suppliers reserved for the last run | 2 | 3 | 4 |
| Total | 8/16 | 13/16 | 16/16 |

SUP-014 illustrates the change. The baseline flagged Yew, while the compiled program approved it with the correct inspection ID. The compiled program incorrectly approved SUP-009, SUP-015 and SUP-019. The policy routed all three to review. The judge checks structure and the decision, and a rationale can still contain unsupported claims. Always inspect the three source panels.

A counterfactual check in evaluate_review.py holds Yew's receipts and inspection fixed and substitutes a shared manufacturer. That change alone activates the dependency rule. The same script checks each missing source and a wrong-supplier citation.
