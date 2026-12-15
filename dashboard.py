import sqlite3
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

DATABASE = Path(__file__).with_name("suppliers.sqlite3")
PORT = 8764


def initialize(db):
    db.execute("PRAGMA foreign_keys = ON")
    with db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='deliveries'").fetchone():
            return
        db.execute("CREATE TABLE suppliers (supplier_id TEXT PRIMARY KEY NOT NULL, name TEXT NOT NULL)")
        db.execute("""CREATE TABLE deliveries (
            delivery_id TEXT PRIMARY KEY NOT NULL,
            supplier_id TEXT NOT NULL REFERENCES suppliers(supplier_id),
            promised_date TEXT NOT NULL, received_date TEXT NOT NULL,
            units_received INTEGER NOT NULL CHECK(units_received > 0),
            units_defective INTEGER NOT NULL CHECK(units_defective BETWEEN 0 AND units_received)
        )""")
        db.executemany("INSERT INTO suppliers VALUES (?, ?)", [
            ("SUP-001", "Cedar Components"), ("SUP-002", "Birch Parts")
        ])
        db.executemany("INSERT INTO deliveries VALUES (?, ?, ?, ?, ?, ?)", [
            ("D-001", "SUP-001", "2026-12-01", "2026-11-30", 100, 0),
            ("D-002", "SUP-001", "2026-12-03", "2026-12-03", 75, 0),
            ("D-003", "SUP-001", "2026-12-05", "2026-12-07", 120, 2),
            ("D-004", "SUP-002", "2026-12-05", "2026-12-08", 80, 0)
        ])


def delivery_panel(db, supplier):
    suppliers = db.execute("SELECT supplier_id, name FROM suppliers ORDER BY supplier_id").fetchall()
    if supplier not in dict(suppliers):
        raise KeyError(supplier)
    rows = db.execute("""
        SELECT delivery_id, promised_date, received_date,
               MAX(0, CAST(julianday(received_date) - julianday(promised_date) AS INTEGER))
        FROM deliveries WHERE supplier_id = ? ORDER BY promised_date, delivery_id
    """, (supplier,)).fetchall()
    total = len(rows)
    late = sum(days > 0 for _, _, _, days in rows)
    rate = f"{100 * late / total:.1f}%" if total else "Unavailable"
    options = "".join(
        f'<option value="{escape(key)}" {"selected" if key == supplier else ""}>{escape(name)}</option>'
        for key, name in suppliers
    )
    body = "".join("<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in row) + "</tr>" for row in rows)
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>Supplier Risk Dashboard</title>
    <style>body{{font:17px/1.6 'Segoe UI',sans-serif;background:#f2f5f3;color:#17352d;margin:5vw auto;padding:0 4vw;max-width:900px}}
    section{{background:white;border:1px solid #cad7cf;border-radius:12px;padding:clamp(12px,3vw,36px);margin-top:20px;overflow-x:auto}}
    select,button{{font:inherit;padding:4px 9px}}table{{border-collapse:collapse;width:100%}}th,td{{text-align:left;padding:8px;border-bottom:1px solid #dae2dd}}
    .metrics{{display:flex;flex-wrap:wrap;gap:32px}}strong{{display:block;font-size:1.6em}}</style>
    <h1>Supplier Risk Dashboard</h1><form><label>Supplier <select name="supplier">{options}</select></label>
    <button>View deliveries</button></form><section><h2>Delivery performance</h2>
    <div class="metrics"><div>Received<strong>{total}</strong></div><div>Late deliveries<strong>{late}</strong></div>
    <div>Late rate<strong>{rate}</strong></div></div><h3>Delivery records</h3>
    <table><thead><tr><th>Delivery</th><th>Promised</th><th>Received</th><th>Days late</th></tr></thead>
    <tbody>{body}</tbody></table><small>Synthetic supplier records</small></section></html>"""


class Dashboard(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        if url.path != "/":
            self.send_error(404)
            return
        supplier = parse_qs(url.query).get("supplier", ["SUP-001"])[0]
        db = sqlite3.connect(DATABASE)
        try:
            page = delivery_panel(db, supplier).encode()
        except KeyError:
            self.send_error(404, "Unknown supplier")
            return
        finally:
            db.close()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)


if __name__ == "__main__":
    connection = sqlite3.connect(DATABASE)
    initialize(connection)
    connection.close()
    with ThreadingHTTPServer(("127.0.0.1", PORT), Dashboard) as server:
        print(f"Supplier Risk Dashboard at http://127.0.0.1:{PORT}", flush=True)
        server.serve_forever()
