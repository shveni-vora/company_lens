
import hashlib
from datetime import datetime, timezone

import networkx as nx

from database.mongodb import connect_to_mongodb
from database.project_scope import PROJECT_SCOPE_ID, get_project_companies


ANALYSIS_VERSION = "1.0.0"
REPORT_TYPE = "evidence_graph"


def make_id(*parts):
    """Create a stable, deterministic graph node identifier."""
    raw = "|".join(str(part) for part in parts)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]
    return digest


def add_node(graph, node_id, node_type, **attributes):
    """Add a node with a consistent type attribute."""
    graph.add_node(
        node_id,
        node_type=node_type,
        **attributes
    )


def add_edge(graph, source, target, relationship, **attributes):
    """Add a directed, labelled relationship."""
    graph.add_edge(
        source,
        target,
        relationship=relationship,
        **attributes
    )


def add_document_node(graph, company_symbol, document_url,
                      document_sha256, document_title=None):
    """Create or reuse a source-document node."""
    document_id = make_id(
        "document",
        company_symbol,
        document_sha256 or document_url
    )

    add_node(
        graph,
        document_id,
        "source_document",
        company_symbol=company_symbol,
        document_title=document_title or "Source document",
        document_url=document_url,
        document_sha256=document_sha256,
    )

    return document_id


def add_company_node(graph, company):
    symbol = company.get("symbol")

    company_id = make_id("company", symbol)

    add_node(
        graph,
        company_id,
        "company",
        company_symbol=symbol,
        company_name=(
            company.get("company_name")
            or company.get("name")
            or symbol
        ),
    )

    return company_id


def add_financial_nodes(graph, company_id, records):
    observation_ids = {}

    for record in records:
        symbol = record.get("company_symbol")
        metric = record.get("metric")
        period = record.get("period_label")
        consolidation = record.get("consolidation")

        observation_id = make_id(
            "financial_metric",
            symbol,
            metric,
            period,
            consolidation,
            record.get("document_sha256"),
        )

        add_node(
            graph,
            observation_id,
            "financial_metric",
            company_symbol=symbol,
            metric=metric,
            period=period,
            metric_value=record.get("metric_value"),
            unit=record.get("unit"),
            consolidation=consolidation,
            validation_status=record.get("validation_status"),
            source_excerpt=record.get("source_excerpt"),
            pdf_page_index=record.get("page_number"),
            pdf_page_reference=record.get("page_number"),
            page_number_convention=record.get("page_number_convention"),
            printed_page_number=record.get("printed_page_number"),
        )

        add_edge(
            graph,
            company_id,
            observation_id,
            "has_financial_metric",
        )

        document_id = add_document_node(
            graph,
            symbol,
            record.get("document_url"),
            record.get("document_sha256"),
            record.get("document_title"),
        )

        add_edge(
            graph,
            observation_id,
            document_id,
            "supported_by",
            pdf_page_index=record.get("page_number"),
            pdf_page_reference=record.get("page_number"),
            page_number_convention=record.get("page_number_convention"),
            printed_page_number=record.get("printed_page_number"),
        )

        observation_ids.setdefault(metric, []).append(
            observation_id
        )

    return observation_ids


def add_strategic_nodes(graph, company_id, reports):
    evidence_count = 0

    for report in reports:
        symbol = report.get("company_symbol")
        comparison_period = report.get("comparison_period")

        for finding in report.get("findings", []):
            category = finding.get("category")

            theme_id = make_id(
                "strategic_theme",
                symbol,
                category,
            )

            add_node(
                graph,
                theme_id,
                "strategic_theme",
                company_symbol=symbol,
                category=category,
                classification=finding.get("classification"),
                comparison_period=comparison_period,
                analysis_version=report.get("analysis_version"),
            )

            add_edge(
                graph,
                company_id,
                theme_id,
                "has_strategic_theme",
            )

            for evidence_period in [
                "previous_evidence",
                "current_evidence",
            ]:
                evidence_items = finding.get(
                    evidence_period, []
                )

                for evidence in evidence_items:
                    document_url = evidence.get("document_url")
                    document_hash = evidence.get(
                        "document_sha256"
                    )
                    pdf_page = evidence.get(
                        "pdf_page_number"
                    )

                    evidence_id = make_id(
                        "strategic_evidence",
                        symbol,
                        category,
                        document_hash,
                        pdf_page,
                        evidence_period,
                    )

                    excerpts = evidence.get(
                        "source_excerpts", []
                    )

                    add_node(
                        graph,
                        evidence_id,
                        "strategic_evidence",
                        company_symbol=symbol,
                        category=category,
                        evidence_period=evidence_period,
                        financial_year=evidence.get(
                            "financial_year"
                        ),
                        evidence_strength=evidence.get(
                            "evidence_strength"
                        ),
                        relevance_score=evidence.get(
                            "relevance_score"
                        ),
                        matched_terms=evidence.get(
                            "matched_terms", []
                        ),
                        source_excerpts=excerpts,
                        pdf_page_number=pdf_page,
                        page_region=evidence.get(
                            "pdf_page_region"
                        ),
                        evidence_method=evidence.get(
                            "evidence_method"
                        ),
                    )

                    add_edge(
                        graph,
                        theme_id,
                        evidence_id,
                        "supported_by_evidence",
                    )

                    document_id = add_document_node(
                        graph,
                        symbol,
                        document_url,
                        document_hash,
                        evidence.get("document_title"),
                    )

                    add_edge(
                        graph,
                        evidence_id,
                        document_id,
                        "sourced_from",
                        pdf_page_number=pdf_page,
                        page_number_convention=evidence.get(
                            "page_number_convention"
                        ),
                    )

                    evidence_count += 1

    return evidence_count


def add_anomaly_nodes(
    graph,
    company_id,
    anomaly_report,
    observation_ids,
):
    if not anomaly_report:
        return 0

    findings = anomaly_report.get("findings", [])

    for finding in findings:
        symbol = anomaly_report.get("company_symbol")
        finding_id = finding.get("finding_id")

        anomaly_node_id = make_id(
            "anomaly",
            symbol,
            finding_id,
        )

        add_node(
            graph,
            anomaly_node_id,
            "financial_anomaly",
            company_symbol=symbol,
            finding_id=finding_id,
            category=finding.get("category"),
            severity=finding.get("severity"),
            title=finding.get("title"),
            observation=finding.get("observation"),
            interpretation=finding.get("interpretation"),
            status=finding.get("status"),
            indicator_values=finding.get(
                "indicator_values", {}
            ),
        )

        add_edge(
            graph,
            company_id,
            anomaly_node_id,
            "has_anomaly_finding",
        )

        for metric in finding.get("metrics", []):
            for observation_id in observation_ids.get(
                metric, []
            ):
                add_edge(
    graph,
    anomaly_node_id,
    observation_id,
    "concerns_metric",
)

        for evidence_index, evidence in enumerate(
            finding.get("evidence", [])
        ):
            document_id = add_document_node(
                graph,
                symbol,
                evidence.get("source_url"),
                evidence.get("document_sha256"),
                evidence.get("document_title"),
            )

            add_edge(
                graph,
                anomaly_node_id,
                document_id,
                "supported_by_source",
                metric=evidence.get("metric"),
                period=evidence.get("period"),
                pdf_page_index=evidence.get(
                    "pdf_page_index"
                ),
                printed_page_number=evidence.get(
                    "printed_page_number"
                ),
                source_excerpt=evidence.get(
                    "source_excerpt"
                ),
                validation_status=evidence.get(
                    "validation_status"
                ),
            )

    return len(findings)


def serialize_graph(graph):
    """Convert NetworkX graph into MongoDB-friendly structures."""
    nodes = []

    for node_id, attributes in graph.nodes(data=True):
        nodes.append({
            "node_id": node_id,
            **attributes,
        })

    edges = []

    for source, target, key, attributes in graph.edges(
        keys=True,
        data=True
    ):
        edges.append({
            "source": source,
            "target": target,
            "edge_key": str(key),
            **attributes,
        })

    return nodes, edges


def generate_evidence_graph(db=None, persist=True):
    """Build the evidence graph, optionally persisting it.

    Supplying db with persist=False supports read-only dashboard rendering.
    """
    client = None
    if db is None:
        client, db = connect_to_mongodb()

    try:
        print("\n========== COMPANY EVIDENCE GRAPH ==========")

        graph = nx.MultiDiGraph()

        companies = get_project_companies(db)
        project_symbols = [item["symbol"] for item in companies if item.get("symbol")]

        financial_records = list(
            db["financial_data"].find({
                "company_symbol": {"$in": project_symbols},
                "validation_status": "validated",
                "consolidation": "consolidated",
                "superseded_at": {"$exists": False},
            })
        )

        strategic_reports = list(
            db["intelligence_reports"].find({
                "report_type": "strategic_change_tracker",
                "report_status": "completed",
                "analysis_version": "1.3.0",
                "company_symbol": {"$in": project_symbols},
            })
        )

        anomaly_reports = list(
            db["intelligence_reports"].find({
                "report_type": "financial_anomaly_detection",
                "company_symbol": {"$in": project_symbols},
            }).sort("generated_at", -1)
        )

        print("Registered companies:", len(companies))
        print("Validated financial records:", len(financial_records))
        print("Accepted strategic reports:", len(strategic_reports))
        print("Anomaly reports:", len(anomaly_reports))

        financial_by_company = {}
        strategic_by_company = {}
        anomaly_by_company = {}

        for record in financial_records:
            financial_by_company.setdefault(
                record.get("company_symbol"), []
            ).append(record)

        for report in strategic_reports:
            strategic_by_company.setdefault(
                report.get("company_symbol"), []
            ).append(report)

        for report in anomaly_reports:
            symbol = report.get("company_symbol")
            if symbol and symbol not in anomaly_by_company:
                anomaly_by_company[symbol] = report

        companies_with_evidence = 0
        total_financial_nodes = 0
        total_strategic_evidence = 0
        total_anomaly_findings = 0

        for company in companies:
            symbol = company.get("symbol")

            company_financial = financial_by_company.get(
                symbol, []
            )
            company_strategic = strategic_by_company.get(
                symbol, []
            )
            company_anomaly = anomaly_by_company.get(symbol)

            if not (
                company_financial
                or company_strategic
                or company_anomaly
            ):
                continue

            company_id = add_company_node(graph, company)
            companies_with_evidence += 1

            observation_ids = add_financial_nodes(
                graph,
                company_id,
                company_financial,
            )

            total_financial_nodes += len(
                observation_ids
            )

            total_strategic_evidence += add_strategic_nodes(
                graph,
                company_id,
                company_strategic,
            )

            total_anomaly_findings += add_anomaly_nodes(
                graph,
                company_id,
                company_anomaly,
                observation_ids,
            )

        nodes, edges = serialize_graph(graph)

        node_type_counts = {}
        for node in nodes:
            node_type = node.get("node_type")
            node_type_counts[node_type] = (
                node_type_counts.get(node_type, 0) + 1
            )

        relationship_counts = {}
        for edge in edges:
            relationship = edge.get("relationship")
            relationship_counts[relationship] = (
                relationship_counts.get(relationship, 0) + 1
            )

        report = {
            "report_type": REPORT_TYPE,
            "analysis_version": ANALYSIS_VERSION,
            "report_status": "completed",
            "generated_at": datetime.now(timezone.utc),
            "graph_type": "directed_multigraph",
            "scope": PROJECT_SCOPE_ID,
            "project_scope": {
                "registered_company_count": len(companies),
                "company_symbols": project_symbols,
            },
            "summary": {
                "registered_companies": len(companies),
                "total_nodes": len(nodes),
                "total_edges": len(edges),
                "companies_with_evidence": companies_with_evidence,
                "nodes": len(nodes),
                "edges": len(edges),
                "financial_metric_types": total_financial_nodes,
                "strategic_evidence_records": (
                    total_strategic_evidence
                ),
                "anomaly_findings": total_anomaly_findings,
            },
            "node_type_counts": node_type_counts,
            "relationship_counts": relationship_counts,
            "nodes": nodes,
            "edges": edges,
            "limitations": [
                "The graph only includes companies with processed evidence.",
                "Only validated consolidated financial records are included.",
                "Strategic evidence inherits the limitations of "
                "Strategic Change Tracker v1.3.0.",
                "Graph relationships represent documented associations, "
                "not proof of causation.",
                "Current coverage is limited to available source records.",
            ],
        }

        if persist:
            db["intelligence_reports"].replace_one(
                {
                    "report_type": REPORT_TYPE,
                    "analysis_version": ANALYSIS_VERSION,
                    "scope": PROJECT_SCOPE_ID,
                },
                report,
                upsert=True,
            )

        print("\nGRAPH SUMMARY")
        print("Companies with evidence:", companies_with_evidence)
        print("Nodes:", len(nodes))
        print("Edges:", len(edges))
        print("Node types:", node_type_counts)
        print("Relationships:", relationship_counts)

        print("\nReport persisted successfully." if persist else "\nRead-only graph built successfully.")
        print("Report type:", REPORT_TYPE)
        print("Analysis version:", ANALYSIS_VERSION)

        print("\n========== EVIDENCE GRAPH COMPLETED ==========")
        return report

    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    generate_evidence_graph()
