"""Parameterized Cypher — the only place queries live.

No text2cypher at runtime: the voice agent picks an intent, the intent maps to
one of these fixed queries, and user input only ever flows in as parameters.
"""


def _fold(expr: str) -> str:
    """Cypher that folds a name the way speech recognition mangles it.

    Lowercase, ä/ö/ü -> a/o/u, ß -> ss, then ae/oe/ue -> a/o/u, so "Brückner",
    "Bruckner" and "Brueckner" all become "bruckner". Applied to both the stored
    name and the parameter, so the comparison stays symmetric.
    """
    for a, b in [("ä", "a"), ("ö", "o"), ("ü", "u"), ("ß", "ss"), ("ae", "a"), ("oe", "o"), ("ue", "u")]:
        expr = f"replace({expr}, '{a}', '{b}')"
    return expr


_name = _fold("toLower(m.name)")
_heard = _fold("toLower(trim($mandant))")

# Candidate clients for what the voice layer heard: by id, or by any part of
# the folded name. app/mandant.py picks exactly one of them or refuses, so a
# short or empty name can never stand for several clients.
RESOLVE_MANDANT = f"""
MATCH (m:Mandant)
WHERE m.id = $mandant OR {_name} CONTAINS {_heard}
RETURN m.id AS id, m.id = $mandant AS by_id, {_name} = {_heard} AS exact
"""

# Full picture for a status call: cases with their Belege, Fristen, governing
# paragraphs, and the last interactions (caller memory), for one resolved client.
STATUS = """
MATCH (m:Mandant {id: $mandant_id})
OPTIONAL MATCH (m)-[:HAT_FALL]->(f:Fall)
OPTIONAL MATCH (f)-[:HAT_BELEG]->(b:Beleg)
OPTIONAL MATCH (f)-[:HAT_FRIST]->(fr:Frist)
OPTIONAL MATCH (f)-[:GOVERNED_BY]->(p:Paragraph)
WITH m, f,
     collect(DISTINCT {_id: b.id, art: b.art, status: b.status}) AS belege,
     collect(DISTINCT {_id: fr.id, art: fr.art, datum: toString(fr.datum)}) AS fristen,
     collect(DISTINCT p.id) AS paragraph_ids,
     collect(DISTINCT ('§ ' + p.id + ' EStG'
       + coalesce(' – ' + coalesce(p.kurzname, CASE WHEN p.titel <> '' THEN p.titel END), ''))) AS paragraphen
WITH m, collect({
       fall: f.id, art: f.art, status: f.status,
       belege: [x IN belege WHERE x.art IS NOT NULL],
       fristen: [x IN fristen WHERE x.art IS NOT NULL],
       paragraphen: paragraphen,
       _paragraphen: paragraph_ids
     }) AS faelle
OPTIONAL MATCH (m)-[:CALLED]->(i:Interaction)
WITH m, faelle, i ORDER BY i.datum DESC
RETURN m.id AS mandant_id, m.name AS name, m.typ AS typ,
       [f IN faelle WHERE f.fall IS NOT NULL] AS faelle,
       [a IN collect({_id: i.id, datum: toString(i.datum), zusammenfassung: i.zusammenfassung})
        WHERE a._id IS NOT NULL][..3] AS letzte_anrufe
"""

# Fields starting with "_" (ids) are for the stage's event feed only: the API
# strips them before answering, so the voice agent never reads an id aloud.

# Only what's blocking: Belege with status 'fehlt', plus the deadline pressure.
MISSING = """
MATCH (m:Mandant {id: $mandant_id})
MATCH (m)-[:HAT_FALL]->(f:Fall)-[:HAT_BELEG]->(b:Beleg {status: 'fehlt'})
OPTIONAL MATCH (f)-[:HAT_FRIST]->(fr:Frist)
RETURN m.name AS name, f.id AS fall, f.art AS fall_art,
       collect(DISTINCT b.art) AS fehlende_belege,
       [x IN collect(DISTINCT {art: fr.art, datum: toString(fr.datum)}) WHERE x.art IS NOT NULL] AS fristen,
       m.id AS _mandant_id, collect(DISTINCT b.id) AS _beleg_ids, collect(DISTINCT fr.id) AS _frist_ids
"""

# Legal context: what a paragraph is, which cases it governs, and what it
# references / is referenced by in the EStG citation network.
WHY = """
MATCH (p:Paragraph {id: $paragraph})
OPTIONAL MATCH (p)-[:VERWEIST_AUF]->(out:Paragraph)
OPTIONAL MATCH (inp:Paragraph)-[:VERWEIST_AUF]->(p)
OPTIONAL MATCH (f:Fall)-[:GOVERNED_BY]->(p)
OPTIONAL MATCH (m:Mandant)-[:HAT_FALL]->(f)
RETURN p.id AS paragraph, p.titel AS titel,
       coalesce(p.kurzname, CASE WHEN p.titel <> '' THEN p.titel END) AS thema,
       collect(DISTINCT out.id) AS verweist_auf,
       collect(DISTINCT inp.id) AS verwiesen_von,
       [x IN collect(DISTINCT {fall: f.id, art: f.art, mandant: m.name, _mandant_id: m.id})
        WHERE x.fall IS NOT NULL] AS betroffene_faelle
"""

# Write path for the voice layer: one Interaction per call, for one resolved client.
LOG_INTERACTION = """
MATCH (m:Mandant {id: $mandant_id})
CREATE (i:Interaction {id: randomUUID(), datum: datetime(), zusammenfassung: $zusammenfassung})
MERGE (m)-[:CALLED]->(i)
RETURN m.id AS mandant_id, i.id AS interaction_id, toString(i.datum) AS datum
"""

# The whole picture the stage starts from: the operational graph plus the
# paragraphs some case is governed by and their direct citation neighbours.
# Each node comes as {key, label, caption, datum, status} (the API finishes the
# date captions), each relationship as
# [fromKey, TYPE, toKey] — the same keys the event feed uses.
SNAPSHOT = """
MATCH (:Fall)-[:GOVERNED_BY]->(g:Paragraph)
OPTIONAL MATCH (g)-[:VERWEIST_AUF]-(nb:Paragraph)
WITH collect(DISTINCT g) + collect(DISTINCT nb) AS pars
UNWIND pars AS par
WITH collect(DISTINCT par) AS pars
CALL (pars) {
  MATCH (n) WHERE n:Mandant OR n:Fall OR n:Beleg OR n:Frist OR n:Interaction
  RETURN collect(n) AS ops
}
WITH pars, ops
UNWIND pars + ops AS n
WITH pars, collect(DISTINCT n) AS nodes
UNWIND nodes AS n
OPTIONAL MATCH (n)-[r:HAT_FALL|HAT_BELEG|HAT_FRIST|GOVERNED_BY|CALLED|VERWEIST_AUF]->(o)
WHERE o IN nodes
WITH nodes, collect(DISTINCT CASE WHEN r IS NOT NULL THEN
       [labels(n)[0] + ':' + n.id, type(r), labels(o)[0] + ':' + o.id] END) AS rels
RETURN [n IN nodes | {
         key: labels(n)[0] + ':' + n.id,
         label: labels(n)[0],
         caption: CASE labels(n)[0]
           WHEN 'Mandant' THEN n.name
           WHEN 'Fall' THEN n.art
           WHEN 'Beleg' THEN n.art
           WHEN 'Frist' THEN n.art
           WHEN 'Paragraph' THEN '§ ' + n.id
           ELSE ''
         END,
         datum: CASE WHEN n.datum IS NULL THEN null ELSE toString(date(n.datum)) END,
         status: n.status,
         kurzname: n.kurzname
       }] AS nodes,
       rels
"""
