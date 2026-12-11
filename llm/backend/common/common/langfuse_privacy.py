"""Redact complete OTel spans without discarding application traces.

Langfuse's mask callback covers observation IO and metadata, but not OTel
resources, status descriptions or automatic exception events. Scrub a copy
at the export boundary so host information cannot suppress an entire trace.
This module is imported only by services that install Langfuse/OTel.
"""

from __future__ import annotations

import base64
import os
from collections.abc import Sequence
from importlib.metadata import version
from typing import Any

from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import Event, ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult
from opentelemetry.sdk.util.instrumentation import InstrumentationScope
from opentelemetry.trace import Link, Status

from common.privacy import mask_langfuse_data, redact_pii


def redact_span(span: ReadableSpan) -> ReadableSpan:
    """Retain correlation, timing and error status while masking persisted text."""
    scope = span.instrumentation_scope
    resource = span.resource
    return ReadableSpan(
        name=redact_pii(span.name),
        context=span.context,
        parent=span.parent,
        kind=span.kind,
        start_time=span.start_time,
        end_time=span.end_time,
        attributes=redact_pii(dict(span.attributes or {})),
        status=Status(span.status.status_code, redact_pii(span.status.description)),
        events=[
            Event(
                name=redact_pii(event.name),
                attributes=redact_pii(dict(event.attributes or {})),
                timestamp=event.timestamp,
            )
            for event in span.events
        ],
        links=[
            Link(context=link.context, attributes=redact_pii(dict(link.attributes or {})))
            for link in span.links
        ],
        resource=Resource(
            redact_pii(dict(resource.attributes or {})),
            schema_url=redact_pii(resource.schema_url),
        ) if resource is not None else None,
        instrumentation_scope=InstrumentationScope(
            name=redact_pii(scope.name),
            version=redact_pii(scope.version),
            schema_url=redact_pii(scope.schema_url),
            attributes=redact_pii(dict(scope.attributes or {})),
        ) if scope is not None else None,
    )


class RedactingSpanExporter(SpanExporter):
    """Apply redaction before an exporter serializes or transmits any span."""

    def __init__(self, exporter: SpanExporter) -> None:
        self._exporter = exporter

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        return self._exporter.export([redact_span(span) for span in spans])

    def shutdown(self) -> None:
        self._exporter.shutdown()

    def force_flush(self, timeout_millis: int = 30_000) -> bool:
        return self._exporter.force_flush(timeout_millis=timeout_millis)


def create_langfuse_span_exporter(*, public_key: str, secret_key: str, base_url: str) -> SpanExporter:
    """Use the pinned Langfuse SDK's OTLP HTTP transport settings with redaction."""
    auth = base64.b64encode(f"{public_key}:{secret_key}".encode()).decode("ascii")
    path = os.environ.get("LANGFUSE_OTEL_TRACES_EXPORT_PATH") or "api/public/otel/v1/traces"
    exporter = OTLPSpanExporter(
        endpoint=f"{base_url.rstrip('/')}/{path.lstrip('/')}",
        headers={
            "Authorization": f"Basic {auth}",
            "x-langfuse-sdk-name": "python",
            "x-langfuse-sdk-version": version("langfuse"),
            "x-langfuse-public-key": public_key,
        },
        timeout=float(os.environ.get("LANGFUSE_TIMEOUT", "5")),
    )
    return RedactingSpanExporter(exporter)


def create_langfuse_client(*, public_key: str, secret_key: str, base_url: str) -> Any:
    """Use the same protection even when prompt fetching initializes the SDK first."""
    from langfuse import Langfuse

    exporter = create_langfuse_span_exporter(public_key=public_key, secret_key=secret_key, base_url=base_url)
    kwargs = {
        "public_key": public_key,
        "secret_key": secret_key,
        "mask": mask_langfuse_data,
        "span_exporter": exporter,
    }
    try:
        return Langfuse(base_url=base_url, **kwargs)
    except TypeError:
        return Langfuse(host=base_url, **kwargs)
