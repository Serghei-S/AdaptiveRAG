import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

DEFAULT_MODELS = ["qwen3.5:4b-q4_K_M", "qwen3.5:9b-q4_K_M"]
DEFAULT_PROMPT = (
    "Кратко, не более 120 слов, объясни по-русски разницу между dense, sparse "
    "и hybrid retrieval в RAG. Не придумывай источники."
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Benchmark local Ollama models.")
    parser.add_argument("--base-url", default="http://127.0.0.1:11434")
    parser.add_argument("--models", nargs="+", default=DEFAULT_MODELS)
    parser.add_argument("--prompt", default=DEFAULT_PROMPT)
    parser.add_argument("--num-ctx", type=int, default=4_096)
    parser.add_argument("--num-predict", type=int, default=160)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/benchmarks/ollama_models.json"),
    )
    return parser.parse_args()


def duration_seconds(nanoseconds: int | float | None) -> float:
    return round(float(nanoseconds or 0) / 1_000_000_000, 3)


def benchmark_model(
    client: httpx.Client,
    base_url: str,
    model: str,
    prompt: str,
    num_ctx: int,
    num_predict: int,
) -> dict[str, Any]:
    response = client.post(
        f"{base_url.rstrip('/')}/api/chat",
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "think": False,
            "keep_alive": "2m",
            "options": {
                "num_ctx": num_ctx,
                "num_predict": num_predict,
                "temperature": 0,
                "seed": 42,
            },
        },
    )
    response.raise_for_status()
    payload = response.json()
    running = client.get(f"{base_url.rstrip('/')}/api/ps")
    running.raise_for_status()
    model_state = next(
        (
            item
            for item in running.json().get("models", [])
            if item.get("name", "").startswith(model)
        ),
        None,
    )
    eval_count = int(payload.get("eval_count", 0))
    eval_seconds = duration_seconds(payload.get("eval_duration"))
    result = {
        "model": model,
        "answer": payload.get("message", {}).get("content", ""),
        "load_seconds": duration_seconds(payload.get("load_duration")),
        "prompt_tokens": payload.get("prompt_eval_count", 0),
        "prompt_seconds": duration_seconds(payload.get("prompt_eval_duration")),
        "generated_tokens": eval_count,
        "generation_seconds": eval_seconds,
        "tokens_per_second": round(eval_count / eval_seconds, 2) if eval_seconds else 0,
        "total_seconds": duration_seconds(payload.get("total_duration")),
        "runtime": model_state,
    }
    unload = client.post(
        f"{base_url.rstrip('/')}/api/generate",
        json={"model": model, "keep_alive": 0},
    )
    unload.raise_for_status()
    return result


def main() -> None:
    args = parse_args()
    results: list[dict[str, Any]] = []
    with httpx.Client(timeout=httpx.Timeout(300.0), trust_env=False) as client:
        for model in args.models:
            results.append(
                benchmark_model(
                    client=client,
                    base_url=args.base_url,
                    model=model,
                    prompt=args.prompt,
                    num_ctx=args.num_ctx,
                    num_predict=args.num_predict,
                )
            )

    report = {
        "created_at": datetime.now(UTC).isoformat(),
        "prompt": args.prompt,
        "num_ctx": args.num_ctx,
        "num_predict": args.num_predict,
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
