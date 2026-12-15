# Supplier Risk Dashboard

**Newton School · Agentic AI Phase 2 · Option 7**

Would I place another order with Cedar? Three of its eight shipments arrived late, and eight out of 1,100 units were defective. I could switch to the backup supplier, but what if both suppliers buy their parts from the same manufacturer?

I built this dashboard to answer those questions in one place. A buyer can check the delivery history, read the inspection report and see who supplies the backup before deciding whether to go ahead with an order. **FLAG** means the buyer should review it.

I used synthetic data for all 24 suppliers. To run the project locally, you’ll need **Python 3.13, Docker Desktop for Neo4j and Ollama**. I’ve included the compiled DSPy program so you can try the dashboard before running the training step.

![Cedar’s delivery history, inspection report and backup manufacturer](docs/review.png)

## The comparison I’d start with

Choose **Rowan** in the supplier dropdown. Open **Compare suppliers** and select **Yew**. Both had one late shipment out of eight, zero defective units and a closed inspection. Why flag just Rowan?

Rowan and its backup both use Works-6. Yew’s backup uses a different manufacturer. For this project, I decided that a delay deserves a second look when switching to the backup still leaves the buyer dependent on the same manufacturer. The graph tells me about that dependency. I’d need more evidence to say who caused the delay.

![Comparison of Cedar and Birch, including on-time rates and backup sources](docs/comparison.png)

## Run it locally

Start Docker Desktop and Ollama. Open PowerShell in the project folder. The Neo4j command creates a dedicated local demo container with authentication disabled and its port restricted to this computer.

    python -m venv .venv
    .\.venv\Scripts\python -m pip install -r requirements.txt
    docker run -d --name supplier-risk-neo4j -p 127.0.0.1:17687:7687 -e NEO4J_AUTH=none neo4j:5-community
    docker logs supplier-risk-neo4j

When the logs show **Started**, run the following commands. If you already created the container, use `docker start supplier-risk-neo4j` instead of creating it again.

    ollama pull qwen2.5:1.5b
    .\.venv\Scripts\python engines.py
    .\.venv\Scripts\streamlit run app.py

Open the local URL printed by Streamlit. The first run downloads packages and model files. Running `engines.py` again rebuilds the demo receipts table. Connection settings are in [.env.example](.env.example).

- **Risk review** — Select Cedar, search for `AX-17` and click **Run AI review**. Compare the original recommendation with the reasons shown above it.
- **Check the lot number** — With Cedar selected, try `AX-18`. There is no match. Cedar’s `AX-17` inspection still appears separately because the decision covers the whole supplier.
- **Ask about deliveries** — Run `ollama pull qwen3:4b-instruct` first. With Cedar selected, ask “How many deliveries were late?” The query should return 3.
- **Try a graph outage** — Run `docker stop supplier-risk-neo4j` and click **Run AI review** again. The delivery and inspection panels should still work. Run `docker start supplier-risk-neo4j`, wait for startup and repeat the review.

## How the three searches work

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
| Retrieval | SQLite parameter binding, normalized dense latent semantic vectors from TF-IDF and truncated SVD, FAISS inner products, BM25 with hyphenated terms, RRF with k=60. I filter exact AX lot numbers, keep dense scores above 0.05 and positive BM25 scores, then show up to two hits. I include the inspection separately if needed. |
| Relationships | Cypher follows BACKUP_FOR and SOURCES_FROM paths to compare actual manufacturer nodes. |
| Execution | ThreadPoolExecutor isolates errors. Per-source timings and an unreachable-graph example are in [retrieval checks](data/retrieval-check.json). |
| Synthesis | DSPy Predict and BootstrapFewShot using local Ollama models. The student sees all three contexts and the explicit policy findings. |
| Text-to-SQL | A separate DSPy call generates SQL for a temporary supplier-scoped table with read-only execution. |

## What I found during testing

The model sometimes approved an order even when its own explanation mentioned a problem. For example, it approved SUP-019 while reporting two late deliveries out of twelve. I kept the original answer visible so you can see where the model and the dashboard disagree.

My [review rules](review_policy.py) flag any defective units, two or more late deliveries, an open inspection, or a delay combined with a shared manufacturer. Missing evidence or an invalid inspection citation also triggers review. The model sees these findings before it answers. The dashboard checks the answer again before displaying the final decision.

| Group | Baseline judge passes | Compiled judge passes | Final decisions matching policy |
|---|---:|---:|---:|
| 12 development suppliers | 5 | 10 | 12 |
| 4 additional suppliers reserved for the last run | 2 | 3 | 4 |
| Total | 7/16 | 13/16 | 16/16 |

I used SUP-001 through SUP-008 for training, SUP-013 through SUP-024 during development and SUP-009 through SUP-012 for the last check. The compiled model incorrectly approved SUP-009, SUP-015 and SUP-019. The rules caught all three.

**What the scores mean.** The judge checks the decision, the inspection ID and whether the explanation contains text. A correct decision can still have a poor explanation. For Rowan, the model returned FLAG but said there were no active triggers. Rowan had a delay and a shared manufacturer. I added a warning for that specific phrase and for decisions that disagree with the final result. Other mistakes in the explanation can still slip through. The 16/16 figure measures agreement with my rules on these examples.

[Individual predictions and evidence](data/evaluation.json) · [Results summary](data/review-evaluation.json) · [Compiled demonstrations](data/compiled.json)

## Reproduce the results

After setup, run the six search and policy tests first. The second command evaluates the included model program.

    .\.venv\Scripts\python -m unittest -v
    .\.venv\Scripts\python evaluate_review.py

To compile again, run the commands below. This replaces the saved program and evaluation files. I used Qwen3 4B Instruct as the teacher and Qwen2.5 1.5B as the student.

    ollama pull qwen3:4b-instruct
    .\.venv\Scripts\python synthesis.py
    .\.venv\Scripts\python evaluate_review.py

The evaluation also checks what happens if one source is missing, a citation belongs to another supplier or only the backup relationship changes.

I started with a three-receipt SQLite exercise. You can follow that example in [the learning handbook](project-handbook.html) by opening it locally. The full dashboard runs from [app.py](app.py).
