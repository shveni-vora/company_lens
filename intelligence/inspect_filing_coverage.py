
from database.mongodb import connect_to_mongodb

client, db = connect_to_mongodb()

try:
    print("\nFILING STATUS COUNTS:")
    status_counts = list(db.filings.aggregate([
        {
            "$group": {
                "_id": "$processing_status",
                "count": {"$sum": 1}
            }
        }
    ]))
    print(status_counts)

    print("\nDOCUMENT TYPE COUNTS:")
    type_counts = list(db.filings.aggregate([
        {
            "$group": {
                "_id": "$document_type",
                "count": {"$sum": 1}
            }
        }
    ]))
    print(type_counts)

    print("\nCOMPANY COVERAGE:")
    company_counts = list(db.filings.aggregate([
        {
            "$group": {
                "_id": "$company_symbol",
                "count": {"$sum": 1}
            }
        },
        {
            "$sort": {"count": -1}
        }
    ]))
    print(company_counts)

finally:
    client.close()
