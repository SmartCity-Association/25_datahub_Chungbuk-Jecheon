"""Create the hybrid Qdrant collection without ingesting documents.

Use when provisioning ``QDRANT_COLLECTION`` before ingest (avoids rag-worker 404).

Examples:
    cd backend/ingest-worker && uv run python -m app.cli.bootstrap_qdrant
    uv run python -m app.cli.bootstrap_qdrant --collection rag_chunks --dim 1024
"""

from __future__ import annotations

import argparse
import logging
import sys

from app.config import settings
from app.indexing.qdrant_writer import bootstrap_qdrant_collection

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Ensure the hybrid Qdrant collection exists (dense + sparse BM25 leg).",
    )
    parser.add_argument(
        "--collection",
        default=None,
        help=f"Collection name (default: {settings.qdrant_collection} from env).",
    )
    parser.add_argument(
        "--dim",
        type=int,
        default=None,
        help=f"Dense vector size (default: {settings.embed_dim} / EMBED_DIM). Must match embedding model.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    bootstrap_qdrant_collection(
        collection_name=args.collection,
        dense_dim=args.dim,
    )
    name = args.collection or settings.qdrant_collection
    dim = args.dim if args.dim is not None else settings.embed_dim
    print(f"OK — Qdrant collection {name!r} is ready (dense_dim={dim}).", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
