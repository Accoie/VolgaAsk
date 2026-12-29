"""Метрики поиска по уникальным идентификаторам эталонных фрагментов."""

import math
import statistics
from collections.abc import Sequence

from database.models import Chunk

TOP_K = 5
METRICS = ("hit_rate", "recall", "precision", "mrr")


def retrieval_metrics(found: Sequence[Chunk], gold_ids: set[int]) -> dict[str, float]:
    if not gold_ids:
        raise ValueError("Для оценки нужен хотя бы один эталонный фрагмент.")

    matches = set()
    reciprocal_rank = 0.0
    for rank, chunk in enumerate(found, 1):
        if chunk.id not in gold_ids:
            continue
        if not matches:
            reciprocal_rank = 1 / rank
        matches.add(chunk.id)

    return {
        "hit_rate": int(bool(matches)),
        "recall": len(matches) / len(gold_ids),
        "precision": len(matches) / len(found) if found else 0,
        "mrr": reciprocal_rank,
    }


def score_search_stages(ranked: list[Chunk], expanded: list[Chunk], gold_ids: set[int]) -> dict:
    return {
        "gold_ids": sorted(gold_ids),
        "top5_ids": [chunk.id for chunk in ranked],
        "linked_ids": [chunk.id for chunk in expanded[len(ranked) :]],
        "top5": retrieval_metrics(ranked, gold_ids),
        "expanded_recall": retrieval_metrics(expanded, gold_ids)["recall"],
    }


def average_metrics(rows: list[dict]) -> dict[str, float]:
    return {key: statistics.mean(row[key] for row in rows) for key in METRICS}


def summarize_method(cases: list[dict], method: str) -> dict:
    rows = [case[method] for case in cases]
    matches = sum(len(set(case["gold"]).intersection(case[method]["ids"])) for case in cases)
    return {
        **average_metrics(rows),
        "complete": sum(row["recall"] == 1 for row in rows),
        "hits": sum(row["hit_rate"] for row in rows),
        "first": sum(row["mrr"] == 1 for row in rows),
        "matches": matches,
        "returned": sum(len(row["ids"]) for row in rows),
    }


def summarize_generation(runs: list[dict]) -> dict:
    scored = [run for run in runs if "error" not in run]
    timings = [run["generation_ms"] for run in runs if "generation_ms" in run]
    return {
        "scored": len(scored),
        "errors": len(runs) - len(scored),
        "answer_accuracy": statistics.mean(run["correct"] for run in scored) if scored else None,
        "faithfulness": statistics.mean(run["faithful"] for run in scored) if scored else None,
        "generation_ms_median": statistics.median(timings) if timings else None,
    }


def summarize(results: list[dict], with_generation: bool = False) -> dict:
    averages = average_metrics([row["top5"] for row in results])
    summary: dict = {f"{metric}@{TOP_K}": value for metric, value in averages.items()}
    summary["expanded_recall"] = statistics.mean(row["expanded_recall"] for row in results)
    for key in ("search_ms", "retrieval_ms"):
        times = sorted(row[key] for row in results)
        summary[f"{key}_median"] = statistics.median(times)
        summary[f"{key}_mean"] = statistics.mean(times)
        summary[f"{key}_p95"] = times[math.ceil(0.95 * len(times)) - 1]
    if with_generation:
        for mode in ("retrieved", "oracle"):
            summary[mode] = summarize_generation([row[mode] for row in results])
    return summary
