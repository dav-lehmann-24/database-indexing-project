import argparse
import json
import random
from pathlib import Path
from faker import Faker


PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = PROJECT_ROOT / "data" / "generated"

CITIES = [
    "Berlin",
    "Hamburg",
    "Munich",
    "Cologne",
    "Frankfurt",
    "Stuttgart",
    "Dresden",
    "Leipzig"
]

CITY_WEIGHTS = [30, 20, 15, 10, 10, 5, 5, 5]

OCCUPATIONS = [
    "Software Engineer",
    "Teacher",
    "Doctor",
    "Accountant",
    "Designer",
    "Data Analyst",
    "Project Manager",
    "Sales Manager"
]


def generate_data(count: int, seed: int):
    rng = random.Random(seed)

    fake = Faker("de_DE")
    fake.seed_instance(seed)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    output_file = OUTPUT_DIR / f"persons_{count}.jsonl"

    with output_file.open("w", encoding="utf-8") as file:
        for person_id in range(1, count + 1):
            person = {
                "person_id": person_id,
                "first_name": fake.first_name(),
                "last_name": fake.last_name(),
                "email": f"person{person_id}@example.com",
                "age": rng.randint(18, 80),
                "city": rng.choices(
                    CITIES,
                    weights=CITY_WEIGHTS,
                    k=1
                )[0],
                "occupation": rng.choice(OCCUPATIONS),
                "salary": rng.randint(25, 150) * 1000
            }

            file.write(
                json.dumps(person, ensure_ascii=False) + "\n"
            )

    print(f"Generated {count:,} persons.")
    print(f"Random seed: {seed}")
    print(f"Output: {output_file}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate benchmark datasets."
    )

    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=42)

    args = parser.parse_args()

    if args.count < 1:
        parser.error("--count must be positive")

    generate_data(args.count, args.seed)
