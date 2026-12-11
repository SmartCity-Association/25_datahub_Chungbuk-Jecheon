import { useEffect, useRef, useState } from "react";
import { api, dateText, withBase } from "./api";
import { useApiAccess } from "./auth";
import { navigateTo } from "./navigation";
import {
  ErrorNotice,
  Loading,
  PageTitle,
  Panel,
  useResource,
} from "./components";

type KeyMetadata = {
  configured: boolean;
  prefix?: string;
  created_at?: string;
  updated_at?: string;
};
type GeneratedKey = {
  secret_key: string;
  prefix: string;
  created_at: string;
  updated_at: string;
};

export function ApiKeyPage() {
  const { data, error, loading, reload } = useResource<KeyMetadata>("/api-key");
  const { setSecret } = useApiAccess();
  const [generated, setGenerated] = useState<GeneratedKey>();
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");
  const [copyMessage, setCopyMessage] = useState("");
  const [confirmOpen, setConfirmOpen] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (confirmOpen) dialog.current?.showModal();
    else dialog.current?.close();
  }, [confirmOpen]);
  async function generate() {
    setBusy(true);
    setActionError("");
    setCopyMessage("");
    try {
      const result = await api<GeneratedKey>("/api-key/rotate", {
        method: "POST",
      });
      setGenerated(result);
      setSecret("");
      setConfirmOpen(false);
      reload();
    } catch (error) {
      setActionError((error as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function copy() {
    if (!generated) return;
    try {
      await navigator.clipboard.writeText(generated.secret_key);
      setCopyMessage("API 키를 복사했습니다.");
    } catch {
      setCopyMessage(
        "클립보드에 접근할 수 없습니다. 아래 키를 직접 선택하여 복사해주세요.",
      );
    }
  }
  return (
    <>
      <PageTitle
        title="API 키 관리"
        description="실제 데이터 조회에 사용할 서비스 API 키 한 개를 관리합니다."
      >
        <a className="button secondary" href="#/api-docs">
          API 문서 보기
        </a>
      </PageTitle>
      <ErrorNotice message={error || actionError} />
      <Panel
        title="데이터 조회용 secret_key"
        description="공개 데이터 목록과 메타데이터는 키 없이 볼 수 있습니다. 레코드와 NGSI-LD API 조회에는 키가 필요합니다."
      >
        {loading && !data ? (
          <Loading />
        ) : data ? (
          <>
            <div className="key-metadata">
              <div>
                <span>발급 상태</span>
                <strong>
                  {data.configured
                    ? "발급됨 · 활성 키 1개"
                    : "아직 발급되지 않음"}
                </strong>
              </div>
              <div>
                <span>키 식별 정보</span>
                <strong>
                  <code>
                    {data.configured ? `${data.prefix || ""}••••••••••••` : "—"}
                  </code>
                </strong>
              </div>
              <div>
                <span>최초 생성일</span>
                <strong>{dateText(data.created_at)}</strong>
              </div>
              <div>
                <span>최근 발급일</span>
                <strong>{dateText(data.updated_at)}</strong>
              </div>
            </div>
            <div className="notice">
              키 원문은 생성·재발급 직후에만 표시됩니다. 새로고침하거나 이
              화면을 나가기 전에 복사해 보관해주세요. 다시 발급하면 기존 키는
              즉시 사용할 수 없게 됩니다.
            </div>
            <button
              className="button primary"
              disabled={busy}
              onClick={() =>
                data.configured ? setConfirmOpen(true) : void generate()
              }
            >
              {busy
                ? "발급 중…"
                : data.configured
                  ? "API 키 재발급"
                  : "API 키 생성"}
            </button>
          </>
        ) : null}
        {generated ? (
          <section className="new-secret" aria-live="polite">
            <strong>새 API 키가 발급되었습니다.</strong>
            <code>{generated.secret_key}</code>
            <p>
              이 키로 조회하는 모든 클라이언트에 동일한 키를 설정해주세요. 키를
              소스 코드나 공개 저장소에 포함하지 마세요.
            </p>
            <div className="button-row">
              <button className="button secondary" onClick={() => void copy()}>
                API 키 복사
              </button>
              <button
                className="button primary"
                onClick={() => {
                  setSecret(generated.secret_key);
                  navigateTo("api-docs");
                }}
              >
                이 키로 API 실행 →
              </button>
            </div>
            {copyMessage ? (
              <p role="status" className="api-key-note">
                {copyMessage}
              </p>
            ) : null}
          </section>
        ) : null}
      </Panel>
      <Panel title="키 사용 방법">
        <p className="body-text">
          요청 헤더 <code>X-API-Key: &lt;secret_key&gt;</code>를 권장합니다.
          헤더를 설정할 수 없는 경우에는{" "}
          <code>?secret_key=&lt;secret_key&gt;</code> 쿼리 파라미터를 사용할 수
          있습니다. 로그인 세션만으로는 실제 데이터가 조회되지 않습니다.
        </p>
        <div className="endpoint-line">
          <span className="method">GET</span>
          <code>{withBase("/ngsi-ld/v1/entities?type=School&limit=20")}</code>
        </div>
        <div className="code-block">
          <pre>{"X-API-Key: <secret_key>\nAccept: application/ld+json"}</pre>
        </div>
      </Panel>
      <dialog
        ref={dialog}
        className="confirm-dialog"
        onCancel={(event) => {
          if (busy) event.preventDefault();
          else setConfirmOpen(false);
        }}
        onClose={() => setConfirmOpen(false)}
      >
        <h2>API 키를 재발급하시겠습니까?</h2>
        <p>
          기존 키는 즉시 무효화됩니다. 연결된 모든 클라이언트의 키를 새 값으로
          교체해야 합니다.
        </p>
        <ErrorNotice message={actionError} />
        <div className="button-row">
          <button
            className="button secondary"
            disabled={busy}
            onClick={() => setConfirmOpen(false)}
          >
            취소
          </button>
          <button
            className="button danger"
            disabled={busy}
            onClick={() => void generate()}
          >
            {busy ? "재발급 중…" : "새 키로 재발급"}
          </button>
        </div>
      </dialog>
    </>
  );
}
