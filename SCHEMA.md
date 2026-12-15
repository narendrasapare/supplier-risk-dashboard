# Phase 2 data design

## One supplier across three stores

The 24 names in engines.py map by position to stable IDs SUP-001 through SUP-024. A seeded generator builds weekly delivery histories, four searchable records per supplier and two typed graph relationships for each supplier. Its fixed profiles vary delays, defective units, inspection status and backup dependency independently.

## SQLite

The receipts table has one row per shipment. The composite key combines supplier and receipt number. Due is the promised date, days_late is a nonnegative delay, units is the received quantity and defects counts rejected units. The dashboard divides total rejected units by total units and counts positive delays to calculate the late rate. The introductory dashboard.py exercise uses a separate database with explicit arrival dates.

## Complaint search

The document ID joins each passage and its vector by position in docs.json. The C1 suffix denotes inspection, C2 freight, C3 contract and C4 warehouse. The index stores normalized dense vectors. Rank fusion combines the selected supplier's semantic and lexical matches and includes C1 for inspection coverage.

## Neo4j

Phase2Supplier nodes have id and name. Each SOURCES_FROM edge leads to a Phase2Maker. A backup points to the primary supplier through BACKUP_FOR. The query compares the primary and backup manufacturers. A shared source combined with a delayed receipt is grounds for review.

## Trace a decision

SUP-013 and SUP-014 both have one delayed receipt out of eight, no rejected units and a closed inspection. Only SUP-013 has a shared upstream source. Change just the graph context in the evaluation to see the rule fire. This is a simulated buying policy.
