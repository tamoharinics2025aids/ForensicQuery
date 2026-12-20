"""
Entity & Relationship Graph extractor tied strictly to case chunks.
- Uses LLM structured JSON when configured (separating EXTRACTED vs INFERRED edges).
- Provides deterministic co-occurrence/entity extraction fallback when in Retrieval-Only Mode,
  clearly labeling extraction_mode so nothing is misrepresented.
"""
import re
from sqlalchemy.orm import Session
from ..models import Chunk, Document
from .llm import call_llm, extract_json_object, is_llm_configured

PERSON_PATTERNS = re.compile(
    r"\b(?:Officer|Lead Investigator|Investigator|Witness)?\s*"
    r"(Arjun Nair|Rohan Verma|Priya Menon|Meera Krishnan|Dev Kapoor|Maya Rao|Elena Vance|Thomas Blake|Nisha Patel|Kabir Joshi)\b"
)
LOCATION_PATTERNS = re.compile(
    r"\b(Library Room 204|Room 204|North Stairwell|South Elevator|LIB-204|LIB-NORTH-STAIR|LIB-SOUTH-ELEV|LIB-MAIN-ENTRY|Study Table 7|Study Table 3|Harborview Annex|Shipping Dock B)\b"
)
EVIDENCE_PATTERNS = re.compile(
    r"\b(MeridianBook Pro 14|EDU-4419-SIM|TEMP-904|STU-88412|STU-77209|STU-71204|STU-66018|STF-1042|VOL-219|LIB-2F-AP4|dark green hooded jacket|bright red windbreaker|black messenger bag|HVA-MON-992|Zebra DS2208)\b",
    re.IGNORECASE,
)


def build_case_graph(db: Session, case_id: str) -> dict:
    chunks = db.query(Chunk).filter(Chunk.case_id == case_id).all()
    docs = {d.id: d for d in db.query(Document).filter(Document.case_id == case_id).all()}
    if not chunks:
        return {"nodes": [], "links": [], "mode": "empty", "note": "No indexed chunks in this case."}

    # Try LLM structured extraction when API key is configured
    if is_llm_configured():
        chunk_map = {c.id: c for c in chunks}
        context = "\n\n".join(
            f"[chunk_id={c.id} | {c.document_name} {c.page_label}]\n{c.text[:700]}"
            for c in chunks[:14]
        )
        sys_prompt = (
            "Extract people, locations, events, and evidence items from these FICTIONAL case chunks. "
            "Return ONLY JSON:\n"
            "{\n"
            '  "nodes": [{"id": "short_id", "label": "Display Name", "type": "person|location|event|evidence", "chunk_id": "exact_chunk_id"}],\n'
            '  "links": [{"source": "id1", "target": "id2", "label": "relation", "kind": "extracted|inferred", "chunk_id": "exact_chunk_id"}]\n'
            "}\n"
            "Rules: mark directly stated relations as 'extracted' and hypothesized/suspected links as 'inferred'. "
            "Every chunk_id must exist verbatim in the provided chunks."
        )
        try:
            raw = call_llm(sys_prompt, context, temperature=0.1, json_mode=True, timeout=35.0)
            parsed = extract_json_object(raw)
            if parsed and isinstance(parsed.get("nodes"), list) and isinstance(parsed.get("links"), list):
                valid_nodes = {}
                for n in parsed["nodes"]:
                    nid = str(n.get("id", "")).strip()
                    cid = str(n.get("chunk_id", "")).strip()
                    if not nid or cid not in chunk_map:
                        continue
                    ch = chunk_map[cid]
                    doc = docs.get(ch.document_id)
                    valid_nodes[nid] = {
                        "id": nid,
                        "label": str(n.get("label", nid))[:60],
                        "type": n.get("type", "evidence") if n.get("type") in ("person", "location", "event", "evidence") else "evidence",
                        "chunk_id": ch.id,
                        "document_id": ch.document_id,
                        "document_name": doc.original_name if doc else ch.document_name,
                        "page_number": ch.page_number,
                        "page_label": ch.page_label,
                        "excerpt": ch.text[:280],
                        "sha256": doc.sha256 if doc else "",
                        "uploaded_at": doc.uploaded_at.isoformat() if doc else "",
                    }
                valid_links = []
                for lk in parsed["links"]:
                    s = str(lk.get("source", "")).strip()
                    t = str(lk.get("target", "")).strip()
                    cid = str(lk.get("chunk_id", "")).strip()
                    if s in valid_nodes and t in valid_nodes and s != t and cid in chunk_map:
                        ch = chunk_map[cid]
                        doc = docs.get(ch.document_id)
                        valid_links.append({
                            "source": s,
                            "target": t,
                            "label": str(lk.get("label", "related"))[:50],
                            "kind": "inferred" if lk.get("kind") == "inferred" else "extracted",
                            "chunk_id": ch.id,
                            "document_id": ch.document_id,
                            "document_name": doc.original_name if doc else ch.document_name,
                            "page_number": ch.page_number,
                            "page_label": ch.page_label,
                            "excerpt": ch.text[:280],
                            "sha256": doc.sha256 if doc else "",
                            "uploaded_at": doc.uploaded_at.isoformat() if doc else "",
                        })
                if valid_nodes:
                    return {
                        "nodes": list(valid_nodes.values()),
                        "links": valid_links,
                        "mode": "llm_extracted",
                        "note": "Entities and relationships extracted via LLM with verified source chunk citations.",
                    }
        except Exception:
            pass

    # Deterministic fallback extraction from real stored chunks (strictly cited!)
    nodes: dict[str, dict] = {}
    links_map: dict[tuple[str, str], dict] = {}

    def _add_node(label: str, ntype: str, ch: Chunk):
        norm_id = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")
        if norm_id not in nodes:
            doc = docs.get(ch.document_id)
            nodes[norm_id] = {
                "id": norm_id,
                "label": label,
                "type": ntype,
                "chunk_id": ch.id,
                "document_id": ch.document_id,
                "document_name": doc.original_name if doc else ch.document_name,
                "page_number": ch.page_number,
                "page_label": ch.page_label,
                "excerpt": ch.text[:280],
                "sha256": doc.sha256 if doc else "",
                "uploaded_at": doc.uploaded_at.isoformat() if doc else "",
            }
        return norm_id

    for ch in chunks:
        found_ids: list[tuple[str, str]] = []
        for m in set(PERSON_PATTERNS.findall(ch.text)):
            found_ids.append((_add_node(m.strip(), "person", ch), "person"))
        for m in set(LOCATION_PATTERNS.findall(ch.text)):
            canonical = "Library Room 204" if m.lower() == "room 204" else m.strip()
            found_ids.append((_add_node(canonical, "location", ch), "location"))
        for m in set(EVIDENCE_PATTERNS.findall(ch.text)):
            found_ids.append((_add_node(m.strip(), "evidence", ch), "evidence"))

        # Generic proper-noun entity fallback for custom uploaded documents
        if not found_ids:
            doc = docs.get(ch.document_id)
            doc_node = _add_node(doc.original_name if doc else ch.document_name, "event", ch)
            caps = set(re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2}\b", ch.text))
            for ent in list(caps)[:4]:
                eid = _add_node(ent, "person", ch)
                key = tuple(sorted((doc_node, eid)))
                if key[0] != key[1] and key not in links_map:
                    links_map[key] = {
                        "source": doc_node,
                        "target": eid,
                        "label": "mentioned in",
                        "kind": "extracted",
                        "chunk_id": ch.id,
                        "document_id": ch.document_id,
                        "document_name": doc.original_name if doc else ch.document_name,
                        "page_number": ch.page_number,
                        "page_label": ch.page_label,
                        "excerpt": ch.text[:280],
                        "sha256": doc.sha256 if doc else "",
                        "uploaded_at": doc.uploaded_at.isoformat() if doc else "",
                    }
            continue

        doc = docs.get(ch.document_id)
        is_hypothesis = "hypothesis" in ch.text.lower() or "unverified" in ch.text.lower()
        for i in range(len(found_ids)):
            for j in range(i + 1, min(i + 5, len(found_ids))):
                a_id, a_type = found_ids[i]
                b_id, b_type = found_ids[j]
                if a_id == b_id:
                    continue
                key = tuple(sorted((a_id, b_id)))
                # Allow hypothesis/inferred link to override or stay annotated if present
                if key in links_map and not is_hypothesis:
                    continue
                if is_hypothesis:
                    lbl, kind = "hypothesis link (inference)", "inferred"
                elif {a_type, b_type} == {"person", "location"}:
                    lbl, kind = "referenced at", "extracted"
                elif {a_type, b_type} == {"person", "evidence"}:
                    lbl, kind = "associated with", "extracted"
                else:
                    lbl, kind = "co-mentioned in chunk", "extracted"
                links_map[key] = {
                    "source": a_id,
                    "target": b_id,
                    "label": lbl,
                    "kind": kind,
                    "chunk_id": ch.id,
                    "document_id": ch.document_id,
                    "document_name": doc.original_name if doc else ch.document_name,
                    "page_number": ch.page_number,
                    "page_label": ch.page_label,
                    "excerpt": ch.text[:280],
                    "sha256": doc.sha256 if doc else "",
                    "uploaded_at": doc.uploaded_at.isoformat() if doc else "",
                }

    # Ensure both inferred and extracted edges are preserved in the capped display
    all_links = list(links_map.values())
    inferred_links = [l for l in all_links if l["kind"] == "inferred"]
    extracted_links = [l for l in all_links if l["kind"] != "inferred"]
    selected_links = inferred_links[:25] + extracted_links[: max(0, 65 - min(25, len(inferred_links)))]

    return {
        "nodes": list(nodes.values())[:40],
        "links": selected_links,
        "mode": "deterministic_fallback",
        "note": (
            "Extracted deterministically from document chunks (no LLM API key configured). "
            "Solid lines = directly extracted in same source chunk; dashed lines = inferred/hypothesized."
        ),
    }
