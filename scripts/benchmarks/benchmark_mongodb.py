import os
import config

from contextlib import contextmanager
from pymongo import MongoClient


def walk_stages(value):
    """Find stages even when the planner uses a nested plan format."""
    if isinstance(value, dict):
        if "stage" in value:
            yield value
        for child in value.values():
            yield from walk_stages(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_stages(child)


class MongoBenchmark:
    name = "mongodb"

    def __init__(self, client):
        self.db = client[config.MONGO_DATABASE]
        self.collection = self.db[config.MONGO_COLLECTION]
        self.version = client.server_info()["version"]

    def count(self):
        return self.collection.count_documents({})

    def check_baseline(self):
        extra = [i["name"] for i in self.collection.list_indexes()
                 if i["name"] != "_id_"]
        if extra:
            raise RuntimeError(f"MongoDB: unexpected indexes: {extra}. Remove them manually.")

    def create_index(self, experiment):
        self.collection.create_index([(f, 1) for f in experiment.fields],
                                     name=experiment.index_name)

    def await_index(self, experiment):
        # create_index returns once the index build has completed.
        pass

    def drop_index(self, experiment):
        self.collection.drop_index(experiment.index_name)

    def execute(self, experiment):
        cursor = self.collection.find(experiment.mongo_filter, {"_id": 0})
        if experiment.sort_salary:
            cursor = cursor.sort("salary", 1)
        if experiment.limit:
            cursor = cursor.limit(experiment.limit)
        with cursor.batch_size(config.BATCH_SIZE) as cursor:
            return sum(1 for _ in cursor)

    def profile(self, experiment):
        command = {"find": config.MONGO_COLLECTION,
                   "filter": experiment.mongo_filter, "projection": {"_id": 0},
                   "batchSize": config.BATCH_SIZE}
        if experiment.sort_salary:
            command["sort"] = {"salary": 1}
        if experiment.limit:
            command["limit"] = experiment.limit
        raw = self.db.command("explain", command, verbosity="executionStats")
        stats = raw["executionStats"]
        stages = list(walk_stages(raw["queryPlanner"]["winningPlan"]))
        return {
            "operators": [s["stage"] for s in stages],
            "index_used": any(s.get("indexName") == experiment.index_name for s in stages),
            "docs_examined": stats["totalDocsExamined"],
            "keys_examined": stats["totalKeysExamined"],
            "profile_server_ms": stats["executionTimeMillis"],
            "result_count": stats["nReturned"],
        }, raw


@contextmanager
def connect():
    with MongoClient(host=config.MONGO_HOST, port=config.MONGO_PORT,
                     username=os.environ["MONGO_ROOT_USERNAME"],
                     password=os.environ["MONGO_ROOT_PASSWORD"],
                     authSource="admin", serverSelectionTimeoutMS=10000) as client:
        client.admin.command("ping")
        yield MongoBenchmark(client)