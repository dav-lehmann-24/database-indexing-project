import argparse
import json
import os

from itertools import batched
from pathlib import Path
from dotenv import load_dotenv
from pymongo import MongoClient


PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env")

BATCH_SIZE = 1000


def import_data(file_path: Path):
    with MongoClient(
        host="localhost",
        port=27017,
        username=os.environ["MONGO_ROOT_USERNAME"],
        password=os.environ["MONGO_ROOT_PASSWORD"],
        authSource="admin"
    ) as client:

        client.admin.command("ping")

        db = client["indexing_benchmark"]
        collection = db["persons"]

        if collection.count_documents({}) > 0:
            raise RuntimeError(
                "Benchmark collection is not empty."
            )

        total = 0

        with file_path.open("r", encoding="utf-8") as file:
            records = (json.loads(line) for line in file)

            for batch in batched(records, BATCH_SIZE):
                collection.insert_many(list(batch))
                total += len(batch)

        print(f"Imported {total:,} documents into MongoDB.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)

    args = parser.parse_args()

    import_data(args.file)