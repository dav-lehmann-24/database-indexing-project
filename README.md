# Impact of Indexing on NoSQL Query Performance

An experimental comparison of MongoDB and Neo4j, developed for the **Databases II** course (Computer Science, Semester 5, 2026).

This project investigates how secondary indexes affect query performance across different dataset sizes and query types. Both databases use the same synthetic person records and comparable property-based queries. The repository accompanies the seminar paper _Impact of Indexing on NoSQL Query Performance: An Experimental Study of MongoDB and Neo4j_.

## Research question

> To what extent does indexing improve query performance in MongoDB and Neo4j, and how does its effectiveness depend on dataset size and query type?

## Experimental design

- **Databases:** MongoDB (document-oriented) and Neo4j (graph-oriented).
- **Dataset sizes:** 1,000, 10,000, 100,000 and 1,000,000 person records.
- **Data generation:** synthetic records generated with Faker and random seed `42`; unique email addresses. Neo4j stores the records as nodes without relationships.
- **Index configurations:** without and with the relevant secondary index; default database indexes are retained.
- **Execution orders:** baseline-first and indexed-first.
- **Per experimental phase:** 5 warm-up executions, 30 timed executions and 1 separate profiling execution.
- **Final dataset:** 8 benchmark runs, 4,800 latency measurements, 800 warm-up executions and 160 execution plans.

Latency is measured using Python's `perf_counter_ns()` and includes query execution, data transfer and complete consumption of the result set. Index creation and profiling are excluded from the timed measurements. No index hints are applied.

For each database, dataset size, query scenario and index condition, the 30 measurements from each execution order are pooled into 60 observations. The primary metric is median end-to-end latency.

**Speedup = median latency without index / median latency with index.** Values above 1 indicate a reduction in median latency; values below 1 indicate an increase.

### Query scenarios

| ID  | Query type | Predicate / operation                                   | Indexed fields |
| --- | ---------- | ------------------------------------------------------- | -------------- |
| E1  | Equality   | `email = person500@example.com`                         | `email`        |
| E2  | Equality   | `city = Berlin`                                         | `city`         |
| E3  | Range      | `50000 <= salary <= 60000`                              | `salary`       |
| E4  | Combined   | `city = Berlin AND age > 40`                            | `city`, `age`  |
| E5  | Sorting    | First 100 records ordered by non-null salary, ascending | `salary`       |

MongoDB uses ascending indexes and Neo4j uses range indexes. E4 uses a compound index; the remaining scenarios use single-property indexes.

### Experimental environment

| Component                   | Configuration                                  |
| --------------------------- | ---------------------------------------------- |
| Host                        | Windows 11, AMD Ryzen 7 5800X, 32 GB RAM       |
| MongoDB                     | 8.0.32                                         |
| Neo4j                       | 2026.09.0 Community                            |
| Python                      | 3.13.14                                        |
| PyMongo                     | 4.20.2                                         |
| Neo4j Python driver         | 6.4.1                                          |
| Docker resource limits      | 4 CPUs and 6 GiB memory per database container |
| MongoDB WiredTiger cache    | 2 GiB                                          |
| Neo4j JVM heap / page cache | 2 GiB each                                     |
| Driver batch / fetch size   | 1,000 records                                  |

These are the settings used for the reported experiments, rather than minimum system requirements.

## Key results

The following speedup factors were obtained at a dataset size of one million records, using the pooled medians from both execution orders.

| Experiment          | MongoDB |   Neo4j |
| ------------------- | ------: | ------: |
| E1 – Email equality | 290.36× | 119.91× |
| E2 – City equality  |   1.04× |   1.02× |
| E3 – Salary range   |   1.62× |   1.11× |
| E4 – Combined query |   1.01× |   1.16× |
| E5 – Salary top 100 | 347.12× |  34.69× |

The largest observed improvements occurred for highly selective equality searches and index-supported top-100 sorting. Queries returning a substantial fraction of the dataset benefited less. Across the 40 database–dataset–query combinations, 36 had a speedup above 1 and four had a speedup below 1. All 80 indexed profiling executions used an index.

The results are descriptive and specific to the tested workloads and environment. They do not establish the general superiority of either database system.

See the [speedup scaling figure](docs/paper/figures/speedup_scaling.pdf) and the [selectivity analysis](docs/paper/figures/selectivity_speedup.pdf) for additional comparisons.

## Project structure

```text
.
├── compose.yaml                 # Database containers
├── .env.example                 # Local environment template
├── requirements.txt             # Python dependencies
├── requirements-lock.txt        # Pinned dependency versions
├── scripts/
│   ├── connect/                 # Database connection helpers
│   ├── data/                    # Dataset generation, import and reset
│   ├── benchmarks/
│   │   ├── config.py
│   │   ├── queries.py
│   │   ├── benchmark_mongodb.py
│   │   ├── benchmark_neo4j.py
│   │   └── run_all.py
│   └── analysis/
│       ├── analyze_results.py
│       └── generate_plots.py
├── data/                        # Local generated datasets
├── results/                     # Original benchmark runs
│   └── analysis/                # Derived statistics (generated)
└── docs/
    └── paper/
        └── figures/             # Figures for the seminar paper
```

Generated datasets and local credentials are not required to reproduce the statistical analysis from the original measurement files.

## Getting started

### 1. Set up the environment

Install Git, Docker with Docker Compose, and Python (3.13.14 for the original environment). Clone the repository and open its root directory:

```bash
git clone https://github.com/dav-lehmann-24/database-indexing-project.git
cd database-indexing-project
python -m venv .venv
```

Activate the virtual environment (Windows PowerShell):

```powershell
.\.venv\Scripts\Activate.ps1
```

Alternatively, in Git Bash on Windows:

```bash
source .venv/Scripts/activate
```

Install the pinned dependencies:

```bash
python -m pip install -r requirements-lock.txt
```

### 2. Start the databases

Copy `.env.example` to `.env` and set your local credentials. The benchmark scripts expect `MONGO_ROOT_USERNAME`, `MONGO_ROOT_PASSWORD`, `NEO4J_USERNAME` and `NEO4J_PASSWORD`. Do not commit `.env` or any real credentials.

```bash
docker compose up -d
docker compose ps
```

Wait until both databases are ready. The benchmark configuration uses MongoDB at `localhost:27017` (`indexing_benchmark.persons`) and Neo4j at `bolt://localhost:7687` (database `neo4j`, label `BenchmarkPerson`).

### 3. Generate and import a dataset

Use the scripts in `scripts/data/` to generate the required synthetic records and import the same dataset into both databases:

- `generate_data.py` — generate synthetic person records.
- `import_mongodb.py` — import the records into MongoDB.
- `import_neo4j.py` — import the records into Neo4j.
- `reset_databases.py` — reset the local benchmark databases when required.

Check the data scripts for their arguments before running them. For each dataset size, ensure both databases contain exactly the expected number of benchmark records and no additional benchmark indexes. Do not mix records from different dataset sizes. Only reset dedicated benchmark databases, never databases containing other data.

### 4. Run the benchmarks

Run the following commands from the project root after importing 1,000 records into both databases:

```bash
# Baseline-first execution order
python scripts/benchmarks/run_all.py --count 1000

# Indexed-first execution order
python scripts/benchmarks/run_all.py --count 1000 --indexed-first
```

Repeat both execution orders for `10000`, `100000` and `1000000`, importing the corresponding dataset into both databases before benchmarking each size. The `--count` parameter specifies the expected number of already imported records; it does not generate or import data.

A smaller diagnostic run can be performed using:

```bash
python scripts/benchmarks/run_all.py --count 1000 --database mongodb --query E1
```

Use `python scripts/benchmarks/run_all.py --help` for all available arguments. The defaults are both databases, all five queries, five warm-ups and 30 measured repetitions.

Each run creates a timestamped directory under `results/` containing:

| File               | Contents                                              |
| ------------------ | ----------------------------------------------------- |
| `measurements.csv` | Individual query latencies and result counts          |
| `summary.csv`      | Per-phase statistics and internal profiling metrics   |
| `metadata.json`    | Run settings, software versions and completion status |
| `plans/*.json`     | Execution plans and associated profiling metrics      |

## Reproduce the analysis

The statistical analysis and plotting scripts can run directly on the original benchmark results **without starting MongoDB or Neo4j**. After installing the Python dependencies, execute:

```bash
python scripts/analysis/analyze_results.py
python scripts/analysis/generate_plots.py
```

The analysis script uses an explicit allowlist (`FINAL_RUNS`) of the eight original benchmark directories. These are the final runs used in the paper, not pilot runs. New benchmark runs are not automatically included; update the allowlist and expected design if analyzing a new experimental campaign.

The analysis validates result counts, measurement counts, run settings and stored profiling metrics. It produces CSV files in `results/analysis/` and a JSON validation report.

| Output                    | Description                                                            |
| ------------------------- | ---------------------------------------------------------------------- |
| `combined_results.csv`    | All original latency measurements with run and execution-order labels  |
| `statistics.csv`          | Pooled descriptive latency statistics                                  |
| `statistics_by_order.csv` | Statistics separated by execution order                                |
| `speedup.csv`             | Speedup factors and percentage latency reductions                      |
| `speedup_by_order.csv`    | Speedup factors separated by execution order                           |
| `internal_metrics.csv`    | MongoDB documents examined and Neo4j database hits, by execution order |
| `run_summaries.csv`       | Original per-phase summary rows                                        |
| `measured_runtime.csv`    | Sum of timed query latencies, excluding setup and other overhead       |
| `validation.json`         | Validation results and original run metadata                           |

The plotting script generates nine vector PDF figures in `docs/paper/figures/`, covering latency scaling, speedup, latency distributions, internal operations, selectivity and execution-order comparison. E5 is excluded from the selectivity plot because its returned result count is capped by `LIMIT`.

## Scope and limitations

The investigation focuses on read-only, property-based queries against synthetic datasets with fixed query parameters. It does not evaluate graph traversals, write performance, index maintenance costs or concurrent workloads. Measurements follow warm-up executions rather than controlled cold-cache conditions. Repeated observations within two benchmark runs per dataset size are not independent experimental replications.

MongoDB's examined documents and Neo4j's database hits are interpreted within their respective database systems, not as directly equivalent metrics. Matching result counts establish comparable result cardinalities, not necessarily identical returned records (for example, when salaries tie in E5).

## Author and academic context

**David Lehmann** — Computer Science, Semester 5 (2026)  
Course: Databases II

Seminar paper: _Impact of Indexing on NoSQL Query Performance: An Experimental Study of MongoDB and Neo4j_.
