"""Read-only text-to-SQL over a view restricted to the chosen supplier."""
import sqlite3
import dspy
from engines import DATA
from synthesis import lm


class ReceiptQuery(dspy.Signature):
    """Output one SQLite SELECT using only selected_receipts(receipt,days_late,units,defects).
    Use days_late > 0 for a late delivery. Use no markdown."""
    question: str = dspy.InputField()
    sql: str = dspy.OutputField()


def answer(supplier, question):
    with dspy.context(lm=lm("teacher")):
        query = dspy.Predict(ReceiptQuery)(question=question).sql.strip()
    db = sqlite3.connect((DATA/"risk.db").resolve().as_uri()+"?mode=ro", uri=True)
    try:
        db.execute("CREATE TEMP TABLE selected_receipts AS SELECT receipt,days_late,units,defects FROM receipts WHERE supplier=?", (supplier,))
        db.execute("PRAGMA query_only=ON")
        def allow(action, table, column, schema, source):
            permitted = (action == sqlite3.SQLITE_SELECT or
                         action == sqlite3.SQLITE_READ and table == "selected_receipts" or
                         action == sqlite3.SQLITE_FUNCTION and column in
                         {"sum","count","avg","min","max","round","total"})
            return sqlite3.SQLITE_OK if permitted else sqlite3.SQLITE_DENY
        db.set_authorizer(allow)
        budget = iter(range(1000))
        db.set_progress_handler(lambda: next(budget,None) is None, 100)
        cursor = db.execute(query)
        return query, [dict(zip([c[0] for c in cursor.description], row)) for row in cursor.fetchmany(50)]
    finally:
        db.close()
