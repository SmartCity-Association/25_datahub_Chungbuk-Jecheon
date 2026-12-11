import type { JobStatus } from '../types'

/**
 * 업로드 작업 하나의 서버 응답을 큐 항목의 다음 상태로 환산한다.
 *
 * 판정 우선순위가 이 모듈의 존재 이유다. Celery 결과는 2시간이면 만료되고
 * (ingest-worker `celery_app.py` result_expires=7200), 만료된 task_id 를 조회하면
 * AsyncResult 가 PENDING 을 돌려준다. admin-api 는 `result.ready()` 가 false 라
 * 실패 분기를 타지 않고 status='pending' 을 그대로 준다. 그 값을 믿으면 이미 끝난
 * 작업이 "영원히 업로드중"으로 남는다.
 *
 * 반면 워커가 Redis 에 쓰는 진행률 해시(`task:progress:{task_id}`)는 7일 살아 있고
 * 성공·실패 결론이 모두 적혀 있다. 그래서 진행률을 Celery 상태보다 먼저 본다.
 */
export type JobOutcome =
  | { kind: 'processing'; progress: number; message: string | null }
  | { kind: 'done' }
  | { kind: 'failed'; error: string }
  | { kind: 'ghost' }

/** 워커가 Redis 진행률에 거는 TTL 과 같은 값. 이보다 오래된 미확인 작업은 결론을 낼 수 없다. */
export const GHOST_TTL_MS = 7 * 24 * 60 * 60 * 1000

const DEFAULT_FAILURE_MESSAGE = '문서 처리에 실패했습니다.'

export function resolveJobOutcome(
  job: JobStatus,
  startedAt: number,
  now: number = Date.now()
): JobOutcome {
  const progress = job.progress ?? null
  const progressStatus = progress?.status

  // 1순위 — Redis 진행률의 결론. Celery 결과가 만료돼도 7일간 유효하다.
  if (progressStatus === 'completed') return { kind: 'done' }
  if (progressStatus === 'failed') {
    return { kind: 'failed', error: progress?.message || DEFAULT_FAILURE_MESSAGE }
  }

  // 2순위 — Celery 상태. 진행률이 아직 안 쓰였거나 이미 만료된 경우에 쓴다.
  if (job.status === 'completed') return { kind: 'done' }
  if (job.status === 'failed') {
    return { kind: 'failed', error: progress?.message || DEFAULT_FAILURE_MESSAGE }
  }

  // 3순위 — 진행 중. 진행률이 있으면 그 값을, 없으면 0 으로 본다.
  if (progress) {
    return {
      kind: 'processing',
      progress: typeof progress.progress === 'number' ? progress.progress : 0,
      message: progress.message ?? null,
    }
  }

  // 4순위 — 진행률도 없고 Celery 도 모르는 작업. TTL 을 넘겼으면 결론이 영영 안 난다.
  if (now - startedAt > GHOST_TTL_MS) return { kind: 'ghost' }

  // 접수 직후라 워커가 아직 진행률을 쓰지 않은 구간이다.
  return { kind: 'processing', progress: 0, message: null }
}
