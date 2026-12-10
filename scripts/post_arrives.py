"""Between the two recorded calls: the office opens the post.

Marks the craftsman invoice (B004) as received and leaves the travel-cost
proof (B005) missing, so call 2 can confirm one and remind about the other.
`scripts/reset_demo.py` undoes it.

Usage: uv run python scripts/post_arrives.py
"""

import os

from dotenv import load_dotenv
from neo4j import GraphDatabase


def main() -> None:
    load_dotenv()
    with GraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"]),
    ) as driver:
        driver.execute_query(
            "MATCH (b:Beleg {id: 'B004'}) SET b.status = 'vorhanden', b.eingegangen = date()",
            database_=os.environ.get("NEO4J_DATABASE"),
        )
    print("Handwerkerrechnung (B004) eingegangen.")


if __name__ == "__main__":
    main()
