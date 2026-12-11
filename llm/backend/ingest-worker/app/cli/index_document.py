"""CLI for offline document indexing.

Examples:
    uv run python -m app.cli.index_document ../../data/sample_data --dry-run
    uv run python -m app.cli.index_document ./doc.pdf --upsert --collection chungbuk_docs
    uv run python -m app.cli.index_document ./doc.pdf --upsert --save-metadata
"""

from __future__ import annotations

import argparse
import sys

from app.config import settings
from app.indexing.qdrant_writer import upsert_to_qdrant
from app.pipeline import discover_inputs, run_offline_pipeline
from app.tagging.access_control import normalize_access_scope
from app.utils import dump_json, ensure_supported_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the offline RAG indexing pipeline for files or directories.")
    parser.add_argument("path", help="Document file or directory to index.")
    parser.add_argument("--dry-run", action="store_true", help="Parse/chunk only and print JSON. This is the default.")
    parser.add_argument("--upsert", action="store_true", help="Embed and upsert chunks into Qdrant.")
    parser.add_argument(
        "--collection",
        default=settings.qdrant_collection,
        help=f"Qdrant collection name. Default: {settings.qdrant_collection}",
    )
    parser.add_argument("--sparse-model", default=settings.sparse_model, help="fastembed sparse model name.")
    parser.add_argument("--chunk-size", type=int, default=None, help="Override chunk size in characters.")
    parser.add_argument("--chunk-overlap", type=int, default=None, help="Override chunk overlap in characters.")
    parser.add_argument("--data-source-type", default=None, help="Override data_source_type metadata.")
    parser.add_argument(
        "--access-scope",
        choices=("open", "close"),
        default=None,
        help="Override access_scope metadata. Allowed values: open, close.",
    )
    parser.add_argument("--include-nodes", action="store_true", help="Include parsed nodes in dry-run JSON output.")
    parser.add_argument("--save-metadata", action="store_true", help="Save document/chunk metadata to PostgreSQL.")
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="Skip files whose checksum already exists in PostgreSQL.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.dry_run and (args.upsert or args.save_metadata):
        parser.error("--dry-run cannot be combined with --upsert or --save-metadata")
    root = ensure_supported_path(args.path)
    upload_to_storage = _should_upload_to_storage(args)

    inputs = discover_inputs(root)
    if not inputs:
        print(f"No supported files found under {root}", file=sys.stderr)
        return 1

    summaries = []
    for file_path in inputs:
        result = run_offline_pipeline(
            file_path,
            chunk_size=args.chunk_size,
            chunk_overlap=args.chunk_overlap,
            skip_if_exists=args.skip_existing,
            upload_to_storage=upload_to_storage,
        )
        if result is None:
            summaries.append({"file": str(file_path), "status": "skipped_duplicate"})
            continue
        _apply_cli_metadata(
            result,
            data_source_type=args.data_source_type,
            access_scope=args.access_scope,
        )
        summary = result.to_dict(include_nodes=args.include_nodes)
        summary["debug"] = _debug_summary(
            storage_write_enabled=upload_to_storage,
            object_key=result.metadata.object_key,
            parser=result.metadata.parser,
            parser_metadata=result.metadata.parser_metadata,
        )
        if args.upsert:
            summary["upserted_points"] = upsert_to_qdrant(
                result,
                collection_name=args.collection,
                sparse_model=args.sparse_model,
            )
            summary["collection"] = args.collection
        if args.save_metadata:
            from app.indexing.metadata_db import save_pipeline_result

            save_pipeline_result(result)
            summary["metadata_saved"] = True
        summaries.append(summary)

    print(dump_json({"file_count": len(inputs), "results": summaries}))
    return 0


def _should_upload_to_storage(args: argparse.Namespace) -> bool:
    return bool(args.upsert or args.save_metadata)


def _apply_cli_metadata(result, *, data_source_type: str | None, access_scope: str | None) -> None:
    resolved_access_scope = normalize_access_scope(access_scope)
    resolved_organization_code = settings.organization_code
    result.metadata.tenant_id = settings.tenant_id
    result.metadata.organization_code = resolved_organization_code
    if data_source_type:
        result.metadata.data_source_type = data_source_type
    if resolved_access_scope:
        result.metadata.access_scope = resolved_access_scope
    result.metadata.parser_metadata["tenant_id"] = settings.tenant_id
    if resolved_organization_code:
        result.metadata.parser_metadata["organization_code"] = resolved_organization_code
    for chunk in result.chunks:
        chunk.tenant_id = settings.tenant_id
        chunk.organization_code = resolved_organization_code
        if data_source_type:
            chunk.data_source_type = data_source_type
        if resolved_access_scope:
            chunk.access_scope = resolved_access_scope


def _debug_summary(
    *,
    storage_write_enabled: bool,
    object_key: str | None,
    parser: str,
    parser_metadata: dict,
) -> dict:
    return {
        "storage_write_enabled": storage_write_enabled,
        "object_key": object_key,
        "parser": parser,
        "parser_metadata": parser_metadata,
    }


if __name__ == "__main__":
    raise SystemExit(main())
