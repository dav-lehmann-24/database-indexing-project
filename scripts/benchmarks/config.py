from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = PROJECT_ROOT / "results"
ENV_FILE = PROJECT_ROOT / ".env"

MONGO_HOST = "localhost"
MONGO_PORT = 27017
MONGO_DATABASE = "indexing_benchmark"
MONGO_COLLECTION = "persons"
NEO4J_URI = "bolt://localhost:7687"
NEO4J_DATABASE = "neo4j"
NEO4J_LABEL = "BenchmarkPerson"

WARMUPS = 5
REPETITIONS = 30
BATCH_SIZE = 1000