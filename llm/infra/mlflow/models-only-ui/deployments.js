/* Explicit deployment requests use existing Registry permissions and APIs. */
(() => {
  "use strict";
  const requestPrefix = "smartcity.deploy.request.";
  const statusTag = "smartcity.deploy.status";
  const agentTag = "smartcity.deploy.agent";
  let context = null;
  let panel = null;
  let dialog = null;
  let state = {};
  let loading = false;

  function route() {
    const match = window.location.hash.match(/^#\/models\/([^/]+)\/versions\/([1-9][0-9]*)(?:\?|$)/);
    if (!match) return null;
    try {
      return { name: decodeURIComponent(match[1]), version: match[2], key: `${match[1]}/${match[2]}` };
    } catch { return null; }
  }

  function tags(items) {
    if (!Array.isArray(items)) return items || {};
    return Object.fromEntries(items.map(({ key, value }) => [key, value]));
  }

  function parse(value) {
    try { return JSON.parse(value || "null") || {}; } catch { return {}; }
  }

  // GPU 서버가 여러 대이면 에이전트가 서버별 태그("<base>.<서버 ID>")를 쓴다. 서버 1대는 "<base>" 하나.
  // 서버별 태그가 하나라도 있으면 예전 단일 태그(오래된 값)는 무시한다.
  function hostEntries(all, base) {
    const entries = Object.keys(all)
      .filter(key => key === base || key.startsWith(`${base}.`))
      .map(key => [key === base ? "" : key.slice(base.length + 1), parse(all[key])]);
    return entries.some(([host]) => host) ? entries.filter(([host]) => host) : entries;
  }

  function aggregateServing(beats) {
    const statuses = beats.map(([, beat]) => beat.serving_status);
    return ["ready", "deploying"].find(status => statuses.includes(status)) || statuses[0];
  }

  // 모든 서버가 끝나야 끝난 것으로 본다. 일부만 끝났으면 아직 전환 중이고,
  // 실패한 서버를 복구하거나 성공했던 서버를 되돌리는 중이면 "롤백 중"이다.
  const doneStates = ["succeeded", "failed", "rolled_back"];
  function aggregateResult(entries, hosts) {
    const latest = entries.map(([, result]) => result).sort((a, b) => Date.parse(b.requested_at || 0) - Date.parse(a.requested_at || 0))[0];
    if (!latest) return {};
    const current = entries.filter(([, result]) => result.request_id === latest.request_id);
    const done = hosts.every(host => current.some(([name, result]) => name === host && doneStates.includes(result.status)));
    const rollingBack = current.some(([, result]) => result.status === "rolling_back");
    const problems = current.filter(([, result]) => ["failed", "rolled_back"].includes(result.status));
    return {
      request_id: latest.request_id,
      status: done ? (problems.length ? "failed" : "succeeded") : (rollingBack ? "rolling_back" : "deploying"),
      error: problems.map(([host, result]) => `${host}: ${result.error || ""}`).join("\n"),
    };
  }

  async function api(endpoint, data, method = "GET") {
    const url = new URL(`ajax-api/2.0/mlflow/${endpoint}`, document.baseURI);
    const options = { method, credentials: "same-origin", cache: "no-store" };
    if (method === "GET") url.search = new URLSearchParams(data).toString();
    else {
      options.headers = { "Content-Type": "application/json" };
      options.body = JSON.stringify(data);
    }
    const response = await fetch(url, options);
    const body = await response.text();
    if (!response.ok) throw new Error(parse(body).message || body || `HTTP ${response.status}`);
    return parse(body);
  }

  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  }

  function text(node, value) {
    if (node.textContent !== value) node.textContent = value;
  }

  function render() {
    if (!panel || !context) return;
    const status = state.pending ? (["deploying", "rolling_back"].includes(state.result?.status) ? state.result.status : "queued") : state.result?.status;
    const labels = { queued: "요청 대기", deploying: "모델 전환 중", rolling_back: "이전 버전으로 롤백 중", succeeded: "배포 완료", failed: "배포 실패" };
    text(panel.querySelector(".modelops-title"), `버전 ${context.version} 배포`);
    text(panel.querySelector(".modelops-summary"), `현재 운영: ${state.production ? `v${state.production}` : "확인되지 않음"} · 배포 서비스: ${state.online ? "연결됨" : "연결되지 않음"}`);
    text(panel.querySelector(".modelops-status"), state.requestError ? "배포 요청을 보내지 못했습니다" : state.error ? "배포 정보를 불러오지 못했습니다" : (labels[status] || "배포할 버전을 확인한 뒤 요청하세요."));
    panel.querySelector(".modelops-status").setAttribute("data-state", status || "idle");
    const button = panel.querySelector(".modelops-request");
    button.disabled = !state.online || !!state.pending || !!state.submitting || !!state.error;
    text(button, state.submitting ? "요청 중…" : "이 버전 배포");
    const error = state.requestError || state.error || (!state.pending && state.result?.status === "failed" ? state.result.error : "");
    panel.querySelector(".modelops-error").hidden = !error;
    text(panel.querySelector(".modelops-error pre"), String(error || ""));
    const waiting = !state.online && !state.error;
    panel.querySelector(".modelops-offline").hidden = !waiting;
    const availability = panel.querySelector(".modelops-availability");
    availability.hidden = !["unavailable", "deploying"].includes(state.servingStatus);
    text(availability, state.servingStatus === "unavailable"
      ? "모델 서비스 복구가 필요합니다. 정상 버전을 선택해 다시 배포하세요."
      : "모델을 다시 불러오는 중입니다. 완료될 때까지 서비스가 일시 중단됩니다.");
  }

  async function refresh() {
    if (!context || loading) return;
    const target = context;
    loading = true;
    try {
      const [registered, version] = await Promise.all([
        api("registered-models/get", { name: target.name }),
        api("model-versions/get", { name: target.name, version: target.version }),
      ]);
      if (context?.key !== target.key) return;
      const model = registered.registered_model;
      const metadata = tags(version.model_version.tags);
      const beats = hostEntries(tags(model.tags), agentTag);
      const multiHost = beats.some(([host]) => host);
      const alive = beat => {
        const age = Date.now() - Date.parse(beat.seen_at);
        return beat.accepting === true && age >= -60000 && age < 60000;
      };
      const results = hostEntries(metadata, statusTag);
      const result = multiHost
        ? aggregateResult(results, beats.map(([host]) => host))
        : parse(metadata[statusTag]);
      const terminal = ["succeeded", "failed"].includes(result.status);
      const pending = Object.keys(metadata).some(key => key.startsWith(requestPrefix) && !(terminal && key === requestPrefix + result.request_id));
      state = {
        ...state, error: "", result, pending,
        production: model.aliases?.find(item => item.alias === "production")?.version,
        // 서버가 여러 대이면 모든 서버의 에이전트가 연결되어야 순차 배포가 끝까지 진행된다.
        online: beats.length > 0 && beats.every(([, beat]) => alive(beat)),
        servingStatus: multiHost ? aggregateServing(beats) : beats[0]?.[1].serving_status,
      };
    } catch (error) {
      if (context?.key === target.key) state.error = String(error.message || error);
    } finally {
      loading = false;
      render();
      // A hash change may have occurred while the previous version was loading.
      if (context && context.key !== target.key) refresh();
    }
  }

  function requestId() {
    // crypto.randomUUID is unavailable on a plain HTTP origin.
    const bytes = new Uint8Array(16);
    crypto.getRandomValues(bytes);
    bytes[6] = (bytes[6] & 15) | 64;
    bytes[8] = (bytes[8] & 63) | 128;
    const hex = Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
  }

  function closeDialog() {
    if (dialog) { dialog.close(); dialog.remove(); dialog = null; }
  }

  function confirmDeployment() {
    if (!context || !state.online || state.pending || state.submitting || dialog) return;
    const target = context;
    dialog = element("dialog", "modelops-dialog");
    dialog.setAttribute("aria-labelledby", "modelops-confirm-title");
    const title = element("h2", "", "모델 배포 요청");
    title.id = "modelops-confirm-title";
    dialog.append(title, element("p", "", `배포 대상: ${target.name} · 버전 ${target.version}`));
    dialog.append(element("p", "", "모델을 다시 불러오는 동안 서비스가 일시 중단됩니다. 기동 확인에 성공하면 운영 버전이 변경됩니다."));
    const actions = element("div", "modelops-actions");
    const cancel = element("button", "modelops-cancel", "취소");
    cancel.type = "button";
    cancel.addEventListener("click", closeDialog);
    const confirm = element("button", "modelops-confirm", "배포 요청");
    confirm.type = "button";
    confirm.addEventListener("click", async () => {
      if (context?.key !== target.key || !state.online || state.pending || state.submitting) { closeDialog(); return; }
      state.submitting = true;
      state.requestError = "";
      confirm.disabled = true;
      closeDialog();
      render();
      try {
        const id = requestId();
        await api("model-versions/set-tag", {
          name: target.name, version: target.version, key: requestPrefix + id,
          value: JSON.stringify({ id, requested_at: new Date().toISOString() }),
        }, "POST");
        if (context?.key === target.key) state.pending = true;
      } catch (error) {
        if (context?.key === target.key) state.requestError = String(error.message || error);
      } finally {
        if (context?.key === target.key) state.submitting = false;
        render();
        refresh();
      }
    });
    actions.append(cancel, confirm);
    dialog.append(actions);
    dialog.addEventListener("cancel", event => { event.preventDefault(); closeDialog(); });
    document.body.append(dialog);
    dialog.showModal();
    cancel.focus();
  }

  function mount() {
    const target = route();
    const main = document.querySelector("#root main");
    if (!target || !main) {
      if (panel) panel.remove();
      panel = null;
      context = null;
      closeDialog();
      return;
    }
    if (context?.key !== target.key) {
      closeDialog();
      if (panel) panel.remove();
      panel = null;
      context = target;
      state = {};
    }
    if (!panel || !panel.isConnected) {
      panel = element("section", "modelops-panel");
      panel.setAttribute("data-modelops-panel", "");
      panel.setAttribute("aria-label", "모델 배포");
      const body = element("div", "modelops-body");
      body.append(element("h3", "modelops-title"), element("p", "modelops-summary"));
      const status = element("p", "modelops-status");
      status.setAttribute("role", "status");
      body.append(status, element("p", "modelops-offline", "GPU 서버에서 배포 서비스를 시작하면 웹 배포를 사용할 수 있습니다."), element("p", "modelops-availability"));
      const error = element("details", "modelops-error");
      error.hidden = true;
      error.append(element("summary", "", "실패 원인"), element("pre"));
      body.append(error);
      const request = element("button", "modelops-request", "이 버전 배포");
      request.type = "button";
      request.addEventListener("click", confirmDeployment);
      panel.append(body, request);
      main.prepend(panel);
      render();
      refresh();
    }
    // Transport metadata is managed by the agent and presented in this panel.
    for (const row of main.querySelectorAll("table tr")) {
      if (row.cells?.[0]?.textContent.trim().startsWith("smartcity.deploy.")) {
        row.setAttribute("data-modelops-internal-tag", "");
      }
    }
  }

  new MutationObserver(mount).observe(document.documentElement, { childList: true, subtree: true });
  window.addEventListener("hashchange", mount);
  window.addEventListener("popstate", mount);
  document.addEventListener("DOMContentLoaded", mount, { once: true });
  setInterval(refresh, 3000);
})();
