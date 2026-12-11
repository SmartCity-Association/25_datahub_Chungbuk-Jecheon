"""Lightweight binary Word (.doc) text extraction via catdoc."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from app.models.nodes import ParsedNode
from app.parsers.base_parser import BaseParser, ParsedDocument

_DEFAULT_TIMEOUT_SEC = 30


class DocParser(BaseParser):
    """Extract plain text from binary .doc files without LibreOffice."""

    supported_extensions: set[str] = {".doc"}

    def __init__(self, *, catdoc_binary: str = "catdoc", timeout_sec: int = _DEFAULT_TIMEOUT_SEC) -> None:
        self.catdoc_binary = catdoc_binary
        self.timeout_sec = timeout_sec

    async def parse(
        self,
        file_path: Path,
        artifacts_dir: Path | None = None,  # noqa: ARG002
    ) -> ParsedDocument:
        ext = file_path.suffix.lower()
        if ext != ".doc":
            raise ValueError(f"DocParser supports only .doc files: {ext}")

        text = _extract_text_with_catdoc(
            file_path,
            catdoc_binary=self.catdoc_binary,
            timeout_sec=self.timeout_sec,
        )
        return ParsedDocument(
            source_path=str(file_path),
            content=text,
            metadata={
                "parser": "catdoc",
                "selected_path": "catdoc_subprocess",
                "format": "doc",
            },
        )


def convert_doc_to_nodes(document: ParsedDocument) -> list[ParsedNode]:
    nodes = [
        ParsedNode(text=text, node_type="page", page_number=index)
        for index, text in enumerate(_split_pages(document.content), start=1)
    ]
    if not nodes:
        raise ValueError("No text extracted from .doc document")
    document.metadata["page_count"] = len(nodes)
    return nodes


def _extract_text_with_catdoc(
    file_path: Path,
    *,
    catdoc_binary: str,
    timeout_sec: int,
) -> str:
    try:
        completed = subprocess.run(
            [catdoc_binary, "-d", "utf-8", str(file_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
            check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("catdoc binary is required to parse .doc files") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"catdoc timed out after {timeout_sec}s while parsing .doc file") from exc

    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        message = (
            f"catdoc failed while parsing .doc file: {detail}" if detail else "catdoc failed while parsing .doc file"
        )
        raise RuntimeError(message)

    text = completed.stdout or ""
    if not text.strip():
        raise ValueError("No text extracted from .doc document")
    return text


def _split_pages(text: str) -> list[str]:
    return [normalized for raw_page in text.split("\f") if (normalized := _normalize_text(raw_page))]


def _normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
