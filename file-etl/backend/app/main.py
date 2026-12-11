import logging
import hashlib
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pyproj import CRS
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from . import auth
from .config import COOKIE_NAME, COOKIE_PATH, COOKIE_SECURE, MAX_UPLOAD_BYTES, PUBLIC_BASE_URL, ROOT_PATH, TOKEN_MAX_AGE, UPLOAD_DIR
from .db import ApiKey, Dataset, Job, Record, Upload, engine, get_db, init_db, now
from .etl import Worker
from .crawl import CrawlWorker, router as crawl_router
from .ngsi import CONTEXT, router as ngsi_router
from .parsers import analyze_file
from .schemas import AnalyzeRequest, DatasetRequest, LoginRequest
from .urls import route_path

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)
worker = Worker()
crawl_worker = CrawlWorker()


@asynccontextmanager
async def lifespan(app):
    init_db()
    if os.getenv("ETL_DISABLE_WORKER") != "1":
        worker.start()
        crawl_worker.start()
    yield
    worker.stop()
    crawl_worker.stop()


app = FastAPI(title="충청북도 데이터 ETL API", version="1.0.0", description="파일 분석·표준화·PostGIS 저장 및 NGSI-LD 읽기 API. 전체 NGSI-LD 브로커가 아닌 조회 기능의 부분 구현입니다.", lifespan=lifespan, root_path=ROOT_PATH, root_path_in_servers=False, servers=[{"url": PUBLIC_BASE_URL or ROOT_PATH}] if PUBLIC_BASE_URL or ROOT_PATH else [])
app.include_router(ngsi_router)
app.include_router(crawl_router)


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    if route_path(request).startswith("/ngsi-ld/"):
        kind = {400: "BadRequestData", 401: "Unauthorized", 404: "ResourceNotFound", 406: "NotAcceptable"}.get(exc.status_code, "InternalError")
        return JSONResponse({"type": f"https://uri.etsi.org/ngsi-ld/errors/{kind}", "title": kind, "detail": str(exc.detail)}, status_code=exc.status_code, headers=exc.headers, media_type="application/problem+json")
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    detail = "; ".join(f'{".".join(str(p) for p in error["loc"] if p != "body")}: {error["msg"]}' for error in exc.errors())
    return await http_error(request, HTTPException(400 if route_path(request).startswith("/ngsi-ld/") else 422, detail))


@app.middleware("http")
async def basic_headers(request, call_next):
    path = route_path(request)
    if path == "/api/uploads" and request.method == "POST":
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > MAX_UPLOAD_BYTES + 1024 * 1024:
                    return JSONResponse({"detail": "업로드 크기 제한을 초과했습니다."}, status_code=413)
            except ValueError:
                return JSONResponse({"detail": "올바르지 않은 Content-Length입니다."}, status_code=400)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    if path.startswith(("/api", "/ngsi-ld")):
        response.headers["Cache-Control"] = "no-store"
    return response


def check_params(request, allowed):
    unknown = set(request.query_params) - set(allowed)
    if unknown:
        raise HTTPException(400, "지원하지 않는 파라미터: " + ", ".join(sorted(unknown)))


def upload_json(upload):
    return {key: getattr(upload, key) for key in ("id", "filename", "size", "status", "created_at", "analysis")}


def job_json(job, db):
    result = {key: getattr(job, key) for key in ("id", "dataset_id", "status", "total_rows", "processed_rows", "error_count", "error_message", "error_samples", "created_at", "completed_at")}
    dataset = db.get(Dataset, job.dataset_id)
    result["dataset_name"] = dataset.name if dataset else "삭제된 데이터셋"
    return result


def dataset_json(dataset, db):
    result = {key: getattr(dataset, key) for key in ("id", "upload_id", "name", "description", "category", "entity_type", "status", "mapping", "record_count", "error_count", "error_message", "created_at", "updated_at")}
    upload = db.get(Upload, dataset.upload_id)
    result["filename"] = upload.filename if upload else None
    result["job_id"] = db.scalar(select(Job.id).where(Job.dataset_id == dataset.id).order_by(Job.created_at.desc()).limit(1))
    result["options"] = dataset.options
    return result


def found(db, model, identifier):
    value = db.get(model, identifier)
    if not value:
        raise HTTPException(404, "대상을 찾을 수 없습니다.")
    return value


@app.get("/health", include_in_schema=False)
@app.get("/api/health", tags=["상태"])
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "PostgreSQL + PostGIS"}


@app.post("/api/auth/login", tags=["인증"])
def login(body: LoginRequest, request: Request, response: Response):
    token = auth.login(body.username, body.password, request.client.host if request.client else "unknown")
    response.set_cookie(COOKIE_NAME, token, max_age=TOKEN_MAX_AGE, httponly=True, secure=COOKIE_SECURE, samesite="strict", path=COOKIE_PATH)
    return {"access_token": token, "token_type": "bearer", "username": body.username}


@app.get("/api/auth/me", tags=["인증"])
def me(user=Depends(auth.require_auth)):
    return {"username": user["username"]}


@app.post("/api/auth/logout", tags=["인증"])
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path=COOKIE_PATH, httponly=True, secure=COOKIE_SECURE, samesite="strict")
    return {"message": "로그아웃했습니다."}


@app.get("/api/dashboard", dependencies=[Depends(auth.require_auth)], tags=["관리"])
def dashboard(db: Session = Depends(get_db)):
    jobs = db.scalars(select(Job).order_by(Job.created_at.desc()).limit(5)).all()
    return {"dataset_count": db.scalar(select(func.count()).select_from(Dataset)), "record_count": db.scalar(select(func.coalesce(func.sum(Dataset.record_count), 0)).where(Dataset.status == "ready")), "upload_count": db.scalar(select(func.count()).select_from(Upload)), "failed_job_count": db.scalar(select(func.count()).select_from(Job).where(Job.status == "failed")), "recent_jobs": [job_json(job, db) for job in jobs], "database": "PostgreSQL + PostGIS"}


@app.post("/api/uploads", dependencies=[Depends(auth.require_auth)], tags=["파일"])
async def upload(file: UploadFile = File(...), db: Session = Depends(get_db)):
    filename = (file.filename or "file").replace("\\", "/").split("/")[-1]
    extension = Path(filename).suffix.lower()
    if extension not in {".csv", ".tsv", ".txt", ".xlsx", ".xls", ".json", ".geojson", ".zip"}:
        raise HTTPException(400, "지원 형식: CSV, TSV, TXT, XLSX, XLS, JSON, GeoJSON, ZIP. SHP는 동반파일과 함께 ZIP으로 업로드하세요.")
    identifier = str(uuid4())
    destination = UPLOAD_DIR / f"{identifier}{extension}"
    size = 0
    try:
        with destination.open("wb") as output:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(413, "업로드 크기 제한을 초과했습니다.")
                output.write(chunk)
        if not size:
            raise HTTPException(400, "빈 파일은 업로드할 수 없습니다.")
        try:
            analysis = await run_in_threadpool(analyze_file, destination, filename)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        item = Upload(id=identifier, filename=filename, path=str(destination), size=size, status="analyzed", analysis=analysis)
        db.add(item)
        db.commit()
        db.refresh(item)
        return upload_json(item)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    finally:
        await file.close()


@app.get("/api/uploads/{upload_id}", dependencies=[Depends(auth.require_auth)], tags=["파일"])
def get_upload(upload_id: str, db: Session = Depends(get_db)):
    return upload_json(found(db, Upload, upload_id))


@app.post("/api/uploads/{upload_id}/analyze", dependencies=[Depends(auth.require_auth)], tags=["파일"])
def analyze(upload_id: str, body: AnalyzeRequest, db: Session = Depends(get_db)):
    item = found(db, Upload, upload_id)
    try:
        item.analysis = analyze_file(Path(item.path), item.filename, **body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    item.status = "analyzed"
    db.commit()
    return item.analysis


@app.post("/api/datasets", status_code=201, dependencies=[Depends(auth.require_auth)], tags=["데이터셋"])
def create_dataset(body: DatasetRequest, db: Session = Depends(get_db)):
    item = found(db, Upload, body.upload_id)
    try:
        analysis = analyze_file(Path(item.path), item.filename, sheet=body.sheet, member=body.member, header_row=body.header_row)
        columns = {column["name"] for column in analysis["columns"]}
        if not columns:
            raise ValueError("분석 가능한 컬럼이 없습니다. 시트와 헤더 행을 다시 선택하세요.")
        if any(column.source not in columns for column in body.mapping):
            raise ValueError("선택한 시트/헤더에 존재하지 않는 원천 컬럼입니다. 다시 분석하세요.")
        if body.longitude_column and (body.longitude_column not in columns or body.latitude_column not in columns):
            raise ValueError("위도/경도 컬럼은 원천 컬럼에서 선택하세요.")
        if body.source_crs:
            CRS.from_user_input(body.source_crs)
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc
    options = body.model_dump(include={"sheet", "member", "header_row", "latitude_column", "longitude_column", "source_crs"})
    if not options.get("source_crs") and analysis.get("source_crs"):
        options["source_crs"] = analysis["source_crs"]
    dataset = Dataset(upload_id=body.upload_id, name=body.name, description=body.description, category=body.category, entity_type=body.entity_type, mapping=[column.model_dump() for column in body.mapping], options=options)
    db.add(dataset)
    db.flush()
    db.add(Job(dataset_id=dataset.id))
    db.commit()
    return dataset_json(dataset, db)


@app.get("/api/datasets", tags=["데이터셋"])
def datasets(request: Request, search: str = "", status: str = "", page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100), db: Session = Depends(get_db), user=Depends(auth.optional_auth)):
    check_params(request, {"search", "status", "page", "page_size"})
    statement = select(Dataset)
    if user is None:
        statement = statement.where(Dataset.status == "ready")
    if search:
        statement = statement.where(Dataset.name.ilike(f"%{search}%"))
    if status:
        if status not in {"queued", "processing", "ready", "failed"}:
            raise HTTPException(400, "올바르지 않은 상태입니다.")
        statement = statement.where(Dataset.status == status)
    total = db.scalar(select(func.count()).select_from(statement.subquery()))
    items = db.scalars(statement.order_by(Dataset.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [dataset_json(item, db) for item in items], "total": total, "page": page, "page_size": page_size}


@app.get("/api/datasets/{dataset_id}", tags=["데이터셋"])
def get_dataset(dataset_id: str, db: Session = Depends(get_db), user=Depends(auth.optional_auth)):
    dataset = found(db, Dataset, dataset_id)
    if user is None and dataset.status != "ready":
        raise HTTPException(404, "대상을 찾을 수 없습니다.")
    return dataset_json(dataset, db)


@app.get("/api/datasets/{dataset_id}/records", dependencies=[Depends(auth.require_api_key)], tags=["데이터셋"])
def records(dataset_id: str, request: Request, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=1000), db: Session = Depends(get_db)):
    check_params(request, {"offset", "limit", "secret_key"})
    dataset = found(db, Dataset, dataset_id)
    if dataset.status != "ready":
        return {"items": [], "total": 0}
    items = db.scalars(select(Record).where(Record.dataset_id == dataset_id).order_by(Record.id).offset(offset).limit(limit)).all()
    return {"items": [{"id": item.id, "entity_id": item.entity_id, "properties": item.properties, "geometry": item.geometry_json} for item in items], "total": dataset.record_count}


@app.delete("/api/datasets/{dataset_id}", dependencies=[Depends(auth.require_auth)], tags=["데이터셋"])
def delete_dataset(dataset_id: str, db: Session = Depends(get_db)):
    dataset = found(db, Dataset, dataset_id)
    if dataset.status in {"queued", "processing"}:
        raise HTTPException(409, "작업 중인 데이터셋은 완료 후 삭제할 수 있습니다.")
    db.delete(dataset)
    db.commit()
    return {"message": "데이터셋과 표준 레코드를 삭제했습니다. 원천 업로드 파일은 보존됩니다."}


@app.get("/api/jobs", dependencies=[Depends(auth.require_auth)], tags=["작업"])
def jobs(request: Request, limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    check_params(request, {"limit"})
    items = db.scalars(select(Job).order_by(Job.created_at.desc()).limit(limit)).all()
    return {"items": [job_json(item, db) for item in items], "total": db.scalar(select(func.count()).select_from(Job))}


@app.get("/contexts/chungbuk.jsonld", tags=["NGSI-LD 조회"])
def jsonld_context():
    return JSONResponse(CONTEXT, media_type="application/ld+json", headers={"Cache-Control": "public, max-age=3600"})


def api_key_metadata(key):
    return {"configured": key is not None, "prefix": key.prefix if key else None, "created_at": key.created_at if key else None, "updated_at": key.updated_at if key else None}


@app.get("/api/api-key", dependencies=[Depends(auth.require_auth)], tags=["API 키"])
def get_api_key(db: Session = Depends(get_db)):
    return api_key_metadata(db.get(ApiKey, 1))


@app.post("/api/api-key/rotate", dependencies=[Depends(auth.require_auth)], tags=["API 키"])
def rotate_api_key(db: Session = Depends(get_db)):
    db.execute(text("SELECT pg_advisory_xact_lock(784273)"))
    raw_key = "cb_" + secrets.token_urlsafe(32)
    key = db.get(ApiKey, 1)
    if key is None:
        key = ApiKey(id=1)
        db.add(key)
    key.key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
    key.prefix = raw_key[:10]
    key.updated_at = now()
    db.commit()
    return {**api_key_metadata(key), "secret_key": raw_key}
