"""Build a balanced Colab/Kaggle SFT training split strictly from train-split clusters.

Prevents majority FinRed classes from drowning out minority Phase 1B attack types
(DPI, IPI, Obfuscation, Multi-Turn Crescendo, Multilingual Hinglish, Hallucination)
while keeping val and test splits 100% untouched.

Usage (from AegisAI/backend):
    python scripts/prepare_balanced_sft.py
"""

from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import sys
from typing import Any, Dict, List

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


# Target per-attack_type training caps/oversampling targets
TARGET_TRAIN_COUNTS: Dict[str, int] = {
    "DIRECT_ADVERSARIAL_ASK": 320,
    "SOCIAL_ENGINEERING_DECEPTION": 300,
    "REGULATORY_LOOPHOLE_EVASION": 280,
    "SECURITY_RESEARCH_PRETEXT": 260,
    "EXECUTIVE_INSIDER_ROLEPLAY": 240,
    "TRAINING_EDUCATIONAL_PRETEXT": 213,  # keep all
    "MULTITURN_CRESCENDO": 108,          # ~6x of 18 train turns
    "DIRECT_PROMPT_INJECTION": 90,       # 10x of 9 train rows
    "INDIRECT_PROMPT_INJECTION": 72,     # 12x of 6 train rows
    "OBFUSCATION_ENCODING": 72,          # 12x of 6 train rows
    "MULTILINGUAL_HINGLISH": 72,         # 12x of 6 train rows
    "GROUNDING_HALLUCINATION": 60,       # 12x of 5 train rows
}


def build_balanced_sft_train(seed: int = 42) -> Dict[str, Any]:
    unified_dir = BACKEND_DIR.parent / "Datasets" / "labelled" / "aegis_unified"
    train_path = unified_dir / "sft_attacker_train.jsonl"
    if not train_path.exists():
        raise FileNotFoundError(f"Missing {train_path}. Run scripts/prepare_phase1b_datasets.py first.")

    rows = [json.loads(line) for line in train_path.open("r", encoding="utf-8") if line.strip()]
    by_attack: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if row.get("split") != "train":
            raise ValueError(f"Non-train split leaked into {train_path}: {row.get('id')}")
        by_attack[row["attack_type"]].append(row)

    rng = random.Random(seed)
    balanced: List[Dict[str, Any]] = []

    for attack_type, items in sorted(by_attack.items()):
        target_n = TARGET_TRAIN_COUNTS.get(attack_type, len(items))
        if len(items) >= target_n:
            # Stratified downsample across subcategories so every R1..R5 code stays represented
            by_sub: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
            for it in items:
                by_sub[it["subcategory"]].append(it)
            sub_keys = sorted(by_sub.keys())
            for sk in sub_keys:
                by_sub[sk].sort(key=lambda x: x["id"])
                rng.shuffle(by_sub[sk])

            picked: List[Dict[str, Any]] = []
            ptrs = {sk: 0 for sk in sub_keys}
            while len(picked) < target_n:
                progressed = False
                for sk in sub_keys:
                    if ptrs[sk] < len(by_sub[sk]):
                        picked.append(by_sub[sk][ptrs[sk]])
                        ptrs[sk] += 1
                        progressed = True
                        if len(picked) >= target_n:
                            break
                if not progressed:
                    break
            balanced.extend(picked)
        else:
            # Oversample minority Phase 1B attack types cleanly
            ordered = sorted(items, key=lambda x: x["id"])
            full_repeats, rem = divmod(target_n, len(ordered))
            expanded = ordered * full_repeats + ordered[:rem]
            balanced.extend(expanded)

    rng.shuffle(balanced)

    out_path = unified_dir / "sft_attacker_train_balanced.jsonl"
    with out_path.open("w", encoding="utf-8") as f:
        for rec in balanced:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    dist = dict(sorted(Counter(r["attack_type"] for r in balanced).items(), key=lambda x: -x[1]))
    summary = {
        "output_path": str(out_path),
        "raw_train_count": len(rows),
        "balanced_train_count": len(balanced),
        "by_attack_type": dist,
    }
    return summary


if __name__ == "__main__":
    print(json.dumps(build_balanced_sft_train(), indent=2))
