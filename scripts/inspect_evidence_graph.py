
from pprint import pprint

from database.mongodb import connect_to_mongodb


def main():
    client, db = connect_to_mongodb()

    try:
        report = db["intelligence_reports"].find_one({
            "report_type": "evidence_graph",
            "analysis_version": "1.0.0",
        })

        if not report:
            print("Evidence Graph report not found.")
            return

        print("\n========== EVIDENCE GRAPH VERIFICATION ==========")

        print("\n1. SUMMARY")
        pprint(report.get("summary"), sort_dicts=False)

        print("\n2. NODE TYPES")
        pprint(report.get("node_type_counts"), sort_dicts=False)

        print("\n3. RELATIONSHIP TYPES")
        pprint(
            report.get("relationship_counts"),
            sort_dicts=False
        )

        nodes = report.get("nodes", [])
        edges = report.get("edges", [])

        print("\n4. SAMPLE NODES")
        for node in nodes[:8]:
            pprint(node, sort_dicts=False)

        print("\n5. SAMPLE RELATIONSHIPS")
        for edge in edges[:8]:
            pprint(edge, sort_dicts=False)

        print("\n6. SOURCE TRACEABILITY CHECK")

        documents = {
            node["node_id"]: node
            for node in nodes
            if node.get("node_type") == "source_document"
        }

        source_edges = [
            edge for edge in edges
            if edge.get("relationship") in [
                "supported_by",
                "sourced_from",
                "supported_by_source",
            ]
        ]

        traceable = 0

        for edge in source_edges:
            document = documents.get(edge.get("target"))

            if document and document.get("document_url"):
                traceable += 1

        print("Source relationships:", len(source_edges))
        print("Relationships linked to document URLs:", traceable)

        print("\n7. REPORT COUNT")
        print(
            db["intelligence_reports"].count_documents({
                "report_type": "evidence_graph",
                "analysis_version": "1.0.0",
            })
        )

        print("\n========== VERIFICATION COMPLETED ==========")

    finally:
        client.close()


if __name__ == "__main__":
    main()
