import argparse
import json
import os

from itertools import batched
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase


PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env")

BATCH_SIZE = 1000


def import_data(file_path: Path):
    with GraphDatabase.driver(
        "bolt://localhost:7687",
        auth=(
            os.environ["NEO4J_USERNAME"],
            os.environ["NEO4J_PASSWORD"]
        )
    ) as driver:

        driver.verify_connectivity()

        total = 0

        with driver.session(database="neo4j") as session:

            existing = session.run(
                """
                MATCH (p:BenchmarkPerson)
                RETURN count(p) AS count
                """
            ).single()["count"]

            if existing > 0:
                raise RuntimeError(
                    "Benchmark nodes already exist."
                )

            with file_path.open("r", encoding="utf-8") as file:
                records = (json.loads(line) for line in file)

                for batch in batched(records, BATCH_SIZE):
                    session.run(
                        """
                        UNWIND $persons AS person
                        CREATE (p:BenchmarkPerson)
                        SET p = person
                        """,
                        persons=list(batch)
                    ).consume()

                    total += len(batch)

        print(f"Imported {total:,} nodes into Neo4j.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)

    args = parser.parse_args()

    import_data(args.file)