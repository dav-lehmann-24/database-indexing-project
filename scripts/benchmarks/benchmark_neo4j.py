import os
import config

from contextlib import contextmanager
from neo4j import GraphDatabase


def walk_profile(node):
    yield node
    for child in node.get("children", []):
        yield from walk_profile(child)


class Neo4jBenchmark:
    name = "neo4j"

    def __init__(self, session, version):
        self.session = session
        self.version = version

    def count(self):
        return self.session.run(
            f"MATCH (p:{config.NEO4J_LABEL}) RETURN count(p) AS n"
        ).single(strict=True)["n"]

    def check_baseline(self):
        rows = self.session.run("""
            SHOW INDEXES YIELD name, type, entityType, labelsOrTypes
            RETURN name, type, entityType, labelsOrTypes
        """)
        extra = [r["name"] for r in rows
                 if r["type"] != "LOOKUP" and r["entityType"] == "NODE"
                 and config.NEO4J_LABEL in (r["labelsOrTypes"] or [])]
        if extra:
            raise RuntimeError(f"Neo4j: unexpected indexes: {extra}. Remove them manually.")

    def create_index(self, experiment):
        # Identifiers come exclusively from our static query definitions.
        fields = ", ".join(f"p.{f}" for f in experiment.fields)
        self.session.run(
            f"CREATE RANGE INDEX {experiment.index_name} "
            f"FOR (p:{config.NEO4J_LABEL}) ON ({fields})"
        ).consume()

    def await_index(self, experiment):
        self.session.run("CALL db.awaitIndex($name, 600)",
                         name=experiment.index_name).consume()

    def drop_index(self, experiment):
        self.session.run(f"DROP INDEX {experiment.index_name} IF EXISTS").consume()

    def execute(self, experiment):
        result = self.session.run(experiment.cypher, experiment.params)
        count = sum(1 for _ in result)
        result.consume()
        return count

    def profile(self, experiment):
        result = self.session.run("PROFILE " + experiment.cypher, experiment.params)
        count = sum(1 for _ in result)
        summary = result.consume()
        raw = summary.profile
        if raw is None:
            raise RuntimeError("Neo4j did not return a PROFILE tree.")
        nodes = list(walk_profile(raw))
        operators = [n.get("operatorType", "") for n in nodes]
        hits = [n["dbHits"] for n in nodes if n.get("dbHits") is not None]
        return {
            "operators": operators,
            "index_used": any("NodeIndex" in op or "NodeUniqueIndex" in op for op in operators),
            "db_hits": sum(hits) if hits else None,
            "result_count": count,
        }, raw


@contextmanager
def connect():
    with GraphDatabase.driver(config.NEO4J_URI,
                              auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"])) as driver:
        driver.verify_connectivity()
        version = driver.get_server_info().agent
        with driver.session(database=config.NEO4J_DATABASE,
                            fetch_size=config.BATCH_SIZE) as session:
            yield Neo4jBenchmark(session, version)
