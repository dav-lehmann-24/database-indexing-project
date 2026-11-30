import argparse
import os

from pathlib import Path
from dotenv import load_dotenv
from pymongo import MongoClient
from neo4j import GraphDatabase


PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env")

BATCH_SIZE = 10000


def reset_databases():
    with MongoClient(
        host="localhost",
        port=27017,
        username=os.environ["MONGO_ROOT_USERNAME"],
        password=os.environ["MONGO_ROOT_PASSWORD"],
        authSource="admin",
        serverSelectionTimeoutMS=10000
    ) as client, GraphDatabase.driver(
        "bolt://localhost:7687",
        auth=(
            os.environ["NEO4J_USERNAME"],
            os.environ["NEO4J_PASSWORD"]
        )
    ) as driver:

        client.admin.command("ping")
        driver.verify_connectivity()

        collection = client["indexing_benchmark"]["persons"]

        count = collection.count_documents({})
        collection.drop()

        print(f"MongoDB: Removed {count:,} documents.")

        total = 0

        with driver.session(database="neo4j") as session:
            while True:
                result = session.run(
                    """
                    MATCH (p:BenchmarkPerson)
                    WITH p LIMIT $batch_size
                    DELETE p
                    RETURN count(*) AS deleted
                    """,
                    batch_size=BATCH_SIZE
                )

                deleted = result.single()["deleted"]
                total += deleted

                if deleted == 0:
                    break

        print(f"Neo4j: Removed {total:,} nodes.")

    print("Database reset completed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Delete benchmark data from both databases."
    )

    parser.add_argument("--confirm", action="store_true")

    args = parser.parse_args()

    if not args.confirm:
        parser.error("Use --confirm to delete benchmark data.")

    reset_databases()
