import { numberText, type Job, type Page } from "./api";
import {
  ErrorNotice,
  JobsTable,
  Loading,
  PageTitle,
  Panel,
  useResource,
} from "./components";
type Summary = {
  dataset_count: number;
  record_count: number;
  upload_count: number;
  failed_job_count: number;
  recent_jobs: Job[];
  database: string;
};
export function Dashboard() {
  const { data, error, loading, reload } = useResource<Summary>(
    "/dashboard",
    5000,
  );
  return (
    <>
      <PageTitle
        title="데이터 현황"
        description="원천데이터 수집부터 표준화, API 제공까지 한눈에 확인하세요."
      >
        <a className="button primary" href="#/upload">
          <span>＋</span> 파일 업로드
        </a>
      </PageTitle>
      <ErrorNotice message={error} />
      {loading && !data ? (
        <Loading />
      ) : data ? (
        <>
          <div className="stats-grid">
            {[
              {
                title: "등록 데이터셋",
                value: data.dataset_count,
                suffix: "개",
                mark: "▤",
                className: "blue",
              },
              {
                title: "표준화 레코드",
                value: data.record_count,
                suffix: "건",
                mark: "≡",
                className: "purple",
              },
              {
                title: "업로드 파일",
                value: data.upload_count,
                suffix: "개",
                mark: "↑",
                className: "teal",
              },
              {
                title: "실패 작업",
                value: data.failed_job_count,
                suffix: "건",
                mark: "!",
                className: "orange",
              },
            ].map((item) => (
              <div className="stat-card" key={item.title}>
                <div>
                  <p>{item.title}</p>
                  <strong>
                    {numberText(item.value)}
                    <small>{item.suffix}</small>
                  </strong>
                </div>
                <span
                  className={`stat-icon ${item.className}`}
                  aria-hidden="true"
                >
                  {item.mark}
                </span>
              </div>
            ))}
          </div>
          <Panel
            title="데이터 처리 흐름"
            description="파일의 구조를 확인하고 표준화 규칙을 지정하면 데이터가 API로 연결됩니다."
          >
            <div className="pipeline">
              <a href="#/upload">
                <span>01</span>
                <div>
                  <strong>원천파일 업로드</strong>
                  <small>CSV · Excel · ZIP · 공간정보</small>
                </div>
              </a>
              <i>›</i>
              <a href="#/upload">
                <span>02</span>
                <div>
                  <strong>분석 및 표준화</strong>
                  <small>구조 확인 · 컬럼 매핑 · 타입 변환</small>
                </div>
              </a>
              <i>›</i>
              <a href="#/datasets">
                <span>03</span>
                <div>
                  <strong>데이터 적재</strong>
                  <small>PostgreSQL · PostGIS</small>
                </div>
              </a>
              <i>›</i>
              <a href="#/api-docs">
                <span>04</span>
                <div>
                  <strong>API 조회</strong>
                  <small>NGSI-LD 표준 응답</small>
                </div>
              </a>
            </div>
          </Panel>
          <Panel
            title="최근 작업 이력"
            actions={
              <a className="text-link" href="#/jobs">
                전체 보기 →
              </a>
            }
          >
            <JobsTable jobs={data.recent_jobs} />
          </Panel>
          <div className="bottom-grid">
            <Panel title="API 활용 안내">
              <p className="body-text">
                적재가 완료된 데이터를 NGSI-LD 엔터티로 조회할 수 있습니다. 인증
                방법과 요청 예제를 확인하고 직접 API를 실행해보세요.
              </p>
              <a className="button secondary" href="#/api-docs">
                API 문서 바로가기 →
              </a>
            </Panel>
            <Panel title="저장소 정보">
              <div className="database-info">
                <span className="db-symbol" aria-hidden="true">
                  ▱
                </span>
                <div>
                  <strong>{data.database || "PostgreSQL"}</strong>
                  <p>정형·비정형 속성과 공간정보를 함께 저장합니다.</p>
                </div>
              </div>
              <button className="text-button" onClick={reload}>
                정보 새로고침 ↻
              </button>
            </Panel>
          </div>
        </>
      ) : null}
    </>
  );
}
export function Jobs() {
  const { data, error, loading, reload } = useResource<Page<Job>>(
    "/jobs?limit=100",
    3000,
  );
  return (
    <>
      <PageTitle
        title="작업 이력"
        description="파일의 표준화 및 데이터 적재 진행 상태를 확인하세요."
      >
        <button className="button secondary" onClick={reload}>
          새로고침 ↻
        </button>
      </PageTitle>
      <ErrorNotice message={error} />
      <Panel
        title="일반 매핑·DB 적재 작업 목록"
        description="최근 100개 작업 · 3초마다 자동 갱신됩니다."
      >
        {loading && !data ? (
          <Loading />
        ) : data ? (
          <JobsTable jobs={data.items} />
        ) : null}
      </Panel>
    </>
  );
}
