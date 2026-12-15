import json
import os
import dspy
from engines import DATA, IDS, retrieve
from review_policy import findings


class Review(dspy.Signature):
    """Review supplier evidence. If any review triggers are listed, decide FLAG.
    If triggers are empty, decide APPROVE. Cite only the inspection ID ending in -C1.
    Explain the actual risk or clearance in plain language using the supplied facts."""
    evidence: str = dspy.InputField()
    citation: str = dspy.OutputField(desc="Copy the exact inspection ID ending in -C1")
    rationale: str = dspy.OutputField(desc="Summarize the review triggers. When clear, say the inspection is closed and risk is within policy.")
    decision: str = dspy.OutputField(desc="FLAG for any active trigger, APPROVE when clear")


def lm(role):
    default = "qwen3:4b-instruct" if role == "teacher" else "qwen2.5:1.5b"
    return dspy.LM("openai/"+os.getenv(role.upper()+"_MODEL", default),
                   api_base=os.getenv("OLLAMA_URL","http://localhost:11434").rstrip("/")+"/v1", api_key="ollama",
                   temperature=0, max_tokens=400)


def judge(example, prediction, trace=None):
    return (prediction.decision == example.decision and
            prediction.citation in example.evidence.split() and
            prediction.citation == example.sid+"-C1" and
            bool(prediction.rationale.strip()))


def program():
    return dspy.Predict(Review)


def model_input(sid, contexts):
    triggers = findings(sid, contexts)
    status = "ACTIVE: " + " ".join(triggers) if triggers else "CLEAR: No active review triggers."
    return "\n".join(contexts) + "\nReview triggers: " + status


# Reviewed scenario expectations. Training, development and test IDs are disjoint.
EXPECTED = "FLAG APPROVE FLAG FLAG FLAG APPROVE FLAG APPROVE FLAG APPROVE APPROVE FLAG FLAG APPROVE FLAG APPROVE FLAG APPROVE FLAG APPROVE FLAG APPROVE FLAG APPROVE".split()


def main():
    dspy.configure(lm=lm("student"))
    train = []
    for sid, label in zip(IDS[:8], EXPECTED[:8]):
        contexts = [value for value, _ in retrieve(sid)]
        if any("unavailable" in v for v in contexts):
            raise RuntimeError(contexts)
        reasons = findings(sid, contexts)
        train.append(dspy.Example(sid=sid, evidence=model_input(sid,contexts),
                     decision=label, citation=sid+"-C1",
                     rationale=" ".join(reasons) or "Inspection closed and delivery risk below threshold.").with_inputs("evidence"))
    train = [train[i] for i in (0,1,2,5,3,4,6,7)]
    assert not judge(train[0], dspy.Prediction(decision="FLAG", citation="invented", rationale="check"))
    compiled = dspy.BootstrapFewShot(metric=judge, teacher_settings={"lm":lm("teacher")},
                    max_bootstrapped_demos=4, max_labeled_demos=4).compile(program(),trainset=train)
    if not any(d.get("augmented") for d in compiled.demos):
        raise RuntimeError("No teacher examples passed the judge")
    compiled.save(str(DATA/"compiled.json"))


if __name__ == "__main__":
    main()
