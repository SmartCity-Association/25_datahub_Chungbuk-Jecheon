from __future__ import annotations

import zipfile
from pathlib import Path
from xml.etree import ElementTree

from app.models.nodes import ParsedNode


def parse_hwpx(file_path: Path) -> list[ParsedNode]:
    nodes: list[ParsedNode] = []
    with zipfile.ZipFile(file_path) as zf:
        xml_names = [name for name in zf.namelist() if name.lower().endswith(".xml")]
        section_names = [name for name in xml_names if "contents/section" in name.lower()]
        for name in sorted(section_names or xml_names):
            try:
                root = ElementTree.fromstring(zf.read(name))
            except ElementTree.ParseError:
                continue
            texts = [elem.text.strip() for elem in root.iter() if elem.text and elem.text.strip()]
            if texts:
                nodes.append(ParsedNode(text="\n".join(texts), node_type="section"))
    return nodes
