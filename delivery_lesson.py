"""Run the delivery performance lesson with Python's built-in SQLite."""
import sqlite3

with sqlite3.connect(":memory:") as db:
    db.execute("""
        CREATE TABLE deliveries (
            delivery_id TEXT PRIMARY KEY NOT NULL,
            supplier_id TEXT NOT NULL,
            promised_date TEXT NOT NULL,
            received_date TEXT NOT NULL
        )
    """)
    db.executemany(
        "INSERT INTO deliveries VALUES (?, ?, ?, ?)",
        [
            ("D-001", "SUP-001", "2026-12-01", "2026-11-30"),
            ("D-002", "SUP-001", "2026-12-03", "2026-12-03"),
            ("D-003", "SUP-001", "2026-12-05", "2026-12-07"),
            ("D-004", "SUP-002", "2026-12-05", "2026-12-08"),
        ],
    )

    supplier = ("SUP-001",)
    detail = db.execute("""
        SELECT delivery_id, promised_date, received_date,
               MAX(0, CAST(julianday(received_date) - julianday(promised_date)
                           AS INTEGER)) AS days_late
        FROM deliveries
        WHERE supplier_id = ?
        ORDER BY delivery_id
    """, supplier)
    print("Delivery | Promised | Received | Days late")
    for row in detail:
        print(*row, sep=" | ")

    summary = db.execute("""
        SELECT COUNT(*) AS total,
               COUNT(CASE WHEN received_date > promised_date THEN 1 END) AS late
        FROM deliveries
        WHERE supplier_id = ?
    """, supplier)
    total, late = summary.fetchone()
    print(f"Received: {total} | Late: {late}")
    if total:
        print(f"Late rate: {100 * late / total:.1f}%")
    else:
        print("Late rate: unavailable")
