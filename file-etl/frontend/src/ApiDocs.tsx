import { useEffect, useRef, useState, type FormEvent } from "react";
import { appBase, withBase, type Dataset, type Page } from "./api";
import { ErrorNotice, PageTitle, Panel, useResource } from "./components";
import { loginHref, useApiAccess, useUsername } from "./auth";
import { jsonWithPropertyLines } from "./apiResponseFormatting";

function CodeBlock({
  code,
  label = "예제 코드",
}: {
  code: string;
  label?: string;
}) {
  const [copied, setCopied] = useState(false);
  const [failed, setFailed] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }
  return (
    <div className="code-block">
      <div className="code-heading">
        <span>{label}</span>
        <button type="button" onClick={() => void copy()}>
          {copied ? "복사 완료 ✓" : "복사"}
        </button>
      </div>
      <pre tabIndex={0}>{code}</pre>
      {failed ? (
        <p role="status">
          클립보드에 접근할 수 없습니다. 코드를 직접 선택하여 복사해주세요.
        </p>
      ) : null}
    </div>
  );
}

type ApiEntity = Record<string, unknown>;
const apiMetadataFields = new Set(["id", "type", "@context", "sourceDataset"]);
function isApiEntity(value: unknown): value is ApiEntity {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}
function propertyValue(value: unknown): unknown {
  if (!isApiEntity(value)) return value;
  if (["Property", "GeoProperty"].includes(String(value.type)) && "value" in value) return value.value;
  if (value.type === "Relationship" && "object" in value) return value.object;
  return value;
}
function displayApiValue(value: unknown): string {
  const unwrapped = propertyValue(value);
  if (unwrapped === undefined) return "—";
  if (unwrapped === null) return "null";
  if (isApiEntity(unwrapped) && typeof unwrapped.type === "string" && "coordinates" in unwrapped) {
    const coordinates = unwrapped.coordinates;
    if (unwrapped.type === "Point" && Array.isArray(coordinates)) return `Point (${coordinates.join(", ")})`;
    return `${unwrapped.type} · 좌표 ${JSON.stringify(coordinates)}`;
  }
  return typeof unwrapped === "object" ? JSON.stringify(unwrapped) : String(unwrapped);
}
function ApiResponseTable({ body, status }: { body: unknown; status: number }) {
  const rows = (Array.isArray(body) ? body : [body]).filter(isApiEntity);
  const columns = [...new Set(rows.flatMap((row) => Object.keys(row)))].filter((name) => !apiMetadataFields.has(name));
  const [selectedColumns, setSelectedColumns] = useState<string[]>([]);
  const [pageIndex, setPageIndex] = useState(0);
  useEffect(() => {
    const nextRows = (Array.isArray(body) ? body : [body]).filter(isApiEntity);
    const nextColumns = [...new Set(nextRows.flatMap((row) => Object.keys(row)))].filter((name) => !apiMetadataFields.has(name));
    setSelectedColumns(nextColumns.slice(0, 6));
    setPageIndex(0);
  }, [body]);
  const visibleColumns = columns.filter((name) => selectedColumns.includes(name));
  const visibleRows = rows.slice(pageIndex * 5, pageIndex * 5 + 5);
  function toggleColumn(name: string) {
    setSelectedColumns((current) => current.includes(name) ? current.filter((item) => item !== name) : [...current, name]);
  }
  return <section className="api-data-results" data-testid="api-data-results" aria-label="실제 API 데이터 조회 결과">
    <div className="api-data-results-heading">
      <h3>데이터 조회 결과</h3>
      <span className="success-text">HTTP {status}</span>
      <strong>조회 결과 {rows.length.toLocaleString("ko-KR")}건</strong>
    </div>
    <p className="field-help">API가 반환한 실제 데이터입니다. 표시할 열을 선택해 값을 확인하고, 전체 응답은 아래 JSON에서 볼 수 있습니다.</p>
    {columns.length ? <details className="api-result-columns">
      <summary>표시할 열 선택 ({visibleColumns.length}/{columns.length})</summary>
      <div className="api-result-column-actions">
        <button type="button" className="text-button" onClick={() => setSelectedColumns(columns)}>전체 선택</button>
        <button type="button" className="text-button" onClick={() => setSelectedColumns([])}>선택 해제</button>
        <button type="button" className="text-button" onClick={() => setSelectedColumns(columns.slice(0, 6))}>처음 6개</button>
      </div>
      <div className="api-result-column-options">{columns.map((name) => <label key={name}>
        <input type="checkbox" checked={selectedColumns.includes(name)} onChange={() => toggleColumn(name)} />
        <span>{name}</span>
      </label>)}</div>
    </details> : null}
    {rows.length === 0 ? <p className="body-text">조회 조건에 맞는 데이터가 없습니다.</p> : !visibleColumns.length ? <p className="body-text">표시할 데이터 열을 선택해주세요.</p> : <div className="table-scroll api-result-table-scroll" tabIndex={0}>
      <table className="data-table api-result-table">
        <thead><tr>{visibleColumns.map((name) => <th key={name} scope="col">{name}</th>)}</tr></thead>
        <tbody>{visibleRows.map((row, index) => <tr key={String(row.id ?? pageIndex * 5 + index)}>{visibleColumns.map((name) => {
          const content = displayApiValue(row[name]);
          return <td key={name} title={content} className={typeof propertyValue(row[name]) === "number" ? "numeric" : undefined}><span>{content.length > 180 ? `${content.slice(0, 177)}…` : content}</span></td>;
        })}</tr>)}</tbody>
      </table>
    </div>}
    {rows.length > 5 ? <div className="api-result-pagination">
      <button type="button" className="button secondary small" disabled={pageIndex === 0} onClick={() => setPageIndex((value) => value - 1)}>이전</button>
      <span>{pageIndex * 5 + 1}–{Math.min(pageIndex * 5 + 5, rows.length)} / {rows.length}건</span>
      <button type="button" className="button secondary small" disabled={(pageIndex + 1) * 5 >= rows.length} onClick={() => setPageIndex((value) => value + 1)}>다음</button>
    </div> : null}
  </section>;
}
const parameters = [
  [
    "secret_key",
    "string",
    "서비스 API 키. X-API-Key 헤더 사용을 권장하며, 헤더 대신 쿼리 파라미터로 전달할 수도 있습니다.",
  ],
  [
    "type",
    "string",
    "엔터티 유형. 여러 유형은 쉼표로 구분합니다. 예: School,Population",
  ],
  ["id", "string", "엔터티 URN. 여러 ID는 쉼표로 구분합니다."],
  [
    "attrs",
    "string",
    "응답에 포함할 속성. 쉼표로 구분합니다. 예: name,address",
  ],
  [
    "q",
    "string",
    "속성 비교 필터. ==, !=, >, >=, <, <= 및 ;(AND)를 지원합니다.",
  ],
  [
    "limit / offset",
    "integer",
    "페이지 크기와 시작 위치. limit 기본 20, 최대 1,000. count=true일 때 0을 지정하여 건수만 조회할 수 있습니다.",
  ],
  [
    "count",
    "boolean",
    "true이면 응답 헤더 NGSILD-Results-Count에 전체 일치 건수를 반환합니다.",
  ],
  [
    "options",
    "string",
    "keyValues를 지정하면 Property 객체 대신 속성값만 반환합니다.",
  ],
  [
    "georel",
    "string",
    "near;maxDistance==1000 또는 within. 거리는 미터 단위입니다.",
  ],
  ["geometry", "string", "near는 Point, within은 Polygon을 사용합니다."],
  [
    "geoproperty",
    "string",
    "공간 속성명. location만 지원하며 공간 조건과 함께 사용합니다.",
  ],
  ["local", "boolean", "로컬 데이터 조회. true만 지원합니다."],
  [
    "coordinates",
    "JSON",
    "GeoJSON 좌표. 경도(X), 위도(Y) 순서이며 EPSG:4326 기준입니다.",
  ],
  [
    "dataset",
    "string",
    "서비스 확장: 특정 업로드 데이터셋의 ID로 조회 범위를 제한합니다.",
  ],
];
export function ApiDocs() {
  const username = useUsername();
  const { secret, setSecret } = useApiAccess();
  const initial = new URLSearchParams(window.location.hash.split("?")[1] || "");
  const [type, setType] = useState(initial.get("type") || (initial.get("dataset") ? "" : "ChungbukData"));
  const inferInitialType = useRef(Boolean(initial.get("dataset") && !initial.get("type")));
  const [dataset, setDataset] = useState(initial.get("dataset") || "");
  const [entityId, setEntityId] = useState("");
  const [attrs, setAttrs] = useState("");
  const [q, setQ] = useState("");
  const [limit, setLimit] = useState(10);
  const [offset, setOffset] = useState(0);
  const [keyValues, setKeyValues] = useState(false);
  const [propertyLines, setPropertyLines] = useState(false);
  const [media, setMedia] = useState("application/ld+json");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<{
    status: number;
    body: unknown;
    duration: number;
    count: string | null;
    link: string | null;
    contentType: string | null;
  }>();
  const { data } = useResource<Page<Dataset>>(
    "/datasets?status=ready&page=1&page_size=100",
  );
  useEffect(() => {
    if (!inferInitialType.current) return;
    const selected = data?.items.find((item) => item.id === dataset);
    if (selected) {
      setType(selected.entity_type);
      inferInitialType.current = false;
    }
  }, [data, dataset]);
  const base = `${window.location.origin}${appBase.replace(/\/$/, "")}`;
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
    count: "true",
  });
  if (type.trim()) params.set("type", type.trim());
  if (dataset) params.set("dataset", dataset);
  if (attrs.trim()) params.set("attrs", attrs.trim());
  if (q.trim()) params.set("q", q.trim());
  if (keyValues) params.set("options", "keyValues");
  const endpoint = entityId.trim()
    ? `/ngsi-ld/v1/entities/${encodeURIComponent(entityId.trim())}${attrs.trim() || keyValues ? `?${new URLSearchParams({ ...(attrs.trim() ? { attrs: attrs.trim() } : {}), ...(keyValues ? { options: "keyValues" } : {}) })}` : ""}`
    : `/ngsi-ld/v1/entities?${params}`;
  const requestPath = withBase(endpoint);
  const curl = `curl '${window.location.origin}${requestPath}' \\\n  -H 'X-API-Key: <secret_key>' \\\n  -H 'Accept: ${media}'`;
  async function execute(event: FormEvent) {
    event.preventDefault();
    if (!secret.trim()) return;
    setBusy(true);
    setError("");
    setResult(undefined);
    const started = performance.now();
    try {
      const response = await fetch(requestPath, {
        credentials: "include",
        headers: { Accept: media, "X-API-Key": secret.trim() },
      });
      const body = await response.json();
      setResult({
        status: response.status,
        body,
        duration: Math.round(performance.now() - started),
        count: response.headers.get("NGSILD-Results-Count"),
        link: response.headers.get("Link"),
        contentType: response.headers.get("Content-Type"),
      });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageTitle
        title="API 문서"
        description="표준화된 충청북도 데이터를 NGSI-LD API로 활용하세요."
      >
        <a
          className="button secondary"
          href={withBase("/contexts/chungbuk.jsonld")}
          target="_blank"
          rel="noreferrer"
        >
          JSON-LD 컨텍스트 ↗
        </a>
      </PageTitle>
      <div className="api-intro">
        <div>
          <span className="eyebrow">DEVELOPER GUIDE</span>
          <h2>
            데이터와 서비스를 연결하는
            <br />
            NGSI-LD API
          </h2>
          <p>일관된 엔터티 구조와 공간 속성으로 도시 데이터를 조회합니다.</p>
        </div>
        <div className="api-version">
          <span>REST API</span>
          <strong>NGSI-LD</strong>
          <small>읽기 API · v1</small>
        </div>
      </div>
      <div className="docs-layout">
        <nav className="docs-nav" aria-label="문서 목차">
          <strong>시작하기</strong>
          <a
            href="#api-overview"
            onClick={(e) => {
              e.preventDefault();
              document
                .getElementById("api-overview")
                ?.scrollIntoView({ behavior: "smooth" });
            }}
          >
            개요 및 지원 범위
          </a>
          <a
            href="#api-auth"
            onClick={(e) => {
              e.preventDefault();
              document
                .getElementById("api-auth")
                ?.scrollIntoView({ behavior: "smooth" });
            }}
          >
            인증
          </a>
          <a
            href="#api-endpoints"
            onClick={(e) => {
              e.preventDefault();
              document
                .getElementById("api-endpoints")
                ?.scrollIntoView({ behavior: "smooth" });
            }}
          >
            엔드포인트
          </a>
          <a
            href="#api-parameters"
            onClick={(e) => {
              e.preventDefault();
              document
                .getElementById("api-parameters")
                ?.scrollIntoView({ behavior: "smooth" });
            }}
          >
            조회 파라미터
          </a>
          <a
            href="#api-response"
            onClick={(e) => {
              e.preventDefault();
              document
                .getElementById("api-response")
                ?.scrollIntoView({ behavior: "smooth" });
            }}
          >
            응답 형식
          </a>
          <a
            href="#api-playground"
            onClick={(e) => {
              e.preventDefault();
              document
                .getElementById("api-playground")
                ?.scrollIntoView({ behavior: "smooth" });
            }}
          >
            API 직접 실행
          </a>
        </nav>
        <div className="docs-content">
          <div id="api-overview">
            <Panel title="개요 및 지원 범위">
              <p className="body-text">
                이 서비스는 적재 완료된 데이터셋을 NGSI-LD 엔터티로 제공하는
                읽기 API입니다. 각 레코드는 고유한 URN, 엔터티 유형, Property
                속성과 선택적인 GeoProperty를 갖습니다.
              </p>
              <div className="base-url">
                <span>BASE URL</span>
                <code>{base}/ngsi-ld/v1</code>
              </div>
              <div className="notice">
                엔터티 목록·상세 조회, 속성 선택, 비교 필터, 페이징, 공간 조회를
                지원합니다. 구독, 엔터티 쓰기, Temporal API, 연합 조회는
                제공하지 않습니다. 미지원 파라미터는 오류로 반환됩니다.
              </div>
              <p className="field-help">
                표준 참조:{" "}
                <a
                  className="text-link"
                  href="https://cim.etsi.org/NGSI-LD/official/clause-6.html"
                  target="_blank"
                  rel="noreferrer"
                >
                  ETSI NGSI-LD API HTTP Binding ↗
                </a>
              </p>
            </Panel>
          </div>
          <div id="api-auth">
            <Panel title="인증">
              <div className="notice">
                데이터셋 목록·상세 메타데이터, 이 문서와 JSON-LD 컨텍스트는
                공개됩니다. 실제 레코드와 NGSI-LD API에는 secret_key가
                필요합니다. 관리자 로그인은 키 발급·재발급과 업로드·수집원
                관리에 사용하며, 로그인 세션이 API 키를 대신하지 않습니다.
              </div>
              <p className="body-text">
                관리자가 발급한 <code>secret_key</code>를 <code>X-API-Key</code>{" "}
                헤더에 넣습니다. 서비스에는 활성 키 한 개가 있으며, 재발급하면
                기존 키는 즉시 무효화됩니다.
              </p>
              <CodeBlock
                label="권장 · API 키 헤더"
                code={`curl '${base}/ngsi-ld/v1/entities?type=School&limit=20' \\\n  -H 'X-API-Key: <secret_key>' \\\n  -H 'Accept: application/ld+json'`}
              />
              <CodeBlock
                label="대안 · 쿼리 파라미터"
                code={`${base}/ngsi-ld/v1/entities?type=School&limit=20&secret_key=<secret_key>`}
              />
              <p className="field-help">
                401 응답이면 키가 누락되었거나 더 이상 유효하지 않은지
                확인하세요. 쿼리 방식은 URL 기록에 키가 남을 수 있으므로 헤더를
                권장합니다.{" "}
                <a
                  className="text-link"
                  href={username ? "#/api-key" : loginHref("api-key")}
                >
                  관리자 API 키 관리 →
                </a>
              </p>
            </Panel>
          </div>
          <div id="api-endpoints">
            <Panel title="엔드포인트">
              <div className="endpoint-list">
                <div>
                  <span className="method">GET</span>
                  <code>{withBase("/ngsi-ld/v1/entities")}</code>
                  <p>조건에 맞는 엔터티 목록을 조회합니다.</p>
                </div>
                <div>
                  <span className="method">GET</span>
                  <code>{withBase("/ngsi-ld/v1/entities/{entityId}")}</code>
                  <p>URL 인코딩한 엔터티 URN으로 단일 엔터티를 조회합니다.</p>
                </div>
                <div>
                  <span className="method">GET</span>
                  <code>{withBase("/contexts/chungbuk.jsonld")}</code>
                  <p>
                    공개 JSON-LD 컨텍스트 문서입니다. 인증 없이 접근할 수
                    있습니다.
                  </p>
                </div>
              </div>
            </Panel>
          </div>
          <div id="api-parameters">
            <Panel title="조회 파라미터">
              <div className="table-scroll">
                <table className="data-table parameter-table">
                  <thead>
                    <tr>
                      <th scope="col">파라미터</th>
                      <th scope="col">타입</th>
                      <th scope="col">설명</th>
                    </tr>
                  </thead>
                  <tbody>
                    {parameters.map(([name, kind, description]) => (
                      <tr key={name}>
                        <td>
                          <code>{name}</code>
                        </td>
                        <td className="muted">{kind}</td>
                        <td>{description}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <h3>속성 필터 예제</h3>
              <CodeBlock
                label="문자열 조건과 숫자 비교"
                code={'q=region=="청주시";population>=1000'}
              />
              <h3>공간 조회 예제</h3>
              <CodeBlock
                label="기준 좌표에서 반경 1 km 이내"
                code={`curl -G '${base}/ngsi-ld/v1/entities' \\\n  -H 'X-API-Key: <secret_key>' \\\n  --data-urlencode 'type=School' \\\n  --data-urlencode 'georel=near;maxDistance==1000' \\\n  --data-urlencode 'geometry=Point' \\\n  --data-urlencode 'coordinates=[127.489,36.642]'`}
              />
              <p className="field-help">
                공간 조건은 location 속성이 있는 레코드에 적용됩니다. dataset은
                이 서비스의 데이터셋 필터 확장으로, NGSI-LD 속성 인스턴스의
                datasetId와 다릅니다.
              </p>
            </Panel>
          </div>
          <div id="api-response">
            <Panel title="응답 형식">
              <p className="body-text">
                <code>Accept: application/ld+json</code>은 각 엔터티에{" "}
                <code>@context</code>를 포함합니다.{" "}
                <code>application/json</code>은 본문에서 컨텍스트를 생략하고
                응답 <code>Link</code> 헤더로 제공합니다.
              </p>
              <CodeBlock
                label="응답 구조 예제 · 실제 데이터가 아닌 설명용 값"
                code={JSON.stringify(
                  {
                    id: "urn:ngsi-ld:School:dataset-id:1",
                    type: "School",
                    name: { type: "Property", value: "학교명" },
                    region: { type: "Property", value: "청주시" },
                    location: {
                      type: "GeoProperty",
                      value: { type: "Point", coordinates: [127.489, 36.642] },
                    },
                    "@context": [`${base}/contexts/chungbuk.jsonld`],
                  },
                  null,
                  2,
                )}
              />
              <div className="table-scroll">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th scope="col">HTTP 상태</th>
                      <th scope="col">설명</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td>200</td>
                      <td>
                        조회 성공. 조건에 맞는 결과가 없으면 빈 배열을
                        반환합니다.
                      </td>
                    </tr>
                    <tr>
                      <td>400 / 422</td>
                      <td>
                        지원하지 않는 조건 또는 유효하지 않은 파라미터입니다.
                      </td>
                    </tr>
                    <tr>
                      <td>401</td>
                      <td>API 키가 없거나 유효하지 않습니다.</td>
                    </tr>
                    <tr>
                      <td>404</td>
                      <td>해당 엔터티가 없습니다.</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </Panel>
          </div>
          <div id="api-playground">
            <Panel
              title="API 직접 실행"
              description="API 키로 실제 데이터를 조회합니다. 입력한 키는 현재 브라우저 메모리에만 보관하며 저장소에 기록하지 않습니다."
            >
              <form onSubmit={execute}>
                <div className="api-key-input">
                  <div className="form-field">
                    <label htmlFor="try-secret-key">
                      API 키 (secret_key) <span className="required">*</span>
                    </label>
                    <input
                      id="try-secret-key"
                      type="password"
                      autoComplete="off"
                      spellCheck={false}
                      required
                      value={secret}
                      onChange={(event) => {
                        setSecret(event.target.value);
                        setResult(undefined);
                      }}
                      placeholder="발급받은 API 키를 입력해주세요"
                    />
                  </div>
                  <button
                    type="button"
                    className="button secondary"
                    onClick={() => {
                      setSecret("");
                      setResult(undefined);
                    }}
                  >
                    키 지우기
                  </button>
                </div>
                <div className="form-grid">
                  <div className="form-field">
                    <label htmlFor="try-dataset">데이터셋</label>
                    <select
                      id="try-dataset"
                      value={dataset}
                      onChange={(e) => {
                        setDataset(e.target.value);
                        const selected = data?.items.find(
                          (d) => d.id === e.target.value,
                        );
                        if (selected) setType(selected.entity_type);
                      }}
                    >
                      <option value="">전체 데이터셋</option>
                      {data?.items.map((d) => (
                        <option value={d.id} key={d.id}>
                          {d.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="form-field">
                    <label htmlFor="try-type">엔터티 유형 (type)</label>
                    <input
                      id="try-type"
                      value={type}
                      onChange={(e) => { inferInitialType.current = false; setType(e.target.value); }}
                      placeholder="예: School"
                    />
                  </div>
                  <div className="form-field">
                    <label htmlFor="try-id">엔터티 ID (단일 조회)</label>
                    <input
                      id="try-id"
                      value={entityId}
                      onChange={(e) => setEntityId(e.target.value)}
                      placeholder="비워두면 목록 조회"
                    />
                  </div>
                  <div className="form-field">
                    <label htmlFor="try-attrs">선택 속성 (attrs)</label>
                    <input
                      id="try-attrs"
                      value={attrs}
                      onChange={(e) => setAttrs(e.target.value)}
                      placeholder="예: name,region"
                    />
                  </div>
                  <div className="form-field full">
                    <label htmlFor="try-query">속성 필터 (q)</label>
                    <input
                      id="try-query"
                      value={q}
                      disabled={!!entityId}
                      onChange={(e) => setQ(e.target.value)}
                      placeholder={'예: region=="청주시";population>=1000'}
                    />
                  </div>
                  <div className="form-field">
                    <label htmlFor="try-limit">조회 개수 (limit)</label>
                    <input
                      id="try-limit"
                      type="number"
                      min="0"
                      max="1000"
                      disabled={!!entityId}
                      value={limit}
                      onChange={(e) => setLimit(Number(e.target.value))}
                    />
                  </div>
                  <div className="form-field">
                    <label htmlFor="try-offset">시작 위치 (offset)</label>
                    <input
                      id="try-offset"
                      type="number"
                      min="0"
                      disabled={!!entityId}
                      value={offset}
                      onChange={(e) => setOffset(Number(e.target.value))}
                    />
                  </div>
                  <div className="form-field">
                    <label htmlFor="try-media">응답 형식 (Accept)</label>
                    <select
                      id="try-media"
                      value={media}
                      onChange={(e) => setMedia(e.target.value)}
                    >
                      <option>application/ld+json</option>
                      <option>application/json</option>
                    </select>
                  </div>
                  <div className="checkbox-field">
                    <label>
                      <input
                        type="checkbox"
                        checked={keyValues}
                        onChange={(e) => setKeyValues(e.target.checked)}
                      />{" "}
                      keyValues · 속성값만 반환
                    </label>
                  </div>
                </div>
                <div className="endpoint-line">
                  <span className="method">GET</span>
                  <code>{requestPath}</code>
                </div>
                <button
                  className="button primary"
                  disabled={busy || !secret.trim()}
                >
                  {busy ? "요청 중…" : "API 실행 →"}
                </button>
              </form>
              <ErrorNotice message={error} />
              <CodeBlock label="현재 요청 cURL" code={curl} />
              {result ? (
                <div className="try-result" aria-live="polite">
                  <div className="response-heading">
                    <strong
                      className={
                        result.status < 400 ? "success-text" : "error-text"
                      }
                    >
                      HTTP {result.status}
                    </strong>
                    <span>{result.duration} ms</span>
                    <span>전체 결과: {result.count ?? "—"}</span>
                  </div>
                  <details>
                    <summary>응답 헤더</summary>
                    <pre>{`Content-Type: ${result.contentType}\nNGSILD-Results-Count: ${result.count ?? "(없음)"}\nLink: ${result.link ?? "(없음)"}`}</pre>
                  </details>
                  {result.status < 400 ? <ApiResponseTable body={result.body} status={result.status} /> : null}
                  <div className={`api-json-view${propertyLines ? " api-property-lines" : ""}`} data-testid="api-response-json">
                    <label className="api-json-view-toggle">
                      <input type="checkbox" checked={propertyLines} onChange={(event) => setPropertyLines(event.target.checked)} />
                      속성별 한 줄
                    </label>
                    <CodeBlock
                      label="응답 본문"
                      code={propertyLines ? jsonWithPropertyLines(result.body) : JSON.stringify(result.body, null, 2)}
                    />
                  </div>
                </div>
              ) : null}
            </Panel>
          </div>
        </div>
      </div>
    </>
  );
}
