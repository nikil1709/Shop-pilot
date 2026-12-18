"""Audit packaged splits and build a family-disjoint SFT dataset."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

SPLITS = ("train", "validation", "test")
DATASET = "indian_retail_marketing_management.jsonl"


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def read_records(archive, filename):
    seen_ids = set()
    with archive.open(filename) as lines:
        for index, line in enumerate(lines, 1):
            try:
                row = json.loads(line)
                if set(row) != {"instruction", "input", "output", "metadata"}:
                    raise ValueError("unexpected fields")
                if not isinstance(row["instruction"], str) or not row["instruction"].strip():
                    raise ValueError("empty or invalid instruction")
                if not all(isinstance(row[key], dict) for key in ("input", "output", "metadata")):
                    raise ValueError("input, output and metadata must be objects")
                if not isinstance(row["output"].get("status"), str):
                    raise ValueError("output has no status")
                for key in ("id", "category"):
                    if not isinstance(row["metadata"].get(key), str) or not row["metadata"][key]:
                        raise ValueError(f"invalid metadata field {key}")
                identifier = row["metadata"]["id"]
                if identifier in seen_ids:
                    raise ValueError("duplicate ID")
                seen_ids.add(identifier)
                canonical(row)
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError(f"{filename}:{index}: {exc}") from exc
            yield row


def family(row):
    # Entire categories are held together because numeric variants share templates.
    return row["metadata"]["category"]


def shape(value):
    if isinstance(value, dict):
        return {key: shape(child) for key, child in value.items()}
    if isinstance(value, list):
        return sorted({canonical(shape(child)) for child in value})
    return type(value).__name__


def preprocess(source: Path, output: Path):
    with ZipFile(source) as archive:
        raw = {row["metadata"]["id"]: row for row in read_records(archive, DATASET)}
        splits = {split: list(read_records(archive, f"{split}.jsonl")) for split in SPLITS}
    input_counts = Counter(canonical([row["instruction"], row["input"]]) for row in raw.values())
    by_family = defaultdict(set)
    by_template = defaultdict(set)
    seen = set()
    for split, records in splits.items():
        for row in records:
            identifier = row["metadata"]["id"]
            if identifier in seen or raw.get(identifier) != row:
                raise ValueError(f"Split overlap or mismatch at {identifier}")
            seen.add(identifier)
            by_family[family(row)].add(split)
            template = canonical([row["instruction"].strip().lower(), shape(row["input"])])
            by_template[template].add(split)
    if seen != raw.keys():
        raise ValueError("Original splits do not cover the complete dataset")

    categories = sorted(by_family, key=lambda name: hashlib.sha256(name.encode()).hexdigest())
    if len(categories) < 5:
        raise ValueError("Need at least five scenario families")
    holdouts = {"validation": set(categories[:2]), "test": set(categories[2:4])}
    holdouts["train"] = set(categories[4:])
    clean = {
        key: [
            row
            for row in rows
            if family(row) in holdouts[key]
            and input_counts[canonical([row["instruction"], row["input"]])] == 1
        ]
        for key, rows in splits.items()
    }
    if any(not rows for rows in clean.values()):
        raise ValueError("A family holdout removed an entire split")
    output.mkdir(parents=True, exist_ok=True)
    for split, rows in clean.items():
        with (output / f"{split}.jsonl").open("w", encoding="utf-8") as stream:
            for row in rows:
                stream.write(
                    canonical(
                        {
                            "messages": [
                                {
                                    "role": "user",
                                    "content": canonical(
                                        {
                                            "instruction": row["instruction"],
                                            "input": row["input"],
                                        }
                                    ),
                                },
                                {"role": "assistant", "content": canonical(row["output"])},
                            ],
                            "metadata": row["metadata"],
                        }
                    )
                    + "\n"
                )
    report = {
        "original_counts": {split: len(rows) for split, rows in splits.items()},
        "clean_counts": {split: len(rows) for split, rows in clean.items()},
        "excluded_counts": {split: len(rows) - len(clean[split]) for split, rows in splits.items()},
        "records_with_duplicate_inputs": sum(n for n in input_counts.values() if n > 1),
        "shared_original_families": sum(len(items) > 1 for items in by_family.values()),
        "shared_original_templates": sum(len(items) > 1 for items in by_template.values()),
        "families": {split: sorted(names) for split, names in holdouts.items()},
        "training_categories": dict(Counter(family(row) for row in clean["train"])),
    }
    (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(preprocess(args.archive, args.output), indent=2))
