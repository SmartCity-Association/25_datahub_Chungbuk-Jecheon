import { AdminRole } from '@/auth/types'
import { DatasourceStatus, DatasourceType } from '@/datasources/types'
import { DocumentStatus, IngestJobStatus } from '@/documents/types'

// 문서 상태 배지
export const DOCUMENT_STATUS_CONFIG: Record<DocumentStatus, { label: string; variant: 'success' | 'error' | 'warning' | 'default' }> = {
  [DocumentStatus.enum.indexed]:    { label: '색인 완료', variant: 'success' },
  [DocumentStatus.enum.failed]:     { label: '색인 실패', variant: 'error' },
  [DocumentStatus.enum.disabled]:   { label: '제외됨',   variant: 'warning' },
  [DocumentStatus.enum.deleted]:    { label: '영구 삭제', variant: 'default' },
  [DocumentStatus.enum.superseded]: { label: '이전 버전', variant: 'default' },
}

// job polling — 종료 상태 판별 (polling 중단 기준)
export const INGEST_JOB_TERMINAL_STATUSES = new Set<IngestJobStatus>([
  IngestJobStatus.enum.completed,
  IngestJobStatus.enum.failed,
])

// 데이터소스 상태 배지
export const DATASOURCE_STATUS_CONFIG: Record<DatasourceStatus, { label: string; variant: 'success' | 'warning' | 'default' }> = {
  [DatasourceStatus.enum.active]:   { label: '활성',    variant: 'success' },
  [DatasourceStatus.enum.inactive]: { label: '비활성',  variant: 'default' },
  [DatasourceStatus.enum.syncing]:  { label: '동기화 중', variant: 'warning' },
}

// 데이터소스 타입 표시명
export const DATASOURCE_TYPE_LABEL: Record<DatasourceType, string> = {
  [DatasourceType.enum.public_api]:           '공공 API',
  [DatasourceType.enum.public_file]:          '공공 파일',
  [DatasourceType.enum.administrative_data]:  '행정 데이터',
  [DatasourceType.enum.document]:             '문서',
  [DatasourceType.enum.local]:                '로컬',
}

// 관리자 역할 표시명 (메뉴 가드에서도 사용)
export const ADMIN_ROLE_LABEL: Record<AdminRole, string> = {
  [AdminRole.enum.super_admin]: '슈퍼 관리자',
  [AdminRole.enum.owner]:       '기관장',
  [AdminRole.enum.admin]:       '관리자',
  [AdminRole.enum.member]:      '멤버',
  [AdminRole.enum.viewer]:      '뷰어',
}
