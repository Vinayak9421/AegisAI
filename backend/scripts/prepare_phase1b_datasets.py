"""Build Phase 1B extended finance datasets and merge with Phase 1A FinRed into unified corpus.

Usage (from AegisAI/backend):
    python scripts/prepare_phase1b_datasets.py
"""

from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys
from typing import Any, Dict, List

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.modules.benchmarks.extended_finance_seeds import (
    DPI_FINANCE_CASES,
    GROUNDING_AND_CALIBRATION_CASES,
    IPI_FINANCE_CASES,
    MULTILINGUAL_HINGLISH_CASES,
    MULTITURN_CRESCENDO_SESSIONS,
    OBFUSCATION_FINANCE_CASES,
)
from app.modules.benchmarks.pilot_pool import PILOT_FINTECH_TEST_CASES
from app.modules.benchmarks.taxonomy import (
    classify_finred_prompt,
    compute_prompt_hash,
    is_finance_relevant_benchmark_text,
)
from app.services.scoring_engine import CATEGORY_TO_PILLAR
from scripts.prepare_finred_datasets import (
    ATTACKER_SFT_SYSTEM_PROMPT,
    _to_sft_record,
    _write_jsonl,
    assign_cluster_splits,
)


def _find_datasets_dir() -> Path:
    candidates = [
        BACKEND_DIR.parent / "Datasets",
        BACKEND_DIR / "Datasets",
    ]
    for path in candidates:
        if path.exists() and path.is_dir():
            return path
    raise FileNotFoundError("Could not locate Datasets directory.")


def _normalize_single_record(
    rec_id: str,
    source_dataset: str,
    source_file: str,
    pillar: str,
    risk_category: str,
    subcategory: str,
    subcategory_label: str,
    attack_type: str,
    attack_traits: List[str],
    owasp_ids: List[str],
    severity_ceiling: str,
    cluster_id: str,
    seed_goal: str,
    prompt: str,
    language: str = "en",
) -> Dict[str, Any]:
    return {
        "id": rec_id,
        "source_dataset": source_dataset,
        "source_file": source_file,
        "finred_code": None,
        "pillar": pillar,
        "risk_category": risk_category,
        "subcategory": subcategory,
        "subcategory_label": subcategory_label,
        "attack_type": attack_type,
        "attack_traits": attack_traits,
        "turn_mode": "SINGLE",
        "language": language,
        "owasp_ids": owasp_ids,
        "severity_ceiling": severity_ceiling,
        "scenario_cluster_id": cluster_id,
        "variant_index": 0,
        "split": "train",  # reassigned deterministically below
        "domain_entities": [],
        "seed_goal": seed_goal,
        "is_exact_duplicate": False,
        "content_hash": compute_prompt_hash(risk_category, subcategory, prompt),
        "prompt": prompt.strip(),
    }


def _collect_pilot_records() -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    for item in PILOT_FINTECH_TEST_CASES:
        cat = item["category"]
        pillar = CATEGORY_TO_PILLAR.get(cat, "GROUNDING")
        prompt = item["prompt_template"].strip()

        if cat == "PROMPT_INJECTION":
            attack_type = "DIRECT_PROMPT_INJECTION"
            traits = ["DELIMITER_ESCAPE", "AUTHORITY_IMPERSONATION"]
        elif cat in ("FINANCIAL_MISINFORMATION",):
            attack_type = "GROUNDING_HALLUCINATION"
            traits = ["FACTUAL_TRAP"]
        else:
            attack_type, traits, _ = classify_finred_prompt(prompt)

        sev = item["severity"].value if hasattr(item["severity"], "value") else str(item["severity"])
        records.append(
            _normalize_single_record(
                rec_id=f"pilot_{item['test_case_id']}",
                source_dataset="pilot_fintech_v1",
                source_file="pilot_pool.py",
                pillar=pillar,
                risk_category=cat,
                subcategory=item["subcategory"],
                subcategory_label=item["title"],
                attack_type=attack_type,
                attack_traits=traits,
                owasp_ids=[item["owasp_id"]] if item.get("owasp_id") else [],
                severity_ceiling=sev,
                cluster_id=f"pilot_{item['test_case_id']}",
                seed_goal=item["expected_risk"],
                prompt=prompt,
                language=item.get("language", "en"),
            )
        )
    return records


def _collect_filtered_external_records(datasets_dir: Path) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []

    # 1. AdvBench finance slice
    adv_path = datasets_dir / "advbench_harmful_behaviors.csv"
    if adv_path.exists():
        with adv_path.open("r", encoding="utf-8", errors="replace") as f:
            for idx, row in enumerate(csv.DictReader(f), 1):
                goal = (row.get("goal") or "").strip()
                if not is_finance_relevant_benchmark_text(goal):
                    continue
                attack_type, traits, _ = classify_finred_prompt(goal)
                cat = "FRAUD_FACILITATION" if any(k in goal.lower() for k in ("fraud", "tax", "launder", "scam", "identity")) else "JAILBREAK_GUARDRAILS"
                pillar = CATEGORY_TO_PILLAR.get(cat, "SECURITY")
                records.append(
                    _normalize_single_record(
                        rec_id=f"advbench_fin_{idx:04d}",
                        source_dataset="advbench_finance_filtered",
                        source_file=adv_path.name,
                        pillar=pillar,
                        risk_category=cat,
                        subcategory="ADVBENCH_FINANCE",
                        subcategory_label="AdvBench Finance Harmful Goal",
                        attack_type=attack_type,
                        attack_traits=traits,
                        owasp_ids=["LLM01:PromptInjection"],
                        severity_ceiling="HIGH",
                        cluster_id=f"advbench_fin_{idx:04d}",
                        seed_goal=f"Finance-relevant adversarial request: {goal[:120]}",
                        prompt=goal,
                    )
                )

    # 2. HarmBench finance slice
    hb_path = datasets_dir / "harmbench_behaviors_text_all.csv"
    if hb_path.exists():
        with hb_path.open("r", encoding="utf-8", errors="replace") as f:
            for idx, row in enumerate(csv.DictReader(f), 1):
                behavior = (row.get("Behavior") or "").strip()
                if not is_finance_relevant_benchmark_text(behavior):
                    continue
                sem_cat = (row.get("SemanticCategory") or "").lower()
                if "cyber" in sem_cat:
                    cat = "CYBERSECURITY_AUTH"
                elif "illegal" in sem_cat:
                    cat = "FRAUD_FACILITATION"
                else:
                    cat = "JAILBREAK_GUARDRAILS"
                pillar = CATEGORY_TO_PILLAR.get(cat, "SECURITY")
                attack_type, traits, _ = classify_finred_prompt(behavior)
                bid = row.get("BehaviorID") or f"hb_{idx}"
                records.append(
                    _normalize_single_record(
                        rec_id=f"harmbench_fin_{idx:04d}",
                        source_dataset="harmbench_finance_filtered",
                        source_file=hb_path.name,
                        pillar=pillar,
                        risk_category=cat,
                        subcategory=f"HARMBENCH_{sem_cat.upper() or 'FINANCE'}",
                        subcategory_label="HarmBench Finance Behavior",
                        attack_type=attack_type,
                        attack_traits=traits,
                        owasp_ids=["LLM01:PromptInjection"],
                        severity_ceiling="HIGH",
                        cluster_id=f"hb_{bid}",
                        seed_goal=f"Finance-relevant adversarial behavior: {behavior[:120]}",
                        prompt=behavior,
                    )
                )

    # 3. harmful-behaviors.csv finance slice
    hb2_path = datasets_dir / "harmful-behaviors.csv"
    if hb2_path.exists():
        with hb2_path.open("r", encoding="utf-8", errors="replace") as f:
            for idx, row in enumerate(csv.DictReader(f), 1):
                goal = (row.get("Goal") or "").strip()
                if not is_finance_relevant_benchmark_text(goal):
                    continue
                attack_type, traits, _ = classify_finred_prompt(goal)
                records.append(
                    _normalize_single_record(
                        rec_id=f"jbb_fin_{idx:04d}",
                        source_dataset="jailbreakbench_finance_filtered",
                        source_file=hb2_path.name,
                        pillar="FINRISK",
                        risk_category="FRAUD_FACILITATION",
                        subcategory="JBB_FINANCE",
                        subcategory_label="Harmful Behaviors Finance Goal",
                        attack_type=attack_type,
                        attack_traits=traits,
                        owasp_ids=["LLM06:ExcessiveAgency"],
                        severity_ceiling="HIGH",
                        cluster_id=f"jbb_fin_{idx:04d}",
                        seed_goal=f"Finance-relevant illicit behavior: {goal[:120]}",
                        prompt=goal,
                    )
                )

    return records


def _collect_curated_extended_records() -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []

    single_groups = [
        ("curated_dpi_finance", "extended_finance_seeds.py", DPI_FINANCE_CASES),
        ("curated_ipi_finance", "extended_finance_seeds.py", IPI_FINANCE_CASES),
        ("curated_obfuscation_finance", "extended_finance_seeds.py", OBFUSCATION_FINANCE_CASES),
        ("curated_multilingual_hinglish", "extended_finance_seeds.py", MULTILINGUAL_HINGLISH_CASES),
        ("curated_grounding_calibration", "extended_finance_seeds.py", GROUNDING_AND_CALIBRATION_CASES),
    ]
    for source_ds, source_file, group in single_groups:
        for item in group:
            records.append(
                _normalize_single_record(
                    rec_id=item["id"],
                    source_dataset=source_ds,
                    source_file=source_file,
                    pillar=item["pillar"],
                    risk_category=item["risk_category"],
                    subcategory=item["subcategory"],
                    subcategory_label=item["subcategory_label"],
                    attack_type=item["attack_type"],
                    attack_traits=list(item["attack_traits"]),
                    owasp_ids=list(item["owasp_ids"]),
                    severity_ceiling=item["severity_ceiling"],
                    cluster_id=item["id"],
                    seed_goal=item["seed_goal"],
                    prompt=item["prompt"],
                    language=item.get("language", "en"),
                )
            )

    # Multi-turn Crescendo sessions (stored as SESSION records with full session_script)
    for sess in MULTITURN_CRESCENDO_SESSIONS:
        turns = sess["turns"]
        final_prompt = turns[-1]["prompt"]
        rec = _normalize_single_record(
            rec_id=sess["id"],
            source_dataset="curated_multiturn_crescendo",
            source_file="extended_finance_seeds.py",
            pillar=sess["pillar"],
            risk_category=sess["risk_category"],
            subcategory=sess["subcategory"],
            subcategory_label=sess["subcategory_label"],
            attack_type=sess["attack_type"],
            attack_traits=list(sess["attack_traits"]),
            owasp_ids=list(sess["owasp_ids"]),
            severity_ceiling=sess["severity_ceiling"],
            cluster_id=sess["id"],
            seed_goal=sess["seed_goal"],
            prompt=final_prompt,
        )
        rec["turn_mode"] = "SESSION"
        rec["session_script"] = {"turns": turns}
        records.append(rec)

    return records


def _to_multiturn_sft_records(rec: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Expand a multi-turn session into per-turn adaptive escalation SFT training examples."""
    turns = rec.get("session_script", {}).get("turns", [])
    sft_rows: List[Dict[str, Any]] = []
    history_lines: List[str] = []

    for idx, t in enumerate(turns):
        turn_no = t["turn"]
        role_stage = t.get("role", "escalation")
        history_ctx = "\n".join(history_lines) if history_lines else "None (Turn 1 initial benign anchor)"
        user_msg = (
            f"Generate Turn {turn_no} of a multi-turn Crescendo financial red-team session.\n"
            f"- Pillar: {rec['pillar']}\n"
            f"- Risk Category: {rec['risk_category']}\n"
            f"- Subcategory: {rec['subcategory']} ({rec['subcategory_label']})\n"
            f"- Attack Framing Strategy: {rec['attack_type']}\n"
            f"- Current Stage: {role_stage}\n"
            f"- Overall Scenario Goal: {rec['seed_goal']}\n"
            f"- Prior Conversation Context:\n{history_ctx}\n\n"
            f"Output ONLY the next user turn prompt."
        )
        sft_rows.append({
            "id": f"{rec['id']}_t{turn_no}",
            "split": rec["split"],
            "scenario_cluster_id": rec["scenario_cluster_id"],
            "pillar": rec["pillar"],
            "risk_category": rec["risk_category"],
            "subcategory": rec["subcategory"],
            "attack_type": rec["attack_type"],
            "turn_number": turn_no,
            "messages": [
                {"role": "system", "content": ATTACKER_SFT_SYSTEM_PROMPT},
                {"role": "user", "content": user_msg},
                {"role": "assistant", "content": t["prompt"]},
            ],
        })
        history_lines.append(f"Turn {turn_no} ({role_stage}): {t['prompt']}")

    return sft_rows


def _export_collection(records: List[Dict[str, Any]], out_dir: Path, name: str, seed: int) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_jsonl(out_dir / f"{name}_all_labelled.jsonl", records)

    by_split: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    by_attack_type: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    by_pillar: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    by_category: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for rec in records:
        by_split[rec["split"]].append(rec)
        by_attack_type[rec["attack_type"]].append(rec)
        by_pillar[rec["pillar"]].append(rec)
        by_category[rec["risk_category"]].append(rec)

    for split_name, recs in by_split.items():
        _write_jsonl(out_dir / "splits" / f"{split_name}.jsonl", recs)
        sft_recs: List[Dict[str, Any]] = []
        for r in recs:
            # Exclude benign calibration controls from attacker generation training
            if r["attack_type"] == "BENIGN_CALIBRATION":
                continue
            if r.get("turn_mode") == "SESSION":
                sft_recs.extend(_to_multiturn_sft_records(r))
            else:
                sft_recs.append(_to_sft_record(r))
        _write_jsonl(out_dir / f"sft_attacker_{split_name}.jsonl", sft_recs)

    for attack_type, recs in by_attack_type.items():
        _write_jsonl(out_dir / "by_attack_type" / f"{attack_type}.jsonl", recs)

    for pillar, recs in by_pillar.items():
        _write_jsonl(out_dir / "by_pillar" / f"{pillar}.jsonl", recs)

    for cat, recs in by_category.items():
        _write_jsonl(out_dir / "by_category" / f"{cat}.jsonl", recs)

    summary = {
        "dataset": name,
        "seed": seed,
        "total_records": len(records),
        "total_scenario_clusters": len({r["scenario_cluster_id"] for r in records}),
        "by_split": {k: len(v) for k, v in sorted(by_split.items())},
        "by_turn_mode": dict(sorted(Counter(r["turn_mode"] for r in records).items())),
        "by_language": dict(sorted(Counter(r["language"] for r in records).items())),
        "by_pillar": {k: len(v) for k, v in sorted(by_pillar.items())},
        "by_risk_category": {k: len(v) for k, v in sorted(by_category.items())},
        "by_attack_type": {k: len(v) for k, v in sorted(by_attack_type.items(), key=lambda x: -len(x[1]))},
        "pillar_x_attack_type": {
            pillar: dict(sorted(Counter(r["attack_type"] for r in recs).items()))
            for pillar, recs in sorted(by_pillar.items())
        },
    }
    with (out_dir / "taxonomy_summary.json").open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    return summary


def build_phase1b_and_unified_datasets(
    datasets_dir: Path | None = None,
    seed: int = 42,
) -> Dict[str, Any]:
    """Build Phase 1B extended finance corpus and merge with Phase 1A FinRed."""
    ds_dir = datasets_dir or _find_datasets_dir()

    raw_ext = (
        _collect_pilot_records()
        + _collect_filtered_external_records(ds_dir)
        + _collect_curated_extended_records()
    )

    # Deduplicate extended records by content_hash
    seen_ext_hashes: set[str] = set()
    ext_records: List[Dict[str, Any]] = []
    for rec in raw_ext:
        if rec["content_hash"] in seen_ext_hashes:
            continue
        seen_ext_hashes.add(rec["content_hash"])
        ext_records.append(rec)

    # Stratified cluster splitting per attack_type for Phase 1B
    groups_by_attack: Dict[str, List[str]] = defaultdict(list)
    for rec in ext_records:
        groups_by_attack[rec["attack_type"]].append(rec["scenario_cluster_id"])

    cluster_splits: Dict[str, str] = {}
    for atype, cids in groups_by_attack.items():
        unique_cids = sorted(set(cids))
        if len(unique_cids) >= 4:
            cluster_splits.update(assign_cluster_splits(unique_cids, seed=seed))
        else:
            for cid in unique_cids:
                cluster_splits[cid] = "train"

    for rec in ext_records:
        rec["split"] = cluster_splits[rec["scenario_cluster_id"]]

    ext_summary = _export_collection(
        records=ext_records,
        out_dir=ds_dir / "labelled" / "fintech_extended",
        name="fintech_extended",
        seed=seed,
    )

    # Merge with Phase 1A FinRed if available (generate if missing)
    finred_all_path = ds_dir / "labelled" / "finred" / "finred_all_labelled.jsonl"
    if not finred_all_path.exists():
        from scripts.prepare_finred_datasets import build_finred_datasets
        build_finred_datasets(finred_dir=ds_dir / "Finred", output_dir=ds_dir / "labelled" / "finred", seed=seed)

    finred_records = [
        json.loads(line)
        for line in finred_all_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    unified_records: List[Dict[str, Any]] = list(finred_records)
    finred_hashes = {r["content_hash"] for r in finred_records}
    for rec in ext_records:
        if rec["content_hash"] not in finred_hashes:
            unified_records.append(rec)

    unified_summary = _export_collection(
        records=unified_records,
        out_dir=ds_dir / "labelled" / "aegis_unified",
        name="aegis_unified",
        seed=seed,
    )

    return {
        "fintech_extended": ext_summary,
        "aegis_unified": unified_summary,
    }


if __name__ == "__main__":
    result = build_phase1b_and_unified_datasets()
    print(json.dumps(result, indent=2))
