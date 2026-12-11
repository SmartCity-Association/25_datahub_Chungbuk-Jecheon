import hashlib
import json
import logging
import threading
import time
from datetime import timedelta
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit, urlunsplit
from uuid import uuid4

import soupsieve
from bs4 import BeautifulSoup
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth import require_auth
from .config import UPLOAD_DIR
from .crawl_http import HTML_LIMIT, FetchError, SafeFetcher, download_filename, filename_matches, read_bounded, stream_download, validate_public_url
from .db import CrawlFile, CrawlResource, CrawlRun, CrawlSource, SessionLocal, Upload, engine, get_db, now
from .parsers import analyze_file

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api", dependencies=[Depends(require_auth)], tags=["파일 수집"])
SOURCE_FIELDS = ("id", "name", "description", "catalog_id", "url", "mode", "link_selector", "detail_link_selector", "max_pages", "filename_pattern", "category", "interval_minutes", "enabled", "max_files", "created_at", "updated_at", "last_run_at", "next_run_at", "last_status", "last_error")
RUN_FIELDS = ("id", "source_id", "source_name", "status", "trigger", "discovered_count", "downloaded_count", "skipped_count", "error_count", "error_message", "created_at", "started_at", "completed_at")
FILE_FIELDS = ("id", "source_id", "source_name", "run_id", "upload_id", "filename", "size", "sha256", "download_url", "created_at", "analysis_status")


def serialize(value, fields):
    return {field: getattr(value, field) for field in fields}


def catalog():
    return json.loads(Path(__file__).with_name("source_catalog.json").read_text(encoding="utf-8"))


class SourceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    catalog_id: int | None = None
    url: str = Field(min_length=8, max_length=8000)
    mode: str = Field(default="direct", pattern="^(direct|page)$")
    link_selector: str = Field(default="a[href]", min_length=1, max_length=500)
    detail_link_selector: str = Field(default="", max_length=500)
    max_pages: int = Field(default=3, ge=1, le=10)
    filename_pattern: str = Field(default="*", min_length=1, max_length=300)
    category: str = Field(default="기타", max_length=100)
    interval_minutes: int = Field(default=1440, ge=15, le=43200)
    enabled: bool = False
    max_files: int = Field(default=10, ge=1, le=50)

    @model_validator(mode="after")
    def normalize(self):
        self.name, self.url = self.name.strip(), self.url.strip()
        if not self.name:
            raise ValueError("수집원 이름을 입력하세요.")
        try:
            soupsieve.compile(self.link_selector)
            self.detail_link_selector = self.detail_link_selector.strip()
            if self.detail_link_selector:
                soupsieve.compile(self.detail_link_selector)
        except Exception as exc:
            raise ValueError("올바르지 않은 CSS 링크 선택자입니다.") from exc
        if any(ord(char) < 32 for char in self.filename_pattern):
            raise ValueError("파일명 패턴에 제어문자를 사용할 수 없습니다.")
        return self


def validate_source(body):
    data = catalog()
    if body.catalog_id is not None and body.catalog_id not in {entry["id"] for entry in data["items"]}:
        raise HTTPException(400, "이 카탈로그 항목은 파일 수집 대상이 아닙니다.")
    try:
        return validate_public_url(body.url).url
    except FetchError as exc:
        raise HTTPException(400, str(exc)) from exc


def source_or_404(db, source_id, lock=False):
    statement = select(CrawlSource).where(CrawlSource.id == source_id)
    if lock:
        statement = statement.with_for_update()
    item = db.scalar(statement)
    if not item:
        raise HTTPException(404, "수집원을 찾을 수 없습니다.")
    return item


def active_run(db, source_id):
    return db.scalar(select(CrawlRun.id).where(CrawlRun.source_id == source_id, CrawlRun.status.in_(["queued", "running"])).limit(1))


def enqueue(db, source, trigger):
    if active_run(db, source.id):
        raise HTTPException(409, "이 수집원의 작업이 이미 대기 또는 실행 중입니다.")
    run = CrawlRun(source_id=source.id, source_name=source.name, trigger=trigger)
    db.add(run)
    source.last_status = "queued"
    source.last_error = None
    if source.enabled:
        source.next_run_at = now() + timedelta(minutes=source.interval_minutes)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "이 수집원의 작업이 이미 대기 또는 실행 중입니다.") from exc
    return run


@router.get("/source-catalog")
def source_catalog():
    return catalog()


@router.get("/crawl-sources")
def list_sources(db: Session = Depends(get_db)):
    items = db.scalars(select(CrawlSource).order_by(CrawlSource.created_at.desc())).all()
    return {"items": [serialize(item, SOURCE_FIELDS) for item in items], "total": len(items)}


@router.post("/crawl-sources", status_code=201)
def create_source(body: SourceInput, db: Session = Depends(get_db)):
    values = body.model_dump()
    values["url"] = validate_source(body)
    source = CrawlSource(**values)
    source.next_run_at = now() + timedelta(minutes=body.interval_minutes) if body.enabled else None
    db.add(source)
    db.commit()
    return serialize(source, SOURCE_FIELDS)


@router.put("/crawl-sources/{source_id}")
def update_source(source_id: str, body: SourceInput, db: Session = Depends(get_db)):
    url = validate_source(body)
    source = source_or_404(db, source_id, lock=True)
    if active_run(db, source_id):
        raise HTTPException(409, "수집 작업이 완료된 후 설정을 변경하세요.")
    for key, value in body.model_dump().items():
        setattr(source, key, url if key == "url" else value)
    source.next_run_at = now() + timedelta(minutes=body.interval_minutes) if body.enabled else None
    db.commit()
    return serialize(source, SOURCE_FIELDS)


@router.delete("/crawl-sources/{source_id}")
def delete_source(source_id: str, db: Session = Depends(get_db)):
    source = source_or_404(db, source_id, lock=True)
    if active_run(db, source_id):
        raise HTTPException(409, "수집 작업이 완료된 후 수집원을 삭제하세요.")
    db.delete(source)
    db.commit()
    return {"message": "수집원과 스케줄을 삭제했습니다. 수집 파일, 실행 이력 및 적재 데이터는 보존됩니다."}


@router.post("/crawl-sources/{source_id}/run", status_code=202)
def run_source(source_id: str, db: Session = Depends(get_db)):
    source = source_or_404(db, source_id, lock=True)
    run = enqueue(db, source, "manual")
    db.commit()
    return serialize(run, RUN_FIELDS)


def validate_list_params(request):
    unknown = set(request.query_params) - {"source_id", "limit"}
    if unknown:
        raise HTTPException(400, "지원하지 않는 파라미터: " + ", ".join(sorted(unknown)))


@router.get("/crawl-runs")
def list_runs(request: Request, source_id: str | None = None, limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    validate_list_params(request)
    statement = select(CrawlRun)
    if source_id:
        statement = statement.where(CrawlRun.source_id == source_id)
    total = db.scalar(select(func.count()).select_from(statement.subquery()))
    items = db.scalars(statement.order_by(CrawlRun.created_at.desc()).limit(limit)).all()
    return {"items": [serialize(item, RUN_FIELDS) for item in items], "total": total}


@router.get("/crawl-files")
def list_files(request: Request, source_id: str | None = None, limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    validate_list_params(request)
    statement = select(CrawlFile)
    if source_id:
        statement = statement.where(CrawlFile.source_id == source_id)
    total = db.scalar(select(func.count()).select_from(statement.subquery()))
    items = db.scalars(statement.order_by(CrawlFile.created_at.desc()).limit(limit)).all()
    return {"items": [serialize(item, FILE_FIELDS) for item in items], "total": total}


def fetch_html(fetcher, url, allowed_origin=None):
    with fetcher.open(url, body_timeout=60, allowed_origin=allowed_origin) as (response, final_url):
        if response.status != 200:
            raise FetchError(f"HTML 페이지 응답 오류(HTTP {response.status}).")
        content_type = (response.getheader("Content-Type") or "").lower()
        if "text/html" not in content_type and "application/xhtml+xml" not in content_type:
            raise FetchError("페이지 수집 모드는 HTML 목록 페이지를 대상으로 합니다.")
        document = read_bounded(response, HTML_LIMIT)
    return BeautifulSoup(document, "html.parser"), final_url


def link_url(base_url, href):
    if not isinstance(href, str) or not href.strip() or href.strip().startswith("#"):
        return None
    try:
        absolute = urlsplit(urljoin(base_url, href.strip()))
    except ValueError:
        return None
    if absolute.scheme.lower() not in {"http", "https"}:
        return None
    return urlunsplit((absolute.scheme, absolute.netloc, absolute.path, absolute.query, ""))


def origin(url):
    parsed = urlsplit(url)
    return (parsed.scheme.lower(), (parsed.hostname or "").encode("idna").decode("ascii").lower().rstrip("."), parsed.port or (443 if parsed.scheme.lower() == "https" else 80))


def download_links(source, soup, final_url):
    candidates, seen = [], set()
    for node in soup.select(source.link_selector, limit=500):
        absolute = link_url(final_url, node.get("href"))
        if not absolute:
            continue
        # The real attachment name can be in Content-Disposition, so do not reject
        # extensionless /FileDown.do links based only on their URL.
        path_name = unquote(urlsplit(absolute).path.rsplit("/", 1)[-1])
        declared_name = node.get("download")
        if declared_name and not filename_matches(declared_name, source.filename_pattern):
            continue
        if Path(path_name).suffix.lower() in {".csv", ".tsv", ".txt", ".xls", ".xlsx", ".zip", ".json", ".geojson"} and not filename_matches(path_name, source.filename_pattern):
            continue
        if absolute not in seen:
            candidates.append(absolute)
            seen.add(absolute)
        if len(candidates) >= 250:
            break
    return candidates


def discover_links(source, fetcher, discovery_errors=None):
    if source.mode == "direct":
        return [source.url]
    discovery_errors = discovery_errors if discovery_errors is not None else []
    soup, final_url = fetch_html(fetcher, source.url)
    detail_selector = getattr(source, "detail_link_selector", "") or ""
    if not detail_selector:
        candidates = download_links(source, soup, final_url)
    else:
        listing_origin = origin(final_url)
        detail_urls, detail_seen = [], set()
        for node in soup.select(detail_selector, limit=500):
            try:
                detail_url = link_url(final_url, node.get("href"))
                if not detail_url or origin(detail_url) != listing_origin or detail_url in detail_seen:
                    continue
            except (ValueError, UnicodeError):
                continue
            detail_urls.append(detail_url)
            detail_seen.add(detail_url)
            if len(detail_urls) >= source.max_pages:
                break
        if not detail_urls:
            raise FetchError("상세 페이지 선택자에 맞는 동일 출처의 링크가 없습니다.")
        candidates, seen = [], set()
        for index, detail_url in enumerate(detail_urls, 1):
            fetcher.check_stop()
            try:
                detail_soup, detail_final_url = fetch_html(fetcher, detail_url, allowed_origin=listing_origin)
                links = download_links(source, detail_soup, detail_final_url)
                if not links:
                    raise FetchError("선택자와 파일명 패턴에 맞는 다운로드 링크가 없습니다.")
                for url in links:
                    if url not in seen:
                        candidates.append(url)
                        seen.add(url)
                    if len(candidates) >= 250:
                        break
            except Exception as exc:
                discovery_errors.append(f"상세 페이지 {index} 확인 실패: {str(exc)[:350]}")
            if len(candidates) >= 250:
                break
    if not candidates and not discovery_errors:
        raise FetchError("선택자와 파일명 패턴에 맞는 다운로드 링크가 없습니다.")
    return candidates


def safe_cleanup_run_files(db, run_id):
    # Only this run's generated files in the configured upload directory are eligible.
    for pattern in (f".crawl-{run_id}-*.part", f"crawl-{run_id}-*"):
        for candidate in UPLOAD_DIR.glob(pattern):
            if candidate.is_file() and candidate.resolve().parent == UPLOAD_DIR.resolve() and not db.scalar(select(Upload.id).where(Upload.path == str(candidate))):
                candidate.unlink(missing_ok=True)


def collect_one(db, source, run, url, fetcher):
    url_hash = hashlib.sha256(url.encode()).hexdigest()
    resource = db.scalar(select(CrawlResource).where(CrawlResource.source_id == source.id, CrawlResource.url_hash == url_hash))
    validators = {}
    if resource:
        validators = {"If-None-Match": resource.etag, "If-Modified-Since": resource.last_modified}
    temp = UPLOAD_DIR / f".crawl-{run.id}-{uuid4()}.part"
    final_path = None
    try:
        with fetcher.open(url, validators) as (response, final_url):
            if response.status == 304:
                if resource is None:
                    raise FetchError("이전에 수집한 파일 없이 HTTP304가 반환되었습니다.")
                resource.checked_at = now()
                db.commit()
                return "skipped", None
            if response.status != 200:
                raise FetchError(f"다운로드 응답 오류(HTTP {response.status}).")
            filename = download_filename(response, final_url)
            if not filename_matches(filename, source.filename_pattern):
                return "skipped", None
            size, digest = stream_download(fetcher, response, temp)
            etag, last_modified = response.getheader("ETag"), response.getheader("Last-Modified")
        duplicate = db.scalar(select(CrawlFile.id).where(CrawlFile.sha256 == digest).limit(1))
        if resource is None:
            resource = CrawlResource(source_id=source.id, url_hash=url_hash, url=url, sha256=digest)
            db.add(resource)
        resource.etag, resource.last_modified, resource.sha256, resource.checked_at = etag, last_modified, digest, now()
        if duplicate:
            db.commit()
            return "skipped", None
        analysis_error = None
        try:
            analysis = analyze_file(temp, filename)
            if analysis.get("analysis_error"):
                analysis_error = analysis["analysis_error"]
        except ValueError as exc:
            analysis_error = str(exc)
            analysis = {"format": Path(filename).suffix.lstrip("."), "encoding": None, "sheets": [], "members": [], "sheet": None, "member": None, "header_row": 1, "columns": [], "preview": [], "sample_size": 0, "warnings": [analysis_error], "source_crs": None, "has_geometry": False, "analysis_error": analysis_error}
        identifier = str(uuid4())
        final_path = UPLOAD_DIR / f"crawl-{run.id}-{identifier}{Path(filename).suffix.lower()}"
        temp.replace(final_path)
        status = "analysis_failed" if analysis_error else "analyzed"
        upload = Upload(id=identifier, filename=filename, path=str(final_path), size=size, status=status, analysis=analysis)
        db.add(upload)
        db.flush()
        db.add(CrawlFile(source_id=source.id, source_name=source.name, run_id=run.id, upload_id=upload.id, filename=filename, size=size, sha256=digest, download_url=final_url, analysis_status=status))
        db.commit()
        return "downloaded", analysis_error
    except Exception:
        db.rollback()
        if final_path and not db.scalar(select(Upload.id).where(Upload.path == str(final_path))):
            final_path.unlink(missing_ok=True)
        raise
    finally:
        temp.unlink(missing_ok=True)


def run_crawl(run_id, stop_event=None):
    with SessionLocal() as db:
        run = db.get(CrawlRun, run_id)
        if not run or run.status != "queued":
            return
        source = db.get(CrawlSource, run.source_id)
        if not source:
            run.status, run.error_message, run.error_count, run.completed_at = "failed", "수집원이 삭제되었습니다.", 1, now()
            db.commit()
            return
        run.status, run.started_at = "running", now()
        source.last_status, source.last_run_at, source.last_error = "running", run.started_at, None
        db.commit()
        errors = []
        try:
            fetcher = SafeFetcher(stop_event)
            discovery_errors = []
            try:
                urls = discover_links(source, fetcher, discovery_errors)
            finally:
                run.error_count += len(discovery_errors)
                errors.extend(discovery_errors[:5])
            run.discovered_count = len(urls)
            db.commit()
            deadline = time.monotonic() + 3600
            for url in urls:
                fetcher.check_stop()
                if run.downloaded_count >= source.max_files:
                    break
                if time.monotonic() > deadline:
                    raise FetchError("한 실행의 수집 제한 시간(1시간)을 초과했습니다.")
                try:
                    state, warning = collect_one(db, source, run, url, fetcher)
                    if state == "downloaded":
                        run.downloaded_count += 1
                    else:
                        run.skipped_count += 1
                    if warning:
                        run.error_count += 1
                        if len(errors) < 5:
                            errors.append("파일 분석 확인 필요: " + warning[:350])
                except Exception as exc:
                    db.rollback()
                    run.error_count += 1
                    if len(errors) < 5:
                        errors.append(str(exc)[:400])
                    log.warning("Crawl file failed in run %s: %s", run_id, str(exc)[:400])
                db.commit()
            run.status = "partial" if run.error_count and run.downloaded_count else "failed" if run.error_count else "completed"
        except Exception as exc:
            db.rollback()
            run.error_count += 1
            errors.append(str(exc)[:500])
            run.status = "partial" if run.downloaded_count else "failed"
        finally:
            run.downloaded_count = db.scalar(select(func.count()).select_from(CrawlFile).where(CrawlFile.run_id == run.id))
            run.completed_at = now()
            run.error_message = " / ".join(errors)[:2000] or None
            source.last_status, source.last_error = run.status, run.error_message
            db.commit()
            safe_cleanup_run_files(db, run.id)


def schedule_due(db):
    sources = db.scalars(select(CrawlSource).where(CrawlSource.enabled.is_(True), CrawlSource.next_run_at <= now()).with_for_update(skip_locked=True)).all()
    for source in sources:
        if not active_run(db, source.id):
            enqueue(db, source, "scheduled")
    db.commit()


def recover_interrupted(db):
    for run in db.scalars(select(CrawlRun).where(CrawlRun.status == "running")).all():
        run.downloaded_count = db.scalar(select(func.count()).select_from(CrawlFile).where(CrawlFile.run_id == run.id))
        run.status = "partial" if run.downloaded_count else "failed"
        run.error_count += 1
        run.error_message = "이전 서버 실행이 중단되었습니다. 수집원을 다시 실행하세요."
        run.completed_at = now()
        source = db.get(CrawlSource, run.source_id) if run.source_id else None
        if source:
            source.last_status, source.last_error = run.status, run.error_message
        safe_cleanup_run_files(db, run.id)
    db.commit()


class CrawlWorker:
    def __init__(self):
        self.stop_event = threading.Event()
        self.thread = None

    def start(self):
        self.stop_event.clear()
        self.thread = threading.Thread(target=self.loop, name="file-crawler", daemon=True)
        self.thread.start()

    def loop(self):
        with engine.connect() as connection:
            if not connection.execute(text("SELECT pg_try_advisory_lock(784272)")).scalar():
                return
            try:
                with SessionLocal() as db:
                    recover_interrupted(db)
                while not self.stop_event.is_set():
                    try:
                        with SessionLocal() as db:
                            schedule_due(db)
                            run_id = db.scalar(select(CrawlRun.id).where(CrawlRun.status == "queued").order_by(CrawlRun.created_at).limit(1))
                        if run_id:
                            run_crawl(run_id, self.stop_event)
                        else:
                            self.stop_event.wait(2)
                    except Exception:
                        log.exception("Crawler queue iteration failed")
                        self.stop_event.wait(5)
            finally:
                connection.execute(text("SELECT pg_advisory_unlock(784272)"))

    def stop(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=10)
