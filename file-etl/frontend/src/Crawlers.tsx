import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, dateText, numberText, sizeText, type Page } from "./api";
import {
  Empty,
  ErrorNotice,
  Loading,
  PageTitle,
  Panel,
  Status,
  useResource,
} from "./components";
import {
  emptySource,
  sourceInput,
  type CatalogEntry,
  type CrawlFile,
  type CrawlRun,
  type CrawlSource,
  type SourceCatalog,
  type SourceInput,
} from "./crawlerApi";

function publicUrl(value?: string) {
  if (!value) return undefined;
  try {
    const parsed = new URL(value);
    return ["http:", "https:"].includes(parsed.protocol)
      ? parsed.href
      : undefined;
  } catch {
    return undefined;
  }
}
function SourceEditor({
  source,
  catalog,
  onClose,
  onSaved,
}: {
  source: CrawlSource | null;
  catalog: CatalogEntry[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const [form, setForm] = useState<SourceInput>(() =>
    source ? sourceInput(source) : { ...emptySource },
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  function set<K extends keyof SourceInput>(key: K, value: SourceInput[K]) {
    setForm((previous) => ({ ...previous, [key]: value }));
  }
  function selectCatalog(value: string) {
    const entry = catalog.find((item) => item.id === Number(value));
    if (!entry || !value) {
      set("catalog_id", null);
      return;
    }
    const url = publicUrl(entry.reference_url) || "";
    setForm((previous) => ({
      ...previous,
      catalog_id: entry.id,
      name: entry.name,
      category: entry.category,
      url,
      mode: /\.(csv|tsv|txt|xlsx?|zip|json|geojson)(\?|$)/i.test(url)
        ? "direct"
        : "page",
      description: entry.note || "",
    }));
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api(
        source
          ? `/crawl-sources/${encodeURIComponent(source.id)}`
          : "/crawl-sources",
        { method: source ? "PUT" : "POST", body: JSON.stringify(form) },
      );
      onSaved();
    } catch (error) {
      setError((error as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const selectedEntry = catalog.find((item) => item.id === form.catalog_id);
  return (
    <dialog
      ref={dialog}
      className="source-dialog"
      onCancel={(event) => {
        if (busy) event.preventDefault();
        else onClose();
      }}
      onClose={onClose}
    >
      <div className="dialog-heading">
        <div>
          <h2>{source ? "파일 수집원 수정" : "파일 수집원 등록"}</h2>
          <p>파일 다운로드 주소와 수집 주기를 설정합니다.</p>
        </div>
        <button
          className="dialog-close"
          type="button"
          aria-label="수집원 설정 닫기"
          disabled={busy}
          onClick={onClose}
        >
          ×
        </button>
      </div>
      <form onSubmit={submit}>
        <fieldset disabled={busy} className="plain-fieldset">
          <div className="form-grid">
            {catalog.length > 0 && (
            <div className="form-field full">
              <label htmlFor="source-catalog">원천데이터 목록</label>
              <select
                id="source-catalog"
                value={form.catalog_id ?? ""}
                onChange={(event) => selectCatalog(event.target.value)}
              >
                <option value="">사용자 직접 등록</option>
                {catalog.map((entry) => (
                  <option key={entry.id} value={entry.id}>
                    {entry.name} · {entry.category}
                  </option>
                ))}
              </select>
              <small className="field-help">
                목록에 없는 수집원은 직접 등록할 수 있습니다.
              </small>
            </div>
            )}
            {selectedEntry && !publicUrl(selectedEntry.reference_url) ? (
              <div className="notice warning form-full">
                이 항목에는 다운로드 URL이 제공되지 않았습니다. 확보한 공개 파일
                주소를 입력하거나, 보유한 자료를{" "}
                <a href="#/upload">직접 업로드</a>해주세요.
              </div>
            ) : null}
            <div className="form-field">
              <label htmlFor="source-name">
                수집원명 <span className="required">*</span>
              </label>
              <input
                id="source-name"
                required
                maxLength={200}
                value={form.name}
                onChange={(event) => set("name", event.target.value)}
                placeholder="예: 충청북도 학교 위치"
              />
            </div>
            <div className="form-field">
              <label htmlFor="source-category">데이터 분류</label>
              <select
                id="source-category"
                value={form.category}
                onChange={(event) => set("category", event.target.value)}
              >
                {Array.from(
                  new Set([
                    "공공데이터",
                    "내부데이터",
                    "민간데이터",
                    "KOSIS",
                    "기타",
                    form.category,
                  ]),
                ).map((category) => (
                  <option key={category}>{category}</option>
                ))}
              </select>
            </div>
            <div className="form-field full">
              <label htmlFor="source-description">설명</label>
              <input
                id="source-description"
                value={form.description}
                onChange={(event) => set("description", event.target.value)}
                placeholder="파일의 내용, 제공기관 등을 입력해주세요"
              />
            </div>
            <div className="form-field full">
              <label htmlFor="source-url">
                수집 URL <span className="required">*</span>
              </label>
              <input
                id="source-url"
                type="url"
                required
                value={form.url}
                onChange={(event) => set("url", event.target.value)}
                placeholder="https://example.org/data.csv"
              />
              <small className="field-help">
                로그인 없이 접근할 수 있는 HTTP(S) 파일 또는 HTML 페이지 주소를
                입력합니다.
              </small>
            </div>
            <div className="form-field">
              <label htmlFor="source-mode">수집 방식</label>
              <select
                id="source-mode"
                value={form.mode}
                onChange={(event) =>
                  set("mode", event.target.value as SourceInput["mode"])
                }
              >
                <option value="direct">직접 파일 URL</option>
                <option value="page">페이지의 다운로드 링크</option>
              </select>
            </div>
            <div className="form-field">
              <label htmlFor="source-pattern">파일명 패턴</label>
              <input
                id="source-pattern"
                required
                value={form.filename_pattern}
                onChange={(event) =>
                  set("filename_pattern", event.target.value)
                }
                placeholder="예: *.csv, *충북*.xlsx"
              />
              <small className="field-help">
                *는 여러 문자, ?는 한 문자입니다. 패턴을 하나만 입력합니다.
              </small>
            </div>
            {form.mode === "page" ? (
              <>
                <div className="form-field full">
                  <label htmlFor="source-detail-selector">
                    상세 페이지 링크 선택자 (선택)
                  </label>
                  <input
                    id="source-detail-selector"
                    value={form.detail_link_selector}
                    onChange={(event) =>
                      set("detail_link_selector", event.target.value)
                    }
                    placeholder="예: a.detail-link"
                  />
                  <small className="field-help">
                    비워두면 현재 페이지에서 파일 링크를 찾습니다. 입력하면
                    목록의 상세 링크를 먼저 따라간 뒤 각 상세 페이지에 다운로드
                    링크 선택자를 적용합니다. 같은 출처(origin)의 상세 페이지만
                    방문합니다.
                  </small>
                </div>
                <div className="form-field full">
                  <label htmlFor="source-max-pages">최대 상세 페이지 수</label>
                  <input
                    id="source-max-pages"
                    type="number"
                    min={1}
                    max={10}
                    required={!!form.detail_link_selector.trim()}
                    disabled={!form.detail_link_selector.trim()}
                    value={form.max_pages}
                    onChange={(event) =>
                      set("max_pages", Number(event.target.value))
                    }
                  />
                  <small className="field-help">
                    1~10개 · 상세 페이지 링크 선택자를 입력한 경우에만
                    적용됩니다.
                  </small>
                </div>
                <div className="form-field full">
                  <label htmlFor="source-selector">
                    다운로드 링크 CSS 선택자
                  </label>
                  <input
                    id="source-selector"
                    required
                    value={form.link_selector}
                    onChange={(event) =>
                      set("link_selector", event.target.value)
                    }
                    placeholder="a[href]"
                  />
                  <small className="field-help">
                    예: a.download, a[href$='.csv']. HTML 안에 실제 href가 있는
                    링크를 선택합니다.
                  </small>
                </div>
              </>
            ) : null}
            <div className="form-field">
              <label htmlFor="source-interval">자동 수집 주기 (분)</label>
              <input
                id="source-interval"
                type="number"
                required
                min={15}
                max={43200}
                value={form.interval_minutes}
                onChange={(event) =>
                  set("interval_minutes", Number(event.target.value))
                }
              />
              <small className="field-help">
                15~43,200분 · 1,440분은 하루입니다.
              </small>
            </div>
            <div className="form-field">
              <label htmlFor="source-max-files">회당 최대 파일 수</label>
              <input
                id="source-max-files"
                type="number"
                required
                min={1}
                max={50}
                value={form.max_files}
                onChange={(event) =>
                  set("max_files", Number(event.target.value))
                }
              />
            </div>
            <div className="form-field full">
              <label className="inline-check" htmlFor="source-enabled">
                <input
                  id="source-enabled"
                  type="checkbox"
                  checked={form.enabled}
                  onChange={(event) => set("enabled", event.target.checked)}
                />
                자동 수집 사용
              </label>
              <small className="field-help">
                사용하면 설정한 주기로 수집합니다. 사용하지 않아도 ‘즉시 수집’을
                실행할 수 있습니다.
              </small>
            </div>
          </div>
        </fieldset>
        <div className="notice">
          수집 파일에서 컬럼을 매핑하면 데이터를 적재할 수 있습니다.
        </div>
        <ErrorNotice message={error} />
        <div className="dialog-actions">
          <button
            className="button secondary"
            type="button"
            disabled={busy}
            onClick={onClose}
          >
            취소
          </button>
          <button
            className="button primary"
            type="submit"
            disabled={busy}
          >
            {busy ? "저장 중…" : source ? "수정 저장" : "수집원 등록"}
          </button>
        </div>
      </form>
    </dialog>
  );
}

export function Crawlers() {
  const [tab, setTab] = useState<"sources" | "runs" | "files">("sources");
  const [sourceFilter, setSourceFilter] = useState("");
  const [editor, setEditor] = useState<CrawlSource | null | undefined>();
  const [removing, setRemoving] = useState<CrawlSource>();
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const deleteDialog = useRef<HTMLDialogElement>(null);
  const catalog = useResource<SourceCatalog>("/source-catalog");
  const sources = useResource<Page<CrawlSource>>("/crawl-sources", 5000);
  const filterQuery = new URLSearchParams({
    limit: "100",
    ...(sourceFilter ? { source_id: sourceFilter } : {}),
  });
  const runs = useResource<Page<CrawlRun>>(`/crawl-runs?${filterQuery}`, 3000);
  const files = useResource<Page<CrawlFile>>(
    `/crawl-files?${filterQuery}`,
    5000,
  );
  useEffect(() => {
    if (removing) deleteDialog.current?.showModal();
    else deleteDialog.current?.close();
  }, [removing]);
  function refresh() {
    sources.reload();
    runs.reload();
    files.reload();
  }
  function showRelated(sourceId: string, nextTab: "runs" | "files") {
    setSourceFilter(sourceId);
    setTab(nextTab);
    setError("");
    setMessage("");
  }
  async function runSource(source: CrawlSource) {
    setBusy(`run:${source.id}`);
    setError("");
    setMessage("");
    try {
      await api<CrawlRun>(
        `/crawl-sources/${encodeURIComponent(source.id)}/run`,
        { method: "POST" },
      );
      setMessage(
        `‘${source.name}’ 수집 요청을 등록했습니다. 수집 이력에서 진행 상태를 확인하세요.`,
      );
      refresh();
    } catch (error) {
      setError((error as Error).message);
    } finally {
      setBusy("");
    }
  }
  async function toggleSource(source: CrawlSource) {
    setBusy(`toggle:${source.id}`);
    setError("");
    setMessage("");
    try {
      await api(`/crawl-sources/${encodeURIComponent(source.id)}`, {
        method: "PUT",
        body: JSON.stringify({
          ...sourceInput(source),
          enabled: !source.enabled,
        }),
      });
      setMessage(
        `‘${source.name}’ 자동 수집을 ${source.enabled ? "중지" : "활성화"}했습니다.`,
      );
      sources.reload();
    } catch (error) {
      setError((error as Error).message);
    } finally {
      setBusy("");
    }
  }
  async function deleteSource() {
    if (!removing) return;
    setBusy(`delete:${removing.id}`);
    setError("");
    setMessage("");
    try {
      await api(`/crawl-sources/${encodeURIComponent(removing.id)}`, {
        method: "DELETE",
      });
      setMessage(
        "수집원과 자동 수집 설정을 삭제했습니다. 이미 수집한 파일은 보존됩니다.",
      );
      if (sourceFilter === removing.id) setSourceFilter("");
      setRemoving(undefined);
      refresh();
    } catch (error) {
      setError((error as Error).message);
    } finally {
      setBusy("");
    }
  }
  const activeCount =
    sources.data?.items.filter((source) => source.enabled).length || 0;
  return (
    <>
      <PageTitle
        title="파일 크롤링"
        description="파일 다운로드 주소와 주기를 등록하고 수집한 자료를 분석·적재하세요."
      >
        <a className="button secondary" href="#/upload">
          보유 파일 업로드
        </a>
        <button
          className="button primary"
          onClick={() => {
            setEditor(null);
            setError("");
          }}
        >
          ＋ 수집원 등록
        </button>
      </PageTitle>
      <div className="crawler-overview">
        <div>
          <span>등록 수집원</span>
          <strong>
            {numberText(sources.data?.total)}
            <small>개</small>
          </strong>
        </div>
        <div>
          <span>자동 수집 사용</span>
          <strong>
            {numberText(activeCount)}
            <small>개</small>
          </strong>
        </div>
      </div>
      <ErrorNotice message={error || sources.error || catalog.error} />
      {message ? (
        <div className="notice" role="status">
          {message}
          <button
            type="button"
            className="text-button"
            onClick={() => {
              setTab("runs");
              setMessage("");
            }}
          >
            수집 이력 보기 →
          </button>
        </div>
      ) : null}
      <Panel className="crawler-panel">
        <div
          className="crawler-tabs"
          role="tablist"
          aria-label="파일 수집 관리"
        >
          {(
            [
              { key: "sources", label: "수집원 관리" },
              { key: "runs", label: "수집 이력" },
              { key: "files", label: "수집 파일" },
            ] as const
          ).map((item) => (
            <button
              key={item.key}
              role="tab"
              aria-selected={tab === item.key}
              aria-controls={`crawler-${item.key}`}
              id={`tab-${item.key}`}
              className={tab === item.key ? "active" : ""}
              onClick={() => setTab(item.key)}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="crawler-toolbar">
          <p>
            {tab === "sources"
              ? "자동 수집 설정과 다음 실행 시각을 관리합니다."
              : tab === "runs"
                ? "최근 100개 작업 · 3초마다 갱신됩니다."
                : "최근 100개 파일 · 수집된 원천파일의 표준화를 진행하세요."}
          </p>
          <div>
            {tab !== "sources" ? (
              <select
                aria-label="수집원별 필터"
                value={sourceFilter}
                onChange={(event) => setSourceFilter(event.target.value)}
              >
                <option value="">전체 수집원</option>
                {sources.data?.items.map((source) => (
                  <option key={source.id} value={source.id}>
                    {source.name}
                  </option>
                ))}
              </select>
            ) : null}
            <button className="button secondary small" onClick={refresh}>
              새로고침 ↻
            </button>
          </div>
        </div>
        {tab === "sources" ? (
          <div
            role="tabpanel"
            id="crawler-sources"
            aria-labelledby="tab-sources"
          >
            {sources.loading && !sources.data ? (
              <Loading />
            ) : sources.data?.items.length ? (
              <div
                className="table-scroll"
                tabIndex={0}
                aria-label="수집원 목록, 가로 스크롤 가능"
              >
                <table className="data-table crawler-source-table">
                  <thead>
                    <tr>
                      <th scope="col">수집원</th>
                      <th scope="col">방식</th>
                      <th scope="col">자동 수집</th>
                      <th scope="col">다음 실행 (한국시간)</th>
                      <th scope="col">최근 수집</th>
                      <th scope="col">관리</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sources.data.items.map((source) => (
                      <tr key={source.id}>
                        <td>
                          <strong className="dataset-name">
                            {source.name}
                          </strong>
                          <a
                            className="source-url"
                            href={publicUrl(source.url)}
                            target="_blank"
                            rel="noreferrer"
                            title={source.url}
                          >
                            {source.url}
                          </a>
                          <small className="file-subtitle">
                            {source.category} · {source.filename_pattern}
                          </small>
                          {source.last_error ? (
                            <details className="error-samples">
                              <summary>최근 오류</summary>
                              <p>{source.last_error}</p>
                            </details>
                          ) : null}
                        </td>
                        <td>
                          {source.mode === "direct"
                            ? "직접 파일"
                            : source.detail_link_selector
                              ? "목록 → 상세"
                              : "페이지 링크"}
                        </td>
                        <td>
                          <button
                            type="button"
                            role="switch"
                            aria-checked={source.enabled}
                            aria-label={`${source.name} 자동 수집`}
                            className={`schedule-switch ${source.enabled ? "enabled" : ""}`}
                            disabled={!!busy}
                            onClick={() => void toggleSource(source)}
                          >
                            <span />
                            {source.enabled ? "사용" : "중지"}
                          </button>
                          <small className="file-subtitle">
                            {numberText(source.interval_minutes)}분 간격
                          </small>
                        </td>
                        <td className="nowrap">
                          {source.enabled
                            ? dateText(source.next_run_at)
                            : "자동 수집 꺼짐"}
                        </td>
                        <td>
                          {source.last_status ? (
                            <Status value={source.last_status} />
                          ) : (
                            <span className="muted">실행 이력 없음</span>
                          )}
                          <small className="file-subtitle">
                            {dateText(source.last_run_at)}
                          </small>
                        </td>
                        <td>
                          <div className="source-actions">
                            <button
                              className="button small dark"
                              disabled={
                                !!busy ||
                                ["queued", "running"].includes(
                                  source.last_status || "",
                                )
                              }
                              onClick={() => void runSource(source)}
                            >
                              {busy === `run:${source.id}`
                                ? "요청 중…"
                                : "즉시 수집"}
                            </button>
                            <button
                              className="button small secondary"
                              disabled={!!busy}
                              onClick={() => setEditor(source)}
                            >
                              수정
                            </button>
                            <button
                              className="button small danger-outline"
                              disabled={
                                !!busy ||
                                ["queued", "running"].includes(
                                  source.last_status || "",
                                )
                              }
                              onClick={() => {
                                setRemoving(source);
                                setError("");
                              }}
                            >
                              삭제
                            </button>
                          </div>
                          <div className="source-text-actions">
                            <button
                              className="text-button"
                              onClick={() => showRelated(source.id, "runs")}
                            >
                              이력
                            </button>
                            <button
                              className="text-button"
                              onClick={() => showRelated(source.id, "files")}
                            >
                              수집 파일
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <Empty title="등록된 파일 수집원이 없습니다.">
                <p>
                  공개 파일 주소 또는 다운로드 링크가 있는 페이지를
                  등록해주세요.
                </p>
                <button
                  className="button primary"
                  onClick={() => setEditor(null)}
                >
                  첫 수집원 등록
                </button>
              </Empty>
            )}
          </div>
        ) : null}
        {tab === "runs" ? (
          <div role="tabpanel" id="crawler-runs" aria-labelledby="tab-runs">
            <ErrorNotice message={runs.error} />
            {runs.loading && !runs.data ? (
              <Loading />
            ) : runs.data?.items.length ? (
              <div
                className="table-scroll"
                tabIndex={0}
                aria-label="수집 이력, 가로 스크롤 가능"
              >
                <table className="data-table crawler-run-table">
                  <thead>
                    <tr>
                      <th scope="col">수집원 / 오류</th>
                      <th scope="col">상태</th>
                      <th scope="col">실행</th>
                      <th scope="col">발견</th>
                      <th scope="col">수집</th>
                      <th scope="col">중복·제외</th>
                      <th scope="col">오류</th>
                      <th scope="col">요청 일시</th>
                      <th scope="col">완료 일시</th>
                    </tr>
                  </thead>
                  <tbody>
                    {runs.data.items.map((run) => (
                      <tr key={run.id}>
                        <td>
                          <strong className="dataset-name">
                            {run.source_name || "삭제된 수집원"}
                          </strong>
                          {run.error_message ? (
                            <details className="error-samples">
                              <summary>상세 오류</summary>
                              <p>{run.error_message}</p>
                            </details>
                          ) : null}
                        </td>
                        <td>
                          <Status value={run.status} />
                        </td>
                        <td>{run.trigger === "scheduled" ? "자동" : "수동"}</td>
                        <td>{numberText(run.discovered_count)}</td>
                        <td>{numberText(run.downloaded_count)}</td>
                        <td>{numberText(run.skipped_count)}</td>
                        <td
                          className={run.error_count ? "error-text" : "muted"}
                        >
                          {numberText(run.error_count)}
                        </td>
                        <td className="nowrap">{dateText(run.created_at)}</td>
                        <td className="nowrap">{dateText(run.completed_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <Empty title="수집 이력이 없습니다.">
                <p>
                  수집원의 ‘즉시 수집’을 실행하거나 자동 수집을 설정해주세요.
                </p>
              </Empty>
            )}
          </div>
        ) : null}
        {tab === "files" ? (
          <div role="tabpanel" id="crawler-files" aria-labelledby="tab-files">
            <ErrorNotice message={files.error} />
            {files.loading && !files.data ? (
              <Loading />
            ) : files.data?.items.length ? (
              <div
                className="table-scroll"
                tabIndex={0}
                aria-label="수집 파일 목록, 가로 스크롤 가능"
              >
                <table className="data-table crawler-file-table">
                  <thead>
                    <tr>
                      <th scope="col">파일명 / 수집원</th>
                      <th scope="col">크기</th>
                      <th scope="col">분석 상태</th>
                      <th scope="col">수집 일시</th>
                      <th scope="col">활용</th>
                    </tr>
                  </thead>
                  <tbody>
                    {files.data.items.map((file) => (
                      <tr key={file.id}>
                        <td>
                          <strong className="dataset-name">
                            {file.filename}
                          </strong>
                          <small className="file-subtitle">
                            {file.source_name || "삭제된 수집원"}
                          </small>
                          <details className="file-provenance">
                            <summary>원천 URL · SHA-256</summary>
                            <a
                              className="text-link"
                              href={publicUrl(file.download_url)}
                              target="_blank"
                              rel="noreferrer"
                            >
                              {file.download_url}
                            </a>
                            <code>{file.sha256}</code>
                          </details>
                        </td>
                        <td className="nowrap">{sizeText(file.size)}</td>
                        <td>
                          <span
                            className={`status ${file.analysis_status === "analyzed" ? "status-ready" : "status-queued"}`}
                          >
                            <i />
                            {file.analysis_status === "analyzed"
                              ? "분석 완료"
                              : "재분석 필요"}
                          </span>
                        </td>
                        <td className="nowrap">{dateText(file.created_at)}</td>
                        <td>
                          <a
                            className="button small primary"
                            href={`#/upload?uploadId=${encodeURIComponent(file.upload_id)}`}
                          >
                            분석·표준화 →
                          </a>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <Empty title="수집된 파일이 없습니다.">
                <p>
                  다운로드가 완료되면 이곳에서 원천파일을 확인하고 적재할 수
                  있습니다.
                </p>
              </Empty>
            )}
          </div>
        ) : null}
      </Panel>
      {editor !== undefined ? (
        <SourceEditor
          key={editor?.id || "new"}
          source={editor}
          catalog={catalog.data?.items || []}
          onClose={() => setEditor(undefined)}
          onSaved={() => {
            setEditor(undefined);
            sources.reload();
            setMessage("수집원 설정을 저장했습니다.");
          }}
        />
      ) : null}
      <dialog
        ref={deleteDialog}
        className="confirm-dialog"
        onCancel={(event) => {
          if (busy) event.preventDefault();
          else setRemoving(undefined);
        }}
        onClose={() => setRemoving(undefined)}
      >
        <h2>파일 수집원을 삭제하시겠습니까?</h2>
        <p>
          <strong>{removing?.name}</strong>의 수집원 설정과 자동 실행 일정이
          삭제됩니다. 이미 수집한 파일과 적재 데이터는 유지됩니다.
        </p>
        <ErrorNotice message={error} />
        <div className="button-row">
          <button
            className="button secondary"
            disabled={!!busy}
            onClick={() => setRemoving(undefined)}
          >
            취소
          </button>
          <button
            className="button danger"
            disabled={!!busy}
            onClick={() => void deleteSource()}
          >
            {busy ? "삭제 중…" : "삭제"}
          </button>
        </div>
      </dialog>
    </>
  );
}
