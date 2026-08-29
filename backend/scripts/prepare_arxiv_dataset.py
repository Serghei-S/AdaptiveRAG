import argparse
import json
from pathlib import Path

from app.services.arxiv_dataset import DEFAULT_QUERY, prepare_dataset


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download and parse a small, page-aware arXiv evaluation dataset."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/sample_rag_hallucination"),
    )
    parser.add_argument("--query", default=DEFAULT_QUERY)
    parser.add_argument("--limit", type=int, default=6)
    parser.add_argument("--request-delay", type=float, default=3.0)
    parser.add_argument("--force", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if not 1 <= args.limit <= 25:
        raise SystemExit("--limit must be between 1 and 25")
    manifest = prepare_dataset(
        output_dir=args.output,
        query=args.query,
        limit=args.limit,
        request_delay_seconds=args.request_delay,
        force=args.force,
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

