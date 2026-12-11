import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  api,
  withBase,
  cellText,
  sizeText,
  MAX_UPLOAD_BYTES,
  type Analysis,
  type Dataset,
  type Mapping,
  type Upload,
} from "./api";
import { ErrorNotice, PageTitle, Panel, RecordTable } from "./components";
import { navigateTo } from "./navigation";

const dataTypes = [
  { value: "string", label: "문자열" },
  { value: "integer", label: "정수" },
  { value: "number", label: "실수" },
  { value: "boolean", label: "참/거짓" },
  { value: "date", label: "날짜" },
  { value: "datetime", label: "날짜·시간" },
];
const uploadLimitText =
  MAX_UPLOAD_BYTES % 1024 ** 3 === 0
    ? `${MAX_UPLOAD_BYTES / 1024 ** 3} GiB`
    : sizeText(MAX_UPLOAD_BYTES);
export function UploadPage() {
  const existingUploadId = new URLSearchParams(
    window.location.hash.split("?")[1] || "",
  ).get("uploadId");
  const [file, setFile] = useState<File>();
  const [upload, setUpload] = useState<Upload>();
  const [analysis, setAnalysis] = useState<Analysis>();
  const [mapping, setMapping] = useState<Mapping[]>([]);
  const [excluded, setExcluded] = useState<string[]>([]);
  const [busy, setBusy] = useState("");
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState("");
  const [dragging, setDragging] = useState(false);
  const [sheet, setSheet] = useState("");
  const [member, setMember] = useState("");
  const [headerRow, setHeaderRow] = useState(1);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("공공데이터");
  const [entityType, setEntityType] = useState("ChungbukData");
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");
  const [crs, setCrs] = useState("EPSG:4326");
  const [analysisSelection, setAnalysisSelection] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  const selectionKey = JSON.stringify({ sheet, member, headerRow });
  const stale = !!analysis && selectionKey !== analysisSelection;
  useEffect(() => {
    if (!existingUploadId) return;
    const controller = new AbortController();
    setBusy("수집 파일 불러오는 중");
    api<Upload>(`/uploads/${encodeURIComponent(existingUploadId)}`, {
      signal: controller.signal,
    })
      .then((result) => {
        if (controller.signal.aborted) return;
        setUpload(result);
        setName(result.filename.replace(/\.[^.]+$/, ""));
        if (result.analysis) acceptAnalysis(result.analysis);
      })
      .catch((error) => {
        if (!controller.signal.aborted) setError(error.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setBusy("");
      });
    return () => controller.abort();
    // A route change remounts this page; existing analysis initializes the form once.
  }, [existingUploadId]);
  function choose(selected?: File) {
    if (!selected) return;
    if (!/\.(csv|tsv|txt|xlsx|xls|json|geojson|zip)$/i.test(selected.name)) {
      setError(
        "CSV, TSV, TXT, Excel, JSON, GeoJSON 또는 ZIP 파일을 선택해주세요. SHP는 구성 파일을 함께 ZIP으로 압축해주세요.",
      );
      return;
    }
    if (selected.size > MAX_UPLOAD_BYTES) {
      setError(`${uploadLimitText} 이하의 파일을 선택해주세요.`);
      return;
    }
    setFile(selected);
    setUpload(undefined);
    setAnalysis(undefined);
    setMapping([]);
    setError("");
    setSheet("");
    setMember("");
    setHeaderRow(1);
    setExcluded([]);
    setName(selected.name.replace(/\.[^.]+$/, ""));
    setProgress(0);
    setLatitude("");
    setLongitude("");
  }
  function acceptAnalysis(result: Analysis) {
    setAnalysis(result);
    setMapping(
      result.columns.map((c) => ({
        source: c.name,
        target: c.suggested_name || c.name,
        data_type: c.data_type || "string",
      })),
    );
    setExcluded([]);
    const selectedSheet = result.sheet || sheet;
    const selectedMember = result.member || member;
    const selectedHeader = result.header_row || headerRow;
    setSheet(selectedSheet);
    setMember(selectedMember);
    setHeaderRow(selectedHeader);
    setAnalysisSelection(
      JSON.stringify({
        sheet: selectedSheet,
        member: selectedMember,
        headerRow: selectedHeader,
      }),
    );
    setCrs(result.source_crs || "EPSG:4326");
    const lat = result.columns.find((c) =>
      /^(위도|latitude|lat)$/i.test(c.name),
    );
    const lon = result.columns.find((c) =>
      /^(경도|longitude|lon|lng)$/i.test(c.name),
    );
    setLatitude(lat?.name || "");
    setLongitude(lon?.name || "");
  }
  async function analyze(uploadId: string, initial = false) {
    setBusy("파일 분석 중");
    setError("");
    try {
      const result = await api<Analysis>(`/uploads/${uploadId}/analyze`, {
        method: "POST",
        body: JSON.stringify({
          sheet: initial ? undefined : sheet || undefined,
          member: initial ? undefined : member || undefined,
          header_row: headerRow,
        }),
      });
      acceptAnalysis(result);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  }
  async function sendFile() {
    if (!file) return;
    setBusy("파일 업로드 중");
    setError("");
    setProgress(0);
    try {
      const result = await new Promise<Upload>((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        xhr.open("POST", withBase("/api/uploads"));
        xhr.withCredentials = true;
        xhr.upload.onprogress = (e) => {
          if (e.lengthComputable)
            setProgress(Math.round((e.loaded / e.total) * 100));
        };
        xhr.onerror = () =>
          reject(
            new Error(
              "서버에 연결할 수 없습니다. 네트워크 상태를 확인해주세요.",
            ),
          );
        xhr.onload = () => {
          let body;
          try {
            body = JSON.parse(xhr.responseText);
          } catch {
            reject(new Error(`업로드에 실패했습니다. (${xhr.status})`));
            return;
          }
          if (xhr.status >= 200 && xhr.status < 300) resolve(body);
          else {
            if (xhr.status === 401)
              window.dispatchEvent(new Event("session-expired"));
            reject(
              new Error(
                typeof body.detail === "string"
                  ? body.detail
                  : `업로드에 실패했습니다. (${xhr.status})`,
              ),
            );
          }
        };
        const form = new FormData();
        form.append("file", file);
        xhr.send(form);
      });
      setUpload(result);
      if (result.analysis) {
        acceptAnalysis(result.analysis);
        setBusy("");
      } else await analyze(result.id, true);
    } catch (e) {
      setError((e as Error).message);
      setBusy("");
    }
  }
  function changeMapping(
    index: number,
    key: "target" | "data_type",
    value: string,
  ) {
    setMapping((previous) =>
      previous.map((m, i) => (i === index ? { ...m, [key]: value } : m)),
    );
  }
  async function createDataset(e: FormEvent) {
    e.preventDefault();
    if (!upload || !analysis) return;
    const selected = mapping.filter((m) => !excluded.includes(m.source));
    if (!selected.length) {
      setError("표준화할 컬럼을 하나 이상 선택해주세요.");
      return;
    }
    if (
      selected.some((m) => !m.target.trim()) ||
      new Set(selected.map((m) => m.target.trim())).size !== selected.length
    ) {
      setError("표준 속성명은 비어 있거나 중복될 수 없습니다.");
      return;
    }
    if (!!latitude !== !!longitude) {
      setError("위도(Y)와 경도(X) 컬럼을 함께 선택해주세요.");
      return;
    }
    setError("");
    setBusy("적재 작업 생성 중");
    try {
      const result = await api<Dataset>("/datasets", {
        method: "POST",
        body: JSON.stringify({
          upload_id: upload.id,
          name,
          description,
          category,
          entity_type: entityType,
          sheet: sheet || undefined,
          member: member || undefined,
          header_row: headerRow,
          mapping: selected.map((m) => ({ ...m, target: m.target.trim() })),
          latitude_column: latitude || undefined,
          longitude_column: longitude || undefined,
          source_crs: crs || undefined,
        }),
      });
      navigateTo(`datasets/${result.id}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  }
  return (
    <>
      <PageTitle
        title={existingUploadId ? "수집 파일 분석·적재" : "파일 업로드"}
        description="원천파일의 구조를 분석하고 표준화할 속성을 지정하세요."
      >
        <a className="button secondary" href="#/datasets">
          목록으로
        </a>
        {existingUploadId ? (
          <a className="button secondary" href="#/crawlers">
            수집 파일 목록
          </a>
        ) : null}
      </PageTitle>
      <ol className="steps">
        <li className={!upload ? "current" : "complete"}>
          <span>1</span>파일 업로드
        </li>
        <li
          className={
            upload && !analysis?.columns.length
              ? "current"
              : analysis?.columns.length
                ? "complete"
                : ""
          }
        >
          <span>2</span>구조 분석
        </li>
        <li className={analysis?.columns.length ? "current" : ""}>
          <span>3</span>표준화 및 적재
        </li>
      </ol>
      <ErrorNotice message={error} />
      <Panel
        title="원천파일 선택"
        description="표 형식 데이터와 공간정보 파일을 업로드할 수 있습니다."
      >
        <div
          className={`dropzone ${dragging ? "dragging" : ""} ${file || upload ? "has-file" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            if (!busy) setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            if (!busy) choose(e.dataTransfer.files[0]);
          }}
        >
          <span className="drop-icon" aria-hidden="true">
            ↑
          </span>
          <strong>
            {file
              ? file.name
              : upload
                ? upload.filename
                : "파일을 이곳에 끌어다 놓거나 선택해주세요."}
          </strong>
          <p>
            {file
              ? sizeText(file.size)
              : upload
                ? `${sizeText(upload.size)} · 저장된 원천파일`
                : `CSV, TSV, TXT, XLSX, XLS, JSON, GeoJSON, ZIP · 최대 ${uploadLimitText}`}
          </p>
          <input
            ref={inputRef}
            type="file"
            className="visually-hidden"
            aria-label="업로드할 원천파일"
            accept=".csv,.tsv,.txt,.xlsx,.xls,.json,.geojson,.zip"
            disabled={!!busy}
            onChange={(e) => choose(e.target.files?.[0])}
          />
          <button
            className="button secondary"
            disabled={!!busy}
            onClick={() => inputRef.current?.click()}
          >
            {file || upload ? "다른 파일 선택" : "파일 선택"}
          </button>
        </div>
        <p className="field-help">
          SHP 공간정보는 .shp, .shx, .dbf, .prj 파일을 하나의 ZIP으로
          압축해주세요. ZIP은 내부 파일을 선택하여 적재합니다.
        </p>
        <div className="panel-bottom">
          <span className="muted">
            {upload
              ? `업로드 완료 · ${upload.filename}`
              : "파일 선택 후 업로드하면 샘플 데이터를 분석합니다."}
          </span>
          <button
            className="button primary"
            disabled={!file || !!busy || !!upload}
            onClick={() => void sendFile()}
          >
            {busy === "파일 업로드 중"
              ? `업로드 중 ${progress}%`
              : upload
                ? "업로드 완료 ✓"
                : "업로드 및 분석 →"}
          </button>
        </div>
        {busy ? (
          <div className="upload-progress" role="status">
            <span className="spinner" />
            {busy}… {busy === "파일 업로드 중" ? `${progress}%` : ""}
            {busy === "파일 업로드 중" ? (
              <progress max="100" value={progress} />
            ) : null}
          </div>
        ) : null}
      </Panel>
      {upload ? (
        <Panel
          title="분석 설정"
          description="시트, 압축파일 내 대상과 헤더 행을 선택해주세요. 설정 변경 후 다시 분석해야 합니다."
        >
          <div className="analysis-options">
            {analysis?.members?.length ? (
              <div className="form-field">
                <label htmlFor="zip-member">ZIP 내부 파일</label>
                <select
                  id="zip-member"
                  value={member}
                  disabled={!!busy}
                  onChange={(e) => {
                    setMember(e.target.value);
                    setSheet("");
                  }}
                >
                  {analysis.members.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              </div>
            ) : null}
            {analysis?.sheets?.length ? (
              <div className="form-field">
                <label htmlFor="sheet">시트</label>
                <select
                  id="sheet"
                  value={sheet}
                  disabled={!!busy}
                  onChange={(e) => setSheet(e.target.value)}
                >
                  {analysis.sheets.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </div>
            ) : null}
            <div className="form-field header-row-field">
              <label htmlFor="header-row">헤더 행 번호</label>
              <input
                id="header-row"
                type="number"
                min="1"
                max="1000"
                value={headerRow}
                disabled={!!busy}
                onChange={(e) =>
                  setHeaderRow(Math.max(1, Number(e.target.value)))
                }
              />
            </div>
            <button
              className="button dark"
              disabled={!!busy}
              onClick={() => void analyze(upload.id)}
            >
              다시 분석
            </button>
          </div>
          {analysis ? (
            <div className="analysis-summary">
              <span>
                형식 <b>{analysis.format.toUpperCase()}</b>
              </span>
              <span>
                인코딩 <b>{analysis.encoding || "해당 없음"}</b>
              </span>
              <span>
                컬럼 <b>{analysis.columns.length}개</b>
              </span>
              <span>
                분석 샘플 <b>{analysis.sample_size}행</b>
              </span>
              <span>
                공간정보 <b>{analysis.has_geometry ? "포함" : "없음"}</b>
              </span>
            </div>
          ) : null}
          <ErrorNotice message={analysis?.analysis_error} />
          {stale ? (
            <div className="notice warning">
              분석 설정이 변경되었습니다. ‘다시 분석’을 실행해주세요.
            </div>
          ) : null}
          {analysis?.warnings?.map((warning, i) => (
            <div className="notice warning" key={i}>
              {warning}
            </div>
          ))}
        </Panel>
      ) : null}
      {analysis && analysis.columns.length > 0 ? (
        <>
          <Panel
            title="원천데이터 미리보기"
            description="샘플을 기준으로 추론한 결과입니다. 보고서형 Excel은 실제 컬럼명이 있는 행을 헤더로 지정해주세요."
          >
            <RecordTable
              rows={analysis.preview}
              columns={analysis.columns.map((c) => c.name)}
            />
          </Panel>
            <form onSubmit={createDataset}>
              <fieldset disabled={!!busy || stale} className="plain-fieldset">
                <Panel title="데이터셋 정보">
                  <div className="form-grid">
                    <div className="form-field">
                      <label htmlFor="dataset-name">
                        데이터셋명 <span className="required">*</span>
                      </label>
                      <input
                        id="dataset-name"
                        required
                        maxLength={200}
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                        placeholder="데이터셋명을 입력해주세요"
                      />
                    </div>
                    <div className="form-field">
                      <label htmlFor="category">데이터 분류</label>
                      <select
                        id="category"
                        value={category}
                        onChange={(e) => setCategory(e.target.value)}
                      >
                        <option>공공데이터</option>
                        <option>내부데이터</option>
                        <option>민간데이터</option>
                        <option>KOSIS</option>
                        <option>기타</option>
                      </select>
                    </div>
                    <div className="form-field">
                      <label htmlFor="entity-type">
                        NGSI-LD 엔터티 유형 <span className="required">*</span>
                      </label>
                      <input
                        id="entity-type"
                        required
                        pattern="[A-Za-z][A-Za-z0-9_]*"
                        title="영문으로 시작하는 영문, 숫자, 밑줄을 입력해주세요."
                        value={entityType}
                        onChange={(e) => setEntityType(e.target.value)}
                        placeholder="예: School, Population"
                      />
                      <small className="field-help">
                        영문으로 시작하는 영문·숫자·밑줄을 사용합니다.
                      </small>
                    </div>
                    <div className="form-field">
                      <label htmlFor="description">설명</label>
                      <input
                        id="description"
                        value={description}
                        onChange={(e) => setDescription(e.target.value)}
                        placeholder="데이터의 내용과 출처를 입력해주세요"
                      />
                    </div>
                  </div>
                </Panel>
                <Panel
                  title="컬럼 매핑 및 표준화"
                  description="표준 속성명과 타입을 수정할 수 있습니다. 행정구역 코드 등 앞자리 0이 중요한 값은 문자열로 지정하세요."
                  actions={
                    <span className="result-count">
                      선택 <b>{mapping.length - excluded.length}</b> /{" "}
                      {mapping.length}
                    </span>
                  }
                >
                  <div className="table-scroll">
                    <table className="data-table mapping-table">
                      <thead>
                        <tr>
                          <th scope="col">포함</th>
                          <th scope="col">원천 컬럼</th>
                          <th scope="col">표준 속성명</th>
                          <th scope="col">데이터 타입</th>
                          <th scope="col">샘플 값</th>
                        </tr>
                      </thead>
                      <tbody>
                        {mapping.map((m, i) => (
                          <tr
                            key={m.source}
                            className={
                              excluded.includes(m.source) ? "excluded" : ""
                            }
                          >
                            <td>
                              <input
                                type="checkbox"
                                aria-label={`${m.source} 컬럼 포함`}
                                checked={!excluded.includes(m.source)}
                                onChange={(e) =>
                                  setExcluded((previous) =>
                                    e.target.checked
                                      ? previous.filter((x) => x !== m.source)
                                      : [...previous, m.source],
                                  )
                                }
                              />
                            </td>
                            <td>{m.source}</td>
                            <td>
                              <input
                                aria-label={`${m.source} 표준 속성명`}
                                required={!excluded.includes(m.source)}
                                disabled={excluded.includes(m.source)}
                                value={m.target}
                                onChange={(e) =>
                                  changeMapping(i, "target", e.target.value)
                                }
                              />
                            </td>
                            <td>
                              <select
                                aria-label={`${m.source} 데이터 타입`}
                                disabled={excluded.includes(m.source)}
                                value={m.data_type}
                                onChange={(e) =>
                                  changeMapping(i, "data_type", e.target.value)
                                }
                              >
                                {dataTypes.map((t) => (
                                  <option value={t.value} key={t.value}>
                                    {t.label}
                                  </option>
                                ))}
                              </select>
                            </td>
                            <td className="sample-value">
                              {analysis.columns[i]?.sample
                                ?.slice(0, 3)
                                .map(cellText)
                                .join(" / ") || "—"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Panel>
                <Panel
                  title="공간정보 설정"
                  description={
                    analysis.has_geometry
                      ? "파일의 공간정보를 EPSG:4326으로 변환하여 저장합니다."
                      : "좌표 컬럼이 있는 데이터는 Point 공간정보를 생성할 수 있습니다. 선택하지 않아도 일반 데이터로 적재됩니다."
                  }
                >
                  <div className="form-grid three-columns">
                    <div className="form-field">
                      <label htmlFor="longitude">경도 / X 좌표 컬럼</label>
                      <select
                        id="longitude"
                        value={longitude}
                        onChange={(e) => setLongitude(e.target.value)}
                      >
                        <option value="">선택하지 않음</option>
                        {analysis.columns.map((c) => (
                          <option key={c.name}>{c.name}</option>
                        ))}
                      </select>
                    </div>
                    <div className="form-field">
                      <label htmlFor="latitude">위도 / Y 좌표 컬럼</label>
                      <select
                        id="latitude"
                        value={latitude}
                        onChange={(e) => setLatitude(e.target.value)}
                      >
                        <option value="">선택하지 않음</option>
                        {analysis.columns.map((c) => (
                          <option key={c.name}>{c.name}</option>
                        ))}
                      </select>
                    </div>
                    <div className="form-field">
                      <label htmlFor="source-crs">원천 좌표계</label>
                      <input
                        id="source-crs"
                        value={crs}
                        onChange={(e) => setCrs(e.target.value)}
                        placeholder="예: EPSG:4326, EPSG:5179"
                      />
                      <small className="field-help">
                        PRJ가 있으면 자동 탐지됩니다. 실제 좌표계를
                        확인해주세요.
                      </small>
                    </div>
                  </div>
                </Panel>
                <div className="submit-bar">
                  <div>
                    <strong>표준화 설정을 확인하셨나요?</strong>
                    <p>
                      적재 완료 후 데이터 관리와 NGSI-LD API에서 조회할 수
                      있습니다.
                    </p>
                  </div>
                  <button className="button primary large" type="submit">
                    표준화 및 DB 적재 →
                  </button>
                </div>
              </fieldset>
            </form>
        </>
      ) : null}
    </>
  );
}
