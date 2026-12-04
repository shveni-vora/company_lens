
from database.mongodb import connect_to_mongodb
from models.company import (
    create_company_document,
    validate_company
)


def add_company(
    company_name,
    symbol,
    sector="Unknown",
    industry="Unknown",
    cin=None,
    bse_code=None,
    website=None
):
    client, db = connect_to_mongodb()

    try:
        company = create_company_document(
            company_name=company_name,
            symbol=symbol,
            sector=sector,
            industry=industry,
            cin=cin,
            bse_code=bse_code,
            website=website
        )

        validate_company(company)

        result = db.companies.update_one(
            {"symbol": company["symbol"]},
            {"$set": company},
            upsert=True
        )

        if result.upserted_id:
            print(f"Company added: {company['company_name']}")
        else:
            print(f"Company updated: {company['company_name']}")

    finally:
        client.close()


if __name__ == "__main__":
    add_company(
        company_name="Reliance Industries Limited",
        symbol="RELIANCE",
        sector="Energy",
        industry="Diversified"
    )
