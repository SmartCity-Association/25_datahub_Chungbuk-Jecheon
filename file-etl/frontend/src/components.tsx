import { useEffect, useState, type ReactNode } from "react";
import { api, cellText, dateText, numberText, type Job } from "./api";

export function useResource<T>(path: string, interval = 0) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let first = true;
    async function get() {
      if (first) setLoading(true);
      try {
        const value = await api<T>(path, { signal: controller.signal });
        if (!controller.signal.aborted) {
          setData(value);
          setError("");
        }
      } catch (e) {
        if (!controller.signal.aborted)
          setError(e instanceof Error ? e.message : "조회에 실패했습니다.");
      } finally {
        if (!controller.signal.aborted) setLoading(false);
        first = false;
      }
    }
    void get();
    const timer = interval
      ? window.setInterval(() => void get(), interval)
      : undefined;
    return () => {
      controller.abort();
      if (timer) clearInterval(timer);
    };
  }, [path, interval, revision]);
  return { data, error, loading, reload: () => setRevision((n) => n + 1) };
}
const statusNames: Record<string, string> = {
  ready: "적재 완료",
  queued: "대기 중",
  processing: "처리 중",
  failed: "실패",
  cancelled: "취소",
  uploaded: "업로드 완료",
  running: "수집 중",
  completed: "수집 완료",
  partial: "일부 성공",
};
export function Status({ value }: { value: string }) {
  return (
    <span className={`status status-${value}`}>
      <i />
      {statusNames[value] || value}
    </span>
  );
}
export function ErrorNotice({ message }: { message?: string }) {
  return message ? (
    <div className="notice error" role="alert">
      <b>확인이 필요합니다</b>
      <span>{message}</span>
    </div>
  ) : null;
}
export function Loading() {
  return (
    <div className="loading" role="status">
      <span className="spinner" />
      데이터를 불러오는 중입니다.
    </div>
  );
}
export function Empty({
  title = "등록된 데이터가 없습니다.",
  children,
}: {
  title?: string;
  children?: ReactNode;
}) {
  return (
    <div className="empty">
      <span className="empty-icon" aria-hidden="true">
        ▤
      </span>
      <strong>{title}</strong>
      {children}
    </div>
  );
}
export function PageTitle({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children?: ReactNode;
}) {
  return (
    <div className="page-title">
      <div>
        <div className="breadcrumb">
          데이터 관리 시스템 <span>/</span> {title}
        </div>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      <div className="page-actions">{children}</div>
    </div>
  );
}
export function Panel({
  title,
  description,
  children,
  actions,
  className = "",
}: {
  title?: string;
  description?: string;
  children: ReactNode;
  actions?: ReactNode;
  className?: string;
}) {
  return (
    <section className={`panel ${className}`}>
      {title ? (
        <div className="panel-heading">
          <div>
            <h2>{title}</h2>
            {description ? <p>{description}</p> : null}
          </div>
          {actions}
        </div>
      ) : null}
      {children}
    </section>
  );
}
export function RecordTable({
  rows,
  columns,
}: {
  rows: Record<string, unknown>[];
  columns?: string[];
}) {
  const keys =
    columns || Array.from(new Set(rows.flatMap((r) => Object.keys(r))));
  if (!rows.length) return <Empty title="표시할 레코드가 없습니다." />;
  return (
    <div
      className="table-scroll"
      tabIndex={0}
      aria-label="데이터 표, 가로 스크롤 가능"
    >
      <table className="data-table record-table">
        <thead>
          <tr>
            <th scope="col">행</th>
            {keys.map((k) => (
              <th scope="col" key={k}>
                {k}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              <td className="muted">{i + 1}</td>
              {keys.map((k) => (
                <td key={k} title={cellText(row[k])}>
                  {cellText(row[k])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export function JobsTable({ jobs }: { jobs: Job[] }) {
  if (!jobs.length)
    return (
      <Empty title="아직 실행한 적재 작업이 없습니다.">
        <p>파일을 업로드하고 표준화를 실행하면 작업 이력이 표시됩니다.</p>
        <a className="button primary" href="#/upload">
          첫 번째 파일 업로드
        </a>
      </Empty>
    );
  return (
    <div className="table-scroll">
      <table className="data-table jobs-table">
        <thead>
          <tr>
            <th scope="col">데이터셋</th>
            <th scope="col">상태</th>
            <th scope="col">처리 행</th>
            <th scope="col">오류</th>
            <th scope="col">시작 일시</th>
            <th scope="col">완료 일시</th>
          </tr>
        </thead>
        <tbody>
          {jobs.map((job) => (
            <tr key={job.id}>
              <td>
                <a className="text-link" href={`#/datasets/${job.dataset_id}`}>
                  {job.dataset_name || job.dataset_id}
                </a>
                {job.error_message ? (
                  <p className="table-error">{job.error_message}</p>
                ) : null}
                {job.error_samples?.length ? (
                  <details className="error-samples">
                    <summary>행 오류 {job.error_count}건 · 샘플 보기</summary>
                    <ul>
                      {job.error_samples.map((sample, i) => (
                        <li key={i}>
                          <b>{sample.row}행</b> {sample.message}
                        </li>
                      ))}
                    </ul>
                  </details>
                ) : null}
              </td>
              <td>
                <Status value={job.status} />
                {job.status === "ready" && job.error_count > 0 ? (
                  <small className="rejected-label">일부 행 제외</small>
                ) : null}
              </td>
              <td>
                {numberText(job.processed_rows)}
                {job.total_rows > 0 &&
                (job.status === "ready" || job.status === "failed") ? (
                  <span className="muted"> / {numberText(job.total_rows)}</span>
                ) : null}
              </td>
              <td className={job.error_count ? "error-text" : "muted"}>
                {numberText(job.error_count)}
              </td>
              <td className="nowrap">{dateText(job.created_at)}</td>
              <td className="nowrap">{dateText(job.completed_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
