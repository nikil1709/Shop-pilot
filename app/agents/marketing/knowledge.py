"""Retrieve synthetic guidance topics without carrying example figures into decisions."""

import json
import logging
import re
from functools import lru_cache
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from .schemas import DecisionPacket, DecisionRequest


class MarketingSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="MARKETING_",
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )
    retrieval_train_jsonl: str = ""
    model_url: str = ""
    model_name: str = ""
    model_api_key: SecretStr = SecretStr("")
    model_local: str = "0"


def keywords(value):
    return frozenset(re.findall(r"[a-z]{3,}", value.lower()))


TOPICS = {
    "campaign_performance": "Separate attributed revenue from proven incremental revenue.",
    "budget_allocation": "Compare acquisition costs and conservative contribution across channels.",
    "discount_profitability": "Count discounts redeemed by buyers who would have bought anyway.",
    "customer_retention": "Measure repeat purchases across comparable cohorts and windows.",
    "channel_selection": "Use aggregate preferences and verify direct outreach consent.",
    "seasonal_campaigns": "Check local demand history for comparable dates before assuming uplift.",
    "inventory_aware_marketing": "Protect baseline demand and reserves before promoting excess.",
    "customer_segmentation": "Use aggregated purchase behaviour and product preferences.",
    "experiment_analysis": "Use a comparable control group to estimate campaign uplift.",
    "local_marketing": "Assess local reach, location and channel costs using shop evidence.",
    "break_even_analysis": "Compare required orders with conservative demand and sellable stock.",
    "strategy_comparison": "Compare strategies over one period and state their operational risks.",
}
LOGGER = logging.getLogger(__name__)


@lru_cache(maxsize=8)
def load_examples(filename: str, modified_at: int):
    examples = []
    with Path(filename).open(encoding="utf-8") as stream:
        for row in map(json.loads, stream):
            metadata = row.get("metadata", {})
            topic = metadata.get("category")
            if topic not in TOPICS:
                continue
            messages = row.get("messages", [])
            source = json.loads(messages[0]["content"]) if messages else {}
            inputs = source.get("input", {})
            evidence = keywords(
                " ".join(
                    str(item)
                    for item in [
                        source.get("instruction", ""),
                        inputs.get("business_type", ""),
                        inputs.get("city", ""),
                        " ".join(inputs.keys()),
                    ]
                )
            )
            identifier = metadata.get("id", "")
            source_id = identifier if re.fullmatch(r"MKT-[0-9]+", identifier) else None
            examples.append((topic, source_id, evidence))
    return tuple(examples)


def enrich(packet: DecisionPacket, request: DecisionRequest) -> DecisionPacket:
    config = MarketingSettings()
    applicable = ["budget_allocation", "inventory_aware_marketing", "strategy_comparison"]
    if request.season:
        applicable.insert(0, "seasonal_campaigns")
    if any(item.offer.model_fields_set for item in request.candidates):
        applicable.insert(0, "discount_profitability")
    selected_topics = []
    if config.retrieval_train_jsonl:
        index = Path(config.retrieval_train_jsonl)
        query = keywords(
            " ".join(
                [
                    request.business_type or "",
                    request.location or "",
                    request.season or "",
                    *(item.channel for item in request.candidates),
                ]
            )
        )
        try:
            matches = [
                (topic, identifier, len(query & evidence))
                for topic, identifier, evidence in load_examples(
                    str(index), index.stat().st_mtime_ns
                )
                if topic in applicable
            ]
        except (OSError, ValueError, AttributeError, IndexError, TypeError, KeyError):
            LOGGER.warning("Marketing retrieval index could not be loaded")
            matches = []
        for topic, identifier, _ in sorted(
            matches, key=lambda item: (applicable.index(item[0]), -item[2], item[1] or "")
        ):
            if topic not in selected_topics and len(selected_topics) < 3:
                selected_topics.append(topic)
                if identifier:
                    packet.reference_example_ids.append(identifier)
        if selected_topics:
            packet.reference_topics = selected_topics
            packet.explanation += " Synthetic guidance: " + " ".join(
                TOPICS[topic] for topic in selected_topics
            )
            packet.explanation_mode = "retrieval"

    endpoint = config.model_url
    name = config.model_name
    if not endpoint or not name or packet.status != "recommended":
        return packet

    # Only share controlled topic text and categorical flags with the configured provider.
    prompt = {
        "status": packet.status,
        "confidence": packet.confidence,
        "channels": [item.channel for item in packet.recommended_campaigns],
        "guidance": [TOPICS[t] for t in selected_topics],
    }
    headers = {"Content-Type": "application/json"}
    key = config.model_api_key.get_secret_value()
    if key:
        headers["Authorization"] = f"Bearer {key}"
    messages = [
        {
            "role": "system",
            "content": (
                "Summarise this marketing plan in one qualitative sentence. "
                "Use supplied facts only. Omit figures and external actions."
            ),
        },
        {"role": "user", "content": json.dumps(prompt)},
    ]
    try:
        model_request = Request(
            endpoint,
            json.dumps(
                {
                    "model": name,
                    "messages": messages,
                    "max_tokens": 90,
                    "temperature": 0,
                }
            ).encode(),
            headers,
        )
        with urlopen(model_request, timeout=5) as response:
            body = json.loads(response.read(100_000))
        narrative = body["choices"][0]["message"]["content"].strip()
        unsupported = {"guarantee", "guaranteed", "definitely", "certainly"}
        if (
            narrative
            and len(narrative) <= 450
            and not any(c.isnumeric() for c in narrative)
            and not (keywords(narrative) & unsupported)
            and (not key or key not in narrative)
        ):
            packet.explanation += " Model commentary: " + narrative
            packet.explanation_mode = "local_model" if config.model_local == "1" else "api_model"
    except (URLError, ValueError, KeyError, IndexError, AttributeError, OSError, TypeError):
        LOGGER.warning("Marketing narration failed. Used available offline explanation.")
    return packet
