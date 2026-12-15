from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import re
import sqlite3
import time
import random
from datetime import date, timedelta

import faiss
import joblib
import numpy as np
from dotenv import load_dotenv
from neo4j import GraphDatabase
from rank_bm25 import BM25Okapi
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import Normalizer

load_dotenv()
DATA = Path(__file__).parent / "data"
NAMES = ["Cedar", "Birch", "Alder", "Elm", "Ash", "Beech", "Maple", "Pine",
         "Oak", "Willow", "Poplar", "Hazel", "Rowan", "Yew", "Spruce", "Fir",
         "Larch", "Aspen", "Cherry", "Walnut", "Teak", "Olive", "Balsa", "Holly"]
IDS = [f"SUP-{i:03}" for i in range(1, 25)]


def graph_driver():
    return GraphDatabase.driver(os.getenv("NEO4J_URI", "bolt://127.0.0.1:17687"),
                                auth=None, connection_timeout=3, max_transaction_retry_time=2)


# Each row specifies late shipments, defective pieces, open incident and shared maker.
PROFILES = [
    (3, 8, True, True), (0, 0, False, False), (1, 0, False, True),
    (0, 0, True, False), (2, 0, False, False), (1, 0, False, False),
    (0, 3, False, False), (0, 0, False, True), (4, 2, False, False),
    (1, 0, False, False), (0, 0, False, True), (0, 0, True, True),
    (1, 0, False, True), (1, 0, False, False), (0, 1, False, False),
    (0, 0, False, True), (0, 0, True, False), (0, 0, False, False),
    (2, 0, False, False), (1, 0, False, False), (3, 8, True, True),
    (0, 0, False, False), (1, 0, False, True), (0, 0, False, True)
]


def generate():
    DATA.mkdir(exist_ok=True)
    docs, edges, receipts = [], [], []
    for i, sid in enumerate(IDS):
        late, defects, incident, shared = PROFILES[i]
        rng = random.Random(431 + i)
        count = 8 if i in (0, 12, 13) else rng.randint(9, 17)
        delayed = rng.sample(range(count), late)
        bad_batch = rng.randrange(count)
        for j in range(count):
            due = date(2026, 12, 5) - timedelta(days=7*(count-j-1))
            delay = rng.randint(1, 5) if j in delayed else 0
            units = rng.choice([75, 100, 150, 200])
            receipts.append((sid, j+1, delay, units, defects if j == bad_batch else 0, due.isoformat()))
        lot = f"AX-{17+i}"
        part = ["seals", "valves", "gaskets", "bearings"][i%4]
        status = "OPEN" if incident else "CLOSED"
        detail = (["cracked during unloading", "failed pressure testing", "showed surface damage"][i%3]
                  if incident else "passed final inspection after sorting")
        notes = [f"{lot} Inspection {status}. Batch of {part} {detail}.",
                 f"Freight desk documented {late} late loads. Carrier file {sid}.",
                 f"Contract requires traceability for {part} and prior approval of substitutions.",
                 f"Warehouse signed the packing record for shipment {count}."]
        for j, note in enumerate(notes):
            docs.append(dict(id=f"{sid}-C{j+1}", supplier=sid, text=note))
        maker = i//2
        backup = (i ^ 1) if shared else (i+2)%24
        edges.append(dict(s=sid, backup=IDS[backup], maker=f"Works-{maker}", name=NAMES[i]))
    with sqlite3.connect(DATA / "risk.db") as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DROP TABLE IF EXISTS receipts")
        db.execute("""CREATE TABLE receipts (supplier TEXT, receipt INTEGER, days_late INTEGER,
                   units INTEGER, defects INTEGER, due TEXT, PRIMARY KEY(supplier,receipt))""")
        db.executemany("INSERT INTO receipts VALUES (?,?,?,?,?,?)", receipts)
    model = make_pipeline(TfidfVectorizer(), TruncatedSVD(n_components=10, random_state=42), Normalizer())
    vectors = np.ascontiguousarray(model.fit_transform([d["text"] for d in docs]), dtype="float32")
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    faiss.write_index(index, str(DATA / "passages.index"))
    joblib.dump(model, DATA / "encoder.joblib")
    (DATA / "docs.json").write_text(json.dumps(docs))
    with graph_driver() as driver:
        driver.execute_query("""UNWIND $edges AS e MERGE (s:Phase2Supplier {id:e.s})
        SET s.name=e.name MERGE (b:Phase2Supplier {id:e.backup})
        MERGE (m:Phase2Maker {name:e.maker}) MERGE (s)-[:SOURCES_FROM]->(m)
        MERGE (b)-[:BACKUP_FOR]->(s)""", edges=edges)
    print(f"{len(IDS)} suppliers, {len(receipts)} receipts, {index.ntotal} vectors, 12 manufacturers, 48 relationships")


def sql(sid):
    with sqlite3.connect((DATA / "risk.db").as_uri()+"?mode=ro", uri=True) as db:
        total, late, defects, units = db.execute("""SELECT count(*), sum(days_late>0), sum(defects), sum(units)
           FROM receipts WHERE supplier=?""", (sid,)).fetchone()
    if not total:
        raise ValueError("no receipts")
    return f"[SQL] {sid}: {late}/{total} deliveries late; {defects}/{units} units defective."


def tokens(value):
    return re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", value.lower())


def semantic(sid, question):
    docs = json.loads((DATA / "docs.json").read_text())
    ids = [i for i,d in enumerate(docs) if d["supplier"] == sid]
    if not ids:
        raise ValueError("no passages")
    index = faiss.read_index(str(DATA / "passages.index"))
    encoder = joblib.load(DATA / "encoder.joblib")
    vector = encoder.transform([question]).astype("float32")
    terms = tokens(question)
    lots = {term for term in terms if re.fullmatch(r"ax-\d+", term)}
    candidates = ids
    if lots:
        candidates = [i for i in ids if lots.intersection(tokens(docs[i]["text"]))]

    distances, neighbors = index.search(vector, index.ntotal)
    dense = [int(i) for i, score in zip(neighbors[0], distances[0])
             if i in candidates and score > 0.05]
    lexical = BM25Okapi([tokens(d["text"]) for d in docs]).get_scores(terms)
    keywords = sorted((i for i in candidates if lexical[i] > 0),
                      key=lambda i: lexical[i], reverse=True)
    scores = {}
    for ranking in (dense, keywords):
        for rank, i in enumerate(ranking, start=1):
            scores[i] = scores.get(i, 0) + 1 / (60 + rank)
    best = sorted(scores, key=scores.get, reverse=True)[:2]
    passages = [docs[i]["id"] + " " + docs[i]["text"] for i in best]
    if not passages:
        passages.append("No matching report for this supplier.")
    # The policy needs the inspection even when the buyer searches for freight.
    inspection = next(docs[i] for i in ids if docs[i]["id"] == sid + "-C1")
    if inspection["id"] not in [docs[i]["id"] for i in best]:
        passages.append(f"Required inspection: {inspection['id']} {inspection['text']}")
    return "[FAISS/BM25] " + " | ".join(passages)


def graph(sid):
    with graph_driver() as driver:
        rows, _, _ = driver.execute_query("""MATCH (s:Phase2Supplier {id:$sid})<-[:BACKUP_FOR]-(b)
        MATCH (s)-[:SOURCES_FROM]->(m), (b)-[:SOURCES_FROM]->(bm)
        RETURN b.name AS backup, m.name AS primary, bm.name AS secondary""", sid=sid)
    if not rows:
        raise ValueError("no supplier path")
    r = rows[0]
    exposure = "SHARED" if r["primary"] == r["secondary"] else "DISTINCT"
    return f"[Graph] {exposure}. Primary uses {r['primary']}; backup {r['backup']} uses {r['secondary']}."


def retrieve(sid, question="cracked damaged seals lot inspection"):
    def timed(fn, args):
        start = time.perf_counter()
        try:
            result = fn(*args)
        except Exception as exc:
            result = f"[{fn.__name__}] unavailable ({type(exc).__name__})"
        return result, round(time.perf_counter()-start, 3)
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(timed, fn, args) for fn,args in
                [(sql,(sid,)), (semantic,(sid,question)), (graph,(sid,))]]
        return [job.result() for job in jobs]


if __name__ == "__main__":
    generate()
