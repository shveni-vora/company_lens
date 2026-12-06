import unittest

import networkx as nx

from intelligence.evidence_graph import (
    add_company_node,
    add_source_archive_nodes,
    add_source_page_node,
)


class EvidenceGraphSourceArchiveTests(unittest.TestCase):
    def test_company_document_and_page_archive_nodes_are_connected(self):
        graph = nx.MultiDiGraph()
        company_id = add_company_node(
            graph,
            {"symbol": "ABB", "company_name": "ABB India"},
        )

        documents, archives = add_source_archive_nodes(
            graph,
            company_id,
            "ABB",
            [{
                "sha256": "a" * 64,
                "document_url": "https://example.test/abb-annual.pdf",
                "filing_title": "ABB Annual Report",
                "filing_type": "annual_report",
                "financial_year": "2024-25",
                "document_status": "downloaded",
                "extraction_status": "completed",
            }],
            [{
                "document_sha256": "a" * 64,
                "document_url": "https://example.test/abb-annual.pdf",
                "page_count": 120,
                "text_page_count": 115,
                "empty_page_count": 5,
                "first_page_number": 1,
                "last_page_number": 120,
            }],
        )

        self.assertEqual(documents, 1)
        self.assertEqual(archives, 1)
        node_types = [data["node_type"] for _, data in graph.nodes(data=True)]
        self.assertIn("company", node_types)
        self.assertIn("source_document", node_types)
        self.assertIn("extracted_page_archive", node_types)

        archive = next(
            data for _, data in graph.nodes(data=True)
            if data["node_type"] == "extracted_page_archive"
        )
        self.assertEqual(archive["page_count"], 120)
        self.assertEqual(archive["text_page_count"], 115)
        self.assertEqual(archive["empty_page_count"], 5)

    def test_page_reference_node_links_to_source_document(self):
        graph = nx.MultiDiGraph()
        company_id = add_company_node(graph, {"symbol": "BEL"})
        document_id, _ = add_source_archive_nodes(
            graph,
            company_id,
            "BEL",
            [{
                "sha256": "b" * 64,
                "document_url": "https://example.test/bel.pdf",
            }],
            [],
        )

        source_document_id = next(
            node_id for node_id, data in graph.nodes(data=True)
            if data["node_type"] == "source_document"
        )
        page_id = add_source_page_node(
            graph, "BEL", source_document_id, 42, "pdf_page_index"
        )

        self.assertIsNotNone(page_id)
        self.assertEqual(graph.nodes[page_id]["page_number"], 42)
        self.assertTrue(
            any(
                source == page_id and target == source_document_id
                and data.get("relationship") == "page_of_document"
                for source, target, data in graph.edges(data=True)
            )
        )


if __name__ == "__main__":
    unittest.main()
