from __future__ import annotations

import csv
from datetime import UTC, datetime
from io import StringIO
from zoneinfo import ZoneInfo

from app.repositories.feedback_report import FeedbackReportRepository
from app.schemas.feedback_report import DislikeReason

SEOUL = ZoneInfo("Asia/Seoul")
REASON_LABELS = {
    DislikeReason.INCORRECT_OR_INCOMPLETE: "올바르지 않거나 끝까지 작성되지 않음",
    DislikeReason.IRRELEVANT_SOURCES: "관련 없는 자료를 사용했음",
    DislikeReason.MISSING_INFORMATION: "필요한 정보를 찾지 못했음",
    DislikeReason.STYLE_OR_TONE: "스타일 또는 어조",
    DislikeReason.OTHER: "기타",
}
CSV_COLUMNS = (
    "feedback_id",
    "created_at",
    "langfuse_trace_id",
    "dislike_reasons",
    "comment",
    "conversation_id",
    "message_id",
    "model",
    "prompt_version",
    "response_time_ms",
    "assistant_created_at",
    "tenant_id",
)


class FeedbackReportService:
    def __init__(self, repository: FeedbackReportRepository | None = None) -> None:
        self.repository = repository or FeedbackReportRepository()

    def resolve_month(
        self,
        month: str | None,
        *,
        now: datetime | None = None,
    ) -> tuple[str, datetime, datetime, datetime]:
        current = (now or datetime.now(SEOUL)).astimezone(SEOUL)
        if month is None:
            year, month_number = current.year, current.month
        else:
            try:
                parsed = datetime.strptime(month, "%Y-%m")
            except ValueError as exc:
                raise ValueError("month must use YYYY-MM format") from exc
            if parsed.strftime("%Y-%m") != month:
                raise ValueError("month must use YYYY-MM format")
            year, month_number = parsed.year, parsed.month

        month_start_local = datetime(year, month_number, 1, tzinfo=SEOUL)
        if month_number == 12:
            next_month_local = datetime(year + 1, 1, 1, tzinfo=SEOUL)
        else:
            next_month_local = datetime(year, month_number + 1, 1, tzinfo=SEOUL)
        if month_number == 1:
            previous_month_local = datetime(year - 1, 12, 1, tzinfo=SEOUL)
        else:
            previous_month_local = datetime(year, month_number - 1, 1, tzinfo=SEOUL)

        return (
            f"{year:04d}-{month_number:02d}",
            month_start_local.astimezone(UTC),
            next_month_local.astimezone(UTC),
            previous_month_local.astimezone(UTC),
        )

    async def get_summary(self, db, *, tenant_id: str, month: str | None = None) -> dict:  # noqa: ANN001
        month_value, month_start, next_month_start, previous_month_start = self.resolve_month(month)
        counts = await self.repository.get_summary_counts(
            db,
            tenant_id=tenant_id,
            month_start=month_start,
            next_month_start=next_month_start,
            previous_month_start=previous_month_start,
        )
        reason_rows = await self.repository.get_reason_counts(
            db,
            tenant_id=tenant_id,
            month_start=month_start,
            next_month_start=next_month_start,
        )

        total_feedbacks = int(counts.get("total_feedbacks") or 0)
        total_likes = int(counts.get("total_likes") or 0)
        total_dislikes = int(counts.get("total_dislikes") or 0)
        previous_feedbacks = int(counts.get("previous_month_feedbacks") or 0)
        previous_dislikes = int(counts.get("previous_month_dislikes") or 0)
        comparable = previous_feedbacks > 0 and previous_dislikes > 0
        delta = (total_dislikes - previous_dislikes) / previous_dislikes if comparable else None
        reason_counts = {str(row["reason"]): int(row["count"] or 0) for row in reason_rows}

        return {
            "month": month_value,
            "total_feedbacks": total_feedbacks,
            "total_dislikes": total_dislikes,
            "total_likes": total_likes,
            "dislike_ratio": total_dislikes / total_feedbacks if total_feedbacks else 0.0,
            "previous_month_dislikes": previous_dislikes,
            "previous_month_delta": delta,
            "previous_month_comparable": comparable,
            "breakdown": [
                {
                    "reason": reason,
                    "label": REASON_LABELS[reason],
                    "count": reason_counts.get(reason.value, 0),
                    "percent": reason_counts.get(reason.value, 0) / total_dislikes if total_dislikes else 0.0,
                }
                for reason in DislikeReason
            ],
        }

    async def get_entries(
        self,
        db,  # noqa: ANN001
        *,
        tenant_id: str,
        month: str | None,
        reason: DislikeReason | None,
        page: int,
        size: int,
    ) -> dict:
        _, month_start, next_month_start, _ = self.resolve_month(month)
        reason_value = reason.value if reason else None
        total = await self.repository.count_entries(
            db,
            tenant_id=tenant_id,
            month_start=month_start,
            next_month_start=next_month_start,
            reason=reason_value,
        )
        items = await self.repository.list_entries(
            db,
            tenant_id=tenant_id,
            month_start=month_start,
            next_month_start=next_month_start,
            reason=reason_value,
            offset=(page - 1) * size,
            limit=size,
        )
        return {
            "items": items,
            "total": total,
            "page": page,
            "size": size,
            "has_next": page * size < total,
        }

    async def export_csv(
        self,
        db,  # noqa: ANN001
        *,
        tenant_id: str,
        month: str | None,
        reason: DislikeReason | None,
    ) -> tuple[str, str]:
        month_value, month_start, next_month_start, _ = self.resolve_month(month)
        rows = await self.repository.list_entries(
            db,
            tenant_id=tenant_id,
            month_start=month_start,
            next_month_start=next_month_start,
            reason=reason.value if reason else None,
        )
        output = StringIO()
        writer = csv.DictWriter(output, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "feedback_id": row["id"],
                    "created_at": row["created_at"].isoformat(),
                    "langfuse_trace_id": row.get("langfuse_trace_id") or "",
                    "dislike_reasons": "|".join(row.get("dislike_reasons") or [DislikeReason.OTHER.value]),
                    "comment": row.get("comment") or "",
                    "conversation_id": row["session_id"],
                    "message_id": row["message_id"],
                    "model": row.get("model") or "",
                    "prompt_version": " · ".join(
                        f"{key} v{version}"
                        for key, version in sorted((row.get("prompt_versions") or {}).items())
                    ),
                    "response_time_ms": row.get("response_time_ms") or "",
                    "assistant_created_at": (
                        row["assistant_created_at"].isoformat() if row.get("assistant_created_at") else ""
                    ),
                    "tenant_id": row.get("tenant_id") or tenant_id,
                }
            )
        return "\ufeff" + output.getvalue(), f"feedback-report-{month_value}.csv"


feedback_report_service = FeedbackReportService()
