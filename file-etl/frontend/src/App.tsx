import { useEffect, useState, type FormEvent } from "react";
import { api } from "./api";
import { ErrorNotice, Loading } from "./components";
import { Dashboard, Jobs } from "./Dashboard";
import { Datasets, DatasetDetail } from "./Datasets";
import { UploadPage } from "./Upload";
import { ApiDocs } from "./ApiDocs";
import { Crawlers } from "./Crawlers";
import { ApiKeyPage } from "./ApiKeyPage";
import { ApiAccessContext, AuthContext, loginHref } from "./auth";
import { navigateTo, ROUTE_CHANGE_EVENT } from "./navigation";

const nav = [
  { path: "dashboard", text: "데이터 현황", icon: "stats" },
  { path: "datasets", text: "데이터 관리", icon: "list" },
  { path: "upload", text: "파일 업로드", icon: "upload" },
  { path: "crawlers", text: "파일 크롤링", icon: "pages" },
  { path: "jobs", text: "작업 이력", icon: "pages" },
  { path: "api-docs", text: "API 문서", icon: "code" },
  { path: "api-key", text: "API 키 관리", icon: "code" },
];
function NavIcon({ icon }: { icon: string }) {
  return (
    <span className="nav-icon" aria-hidden="true">
      {icon === "stats" || icon === "pages" ? (
        <span>{icon === "stats" ? "▥" : "▤"}</span>
      ) : icon === "list" ? (
        <span className="list-icon">
          <i />
          <i />
          <i />
        </span>
      ) : icon === "upload" ? (
        <span className="upload-icon">↑</span>
      ) : (
        <span className="code-icon">&lt;/&gt;</span>
      )}
    </span>
  );
}
function Login({
  onLogin,
  expired,
}: {
  onLogin: (name: string) => void;
  expired: boolean;
}) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await api<{ username: string }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      onLogin(result.username);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="login-page">
      <header className="login-header">
        <strong>FILE ETL</strong>
      </header>
      <main className="login-main">
        <div className="login-intro">
          <h1>파일 데이터 관리</h1>
          <p>파일 수집, 데이터 적재, NGSI-LD 조회 키를 관리합니다.</p>
        </div>
        <section className="login-card">
          <span className="eyebrow">ADMINISTRATOR</span>
          <h2>관리자 로그인</h2>
          <p>데이터 관리 서비스를 이용하려면 로그인하세요.</p>
          {expired ? (
            <div className="notice">
              로그인 세션이 만료되었습니다. 다시 로그인해주세요.
            </div>
          ) : null}
          <ErrorNotice message={error} />
          <form onSubmit={submit}>
            <label htmlFor="username">아이디</label>
            <input
              id="username"
              autoComplete="username"
              placeholder="아이디를 입력해주세요"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
            <label htmlFor="password">비밀번호</label>
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              placeholder="비밀번호를 입력해주세요"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            <button className="button primary login-button" disabled={busy}>
              {busy ? "로그인 중…" : "로그인"}
            </button>
          </form>
          <p className="login-footer">충청북도 스마트시티 데이터포털 · ETL</p>
          <a className="login-catalog-link" href="#/datasets">
            공개 데이터 목록으로 돌아가기 →
          </a>
        </section>
      </main>
      <footer className="copyright">
        © CHUNGCHEONGBUK-DO. All rights reserved.
      </footer>
    </div>
  );
}
export default function App() {
  const [username, setUsername] = useState<string | null>(null);
  const [checking, setChecking] = useState(true);
  const [expired, setExpired] = useState(false);
  const [route, setRoute] = useState(
    () => window.location.hash.slice(2) || "datasets",
  );
  const [mobileMenu, setMobileMenu] = useState(false);
  const [logoutError, setLogoutError] = useState("");
  const [apiSecret, setApiSecret] = useState("");
  useEffect(() => {
    let active = true;
    api<{ username: string }>("/auth/me")
      .then((r) => {
        if (active) setUsername(r.username);
      })
      .catch(() => {})
      .finally(() => {
        if (active) setChecking(false);
      });
    const change = () => {
      setRoute(window.location.hash.slice(2) || "datasets");
      setMobileMenu(false);
      window.scrollTo(0, 0);
    };
    const expire = () => {
      setUsername(null);
      setExpired(true);
    };
    const navigateLink = (event: MouseEvent) => {
      if (
        event.defaultPrevented ||
        event.button !== 0 ||
        event.metaKey ||
        event.ctrlKey ||
        event.shiftKey ||
        event.altKey
      )
        return;
      const anchor =
        event.target instanceof Element
          ? event.target.closest<HTMLAnchorElement>('a[href^="#/"]')
          : null;
      if (
        !anchor ||
        anchor.hasAttribute("download") ||
        (anchor.target && anchor.target !== "_self")
      )
        return;
      const hash = anchor.getAttribute("href");
      if (!hash) return;
      event.preventDefault();
      navigateTo(hash);
    };
    document.addEventListener("click", navigateLink, true);
    window.addEventListener("hashchange", change);
    window.addEventListener("popstate", change);
    window.addEventListener(ROUTE_CHANGE_EVENT, change);
    window.addEventListener("session-expired", expire);
    return () => {
      active = false;
      document.removeEventListener("click", navigateLink, true);
      window.removeEventListener("hashchange", change);
      window.removeEventListener("popstate", change);
      window.removeEventListener(ROUTE_CHANGE_EVENT, change);
      window.removeEventListener("session-expired", expire);
    };
  }, []);
  async function logout() {
    try {
      await api("/auth/logout", { method: "POST" });
      setUsername(null);
      setExpired(false);
      setLogoutError("");
      setApiSecret("");
      navigateTo("datasets");
    } catch (e) {
      setLogoutError((e as Error).message);
    }
  }
  if (checking)
    return (
      <div className="initial-loading">
        <Loading />
      </div>
    );
  const current = route.split("?")[0].split("/")[0];
  const protectedRoute = [
    "dashboard",
    "upload",
    "jobs",
    "crawlers",
    "api-key",
  ].includes(current);
  if (current === "login" || (!username && protectedRoute))
    return (
      <Login
        expired={expired}
        onLogin={(name) => {
          setUsername(name);
          setExpired(false);
          if (current === "login") {
            const next =
              new URLSearchParams(route.split("?")[1] || "").get("next") ||
              "dashboard";
            navigateTo(
              /^(dashboard|datasets|upload|jobs|crawlers|api-docs|api-key)(\/|\?|$)/.test(
                next,
              )
                ? next
                : "dashboard",
            );
          }
        }}
      />
    );
  return (
    <AuthContext.Provider value={username}>
      <ApiAccessContext.Provider
        value={{ secret: apiSecret, setSecret: setApiSecret }}
      >
        <div className="app-shell">
          <a
            className="skip-link"
            href="#main-content"
            onClick={(e) => {
              e.preventDefault();
              document.getElementById("main-content")?.focus();
            }}
          >
            본문으로 이동
          </a>
          <header className="topbar">
            <a className="brand" href={username ? "#/dashboard" : "#/datasets"}>
              <strong>FILE ETL</strong>
            </a>
            <div className="header-title">
              {username ? "데이터 ETL 관리 시스템" : "충청북도 데이터 서비스"}{" "}
              <span>{username ? "ADMIN" : "OPEN DATA"}</span>
            </div>
            <div className="account">
              {username ? (
                <>
                  <span className="avatar" aria-hidden="true">
                    A
                  </span>
                  <span>
                    <strong>{username}</strong>{" "}
                    <span className="muted">관리자</span>
                  </span>
                  <button className="text-button" onClick={() => void logout()}>
                    로그아웃
                  </button>
                </>
              ) : (
                <a className="button secondary public-login" href={loginHref()}>
                  관리자 로그인
                </a>
              )}
            </div>
            <button
              className="menu-toggle"
              aria-label="메뉴 열기"
              aria-expanded={mobileMenu}
              onClick={() => setMobileMenu(!mobileMenu)}
            >
              ☰
            </button>
          </header>
          <aside className={`sidebar ${mobileMenu ? "open" : ""}`}>
            <div className="sidebar-label">
              {username ? "DATA MANAGEMENT" : "DATA CATALOG"}
            </div>
            <nav aria-label="주 메뉴">
              {nav
                .filter(
                  (item) =>
                    username || ["datasets", "api-docs"].includes(item.path),
                )
                .map((item) => (
                  <a
                    key={item.path}
                    href={`#/${item.path}`}
                    className={current === item.path ? "active" : ""}
                    aria-current={current === item.path ? "page" : undefined}
                  >
                    <NavIcon icon={item.icon} />
                    <span>
                      {!username && item.path === "datasets"
                        ? "데이터 목록"
                        : item.text}
                    </span>
                    {current === item.path ? (
                      <span className="nav-arrow">›</span>
                    ) : null}
                  </a>
                ))}
            </nav>
            <div className="sidebar-footer">
              <span className="sidebar-dot" />
              충청북도 데이터 플랫폼<small>Smart City · ETL Service</small>
            </div>
          </aside>
          {mobileMenu ? (
            <button
              className="menu-backdrop"
              aria-label="메뉴 닫기"
              onClick={() => setMobileMenu(false)}
            />
          ) : null}
          <main id="main-content" className="main-content" tabIndex={-1}>
            <ErrorNotice message={logoutError} />
            {current === "dashboard" ? (
              <Dashboard />
            ) : current === "datasets" ? (
              route.split("/")[1] ? (
                <DatasetDetail
                  key={`${route}:${username || "public"}`}
                  id={route.split("?")[0].split("/")[1]}
                />
              ) : (
                <Datasets key={username || "public"} />
              )
            ) : current === "upload" ? (
              <UploadPage key={route} />
            ) : current === "crawlers" ? (
              <Crawlers />
            ) : current === "jobs" ? (
              <Jobs />
            ) : current === "api-docs" ? (
              <ApiDocs key={`${route}:${username || "public"}`} />
            ) : current === "api-key" ? (
              <ApiKeyPage />
            ) : (
              <div className="panel">
                <h1>페이지를 찾을 수 없습니다.</h1>
                <a href="#/datasets">데이터 목록으로 이동</a>
              </div>
            )}
            <footer className="content-footer">
              충청북도 스마트시티 데이터포털 <span>데이터 ETL 관리 시스템</span>
            </footer>
          </main>
        </div>
      </ApiAccessContext.Provider>
    </AuthContext.Provider>
  );
}
