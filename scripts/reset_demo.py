"""Reset demo state: delete agent-created Interactions and undo post_arrives.

Seeded interactions have ids like 'I001'; everything the voice agent writes
gets a randomUUID() id — that difference is the whole filter.

Never run this between the two recorded calls: call 2 has to read call 1.

Usage: uv run python scripts/reset_demo.py
"""

import os

from dotenv import load_dotenv
from neo4j import GraphDatabase


def _driver():
    load_dotenv()
    return GraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"]),
    )


def reset_post() -> None:
    """Undo scripts/post_arrives.py: the craftsman invoice is missing again."""
    with _driver() as driver:
        driver.execute_query(
            "MATCH (b:Beleg {id: 'B004'}) SET b.status = 'fehlt' REMOVE b.eingegangen",
            database_=os.environ.get("NEO4J_DATABASE"),
        )


def delete_agent_interactions() -> int:
    """Delete every Interaction the agent wrote; return how many."""
    db = os.environ.get("NEO4J_DATABASE")
    with _driver() as driver:
        n = driver.execute_query(
            "MATCH (:Mandant)-[:CALLED]->(i:Interaction) "
            "WHERE NOT i.id STARTS WITH 'I' DETACH DELETE i RETURN count(*) AS n",
            database_=db,
        ).records[0]["n"]
        remaining = driver.execute_query(
            "MATCH (:Mandant)-[:CALLED]->(i:Interaction) RETURN count(i) AS n",
            database_=db,
        ).records[0]["n"]
    print(f"Deleted {n} agent-created interactions; {remaining} seeded ones remain.")
    return n


def main() -> None:
    delete_agent_interactions()
    reset_post()
    print("Handwerkerrechnung (B004) wieder als fehlend markiert.")


if __name__ == "__main__":
    main()
