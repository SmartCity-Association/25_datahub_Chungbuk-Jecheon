import json
import logging
import math
import re
import threading
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path

from geoalchemy2.shape import from_shape
from pyproj import CRS, Transformer
from shapely.geometry import Point, mapping as geo_mapping, shape
from sqlalchemy import delete, insert, select, text, update

from .config import BATCH_SIZE
from .db import Dataset, Job, Record, SessionLocal, Upload, engine, now
from .parsers import iter_records

log = logging.getLogger(__name__)


@lru_cache(maxsize=32)
def coordinate_transformer(source_crs):
    crs = CRS.from_user_input(source_crs)
    return None if crs == CRS.from_epsg(4326) else Transformer.from_crs(crs, 4326, always_xy=True)


def convert_value(value, data_type):
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if data_type == "string":
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        return str(value).strip()
    raw = str(value).strip()
    if raw.lower() in {"null", "none", "nan", "n/a", "na", "-", "..", "..."}:
        return None
    if data_type in {"integer", "number"}:
        try:
            number = Decimal(raw.replace(",", ""))
        except InvalidOperation as exc:
            raise ValueError(f"숫자로 변환할 수 없습니다: {raw[:80]}") from exc
        if not number.is_finite():
            raise ValueError("무한대/NaN은 저장할 수 없습니다.")
        if data_type == "integer":
            if number != number.to_integral_value():
                raise ValueError(f"정수가 아닙니다: {raw[:80]}")
            return int(number)
        result = float(number)
        if not math.isfinite(result):
            raise ValueError("숫자가 허용 범위를 초과했습니다.")
        return result
    if data_type == "boolean":
        if raw.lower() in {"true", "1", "yes", "y", "예", "참"}:
            return True
        if raw.lower() in {"false", "0", "no", "n", "아니오", "거짓"}:
            return False
        raise ValueError(f"참/거짓으로 변환할 수 없습니다: {raw[:80]}")
    if data_type in {"date", "datetime"}:
        cleaned = raw.replace("년", "-").replace("월", "-").replace("일", "").replace("/", "-").strip()
        if re.fullmatch(r"\d{8}", cleaned):
            cleaned = f"{cleaned[:4]}-{cleaned[4:6]}-{cleaned[6:]}"
        if re.fullmatch(r"\d{4}\.\s*\d{1,2}\.\s*\d{1,2}\.?", cleaned):
            cleaned = cleaned.rstrip(".").replace(".", "-").replace(" ", "")
        try:
            parsed = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        except ValueError:
            try:
                parsed = datetime.strptime(cleaned, "%Y-%m-%d")
            except ValueError as exc:
                raise ValueError(f"날짜 형식이 올바르지 않습니다: {raw[:80]}") from exc
        if data_type == "date":
            return parsed.date().isoformat()
        # Source timestamps without a timezone are Korean local time.
        if parsed.tzinfo is None:
            from datetime import timedelta
            parsed = parsed.replace(tzinfo=timezone(timedelta(hours=9)))
        return parsed.isoformat()
    raise ValueError(f"지원하지 않는 타입: {data_type}")


def normalize_row(raw, mappings, options):
    properties = {}
    for column in mappings:
        try:
            value = convert_value(raw.get(column["source"]), column["data_type"])
        except ValueError as exc:
            raise ValueError(f'{column["source"]}: {exc}') from exc
        if value is not None:
            properties[column["target"]] = value
    geometry_json = raw.get("__geometry__")
    longitude = options.get("longitude_column")
    latitude = options.get("latitude_column")
    if longitude and latitude:
        x = convert_value(raw.get(longitude), "number")
        y = convert_value(raw.get(latitude), "number")
        if (x is None) != (y is None):
            raise ValueError("위도/경도 중 하나가 누락되었습니다.")
        if x is not None:
            source_crs = options.get("source_crs") or "EPSG:4326"
            transformer = coordinate_transformer(source_crs)
            if transformer:
                x, y = transformer.transform(x, y)
            geometry_json = {"type": "Point", "coordinates": [x, y]}
    geometry = None
    if geometry_json:
        geom = shape(geometry_json)
        if geom.has_z:
            raise ValueError("3차원 좌표는 지원하지 않습니다. 2차원 경위도로 변환하세요.")
        if geom.is_empty or not geom.is_valid:
            raise ValueError("유효하지 않은 공간 도형입니다.")
        min_x, min_y, max_x, max_y = geom.bounds
        if not all(math.isfinite(v) for v in geom.bounds) or min_x < -180 or max_x > 180 or min_y < -90 or max_y > 90:
            raise ValueError("좌표가 EPSG:4326 경위도 범위를 벗어났습니다. 원본 좌표계를 확인하세요.")
        geometry_json = geo_mapping(geom)
        geometry = from_shape(geom, srid=4326)
    json.dumps(properties, ensure_ascii=False, allow_nan=False)
    if not properties and geometry is None:
        raise ValueError("표준화 결과에 값이 없습니다.")
    return properties, geometry_json, geometry


def run_job(job_id, stop_event=None):
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        if not job or job.status != "queued":
            return
        dataset = db.get(Dataset, job.dataset_id)
        upload = db.get(Upload, dataset.upload_id)
        job.status = dataset.status = "processing"
        db.commit()
        options = dataset.options
        batch, seen, accepted, errors, samples = [], 0, 0, 0, []

        def flush():
            if batch:
                db.execute(insert(Record), batch)
                batch.clear()
            job.processed_rows = seen
            job.total_rows = seen
            job.error_count = errors
            job.error_samples = list(samples)
            dataset.record_count = accepted
            dataset.error_count = errors
            db.commit()

        try:
            records = iter_records(Path(upload.path), upload.filename, sheet=options.get("sheet"), member=options.get("member"), header_row=options.get("header_row", 1), source_crs=options.get("source_crs"))
            for raw in records:
                if stop_event and stop_event.is_set():
                    raise RuntimeError("서버 종료로 작업이 중단되었습니다. 같은 원천파일을 다시 등록하세요.")
                seen += 1
                try:
                    properties, geometry_json, geometry = normalize_row(raw, dataset.mapping, options)
                    batch.append({"dataset_id": dataset.id, "entity_id": f"urn:ngsi-ld:{dataset.entity_type}:{dataset.id}:{seen}", "properties": properties, "geometry_json": geometry_json, "geometry": geometry})
                    accepted += 1
                except (ValueError, TypeError, OverflowError) as exc:
                    errors += 1
                    if len(samples) < 20:
                        samples.append({"row": seen, "message": str(exc)[:500]})
                if seen % BATCH_SIZE == 0:
                    flush()
            flush()
            if not accepted:
                raise ValueError("적재 가능한 행이 없습니다. 헤더와 컬럼 타입을 확인하세요.")
            job.status = dataset.status = "ready"
            job.completed_at = now()
            job.error_message = f"{errors:,}개 행을 제외했습니다. 오류 샘플을 확인하세요." if errors else None
            dataset.error_message = job.error_message
            db.commit()
        except Exception as exc:
            log.exception("ETL job failed: %s", job_id)
            db.rollback()
            # A failed dataset never exposes partially committed batches.
            db.execute(delete(Record).where(Record.dataset_id == dataset.id))
            job.status = dataset.status = "failed"
            job.error_count = dataset.error_count = errors
            job.processed_rows = seen
            job.total_rows = seen
            job.error_samples = list(samples)
            job.error_message = dataset.error_message = str(exc)[:2000]
            job.completed_at = now()
            dataset.record_count = 0
            db.commit()


class Worker:
    """A single persistent DB queue worker, protected by a PostgreSQL advisory lock."""

    def __init__(self):
        self.stop_event = threading.Event()
        self.thread = None

    def start(self):
        self.thread = threading.Thread(target=self.loop, name="etl-worker", daemon=True)
        self.thread.start()

    def loop(self):
        # Session-scoped advisory lock also prevents accidental duplicate workers.
        with engine.connect() as lock_connection:
            if not lock_connection.execute(text("SELECT pg_try_advisory_lock(784271)")).scalar():
                log.info("Another process owns the ETL worker lock.")
                return
            try:
                with SessionLocal() as db:
                    interrupted = db.scalars(select(Job).where(Job.status == "processing")).all()
                    for job in interrupted:
                        dataset = db.get(Dataset, job.dataset_id)
                        db.execute(delete(Record).where(Record.dataset_id == dataset.id))
                        job.status = dataset.status = "failed"
                        job.error_message = dataset.error_message = "이전 서버 실행이 중단되었습니다. 원천파일을 다시 등록하세요."
                        job.completed_at = now()
                        dataset.record_count = 0
                    db.commit()
                while not self.stop_event.is_set():
                    with SessionLocal() as db:
                        job_id = db.scalar(select(Job.id).where(Job.status == "queued").order_by(Job.created_at).limit(1))
                    if job_id:
                        run_job(job_id, self.stop_event)
                    else:
                        self.stop_event.wait(1)
            finally:
                lock_connection.execute(text("SELECT pg_advisory_unlock(784271)"))

    def stop(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=10)
