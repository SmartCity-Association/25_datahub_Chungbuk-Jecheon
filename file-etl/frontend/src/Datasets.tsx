import { useEffect, useRef, useState, type FormEvent } from "react";
import { loginHref, useApiAccess, useUsername } from "./auth";
import { navigateTo } from "./navigation";
import {
  api,
  withBase,
  dateText,
  numberText,
  type Dataset,
  type DataRecord,
  type Page,
} from "./api";
import {
  Empty,
  ErrorNotice,
  Loading,
  PageTitle,
  Panel,
  RecordTable,
  Status,
  useResource,
} from "./components";

export function Datasets() {
  const username = useUsername();
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const { data, error, loading, reload } = useResource<Page<Dataset>>(
    `/datasets?${new URLSearchParams({ search: query, status, page: String(page), page_size: "10" })}`,
    5000,
  );
  const pages = Math.max(1, Math.ceil((data?.total || 0) / 10));
  function filter(e: FormEvent) {
    e.preventDefault();
    setQuery(search);
    setPage(1);
  }
  return (
    <>
      <PageTitle
        title={username ? "데이터 관리" : "데이터 목록"}
        description={
          username
            ? "등록한 데이터셋과 표준화된 레코드를 관리하세요."
            : "충청북도의 공개 데이터셋과 표준 속성 정보를 살펴보세요."
        }
      >
        {username ? (
          <a className="button primary" href="#/upload">
            ＋ 데이터 등록
          </a>
        ) : (
          <a className="button secondary" href="#/api-docs">
            API 활용 안내 →
          </a>
        )}
      </PageTitle>
      <ErrorNotice message={error} />
      <Panel>
        <form className="filter-bar" onSubmit={filter}>
          {username ? (
            <div className="filter-field">
              <label htmlFor="dataset-status">적재 상태</label>
              <select
                id="dataset-status"
                value={status}
                onChange={(e) => {
                  setStatus(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">전체 상태</option>
                <option value="ready">적재 완료</option>
                <option value="processing">처리 중</option>
                <option value="queued">대기 중</option>
                <option value="failed">실패</option>
              </select>
            </div>
          ) : null}
          <div className="filter-field search-field">
            <label htmlFor="dataset-search">데이터셋 검색</label>
            <input
              id="dataset-search"
              placeholder="데이터셋명을 입력해주세요"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <button className="button dark" type="submit">
            검색
          </button>
          <button
            className="button secondary"
            type="button"
            aria-label="데이터 목록 새로고침"
            onClick={reload}
          >
            ↻
          </button>
        </form>
      </Panel>
      <Panel
        title="데이터셋 목록"
        actions={
          <span className="result-count">
            전체 <b>{numberText(data?.total)}</b>개
          </span>
        }
      >
        {loading && !data ? (
          <Loading />
        ) : data?.items.length ? (
          <>
            <div className="table-scroll">
              <table className="data-table dataset-table">
                <thead>
                  <tr>
                    <th scope="col">데이터셋명</th>
                    <th scope="col">분류</th>
                    <th scope="col">엔터티 유형</th>
                    <th scope="col">상태</th>
                    <th scope="col">레코드</th>
                    <th scope="col">등록일</th>
                    <th scope="col">상세 정보</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((d) => (
                    <tr key={d.id}>
                      <td>
                        <a className="dataset-name" href={`#/datasets/${d.id}`}>
                          {d.name}
                        </a>
                        <small className="file-subtitle">
                          {d.filename || d.description || "—"}
                        </small>
                      </td>
                      <td>{d.category || "기타"}</td>
                      <td>
                        <code className="inline-code">{d.entity_type}</code>
                      </td>
                      <td>
                        <Status value={d.status} />
                      </td>
                      <td className="numeric">{numberText(d.record_count)}</td>
                      <td className="nowrap muted">{dateText(d.created_at)}</td>
                      <td>
                        <a
                          className="button small secondary"
                          href={`#/datasets/${d.id}`}
                        >
                          상세
                        </a>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="pagination" aria-label="페이지 탐색">
              <button
                disabled={page <= 1}
                onClick={() => setPage(1)}
                aria-label="첫 페이지"
              >
                «
              </button>
              <button
                disabled={page <= 1}
                onClick={() => setPage((n) => n - 1)}
                aria-label="이전 페이지"
              >
                ‹
              </button>
              {Array.from(
                { length: Math.min(pages, 5) },
                (_, i) => Math.max(1, Math.min(page - 2, pages - 4)) + i,
              ).map((n) => (
                <button
                  className={n === page ? "selected" : ""}
                  aria-current={n === page ? "page" : undefined}
                  key={n}
                  onClick={() => setPage(n)}
                >
                  {n}
                </button>
              ))}
              <button
                disabled={page >= pages}
                onClick={() => setPage((n) => n + 1)}
                aria-label="다음 페이지"
              >
                ›
              </button>
              <button
                disabled={page >= pages}
                onClick={() => setPage(pages)}
                aria-label="마지막 페이지"
              >
                »
              </button>
            </div>
          </>
        ) : (
          <Empty
            title={
              query || status
                ? "검색 결과가 없습니다."
                : "등록된 데이터셋이 없습니다."
            }
          >
            <p>
              {query || status
                ? "검색어 또는 적재 상태를 변경해보세요."
                : username
                  ? "원천파일을 업로드하여 첫 데이터셋을 만들어보세요."
                  : "현재 공개된 데이터셋이 없습니다."}
            </p>
            {username && !query && !status ? (
              <a className="button primary" href="#/upload">
                파일 업로드
              </a>
            ) : null}
          </Empty>
        )}
      </Panel>
    </>
  );
}
export function DatasetDetail({ id }: { id: string }) {
  const username = useUsername();
  const { secret, setSecret } = useApiAccess();
  const [requestKey, setRequestKey] = useState(secret);
  const [requestVersion, setRequestVersion] = useState(0);
  const {
    data: dataset,
    error,
    loading,
  } = useResource<Dataset>(`/datasets/${encodeURIComponent(id)}`, 3000);
  const [offset, setOffset] = useState(0);
  const [records, setRecords] = useState<Page<DataRecord>>();
  const [recordsError, setRecordsError] = useState("");
  const [recordsLoading, setRecordsLoading] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const dialogRef = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (dataset?.status !== "ready" || !requestKey) {
      setRecordsLoading(false);
      return;
    }
    const controller = new AbortController();
    setRecordsLoading(true);
    setRecords(undefined);
    api<Page<DataRecord>>(
      `/datasets/${encodeURIComponent(id)}/records?offset=${offset}&limit=20`,
      { signal: controller.signal, headers: { "X-API-Key": requestKey } },
    )
      .then((r) => {
        setRecords(r);
        setRecordsError("");
      })
      .catch((e) => {
        if (!controller.signal.aborted) setRecordsError(e.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setRecordsLoading(false);
      });
    return () => controller.abort();
  }, [id, offset, dataset?.status, requestKey, requestVersion]);
  useEffect(() => {
    if (deleteOpen) dialogRef.current?.showModal();
    else dialogRef.current?.close();
  }, [deleteOpen]);
  async function remove() {
    setDeleting(true);
    setDeleteError("");
    try {
      await api(`/datasets/${id}`, { method: "DELETE" });
      navigateTo("datasets");
    } catch (e) {
      setDeleteError((e as Error).message);
    } finally {
      setDeleting(false);
    }
  }
  const apiUrl = dataset
    ? withBase(
        `/ngsi-ld/v1/entities?${new URLSearchParams({ type: dataset.entity_type, dataset: id, limit: "20", count: "true" })}`,
      )
    : "";
  return (
    <>
      <PageTitle
        title="데이터셋 상세"
        description="표준화 결과와 API 제공 정보를 확인하세요."
      >
        <a className="button secondary" href="#/datasets">
          목록으로
        </a>
        {dataset && username ? (
          <button
            className="button danger-outline"
            disabled={["queued", "processing"].includes(dataset.status)}
            onClick={() => setDeleteOpen(true)}
          >
            삭제
          </button>
        ) : null}
      </PageTitle>
      <ErrorNotice message={error} />
      {loading && !dataset ? (
        <Loading />
      ) : dataset ? (
        <>
          <Panel
            title={dataset.name}
            actions={<Status value={dataset.status} />}
          >
            <dl className="metadata-grid">
              <dt>분류</dt>
              <dd>{dataset.category || "기타"}</dd>
              <dt>엔터티 유형</dt>
              <dd>
                <code>{dataset.entity_type}</code>
              </dd>
              <dt>원천파일</dt>
              <dd>{dataset.filename || "—"}</dd>
              <dt>등록일</dt>
              <dd>{dateText(dataset.created_at)}</dd>
              <dt>적재 레코드</dt>
              <dd>{numberText(dataset.record_count)}건</dd>
              <dt>오류 행</dt>
              <dd className={dataset.error_count ? "error-text" : ""}>
                {numberText(dataset.error_count)}건
              </dd>
              <dt>설명</dt>
              <dd className="wide">
                {dataset.description || "설명이 없습니다."}
              </dd>
            </dl>
            <ErrorNotice message={dataset.error_message} />
            {dataset.error_count > 0 ? (
              <div className="notice warning">
                표준화 중 {numberText(dataset.error_count)}개 행이
                제외되었습니다.{" "}
                {username ? (
                  <a href="#/jobs">작업 이력에서 행 오류 확인 →</a>
                ) : null}
              </div>
            ) : null}
            {dataset.status === "queued" || dataset.status === "processing" ? (
              <div className="notice">
                <span className="spinner" />
                데이터를 처리하고 있습니다. 완료된 데이터만 조회할 수 있습니다.{" "}
                <a href="#/jobs">작업 이력 확인 →</a>
              </div>
            ) : null}
          </Panel>
          <Panel
            title="표준화 컬럼"
            description="원천 컬럼에 적용한 이름과 데이터 타입입니다."
          >
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th scope="col">
                      원천 컬럼
                    </th>
                    <th scope="col">표준 속성명</th>
                    <th scope="col">데이터 타입</th>
                  </tr>
                </thead>
                <tbody>
                  {dataset.mapping.map((m, i) => (
                    <tr key={i}>
                      <td>{m.source}</td>
                      <td>
                        <code>{m.target}</code>
                      </td>
                      <td>{m.data_type}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
          {dataset.status === "ready" ? (
            <>
              <Panel
                title="데이터 미리보기"
                actions={
                  <span className="result-count">
                    전체{" "}
                    <b>{numberText(records?.total ?? dataset.record_count)}</b>
                    건
                  </span>
                }
              >
                <form
                  className="public-record-gate"
                  onSubmit={(event) => {
                    event.preventDefault();
                    setOffset(0);
                    setRecordsError("");
                    setRequestKey(secret.trim());
                    setRequestVersion((value) => value + 1);
                  }}
                >
                  <p>
                    실제 레코드는 API 키로 조회합니다. 키는 현재 브라우저
                    메모리에만 보관됩니다.
                  </p>
                  <div className="api-key-input">
                    <div className="form-field">
                      <label htmlFor="record-secret-key">
                        API 키 (secret_key)
                      </label>
                      <input
                        id="record-secret-key"
                        type="password"
                        autoComplete="off"
                        spellCheck={false}
                        required
                        value={secret}
                        onChange={(event) => {
                          setSecret(event.target.value);
                          setRequestKey("");
                          setRecords(undefined);
                          setRecordsError("");
                        }}
                        placeholder="발급받은 API 키를 입력해주세요"
                      />
                    </div>
                    <button
                      className="button primary"
                      disabled={recordsLoading || !secret.trim()}
                    >
                      데이터 조회
                    </button>
                    <button
                      className="button secondary"
                      type="button"
                      onClick={() => {
                        setSecret("");
                        setRequestKey("");
                        setRecords(undefined);
                        setRecordsError("");
                      }}
                    >
                      키 지우기
                    </button>
                  </div>
                  {!secret ? (
                    <a
                      className="text-link"
                      href={username ? "#/api-key" : loginHref("api-key")}
                    >
                      관리자 API 키 관리 →
                    </a>
                  ) : null}
                </form>
                <ErrorNotice message={recordsError} />
                {recordsLoading ? (
                  <Loading />
                ) : records ? (
                  <RecordTable
                    rows={records.items.map((r) => ({
                      entity_id: r.entity_id,
                      ...r.properties,
                      ...(r.geometry ? { location: r.geometry } : {}),
                    }))}
                  />
                ) : null}
                {records ? (
                  <div className="pagination">
                    <button
                      disabled={offset === 0 || recordsLoading}
                      onClick={() => setOffset((n) => Math.max(0, n - 20))}
                    >
                      ‹ 이전
                    </button>
                    <span>
                      {Math.floor(offset / 20) + 1} /{" "}
                      {Math.max(1, Math.ceil((records?.total || 0) / 20))}
                    </span>
                    <button
                      disabled={
                        offset + 20 >= (records?.total || 0) || recordsLoading
                      }
                      onClick={() => setOffset((n) => n + 20)}
                    >
                      다음 ›
                    </button>
                  </div>
                ) : null}
              </Panel>
              <Panel title="NGSI-LD API">
                <div className="endpoint-line">
                  <span className="method">GET</span>
                  <code>{apiUrl}</code>
                </div>
                <div className="button-row">
                  <a
                    className="button primary"
                    href={`#/api-docs?type=${encodeURIComponent(dataset.entity_type)}&dataset=${encodeURIComponent(id)}`}
                  >
                    API 문서에서 실행
                  </a>
                </div>
              </Panel>
            </>
          ) : null}
        </>
      ) : null}
      <dialog
        ref={dialogRef}
        className="confirm-dialog"
        onCancel={() => setDeleteOpen(false)}
        onClose={() => setDeleteOpen(false)}
      >
        <h2>데이터셋을 삭제하시겠습니까?</h2>
        <p>
          <strong>{dataset?.name}</strong>의 적재 레코드와 작업 이력이
          삭제됩니다. 이 작업은 되돌릴 수 없습니다.
        </p>
        <ErrorNotice message={deleteError} />
        <div className="button-row">
          <button
            className="button secondary"
            disabled={deleting}
            onClick={() => setDeleteOpen(false)}
          >
            취소
          </button>
          <button
            className="button danger"
            disabled={deleting}
            onClick={() => void remove()}
          >
            {deleting ? "삭제 중…" : "삭제"}
          </button>
        </div>
      </dialog>
    </>
  );
}
