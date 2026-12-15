"""Compare two model programs and the final decision on the same reviews."""
import json
import dspy
from engines import DATA, IDS, retrieve
from synthesis import EXPECTED, lm, program, model_input, judge
from review_policy import review_proposal, findings


def main():
    dspy.configure(lm=lm("student"))
    compiled = program()
    compiled.load(str(DATA / "compiled.json"))
    baseline = program()
    results = []
    for sid, expected in zip(IDS[12:] + IDS[8:12], EXPECTED[12:] + EXPECTED[8:12]):
        contexts = [v for v, _ in retrieve(sid)]
        assert all("unavailable" not in v for v in contexts)
        evidence = model_input(sid, contexts)
        case = dspy.Example(sid=sid, decision=expected, evidence=evidence)
        record = dict(group="fresh" if sid in IDS[8:12] else "development", supplier=sid, expected=expected, contexts=contexts)
        for version, module in [("baseline", baseline), ("compiled", compiled)]:
            try:
                pred = module(evidence=evidence)
            except Exception as exc:
                pred = dspy.Prediction(decision="ERROR", citation="", rationale=type(exc).__name__)
            record[version] = dict(**pred.toDict(), passed=judge(case, pred))
        outcome = review_proposal(sid, contexts, pred)
        record.update(final=outcome.decision, reasons=outcome.reasons, warning=outcome.warning)
        results.append(record)
        print(sid, expected, record["baseline"]["decision"], pred.decision, outcome.decision, flush=True)
    for i in range(3):
        contexts = results[1]["contexts"].copy()
        contexts[i] = "unavailable"
        assert findings("SUP-014", contexts)
    case = results[1]
    wrong = dspy.Prediction(decision="APPROVE", citation="SUP-001-C1", rationale="test")
    assert review_proposal(case["supplier"], case["contexts"], wrong).decision == "FLAG"
    changed = case["contexts"].copy()
    changed[2] = results[0]["contexts"][2]
    assert not findings(case["supplier"], case["contexts"])
    assert findings(case["supplier"], changed)
    (DATA/"evaluation.json").write_text(json.dumps(results, indent=2))
    summary = {version: sum(r[version]["passed"] for r in results) for version in ["baseline","compiled"]}
    summary["final"] = sum(r["final"] == r["expected"] for r in results)
    summary["cases"] = len(results)
    (DATA/"review-evaluation.json").write_text(json.dumps(summary, indent=2))
    print(summary)


if __name__ == "__main__":
    main()
