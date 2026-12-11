// 테넌트별 브랜딩 메타데이터
// NEXT_PUBLIC_TENANT_NAME 은 docker-compose.app.yml 의 build arg(${TENANT_NAME})로 주입되며,
// 빌드 시점에 클라이언트 번들로 인라인된다. (예: 충청북도 / 제천시)

const BASE_APP_TITLE = 'Admin'

const TENANT_NAME = process.env.NEXT_PUBLIC_TENANT_NAME?.trim()

// 테넌트명이 있으면 "${테넌트명} Admin", 없으면 접두어 없이 기본 타이틀만 반환
export const APP_TITLE = TENANT_NAME ? `${TENANT_NAME} ${BASE_APP_TITLE}` : BASE_APP_TITLE
