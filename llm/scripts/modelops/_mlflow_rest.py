"""Small standard-library MLflow Registry client for host deployment processes."""

from __future__ import annotations

import base64
import json
import os
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from _mlflow_model import ResolvedModel


def tags_dict(items) -> dict[str, str]:
    if isinstance(items, dict):
        return dict(items)
    return {item["key"]: item.get("value", "") for item in items or []}


def entity(data):
    return SimpleNamespace(**{**data, "tags": tags_dict(data.get("tags"))})


class RegistryError(RuntimeError):
    def __init__(self, endpoint, status_code, detail):
        super().__init__(f"MLflow {endpoint}: HTTP {status_code}: {detail}")
        self.status_code = status_code
        try:
            self.error_code = json.loads(detail).get("error_code")
        except (ValueError, AttributeError):
            self.error_code = None


class RegistryClient:
    def __init__(self, uri: str | None = None, timeout: float | None = None):
        self.uri = (
            uri or os.environ.get("MLFLOW_TRACKING_URI", "http://localhost:15000")
        ).rstrip("/")
        if urlparse(self.uri).scheme not in {"http", "https"}:
            raise ValueError("Deployment requires an HTTP(S) MLFLOW_TRACKING_URI")
        self.timeout = timeout or float(
            os.environ.get("MLFLOW_HTTP_REQUEST_TIMEOUT", "15")
        )

    def request(self, endpoint: str, method="GET", **data):
        url = f"{self.uri}/api/2.0/mlflow/{endpoint}"
        headers = {"Content-Type": "application/json"}
        if token := os.environ.get("MLFLOW_TRACKING_TOKEN"):
            headers["Authorization"] = f"Bearer {token}"
        elif username := os.environ.get("MLFLOW_TRACKING_USERNAME"):
            password = os.environ.get("MLFLOW_TRACKING_PASSWORD", "")
            encoded = base64.b64encode(f"{username}:{password}".encode()).decode()
            headers["Authorization"] = f"Basic {encoded}"
        body = None
        if method == "GET":
            url += "?" + urlencode(data)
        else:
            body = json.dumps(data).encode()
        try:
            with urlopen(
                Request(url, data=body, headers=headers, method=method),
                timeout=self.timeout,
            ) as response:
                return json.loads(response.read() or b"{}")
        except HTTPError as error:
            detail = error.read(2048).decode(errors="replace")
            raise RegistryError(endpoint, error.code, detail) from error

    def get_registered_model(self, name):
        return entity(
            self.request("registered-models/get", name=name)["registered_model"]
        )

    def get_model_version(self, name, version):
        return entity(
            self.request("model-versions/get", name=name, version=str(version))[
                "model_version"
            ]
        )

    def get_model_version_by_alias(self, name, alias):
        return entity(
            self.request("registered-models/alias", name=name, alias=alias)[
                "model_version"
            ]
        )

    def iter_model_versions(self, name):
        if not name or any(char in name for char in "'\\"):
            raise ValueError("Unsupported deployment model name")
        page_token = ""
        while True:
            page = self.request(
                "model-versions/search",
                filter=f"name = '{name}'",
                max_results=100,
                page_token=page_token,
            )
            for version in page.get("model_versions", []):
                yield entity(version)
            next_token = page.get("next_page_token", "")
            if not next_token:
                return
            if next_token == page_token:
                raise RuntimeError("MLflow returned a repeated page token")
            page_token = next_token

    def set_model_version_tag(self, name, version, key, value):
        self.request(
            "model-versions/set-tag",
            "POST",
            name=name,
            version=str(version),
            key=key,
            value=str(value),
        )

    def delete_model_version_tag(self, name, version, key):
        self.request(
            "model-versions/delete-tag",
            "DELETE",
            name=name,
            version=str(version),
            key=key,
        )

    def set_registered_model_tag(self, name, key, value):
        self.request(
            "registered-models/set-tag", "POST", name=name, key=key, value=str(value)
        )

    def set_registered_model_alias(self, name, alias, version):
        self.request(
            "registered-models/alias",
            "POST",
            name=name,
            alias=alias,
            version=str(version),
        )


def configure_mlflow() -> RegistryClient:
    return RegistryClient()


def resolve_model(client, name, *, version=None, alias=None) -> ResolvedModel:
    if alias:
        model = client.get_model_version_by_alias(name, alias)
    elif version is not None:
        model = client.get_model_version(name, version)
    else:
        raise ValueError("Either version or alias is required")
    registered = client.get_registered_model(name)
    return ResolvedModel(
        name=name,
        version=str(model.version),
        alias=alias,
        source=getattr(model, "source", None),
        tags=model.tags,
        registered_model_tags=registered.tags,
    )
