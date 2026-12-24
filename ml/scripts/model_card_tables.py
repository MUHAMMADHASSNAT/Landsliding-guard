"""Fill the result tables in MODEL_CARD.md from results/*.csv (no hand-typed numbers).

  python ml/scripts/model_card_tables.py
"""
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lsg.config import RESULTS, ROOT  # noqa: E402


def pm(row, m):
    return f"{row[m + '_mean']:.3f} ± {row[m + '_std']:.3f}"


VARIANTS = [("terrain", "terrain (deployed)"), ("full", "full")]


def both(stem: str) -> pd.DataFrame:
    parts = []
    for v, label in VARIANTS:
        f = RESULTS / f"{stem}_{v}.csv"
        if f.exists():
            parts.append(pd.read_csv(f).assign(variant=label))
    return pd.concat(parts, ignore_index=True)


def results_table() -> str:
    d = both("susceptibility_cv")
    lines = ["| Features | Experiment (trigger group, block size) | Model | ROC-AUC | PR-AUC | F1 | Precision | Recall | Brier |",
             "|---|---|---|---|---|---|---|---|---|"]
    for _, r in d.iterrows():
        lines.append(f"| {r.variant} | {r.experiment.replace('|', ' · ')} | {r.model} | {pm(r, 'roc_auc')} | {pm(r, 'pr_auc')} | {pm(r, 'f1')} | "
                     f"{pm(r, 'precision')} | {pm(r, 'recall')} | {pm(r, 'brier')} |")
    return "\n".join(lines)


def transfer_table() -> str:
    d = both("susceptibility_transfer")
    lines = ["| Features | Train on | Test on | Model | ROC-AUC | PR-AUC | F1 |", "|---|---|---|---|---|---|---|"]
    for _, r in d.iterrows():
        lines.append(f"| {r.variant} | {r.train} | {r.test} | {r.model} | {r.roc_auc:.3f} | {r.pr_auc:.3f} | {r.f1:.3f} |")
    return "\n".join(lines)


def shap_table() -> str:
    d = both("shap_importance")
    lines = ["| Model | Feature | mean abs SHAP (log-odds) | mean SHAP when feature is above its median |", "|---|---|---|---|"]
    for _, r in d.iterrows():
        lines.append(f"| {r.variant} | {r.feature} | {r.mean_abs_shap:.3f} | {r.mean_shap_when_high:+.3f} |")
    return "\n".join(lines)


def main():
    p = ROOT / "MODEL_CARD.md"
    s = p.read_text(encoding="utf-8")
    for key, fn in [("RESULTS", results_table), ("TRANSFER", transfer_table), ("SHAP", shap_table)]:
        s = re.sub(rf"<!-- {key} -->.*?<!-- /{key} -->", lambda _m: f"<!-- {key} -->\n{fn()}\n<!-- /{key} -->", s, flags=re.S)
    p.write_text(s, encoding="utf-8")
    print("MODEL_CARD.md tables updated")


if __name__ == "__main__":
    main()
