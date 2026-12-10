"""Which graph nodes and relationships an answer was built from, for the stage.

Queries return a few private fields (keys starting with "_", e.g. a Beleg's id)
next to what Lena reads. The functions here turn those rows into node keys
("<Label>:<id>") and relationship triples ([fromKey, TYPE, toKey]) for the
event feed; `strip_private` removes the private fields before the agent sees
the response, so Lena never reads an id aloud.
"""

from typing import Any


def node_key(label: str, id: str) -> str:
    return f"{label}:{id}"


def strip_private(obj: Any) -> Any:
    """Drop every dict key starting with '_', at any depth."""
    if isinstance(obj, dict):
        return {k: strip_private(v) for k, v in obj.items() if not k.startswith("_")}
    if isinstance(obj, list):
        return [strip_private(v) for v in obj]
    return obj


class _Graph:
    """Collects nodes and rels in first-seen order, without duplicates."""

    def __init__(self) -> None:
        self.nodes: list[str] = []
        self.rels: list[list[str]] = []
        self.states: dict[str, str] = {}

    def node(self, label: str, id: str | None) -> str | None:
        if not id:
            return None
        key = node_key(label, id)
        if key not in self.nodes:
            self.nodes.append(key)
        return key

    def rel(self, a: str | None, type: str, b: str | None) -> None:
        if a and b and [a, type, b] not in self.rels:
            self.rels.append([a, type, b])

    def out(self) -> dict:
        return {"nodes": self.nodes, "rels": self.rels, "states": self.states}


def status_graph(rows: list[dict]) -> dict:
    g = _Graph()
    for row in rows:
        m = g.node("Mandant", row.get("mandant_id"))
        for fall in row.get("faelle") or []:
            f = g.node("Fall", fall.get("fall"))
            g.rel(m, "HAT_FALL", f)
            for b in fall.get("belege") or []:
                bk = g.node("Beleg", b.get("_id"))
                g.rel(f, "HAT_BELEG", bk)
                if bk and b.get("status"):
                    g.states[bk] = b["status"]
            for fr in fall.get("fristen") or []:
                g.rel(f, "HAT_FRIST", g.node("Frist", fr.get("_id")))
            for pid in fall.get("_paragraphen") or []:
                g.rel(f, "GOVERNED_BY", g.node("Paragraph", pid))
        for anruf in row.get("letzte_anrufe") or []:
            g.rel(m, "CALLED", g.node("Interaction", anruf.get("_id")))
    return g.out()


def missing_graph(rows: list[dict]) -> dict:
    g = _Graph()
    for row in rows:
        m = g.node("Mandant", row.get("_mandant_id"))
        f = g.node("Fall", row.get("fall"))
        g.rel(m, "HAT_FALL", f)
        for bid in row.get("_beleg_ids") or []:
            bk = g.node("Beleg", bid)
            g.rel(f, "HAT_BELEG", bk)
            g.states[bk] = "fehlt"  # MISSING only returns receipts with status 'fehlt'
        for frid in row.get("_frist_ids") or []:
            g.rel(f, "HAT_FRIST", g.node("Frist", frid))
    return g.out()


def why_graph(rows: list[dict]) -> dict:
    g = _Graph()
    for row in rows:
        p = g.node("Paragraph", row.get("paragraph"))
        for out in row.get("verweist_auf") or []:
            g.rel(p, "VERWEIST_AUF", g.node("Paragraph", out))
        for inp in row.get("verwiesen_von") or []:
            g.rel(g.node("Paragraph", inp), "VERWEIST_AUF", p)
        for fall in row.get("betroffene_faelle") or []:
            f = g.node("Fall", fall.get("fall"))
            g.rel(f, "GOVERNED_BY", p)
            g.rel(g.node("Mandant", fall.get("_mandant_id")), "HAT_FALL", f)
    return g.out()


def interaction_graph(row: dict) -> dict:
    """The node_written payload for a freshly logged call."""
    key = node_key("Interaction", row["interaction_id"])
    datum = (row.get("datum") or "")[:10]
    caption = ".".join(reversed(datum.split("-"))) if datum else ""
    return {
        "node": {"key": key, "label": "Interaction", "caption": caption},
        "rels": [[node_key("Mandant", row["mandant_id"]), "CALLED", key]],
    }
