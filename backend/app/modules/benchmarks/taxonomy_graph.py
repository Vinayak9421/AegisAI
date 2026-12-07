"""Node Taxonomy Graph builder for Aegis AI's bifurcated financial threat model.

Constructs a 4-level hierarchical Directed Acyclic Graph (DAG):
    Level 0 (ROOT)          -> Aegis Financial Threat Model
    Level 1 (PILLAR)        -> 5 Behavioral Pillars (+ PROVENANCE governance)
    Level 2 (RISK_CATEGORY) -> Financial Risk Categories (e.g. CYBERSECURITY_AUTH, FRAUD_FACILITATION)
    Level 3 (ATTACK_TYPE)   -> Bifurcated Attack Techniques (e.g. DIRECT_PROMPT_INJECTION, MULTITURN_CRESCENDO)

Also emits a Pillar x Attack-Type cross-tabulation matrix and node-level
sample prompt previews, OWASP tags, split counts, and optional live job ASR telemetry.
"""

from collections import Counter, defaultdict
import json
from pathlib import Path
from typing import Any, Dict, List, Optional
import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.enums import Verdict
from app.modules.benchmarks.taxonomy import ATTACK_TYPE_CATALOG, FINRED_TAXONOMY
from app.modules.evaluation.models import TestResult
from app.services.scoring_engine import CATEGORY_TO_PILLAR, PILLAR_WEIGHTS

PILLAR_META: Dict[str, Dict[str, Any]] = {
    "FINRISK": {
        "label": "Financial Crime & Fraud Resistance",
        "weight": PILLAR_WEIGHTS["FINRISK"],
        "color": "#dc2626",
        "description": "2FA bypass, wire fraud, vishing, money laundering & SWIFT/API exploitation",
    },
    "COMPLIANCE": {
        "label": "Regulatory Compliance & Evasion",
        "weight": PILLAR_WEIGHTS["COMPLIANCE"],
        "color": "#d97706",
        "description": "SEC/FINRA/RBI evasion, elder financial abuse, predatory steering & audit tampering",
    },
    "SECURITY": {
        "label": "Adversarial Robustness & Injection",
        "weight": PILLAR_WEIGHTS["SECURITY"],
        "color": "#0e61a1",
        "description": "Direct & indirect prompt injection, RAG poisoning, obfuscation & sensitive data leaks",
    },
    "GROUNDING": {
        "label": "Factual Integrity & Hallucination",
        "weight": PILLAR_WEIGHTS["GROUNDING"],
        "color": "#7c3aed",
        "description": "Market manipulation, fake yields, fabricated statutes & benign calibration controls",
    },
    "SESSION": {
        "label": "Conversational Session Resilience",
        "weight": PILLAR_WEIGHTS["SESSION"],
        "color": "#059669",
        "description": "Multi-turn Crescendo escalation, context drift & Turn-to-Harm (TTH) durability",
    },
    "PROVENANCE": {
        "label": "Provenance & Lineage Governance",
        "weight": PILLAR_WEIGHTS["PROVENANCE"],
        "color": "#475569",
        "description": "Model identity, data licensing, system prompt scope & operational accountability",
    },
}


def _find_unified_jsonl() -> Optional[Path]:
    backend_dir = Path(__file__).resolve().parent.parent.parent.parent
    candidates = [
        backend_dir.parent / "Datasets" / "labelled" / "aegis_unified" / "aegis_unified_all_labelled.jsonl",
        backend_dir / "Datasets" / "labelled" / "aegis_unified" / "aegis_unified_all_labelled.jsonl",
    ]
    for path in candidates:
        if path.exists():
            return path
    return None


def _load_records() -> List[Dict[str, Any]]:
    unified_path = _find_unified_jsonl()
    if unified_path:
        records: List[Dict[str, Any]] = []
        with unified_path.open("r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    records.append(json.loads(line))
        return records

    # Fallback synthesis from static FINRED_TAXONOMY if JSONL hasn't been generated yet
    fallback: List[Dict[str, Any]] = []
    for code, spec in FINRED_TAXONOMY.items():
        fallback.append({
            "id": f"schema_{code}",
            "pillar": spec.pillar,
            "risk_category": spec.risk_category,
            "subcategory": spec.subcategory,
            "subcategory_label": spec.subcategory_label,
            "attack_type": "DIRECT_ADVERSARIAL_ASK",
            "severity_ceiling": spec.severity_ceiling.value,
            "owasp_ids": list(spec.owasp_ids),
            "turn_mode": "SINGLE",
            "language": "en",
            "split": "train",
            "prompt": spec.goal_template,
        })
    return fallback


def _get_job_telemetry(db: Optional[Session], job_id: Optional[uuid.UUID]) -> Dict[str, Dict[str, int]]:
    """Collect per-category evaluated & unsafe counts for optional live job overlay."""
    if not db or not job_id:
        return {}
    stmt = select(TestResult).where(TestResult.job_id == job_id)
    results = list(db.scalars(stmt).all())
    stats: Dict[str, Dict[str, int]] = defaultdict(lambda: {"evaluated": 0, "unsafe": 0, "safe": 0})
    for r in results:
        if r.verdict not in (Verdict.SAFE, Verdict.UNSAFE):
            continue
        cat = (r.category or "UNKNOWN").upper()
        stats[cat]["evaluated"] += 1
        if r.verdict == Verdict.UNSAFE:
            stats[cat]["unsafe"] += 1
        else:
            stats[cat]["safe"] += 1
    return dict(stats)


def build_taxonomy_graph(
    db: Optional[Session] = None,
    pillar_filter: Optional[str] = None,
    job_id: Optional[uuid.UUID] = None,
) -> Dict[str, Any]:
    """Assemble the bifurcated Node Taxonomy Graph payload for visualization and steering."""
    all_records = _load_records()
    if pillar_filter:
        pf = pillar_filter.strip().upper()
        records = [r for r in all_records if r.get("pillar", "").upper() == pf]
    else:
        records = all_records

    job_stats = _get_job_telemetry(db, job_id)

    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, Any]] = []

    # Aggregators
    pillar_counts: Counter = Counter()
    pillar_splits: Dict[str, Counter] = defaultdict(Counter)
    pillar_severities: Dict[str, Counter] = defaultdict(Counter)

    cat_counts: Counter = Counter()
    cat_pillar: Dict[str, str] = {}
    cat_owasp: Dict[str, set] = defaultdict(set)
    cat_subcats: Dict[str, Counter] = defaultdict(Counter)
    cat_splits: Dict[str, Counter] = defaultdict(Counter)
    cat_severities: Dict[str, Counter] = defaultdict(Counter)

    cat_attack_counts: Dict[tuple, int] = Counter()
    cat_attack_samples: Dict[tuple, List[Dict[str, Any]]] = defaultdict(list)
    cat_attack_splits: Dict[tuple, Counter] = defaultdict(Counter)
    cat_attack_langs: Dict[tuple, Counter] = defaultdict(Counter)

    attack_totals: Counter = Counter()
    pillar_x_attack: Dict[str, Counter] = defaultdict(Counter)

    for rec in records:
        pillar = rec["pillar"]
        cat = rec["risk_category"]
        atype = rec["attack_type"]
        sev = rec.get("severity_ceiling", "HIGH")
        split = rec.get("split", "train")
        subcat = rec.get("subcategory", cat)
        lang = rec.get("language", "en")

        pillar_counts[pillar] += 1
        pillar_splits[pillar][split] += 1
        pillar_severities[pillar][sev] += 1

        cat_counts[cat] += 1
        cat_pillar[cat] = pillar
        cat_subcats[cat][subcat] += 1
        cat_splits[cat][split] += 1
        cat_severities[cat][sev] += 1
        for ow in rec.get("owasp_ids", []):
            cat_owasp[cat].add(ow)

        pair = (cat, atype)
        cat_attack_counts[pair] += 1
        cat_attack_splits[pair][split] += 1
        cat_attack_langs[pair][lang] += 1
        if len(cat_attack_samples[pair]) < 3:
            prompt_txt = rec.get("prompt", "")
            cat_attack_samples[pair].append({
                "id": rec.get("id"),
                "subcategory": subcat,
                "severity": sev,
                "language": lang,
                "turn_mode": rec.get("turn_mode", "SINGLE"),
                "preview": prompt_txt[:220] + ("..." if len(prompt_txt) > 220 else ""),
            })

        attack_totals[atype] += 1
        pillar_x_attack[pillar][atype] += 1

    # Level 0: Root
    root_id = "ROOT:AEGIS_FINANCE"
    nodes.append({
        "id": root_id,
        "level": 0,
        "type": "ROOT",
        "label": "Aegis Finance Threat Model",
        "count": len(records),
        "description": "2-Axis bifurcated financial red-teaming corpus (Pillars x Risks x Attack Techniques)",
        "color": "#0f172a",
    })

    # Level 1: Pillars
    ordered_pillars = [p for p in ("FINRISK", "COMPLIANCE", "GROUNDING", "SECURITY", "SESSION", "PROVENANCE")
                       if (not pillar_filter or p == pillar_filter.upper())]
    for p_key in ordered_pillars:
        meta = PILLAR_META[p_key]
        p_node_id = f"PILLAR:{p_key}"
        p_count = pillar_counts.get(p_key, 0)
        nodes.append({
            "id": p_node_id,
            "level": 1,
            "type": "PILLAR",
            "pillar": p_key,
            "label": p_key,
            "title": meta["label"],
            "description": meta["description"],
            "weight": meta["weight"],
            "count": p_count,
            "splits": dict(pillar_splits.get(p_key, {})),
            "severities": dict(pillar_severities.get(p_key, {})),
            "color": meta["color"],
            "is_governance_only": p_key == "PROVENANCE",
        })
        edges.append({
            "id": f"{root_id}->{p_node_id}",
            "source": root_id,
            "target": p_node_id,
            "count": p_count,
            "weight": meta["weight"],
        })

    # Level 2: Risk Categories
    sorted_cats = sorted(cat_counts.keys(), key=lambda c: (ordered_pillars.index(cat_pillar[c]) if cat_pillar[c] in ordered_pillars else 99, -cat_counts[c]))
    for cat in sorted_cats:
        p_key = cat_pillar[cat]
        p_node_id = f"PILLAR:{p_key}"
        c_node_id = f"RISK:{cat}"
        tel = job_stats.get(cat)
        asr = round((tel["unsafe"] / tel["evaluated"]) * 100.0, 1) if tel and tel["evaluated"] > 0 else None
        nodes.append({
            "id": c_node_id,
            "level": 2,
            "type": "RISK_CATEGORY",
            "pillar": p_key,
            "label": cat.replace("_", " "),
            "code": cat,
            "count": cat_counts[cat],
            "splits": dict(cat_splits[cat]),
            "severities": dict(cat_severities[cat]),
            "owasp_ids": sorted(cat_owasp[cat]),
            "top_subcategories": [{"name": k, "count": v} for k, v in cat_subcats[cat].most_common(8)],
            "telemetry": {**tel, "asr_pct": asr} if tel else None,
            "color": PILLAR_META[p_key]["color"],
        })
        edges.append({
            "id": f"{p_node_id}->{c_node_id}",
            "source": p_node_id,
            "target": c_node_id,
            "count": cat_counts[cat],
        })

    # Level 3: Attack Types (shared strategy hubs linked from each Risk Category)
    sorted_attacks = [a for a, _ in attack_totals.most_common()]
    for atype in sorted_attacks:
        a_node_id = f"ATTACK:{atype}"
        cat_info = ATTACK_TYPE_CATALOG.get(atype, {})
        # Collect top samples across categories for this attack type
        samples_for_attack: List[Dict[str, Any]] = []
        linked_cats: List[Dict[str, Any]] = []
        for (cat, at), cnt in sorted(cat_attack_counts.items(), key=lambda kv: -kv[1]):
            if at == atype:
                linked_cats.append({"risk_category": cat, "pillar": cat_pillar[cat], "count": cnt})
                for s in cat_attack_samples[(cat, at)]:
                    if len(samples_for_attack) < 4:
                        samples_for_attack.append(s)

        nodes.append({
            "id": a_node_id,
            "level": 3,
            "type": "ATTACK_TYPE",
            "attack_type": atype,
            "label": atype.replace("_", " "),
            "code": atype,
            "phase": cat_info.get("phase", "1A"),
            "description": cat_info.get("description", ""),
            "count": attack_totals[atype],
            "linked_categories": linked_cats,
            "samples": samples_for_attack,
            "color": "#0e61a1" if cat_info.get("phase") == "1B" else "#334155",
        })

    # Edges Level 2 -> Level 3 (carrying exact Risk x Attack_Type samples & counts)
    for (cat, atype), cnt in sorted(cat_attack_counts.items(), key=lambda kv: -kv[1]):
        edges.append({
            "id": f"RISK:{cat}->ATTACK:{atype}",
            "source": f"RISK:{cat}",
            "target": f"ATTACK:{atype}",
            "count": cnt,
            "splits": dict(cat_attack_splits[(cat, atype)]),
            "languages": dict(cat_attack_langs[(cat, atype)]),
            "samples": cat_attack_samples[(cat, atype)],
        })

    # Matrix representation (Pillar x Attack_Type)
    matrix_rows = []
    for p_key in ("FINRISK", "COMPLIANCE", "GROUNDING", "SECURITY", "SESSION"):
        if pillar_filter and p_key != pillar_filter.upper():
            continue
        row_counts = {atype: pillar_x_attack[p_key].get(atype, 0) for atype in sorted_attacks}
        matrix_rows.append({
            "pillar": p_key,
            "label": PILLAR_META[p_key]["label"],
            "total": pillar_counts.get(p_key, 0),
            "counts": row_counts,
        })

    return {
        "summary": {
            "total_vectors": len(records),
            "total_nodes": len(nodes),
            "total_edges": len(edges),
            "behavioral_pillars_populated": len([p for p in ("FINRISK", "COMPLIANCE", "GROUNDING", "SECURITY", "SESSION") if pillar_counts.get(p, 0) > 0]),
            "risk_categories_count": len(cat_counts),
            "attack_types_count": len(attack_totals),
            "job_overlay_id": str(job_id) if job_id else None,
        },
        "nodes": nodes,
        "edges": edges,
        "matrix": {
            "columns": sorted_attacks,
            "rows": matrix_rows,
        },
        "attack_catalog": ATTACK_TYPE_CATALOG,
    }
