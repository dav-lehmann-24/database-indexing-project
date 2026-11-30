from dataclasses import dataclass
from config import NEO4J_LABEL


@dataclass(frozen=True)
class Experiment:
    id: str
    name: str
    fields: tuple[str, ...]
    mongo_filter: dict
    cypher_where: str
    params: dict
    sort_salary: bool = False
    limit: int = 0

    @property
    def index_name(self) -> str:
        return f"benchmark_{self.id.lower()}_" + "_".join(self.fields)

    @property
    def cypher(self) -> str:
        query = (
            f"MATCH (p:{NEO4J_LABEL}) WHERE {self.cypher_where} "
            "RETURN properties(p) AS person"
        )
        if self.sort_salary:
            query += " ORDER BY p.salary ASC"
        if self.limit:
            query += f" LIMIT {self.limit}"
        return query


EXPERIMENTS = (
    Experiment("E1", "email_equality", ("email",),
               {"email": "person500@example.com"},
               "p.email = $email", {"email": "person500@example.com"}),
    Experiment("E2", "city_equality", ("city",),
               {"city": "Berlin"}, "p.city = $city", {"city": "Berlin"}),
    Experiment("E3", "salary_range", ("salary",),
               {"salary": {"$gte": 50000, "$lte": 60000}},
               "p.salary >= $low AND p.salary <= $high", {"low": 50000, "high": 60000}),
    Experiment("E4", "city_age_combined", ("city", "age"),
               {"city": "Berlin", "age": {"$gt": 40}},
               "p.city = $city AND p.age > $age", {"city": "Berlin", "age": 40}),
    Experiment("E5", "salary_top_100", ("salary",),
               {"salary": {"$ne": None}}, "p.salary IS NOT NULL", {},
               sort_salary=True, limit=100),
)
