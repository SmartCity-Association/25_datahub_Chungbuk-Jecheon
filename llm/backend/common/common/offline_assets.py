"""Prefetch and exercise the CPU models embedded in offline worker images."""

import argparse
import os
from pathlib import Path


def run(check=False, docling=False):
    from fastembed import SparseTextEmbedding

    model = SparseTextEmbedding(model_name="Qdrant/bm25", local_files_only=check)
    vectors = list(model.embed(["offline bundle verification"]))
    if len(vectors) != 1 or not len(vectors[0].indices):
        raise RuntimeError("Sparse model verification failed")
    if docling:
        artifacts = Path("/opt/smartcity/assets/docling")
        if not check:
            from docling.utils.model_downloader import download_models

            download_models(
                output_dir=artifacts, with_layout=True, with_tableformer=True,
                with_code_formula=False, with_picture_classifier=False, with_rapidocr=False,
            )
        else:
            # Match the production PDF parser and load its models with network disabled.
            os.environ["DOCLING_ARTIFACTS_PATH"] = str(artifacts)
            from app.parsers.pdf_parser import _build_docling_converter
            from docling.datamodel.base_models import InputFormat

            _build_docling_converter().initialize_pipeline(InputFormat.PDF)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "check"))
    parser.add_argument("--docling", action="store_true")
    args = parser.parse_args()
    run(check=args.command == "check", docling=args.docling)
