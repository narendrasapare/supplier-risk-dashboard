"""Run after engines.py. These checks do not need Ollama or a live graph."""
import unittest
from types import SimpleNamespace

from engines import semantic
from review_policy import review_proposal


class ReportSearch(unittest.TestCase):
    def test_exact_lot(self):
        result = semantic("SUP-001", "ax-17")
        self.assertIn("SUP-001-C1 AX-17", result)
        self.assertNotIn(" | ", result)

    def test_no_match_keeps_inspection_separate(self):
        for query in ("AX-18 inspection", "zzzzzz", ""):
            with self.subTest(query=query):
                result = semantic("SUP-001", query)
                self.assertIn("No matching report for this supplier. | Required inspection: SUP-001-C1", result)
                self.assertNotIn("SUP-002", result)

    def test_freight_first(self):
        result = semantic("SUP-001", "freight")
        self.assertTrue(result.startswith("[FAISS/BM25] SUP-001-C2"))
        self.assertIn("Required inspection: SUP-001-C1", result)


class SupplierReview(unittest.TestCase):
    def setUp(self):
        self.records = ["[SQL] SUP-013: 1/8 deliveries late; 0/900 units defective.",
                        "[FAISS/BM25] SUP-013-C1 Inspection CLOSED.", "[Graph] DISTINCT."]
        self.model = SimpleNamespace(decision="APPROVE", citation="SUP-013-C1",
                                     rationale="No active review triggers listed.")

    def review(self):
        return review_proposal("SUP-013", self.records, self.model)

    def test_backup_changes_decision(self):
        self.assertEqual(self.review().decision, "APPROVE")
        self.records[2] = "[Graph] SHARED."
        self.assertEqual(self.review().decision, "FLAG")
        self.assertIn("differ", self.review().warning)
        self.model.decision = "FLAG"
        self.assertIn("explanation", self.review().warning)

    def test_missing_evidence(self):
        for i in range(3):
            records = self.records.copy()
            records[i] = "unavailable"
            self.assertEqual(review_proposal("SUP-013", records, self.model).decision, "FLAG")

    def test_wrong_citation(self):
        self.model.citation = "SUP-001-C1"
        self.assertEqual(self.review().decision, "FLAG")
