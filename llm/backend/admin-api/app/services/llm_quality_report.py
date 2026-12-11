from __future__ import annotations

import re
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from app.repositories.llm_quality_report import LlmQualityReportRepository
from app.schemas.llm_quality_report import LlmQualityType

SEOUL = ZoneInfo("Asia/Seoul")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?<!\d)01[016789]-?\d{3,4}-?\d{4}(?!\d)")
_RRN = re.compile(r"(?<!\d)\d{6}-?[1-4]\d{6}(?!\d)")
_ACCOUNT = re.compile(r"(?<!\d)(?:\d{2,6}-){1,4}\d{2,6}(?!\d)")

RECOMMENDATIONS = {
    LlmQualityType.ANSWER_FAILURE: {
        "code": "llm_capacity_review",
        "title": "장애 유형과 발생 시간대를 확인해 주세요",
        "description": (
            "일시적인 모델 응답 지연 또는 연결 문제로 답변이 완료되지 않았습니다. "
            "오류 단계와 provider를 함께 확인해 검색 장애가 섞이지 않도록 구분합니다."
        ),
        "actions": [
            "시간대별 LLM latency와 모델 서버 상태를 대조합니다.",
            "error_code와 error_stage를 함께 사용해 실제 장애 지점을 분류합니다.",
            "동일 오류가 반복되면 타임아웃·재시도 설정을 점검합니다.",
        ],
    },
    LlmQualityType.UNGROUNDED: {
        "code": "generation_prompt_review",
        "title": "답변과 근거 문서를 함께 검토해 주세요",
        "description": (
            "재생성 후에도 문서 근거와의 일치도가 기준보다 낮은 답변입니다. "
            "질문과 최종 점수를 중심으로 우선 검토해 주세요."
        ),
        "actions": [
            "낮은 점수 질문의 검색 결과가 실제 질문 의도와 일치하는지 확인합니다.",
            "근거에 없는 단정 표현을 억제하도록 생성 프롬프트를 보완합니다.",
            "모델·프롬프트 버전별 발생률을 비교합니다.",
        ],
    },
}

SOURCE_COVERAGE_RECOMMENDATION = {
    "code": "source_coverage_review",
    "title": "관련 근거 문서 보강을 검토해 주세요",
    "description": (
        "근거성 기준 미달 답변에서 검색된 출처 수가 부족합니다. "
        "질문 의도에 맞는 문서가 검색 대상에 포함되는지 확인해 주세요."
    ),
    "actions": [
        "낮은 점수 질문에 검색 결과가 없거나 한 건뿐인지 확인합니다.",
        "질문 주제에 해당하는 최신 근거 문서의 수집·색인 상태를 점검합니다.",
        "문서 보강 후 동일 질문의 검색 결과와 최종 점수를 다시 비교합니다.",
    ],
}

VERSION_REGRESSION_RECOMMENDATION = {
    "code": "version_regression_review",
    "title": "모델·프롬프트 버전별 품질률을 비교해 주세요",
    "description": (
        "특정 모델 또는 프롬프트 버전에 품질 저하가 집중되어 있습니다. "
        "이전 버전과 발생률을 비교해 변경 영향을 확인해 주세요."
    ),
    "actions": [
        "문제가 집중된 모델·프롬프트 버전과 배포 시점을 확인합니다.",
        "이전 버전의 동일 질문 결과와 실패율·근거성 점수를 비교합니다.",
        "회귀가 확인되면 운영 절차에 따라 rollback 검토를 요청합니다.",
    ],
}

FAILURE_TRIAGE_RECOMMENDATION = {
    "code": "failure_triage_review",
    "title": "오류 유형과 처리 단계를 확인해 주세요",
    "description": (
        "답변 완료 실패가 확인됐지만 특정 원인으로 단정할 수 없습니다. "
        "provider, error_code, error_stage를 함께 확인해 조사 범위를 좁혀 주세요."
    ),
    "actions": [
        "실패한 요청의 provider와 error_code 분포를 확인합니다.",
        "error_stage와 실행 로그를 대조해 실제 실패 단계를 분류합니다.",
        "동일 유형이 반복되면 해당 provider의 연결·재시도 설정을 점검합니다.",
    ],
}


class LlmQualityReportService:
    def __init__(self, repository: LlmQualityReportRepository | None = None) -> None:
        self.repository = repository or LlmQualityReportRepository()

    @staticmethod
    def resolve_period(month: str, now: datetime | None = None) -> tuple[datetime, ...]:
        try:
            parsed = datetime.strptime(month, "%Y-%m")
        except ValueError as exc:
            raise ValueError("month must use YYYY-MM format") from exc
        start_local = datetime(parsed.year, parsed.month, 1, tzinfo=SEOUL)
        next_local = datetime(parsed.year + (parsed.month == 12), parsed.month % 12 + 1, 1, tzinfo=SEOUL)
        previous_local = datetime(
            parsed.year - (parsed.month == 1), 12 if parsed.month == 1 else parsed.month - 1, 1, tzinfo=SEOUL
        )
        current = (now or datetime.now(SEOUL)).astimezone(SEOUL)
        is_current_month = start_local <= current < next_local
        current_end_local = current if is_current_month else next_local
        previous_end_local = (
            min(start_local, previous_local + (current - start_local)) if is_current_month else start_local
        )
        return tuple(
            value.astimezone(UTC) for value in (start_local, current_end_local, previous_local, previous_end_local)
        )

    async def get_summary(
        self,
        db,
        *,
        tenant_id: str,
        month: str,
        allowed_organization_codes: tuple[str, ...] | None = None,
    ) -> dict:  # noqa: ANN001
        current_start, current_end, previous_start, previous_end = self.resolve_period(month)
        row = await self.repository.get_summary(
            db,
            tenant_id=tenant_id,
            current_start=current_start,
            current_end=current_end,
            previous_start=previous_start,
            previous_end=previous_end,
            allowed_organization_codes=allowed_organization_codes,
        )
        eligible = int(row.get("eligible_count") or 0)
        evaluated = int(row.get("evaluated_count") or 0)
        failures = int(row.get("failure_count") or 0)
        ungrounded = int(row.get("ungrounded_count") or 0)
        completed_non_fallback = int(row.get("completed_non_fallback_count") or 0)
        thresholds = [float(value) for value in (row.get("thresholds") or [])]
        return {
            "month": month,
            "timezone": "Asia/Seoul",
            "population": {
                "eligible_terminal_answers": eligible,
                "groundedness_evaluated_answers": evaluated,
                "blocked_answers": int(row.get("blocked_count") or 0),
                "legacy_excluded_answers": int(row.get("legacy_count") or 0),
                "judge_coverage": evaluated / completed_non_fallback if completed_non_fallback else 0.0,
            },
            "answer_failure": self._card(failures, eligible, int(row.get("previous_failure_count") or 0)),
            "ungrounded": {
                **self._card(ungrounded, evaluated, int(row.get("previous_ungrounded_count") or 0)),
                "threshold": thresholds[0] if len(thresholds) == 1 else None,
                "threshold_mixed": len(thresholds) > 1,
            },
            "recommendations": {
                LlmQualityType.ANSWER_FAILURE: self._recommendation(LlmQualityType.ANSWER_FAILURE, failures, row),
                LlmQualityType.UNGROUNDED: self._recommendation(LlmQualityType.UNGROUNDED, ungrounded, row),
            },
            "data_quality": {
                "metadata_inconsistent_count": int(row.get("inconsistent_count") or 0),
                "missing_request_link_count": int(row.get("missing_link_count") or 0),
            },
        }

    async def get_entries(
        self,
        db,
        *,
        tenant_id: str,
        month: str,
        quality_type: LlmQualityType,
        page: int,
        size: int,
        allowed_organization_codes: tuple[str, ...] | None = None,
    ) -> dict:  # noqa: ANN001
        month_start, month_end, _, _ = self.resolve_period(month)
        params = {
            "tenant_id": tenant_id,
            "month_start": month_start,
            "month_end": month_end,
            "quality_type": quality_type.value,
            "offset": (page - 1) * size,
            "limit": size,
            "allowed_organization_codes": (
                list(allowed_organization_codes) if allowed_organization_codes is not None else None
            ),
        }
        total = await self.repository.count_entries(db, **params)
        rows = await self.repository.list_entries(db, **params)
        items = [
            {
                "id": str(row["id"]),
                "question_excerpt": self.mask_question(row.get("question")),
                "final_score": None if quality_type is LlmQualityType.ANSWER_FAILURE else row.get("final_score"),
                "occurred_at": row["occurred_at"],
            }
            for row in rows
        ]
        return {
            "type": quality_type,
            "items": items,
            "total": total,
            "page": page,
            "size": size,
            "has_next": page * size < total,
            "recommendation": None,
        }

    @staticmethod
    def _card(count: int, denominator: int, previous: int) -> dict:
        return {
            "count": count,
            "rate": count / denominator if denominator else 0.0,
            "denominator": denominator,
            "previous_count": previous,
            "delta_count": count - previous,
        }

    @staticmethod
    def mask_question(value: str | None) -> str:
        text = (value or "").strip()
        for pattern, replacement in (
            (_EMAIL, "[이메일]"),
            (_PHONE, "[전화번호]"),
            (_RRN, "[주민등록번호]"),
            (_ACCOUNT, "[계좌번호]"),
        ):
            text = pattern.sub(replacement, text)
        return text[:120]

    @staticmethod
    def _recommendation(quality_type: LlmQualityType, count: int, row: dict) -> dict | None:
        if count <= 0:
            return None
        if quality_type is LlmQualityType.ANSWER_FAILURE:
            if int(row.get("llm_timeout_failure_count") or 0) * 2 >= count:
                return RECOMMENDATIONS[LlmQualityType.ANSWER_FAILURE]
            if count >= 2 and int(row.get("dominant_failure_version_count") or 0) * 2 >= count:
                return VERSION_REGRESSION_RECOMMENDATION
            return FAILURE_TRIAGE_RECOMMENDATION
        if int(row.get("low_source_ungrounded_count") or 0) * 2 >= count:
            return SOURCE_COVERAGE_RECOMMENDATION
        if count >= 2 and int(row.get("dominant_ungrounded_version_count") or 0) * 2 >= count:
            return VERSION_REGRESSION_RECOMMENDATION
        return RECOMMENDATIONS[LlmQualityType.UNGROUNDED]


llm_quality_report_service = LlmQualityReportService()
