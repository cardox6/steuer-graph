"""Node keys and relationships the stage animates, derived from the rows a query returned."""

from app.graphkeys import missing_graph, status_graph, strip_private, why_graph

ROW = {
    "mandant_id": "M002", "name": "Jonas Brückner", "typ": "Privatperson",
    "faelle": [{
        "fall": "F002", "art": "ESt-Erklärung 2025", "status": "wartet auf Belege",
        "belege": [{"_id": "B004", "art": "Handwerkerrechnung", "status": "fehlt"}],
        "fristen": [{"_id": "FR01", "art": "Abgabefrist ESt 2025", "datum": "2027-03-01"}],
        "paragraphen": ["§ 35a EStG – Handwerker- und haushaltsnahe Leistungen"],
        "_paragraphen": ["35a"],
    }],
    "letzte_anrufe": [{"_id": "I003", "datum": "2026-11-27T09:05:00", "zusammenfassung": "…"}],
}


def test_status_graph_walks_from_client_to_receipts():
    g = status_graph([ROW])
    for rel in (["Mandant:M002", "HAT_FALL", "Fall:F002"], ["Fall:F002", "HAT_BELEG", "Beleg:B004"],
                ["Fall:F002", "HAT_FRIST", "Frist:FR01"], ["Fall:F002", "GOVERNED_BY", "Paragraph:35a"],
                ["Mandant:M002", "CALLED", "Interaction:I003"]):
        assert rel in g["rels"]
    assert set(g["nodes"]) >= {"Mandant:M002", "Beleg:B004", "Paragraph:35a", "Interaction:I003"}
    assert g["states"] == {"Beleg:B004": "fehlt"}


def test_strip_private_removes_underscore_keys_at_any_depth():
    s = strip_private(ROW)
    assert s["faelle"][0]["belege"][0] == {"art": "Handwerkerrechnung", "status": "fehlt"}
    assert "_paragraphen" not in s["faelle"][0] and "_id" not in s["letzte_anrufe"][0]


def test_why_graph_has_citations_and_governed_cases():
    g = why_graph([{"paragraph": "35a", "verweist_auf": ["35"], "verwiesen_von": ["10"],
                    "betroffene_faelle": [{"fall": "F002", "art": "x", "mandant": "Jonas Brückner", "_mandant_id": "M002"}]}])
    assert ["Paragraph:35a", "VERWEIST_AUF", "Paragraph:35"] in g["rels"]
    assert ["Paragraph:10", "VERWEIST_AUF", "Paragraph:35a"] in g["rels"]
    assert ["Fall:F002", "GOVERNED_BY", "Paragraph:35a"] in g["rels"]
    assert ["Mandant:M002", "HAT_FALL", "Fall:F002"] in g["rels"]


def test_missing_graph_marks_missing_receipts():
    g = missing_graph([{"name": "Jonas Brückner", "fall": "F002", "fall_art": "x",
                        "fehlende_belege": ["Nachweis Fahrtkosten"], "fristen": [],
                        "_mandant_id": "M002", "_beleg_ids": ["B005"], "_frist_ids": ["FR01"]}])
    assert ["Fall:F002", "HAT_BELEG", "Beleg:B005"] in g["rels"]
    assert ["Fall:F002", "HAT_FRIST", "Frist:FR01"] in g["rels"]
    assert g["states"] == {"Beleg:B005": "fehlt"}
