"""Reproducible performance benchmark for MoodMentor NLP, Transformer, and API layers."""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import tempfile
import time
from pathlib import Path
from typing import Any

import psutil
import torch
from fastapi.testclient import TestClient

from moodmentor.config import get_settings, reset_settings_cache
from moodmentor.database.connection import get_engine, reset_engine_cache
from moodmentor.database.models import Base
from moodmentor.emotion.emotion_service import predict_emotions_batch
from moodmentor.preprocessing import preprocess_text
from moodmentor.sentiment.vader_analyzer import analyze_vader_sentiment

SAMPLE_POOL: tuple[str, ...] = (
    "I feel stressed and overwhelmed with all the overlapping deadlines this week.",
    "Today was surprisingly peaceful; taking a slow walk cleared my mind.",
    "I am genuinely grateful for my friend calling to check in on me tonight.",
    "Nothing seems to be going right today, and I just feel tired and discouraged.",
    "I am excited about the new project, though a little nervous about presenting it!",
    "Just finished organizing my desk and writing out tomorrow's schedule.",
    "I feel angry about how the meeting went, and I need some space to cool down.",
    "I am proud of myself for setting healthy boundaries and logging off on time.",
)


def build_benchmark_texts(count: int) -> list[str]:
    return [SAMPLE_POOL[i % len(SAMPLE_POOL)] for i in range(count)]


def measure_stage_timings(
    texts: list[str],
    *,
    model_name: str = "distilbert",
    batch_size: int = 32,
) -> dict[str, Any]:
    proc = psutil.Process(os.getpid())
    rss_before_mb = round(proc.memory_info().rss / (1024 * 1024), 2)

    t0 = time.perf_counter()
    prep_results = [preprocess_text(t) for t in texts]
    prep_sec = time.perf_counter() - t0

    t1 = time.perf_counter()
    _ = [analyze_vader_sentiment(p.cleaned_text) for p in prep_results]
    vader_sec = time.perf_counter() - t1

    # Warm up transformer once so model load time is separated from batch inference
    _ = predict_emotions_batch([prep_results[0].cleaned_text], model_name=model_name)

    t2 = time.perf_counter()
    _ = predict_emotions_batch(
        [p.cleaned_text for p in prep_results],
        model_name=model_name,
        batch_size=batch_size,
    )
    transformer_sec = time.perf_counter() - t2

    rss_after_mb = round(proc.memory_info().rss / (1024 * 1024), 2)
    total_pipeline_sec = prep_sec + vader_sec + transformer_sec

    return {
        "entry_count": len(texts),
        "model_name": model_name,
        "batch_size": batch_size,
        "preprocessing_seconds": round(prep_sec, 4),
        "vader_seconds": round(vader_sec, 4),
        "transformer_batch_seconds": round(transformer_sec, 4),
        "total_pipeline_seconds": round(total_pipeline_sec, 4),
        "entries_per_second": round(len(texts) / max(total_pipeline_sec, 1e-6), 2),
        "target_500_under_120s_met": (
            total_pipeline_sec < 120.0 if len(texts) >= 500 else None
        ),
        "memory_rss_before_mb": rss_before_mb,
        "memory_rss_after_mb": rss_after_mb,
    }


def measure_api_latency(num_requests: int = 25, model_name: str = "distilbert") -> dict[str, Any]:
    """Measure end-to-end FastAPI /analyze p50 and p95 latency on local SQLite test DB."""
    import gc

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = Path(tmpdir) / "bench.db"
        os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
        os.environ["RATE_LIMIT_REQUESTS_PER_MINUTE"] = "10000"
        reset_settings_cache()
        reset_engine_cache()

        from moodmentor.api.main import create_app

        engine = get_engine()
        Base.metadata.create_all(bind=engine)
        app = create_app()

        latencies_ms: list[float] = []
        with TestClient(app) as client:
            client.post(
                "/auth/register",
                json={"email": "bench@example.com", "password": "BenchmarkPassword123!"},
            )
            login_resp = client.post(
                "/auth/login",
                json={"email": "bench@example.com", "password": "BenchmarkPassword123!"},
            )
            token = login_resp.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # Warm-up request
            client.post(
                "/analyze",
                json={"text": SAMPLE_POOL[0], "model": model_name, "save_history": True},
                headers=headers,
            )

            for i in range(num_requests):
                t0 = time.perf_counter()
                resp = client.post(
                    "/analyze",
                    json={
                        "text": SAMPLE_POOL[i % len(SAMPLE_POOL)],
                        "model": model_name,
                        "save_history": True,
                    },
                    headers=headers,
                )
                assert resp.status_code == 200, resp.text
                latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        engine.dispose()
        gc.collect()
        reset_engine_cache()

    sorted_lat = sorted(latencies_ms)
    p95_idx = min(len(sorted_lat) - 1, int(0.95 * len(sorted_lat)))
    return {
        "num_requests": num_requests,
        "model_name": model_name,
        "p50_ms": round(statistics.median(sorted_lat), 2),
        "p95_ms": round(sorted_lat[p95_idx], 2),
        "mean_ms": round(statistics.mean(sorted_lat), 2),
        "min_ms": round(min(sorted_lat), 2),
        "max_ms": round(max(sorted_lat), 2),
        "target_p95_under_500ms_met": sorted_lat[p95_idx] < 500.0,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run MoodMentor performance benchmarks.")
    parser.add_argument("--entries", type=int, default=500)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--model", default="distilbert", choices=["distilbert", "bert"])
    parser.add_argument("--api-requests", type=int, default=25)
    parser.add_argument("--output", type=Path, default=Path("models/benchmark_results.json"))
    args = parser.parse_args()

    texts = build_benchmark_texts(args.entries)
    results = {
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "cpu_count": os.cpu_count(),
            "torch_version": torch.__version__,
            "device": "cuda" if torch.cuda.is_available() else "cpu",
            "settings_model_name": get_settings().model_name,
        },
        "pipeline_batch": measure_stage_timings(
            texts,
            model_name=args.model,
            batch_size=args.batch_size,
        ),
        "api_single_request": measure_api_latency(
            num_requests=args.api_requests,
            model_name=args.model,
        ),
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()

