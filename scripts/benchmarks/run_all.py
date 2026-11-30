import argparse
import csv
import json
import platform
import statistics
import config

from datetime import datetime, timezone
from importlib.metadata import version
from time import perf_counter_ns
from dotenv import load_dotenv
from queries import EXPERIMENTS


RAW_FIELDS = ["database", "dataset_size", "experiment", "query_name", "condition",
              "repetition", "elapsed_ns", "latency_ms", "result_count"]
SUMMARY_FIELDS = ["database", "dataset_size", "experiment", "query_name", "condition",
                  "median_ms", "mean_ms", "stdev_ms", "result_count", "index_used",
                  "operators", "docs_examined", "keys_examined", "db_hits", "profile_server_ms"]


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")


def measure_phase(backend, experiment, condition, args, folder, raw_writer, summary_writer):
    for _ in range(args.warmups):
        backend.execute(experiment)

    samples, counts = [], set()
    base = {"database": backend.name, "dataset_size": args.count,
            "experiment": experiment.id, "query_name": experiment.name,
            "condition": condition}

    for i in range(1, args.repetitions + 1):
        start = perf_counter_ns()
        count = backend.execute(experiment)
        elapsed = perf_counter_ns() - start
        ms = elapsed / 1_000_000
        samples.append(ms)
        counts.add(count)
        raw_writer.writerow({**base, "repetition": i, "elapsed_ns": elapsed,
                             "latency_ms": ms, "result_count": count})

    # Profiling is deliberately outside the timed queries
    metrics, raw_plan = backend.profile(experiment)
    if len(counts) != 1 or metrics["result_count"] not in counts:
        raise RuntimeError(f"Inconsistent result counts: {backend.name} {experiment.id}")
    count = counts.pop()
    if experiment.id == "E1" and count != 1:
        raise RuntimeError("E1 must return exactly one person.")
    if experiment.id == "E5" and count != 100:
        raise RuntimeError("E5 must return exactly 100 persons.")
    write_json(folder / "plans" / f"{backend.name}_{experiment.id}_{condition}.json",
               {"metrics": metrics, "plan": raw_plan})
    if condition == "without_index" and metrics["index_used"]:
        raise RuntimeError("Unexpected benchmark index in the baseline plan.")
    row = {**base, "median_ms": statistics.median(samples),
           "mean_ms": statistics.mean(samples), "stdev_ms": statistics.stdev(samples),
           **metrics, "operators": " | ".join(metrics["operators"])}
    summary_writer.writerow(row)
    print(f"  {condition:13} median={row['median_ms']:.4f} ms  "
          f"rows={count}  index_used={metrics['index_used']}", flush=True)
    if condition == "with_index" and not metrics["index_used"]:
        print("  Note: optimizer did not choose the available index.", flush=True)
    return count


def run_experiment(backend, experiment, args, folder, raw_writer, summary_writer):
    backend.check_baseline()
    counts = {}
    conditions = ["without_index", "with_index"]
    if args.indexed_first:
        conditions.reverse()
    print(f"{backend.name} / {experiment.id} / {experiment.name}", flush=True)
    for condition in conditions:
        if condition == "with_index":
            backend.create_index(experiment)
            try:
                backend.await_index(experiment)
                counts[condition] = measure_phase(backend, experiment, condition, args,
                                                  folder, raw_writer, summary_writer)
            finally:
                backend.drop_index(experiment)
        else:
            backend.check_baseline()
            counts[condition] = measure_phase(backend, experiment, condition, args,
                                              folder, raw_writer, summary_writer)
    if counts["without_index"] != counts["with_index"]:
        raise RuntimeError(f"Different result counts for {backend.name} {experiment.id}")
    backend.check_baseline()
    return counts["without_index"]


def main():
    parser = argparse.ArgumentParser(description="Benchmark NoSQL queries with and without indexes.")
    parser.add_argument("--count", type=int, default=1000, help="Expected number of imported persons")
    parser.add_argument("--database", choices=["both", "mongodb", "neo4j"], default="both")
    parser.add_argument("--query", choices=["all"] + [e.id for e in EXPERIMENTS], default="all")
    parser.add_argument("--warmups", type=int, default=config.WARMUPS)
    parser.add_argument("--repetitions", type=int, default=config.REPETITIONS)
    parser.add_argument("--indexed-first", action="store_true", help="Reverse phase order")
    args = parser.parse_args()
    if args.count < 500 or args.warmups < 0 or args.repetitions < 2:
        parser.error("count >= 500, warmups >= 0 and repetitions >= 2 required")

    load_dotenv(config.ENV_FILE)
    backends = []
    if args.database in ("both", "mongodb"):
        from benchmark_mongodb import connect
        backends.append(connect)
    if args.database in ("both", "neo4j"):
        from benchmark_neo4j import connect
        backends.append(connect)
    experiments = [e for e in EXPERIMENTS if args.query in ("all", e.id)]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    folder = config.RESULTS_DIR / f"run_{args.count}_{stamp}"
    (folder / "plans").mkdir(parents=True)
    metadata = {"started_utc": stamp, "status": "running", "settings": vars(args),
                "platform": platform.platform(), "python": platform.python_version(),
                "drivers": {p: version(p) for p in ("pymongo", "neo4j")},
                "batch_size": config.BATCH_SIZE, "database_versions": {}}
    write_json(folder / "metadata.json", metadata)
    reference_counts = {}
    try:
        with (folder / "measurements.csv").open("w", newline="", encoding="utf-8") as raw_file, \
             (folder / "summary.csv").open("w", newline="", encoding="utf-8") as summary_file:
            raw_writer = csv.DictWriter(raw_file, fieldnames=RAW_FIELDS)
            summary_writer = csv.DictWriter(summary_file, fieldnames=SUMMARY_FIELDS)
            raw_writer.writeheader()
            summary_writer.writeheader()
            for connect in backends:
                with connect() as backend:
                    metadata["database_versions"][backend.name] = backend.version
                    write_json(folder / "metadata.json", metadata)
                    actual = backend.count()
                    if actual != args.count:
                        raise RuntimeError(f"{backend.name}: expected {args.count}, found {actual} persons")
                    for experiment in experiments:
                        count = run_experiment(backend, experiment, args, folder,
                                               raw_writer, summary_writer)
                        if reference_counts.setdefault(experiment.id, count) != count:
                            raise RuntimeError(f"Different result counts between databases: {experiment.id}")
                        raw_file.flush()
                        summary_file.flush()
        metadata["status"] = "complete"
    finally:
        if metadata["status"] != "complete":
            metadata["status"] = "incomplete"
        write_json(folder / "metadata.json", metadata)
        print(f"Results: {folder}", flush=True)


if __name__ == "__main__":
    main()