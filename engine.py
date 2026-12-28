"""Browser entry points for the released SatyaCheck replay."""
import gzip
import json
import math
from functools import lru_cache
from satya import DATA, evaluate, output, verify_sources


@lru_cache(maxsize=1)
def inputs():
    verify_sources()
    docs = json.loads((DATA / "manifest.json").read_text())
    with gzip.open(DATA / "responses.jsonl.gz", "rt") as source:
        records = {}
        for line in source:
            row = json.loads(line)
            doc = docs[row["index"]]
            records[doc["id"]] = (doc, row)
    if len(records) != 192:
        raise ValueError("Expected the complete set of 192 recorded receipts.")
    return records


def run_receipt(case_id):
    doc, row = inputs()[case_id]
    result = evaluate.per_page(doc, row, None, [])
    answer = output(row)
    tokens = [
        {"text": token["text"], "probability": token["p"] if math.isfinite(token["p"]) else None}
        for token in row["v"]["tokens"]
        if not token["special"]
    ]
    return {
        **answer,
        "reference": result["reference"],
        "outcome": result["v11_status"],
        "digitConfidence": min(
            (token["probability"] for token in tokens
             if token["probability"] is not None and any(c.isdigit() for c in token["text"])),
            default=None,
        ),
        "tokens": tokens,
        "structured": row["s"]["answer"],
        "paymentRows": row.get("retry_rows11", row.get("rows11", {})).get("answer"),
        "confirmation": result["v11_check"],
    }


def run_study():
    rows = [
        evaluate.per_page(doc, row, None, [])
        for doc, row in inputs().values()
    ]
    groups = {"all": rows}
    for dataset in ("wildreceipt", "india"):
        groups[dataset] = [row for row in rows if row["dataset"] == dataset]
    return {name: evaluate.metrics(name, group) for name, group in groups.items()}
