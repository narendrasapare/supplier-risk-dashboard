"""Explicit purchasing rules, evaluated independently of the model output."""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Outcome:
    decision: str
    reasons: tuple[str, ...]
    warning: str = ""


def findings(sid, contexts):
    sql, notes, graph = contexts
    reasons = []
    match = re.fullmatch(r"\[SQL\] " + re.escape(sid) +
                         r": (\d+)/(\d+) deliveries late; (\d+)/(\d+) units defective\.", sql)
    late = 0
    if match:
        late, deliveries, defects, units = map(int, match.groups())
        if defects:
            reasons.append(f"Receiving recorded {defects} defective units out of {units}.")
        if late >= 2:
            reasons.append(f"{late} of {deliveries} deliveries arrived late.")
    else:
        reasons.append("Delivery counts unavailable.")
    if "Inspection OPEN." in notes:
        reasons.append("An inspection incident is still open.")
    elif "Inspection CLOSED." not in notes:
        reasons.append("Inspection status unavailable.")
    if graph.startswith("[Graph] SHARED."):
        if late:
            reasons.append("The backup shares a manufacturer after a delivery delay.")
    elif not graph.startswith("[Graph] DISTINCT."):
        reasons.append("Manufacturer relationship unavailable.")
    return reasons


def review_proposal(sid, contexts, proposal):
    reasons = findings(sid, contexts)
    if proposal.citation != sid+"-C1" or proposal.citation not in contexts[1].split():
        reasons.append("The model did not cite this supplier's inspection record.")
    if proposal.decision not in {"APPROVE", "FLAG"} or not (proposal.rationale or "").strip():
        reasons.append("Incomplete model recommendation.")
    decision = "FLAG" if reasons else proposal.decision
    warning = ""
    if proposal.decision != decision:
        warning = "The model and the final decision differ. Check the evidence above."
    elif reasons and "no active review triggers" in (proposal.rationale or "").lower():
        warning = "The explanation says there are no triggers, but the records require review."
    return Outcome(decision, tuple(reasons), warning)
