"""Evaluate generated responses on a prepared held-out split."""

import argparse
import json
import math
import re
from collections import Counter
from pathlib import Path

from inference import load_generator


def numeric_fields(value, path=()):
    if isinstance(value, dict):
        for name, item in value.items():
            yield from numeric_fields(item, (*path, name))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from numeric_fields(item, (*path, index))
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        yield path, value


def object_from(text):
    def invalid(value):
        raise ValueError(f"Non-finite JSON number: {value}")

    try:
        parsed = json.loads(text, parse_constant=invalid)
    except ValueError:
        return None
    return parsed if isinstance(parsed, dict) else None


def terms(value):
    if not isinstance(value, list):
        return set()
    return set(re.findall(r"[a-z]{4,}", " ".join(str(item) for item in value).lower()))


def close(left, right):
    return math.isclose(left, right, rel_tol=0.01, abs_tol=0.01)


def score(actual, expected, inputs):
    counts = Counter()
    counts["records"] = 1
    wanted = dict(numeric_fields(expected.get("calculations", {})))
    counts["numerical_expected"] = len(wanted)
    if expected.get("missing_information"):
        counts["missing_information_expected"] = 1
    if actual is None:
        return counts
    counts["valid_json"] = 1
    counts["valid_structure"] = int(
        isinstance(actual.get("status"), str)
        and isinstance(actual.get("calculations"), dict)
        and isinstance(actual.get("recommendations"), list)
        and isinstance(actual.get("missing_information"), list)
    )
    counts["matching_status"] = int(actual.get("status") == expected.get("status"))
    produced = dict(numeric_fields(actual.get("calculations", {})))
    counts["numerical_correct"] = sum(
        key in produced and close(value, produced[key]) for key, value in wanted.items()
    )
    counts["unsupported_numerical_fields"] = sum(key not in wanted for key in produced)
    counts["produced_numerical_fields"] = len(produced)
    if counts["missing_information_expected"]:
        counts["missing_information_handled"] = int(
            bool(actual.get("missing_information"))
            and bool(
                terms(actual.get("missing_information")) & terms(expected["missing_information"])
            )
        )
    reference = terms(expected.get("recommendations"))
    counts["recommendation_keyword_overlap"] = int(
        bool(reference & terms(actual.get("recommendations")))
    )
    output_terms = terms(actual.get("assumptions")) | terms(actual.get("recommendations"))
    counts["forecast_uncertainty_mentioned"] = int(
        bool(output_terms & {"forecast", "uncertainty", "hypothetical", "estimated"})
    )
    packet = actual.get("decision_packet")
    expected_packet = expected.get("decision_packet")
    if isinstance(packet, dict) and isinstance(expected_packet, dict):
        counts["matching_recipient_category_and_approval"] = int(
            all(
                packet.get(key) == expected_packet.get(key)
                for key in ("recipient", "category", "approval_status")
            )
        )
        budget = inputs.get("finance_management_agent", {}).get("campaign_budget_inr")
        spend = packet.get("recommended_campaign_spend_inr")
        if isinstance(budget, (int, float)):
            counts["budget_checkable"] = 1
            counts["within_budget"] = int(isinstance(spend, (int, float)) and 0 <= spend <= budget)
    stock = inputs.get("inventory_management_agent", {}).get("available_units")
    proposed = (
        (actual.get("calculations") or {}).get("estimated_orders")
        if (isinstance(actual.get("calculations"), dict))
        else None
    )
    if isinstance(stock, (int, float)) and ("estimated_orders",) in wanted:
        counts["inventory_checkable"] = 1
        counts["within_inventory"] = int(
            isinstance(proposed, (int, float)) and 0 <= proposed <= stock
        )
    return counts


def evaluate(model, adapter, dataset):
    generate = load_generator(model, adapter)
    total = Counter()
    with dataset.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            messages = row["messages"]
            expected = json.loads(messages[-1]["content"])
            request = json.loads(messages[0]["content"])
            total.update(score(object_from(generate(messages[:-1])), expected, request["input"]))
    return dict(total)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path)
    parser.add_argument("dataset", type=Path, help="Prepared held-out test.jsonl")
    parser.add_argument("--adapter", type=Path)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.model, args.adapter, args.dataset), indent=2))
