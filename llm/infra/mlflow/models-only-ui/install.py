"""Add the Models-only browser shell to the pinned MLflow distribution."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import re
from importlib.metadata import version
from pathlib import Path


SUPPORTED_VERSION = "3.18.0"
ASSETS_DIR = Path(__file__).resolve().parent
MARKER = '<!-- mlflow-models-only-ui -->'
INJECTION = re.compile(
    r'<!-- mlflow-models-only-ui -->.*?<!-- /mlflow-models-only-ui -->', re.DOTALL
)


def install(build_dir: Path) -> None:
    index_file = build_dir / "index.html"
    html = index_file.read_text(encoding="utf-8")
    if '</head>' not in html or 'static-files/static/js/' not in html:
        raise ValueError(f"Unrecognized MLflow UI index: {index_file}")

    # Content hashes prevent browsers caching an older customization after a rebuild.
    files = {}
    for source in ("models-only.css", "models-only.js", "deployments.js"):
        stem, extension = source.rsplit(".", 1)
        content = (ASSETS_DIR / source).read_bytes()
        digest = hashlib.sha256(content).hexdigest()[:12]
        filename = f"{stem}.{digest}.{extension}"
        (build_dir / filename).write_bytes(content)
        files[source] = filename

    injection = (
        f'{MARKER}\n'
        f'<link rel="stylesheet" href="static-files/{files["models-only.css"]}"/>\n'
        f'<script src="static-files/{files["models-only.js"]}"></script>\n'
        f'<script src="static-files/{files["deployments.js"]}"></script>\n'
        '<!-- /mlflow-models-only-ui -->'
    )
    # Execute before MLflow's deferred bundle, including on direct non-Models URLs.
    html = INJECTION.sub('', html).replace('</head>', f'{injection}</head>')
    index_file.write_text(html, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path, help="Explicit extracted build directory for UI verification.")
    args = parser.parse_args()
    if args.build_dir:
        build_dir = args.build_dir
    else:
        installed = version("mlflow")
        if installed != SUPPORTED_VERSION:
            raise SystemExit(f"Models-only UI supports MLflow {SUPPORTED_VERSION}; found {installed}")
        spec = importlib.util.find_spec("mlflow")
        build_dir = Path(spec.origin).parent / "server" / "js" / "build"
    install(build_dir)
    print(f"Installed Models-only UI in {build_dir}")


if __name__ == "__main__":
    main()
