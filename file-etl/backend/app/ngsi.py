import json
import math
import re
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from geoalchemy2 import Geography
from shapely.geometry import shape
from sqlalchemy import Numeric, String, case, cast, func, select
from sqlalchemy.orm import Session

from .auth import require_api_key
from .db import Dataset, Record, get_db
from .urls import public_url

router = APIRouter(prefix="/ngsi-ld/v1", dependencies=[Depends(require_api_key)], tags=["NGSI-LD 조회"])
CORE_CONTEXT = "https://uri.etsi.org/ngsi-ld/v1/ngsi-ld-core-context.jsonld"
VOCAB = "https://data.chungbuk.go.kr/ontology/"
CONTEXT = {"@context": [CORE_CONTEXT, {"@vocab": VOCAB, "sourceDataset": VOCAB + "sourceDataset"}]}


def context_url(request):
    return public_url(request, "/contexts/chungbuk.jsonld")


def bad(message, code=400):
    raise HTTPException(code, message)


def parameters(request, allowed):
    allowed = set(allowed) | {"secret_key"}
    unknown = set(request.query_params) - allowed
    if unknown:
        bad("지원하지 않는 조회 파라미터: " + ", ".join(sorted(unknown)))
    for key in allowed:
        if len(request.query_params.getlist(key)) > 1:
            bad(f"파라미터는 한 번만 지정하세요: {key}")
    link = request.headers.get("link")
    if link:
        urls = re.findall(r"<([^>]+)>", link)
        if not urls or any(url not in {context_url(request), CORE_CONTEXT} for url in urls):
            bad("이 서비스에서 제공하는 JSON-LD 컨텍스트만 사용할 수 있습니다.")


def response_mode(request):
    accept = request.headers.get("accept", "application/json")
    ranges = []
    for position, part in enumerate(accept.split(",")):
        segments = [segment.strip() for segment in part.split(";")]
        media, quality = segments[0], 1.0
        try:
            for segment in segments[1:]:
                if segment.startswith("q="):
                    quality = float(segment[2:])
        except ValueError:
            bad("Accept 헤더의 q 값이 올바르지 않습니다.")
        if not 0 <= quality <= 1:
            bad("Accept 헤더의 q 값은 0~1이어야 합니다.")
        ranges.append((media, quality, position))
    candidates = []
    for offered in ("application/json", "application/ld+json"):
        matches = [(2 if media == offered else 1 if media == "application/*" else 0, -position, quality) for media, quality, position in ranges if media in {offered, "application/*", "*/*"}]
        if matches:
            specificity, order, quality = max(matches)
            if quality > 0:
                candidates.append((quality, specificity, order, offered == "application/json", offered))
    if candidates:
        return max(candidates)[-1]
    bad("application/json 또는 application/ld+json 응답만 지원합니다.", 406)


def integer_param(params, name, default, minimum, maximum):
    try:
        value = int(params.get(name, default))
        if value < minimum or value > maximum:
            raise ValueError()
        return value
    except (TypeError, ValueError):
        bad(f"{name}은 {minimum}~{maximum} 범위의 정수여야 합니다.")


def requested_attrs(params):
    attrs = [a.strip() for a in params.get("attrs", "").split(",") if a.strip()]
    if any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", a) for a in attrs):
        bad("attrs는 쉼표로 구분한 표준 컬럼명이어야 합니다.")
    return set(attrs) if attrs else None


def options(params):
    option = params.get("options", "")
    if option not in {"", "keyValues", "normalized"}:
        bad("options는 keyValues 또는 normalized만 지원합니다.")
    return option == "keyValues"


def entity(record, dataset, attrs, key_values, mode, request):
    result = {"id": record.entity_id, "type": dataset.entity_type}
    for key, value in record.properties.items():
        if attrs is None or key in attrs:
            result[key] = value if key_values else {"type": "Property", "value": value}
    if record.geometry_json and (attrs is None or "location" in attrs):
        result["location"] = record.geometry_json if key_values else {"type": "GeoProperty", "value": record.geometry_json}
    if attrs is None or "sourceDataset" in attrs:
        dataset_urn = f"urn:ngsi-ld:Dataset:{dataset.id}"
        result["sourceDataset"] = dataset_urn if key_values else {"type": "Relationship", "object": dataset_urn}
    if mode == "application/ld+json":
        result["@context"] = context_url(request)
    return result


def build_q(statement, q):
    if len(q) > 4000:
        bad("q가 너무 깁니다.")
    for term in q.split(";"):
        match = re.fullmatch(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*(==|!=|>=|<=|>|<)\s*(.+?)\s*", term)
        if not match:
            bad("q는 컬럼==값 비교와 세미콜론(AND) 연결만 지원합니다.")
        attribute, operator, literal = match.groups()
        if len(literal) >= 2 and literal[0] == literal[-1] == "'":
            value = literal[1:-1]
        else:
            try:
                value = json.loads(literal)
            except json.JSONDecodeError:
                if re.fullmatch(r"[\w.\-가-힣]+", literal):
                    value = literal
                else:
                    bad("q 문자열은 큰따옴표로 감싸세요.")
        json_value = Record.properties[attribute]
        if isinstance(value, bool):
            if operator not in {"==", "!="}:
                bad("참/거짓 값은 ==, != 비교만 지원합니다.")
            expression = json_value.as_boolean()
            # CASE prevents an invalid cast when other datasets use the same name as a string.
            expression = case((func.jsonb_typeof(json_value) == "boolean", expression), else_=None)
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            if not math.isfinite(value):
                bad("q 숫자는 유한한 값이어야 합니다.")
            expression = case((func.jsonb_typeof(json_value) == "number", cast(json_value.as_string(), Numeric)), else_=None)
        elif isinstance(value, str):
            expression = json_value.as_string()
        else:
            bad("q는 문자열/숫자/참거짓 리터럴만 지원합니다.")
        comparisons = {"==": lambda: expression == value, "!=": lambda: expression != value, ">": lambda: expression > value, "<": lambda: expression < value, ">=": lambda: expression >= value, "<=": lambda: expression <= value}
        statement = statement.where(comparisons[operator]())
    return statement


def build_geo(statement, params):
    keys = {"georel", "geometry", "coordinates"}
    present = keys & set(params)
    if not present:
        if "geoproperty" in params:
            bad("geoproperty에는 공간 조회 조건이 필요합니다.")
        return statement
    if present != keys:
        bad("georel, geometry, coordinates를 함께 지정하세요.")
    if params.get("geoproperty", "location") != "location":
        bad("공간 조회 속성은 location만 지원합니다.")
    geometry_type = params["geometry"]
    try:
        geometry = {"type": geometry_type, "coordinates": json.loads(params["coordinates"])}
        geom = shape(geometry)
        if geom.is_empty or not geom.is_valid or not all(math.isfinite(v) for v in geom.bounds):
            raise ValueError()
        min_x, min_y, max_x, max_y = geom.bounds
        if min_x < -180 or max_x > 180 or min_y < -90 or max_y > 90:
            raise ValueError()
    except Exception:
        bad("coordinates는 EPSG:4326의 유효한 GeoJSON 좌표 배열이어야 합니다.")
    query_geometry = func.ST_SetSRID(func.ST_GeomFromGeoJSON(json.dumps(geometry)), 4326)
    relation = params["georel"]
    if relation == "within" and geometry_type == "Polygon":
        return statement.where(func.ST_Within(Record.geometry, query_geometry))
    near = re.fullmatch(r"near;maxDistance==([0-9]+(?:\.[0-9]+)?)", relation)
    if near and geometry_type == "Point":
        distance = float(near.group(1))
        if distance > 20000000:
            bad("maxDistance는 20,000,000m 이하여야 합니다.")
        return statement.where(func.ST_DWithin(cast(Record.geometry, Geography(srid=4326)), cast(query_geometry, Geography(srid=4326)), distance))
    bad("공간 조회는 Point + near;maxDistance==미터 또는 Polygon + within을 지원합니다.")


def response(payload, request, mode, total=None, links=None):
    headers = {}
    link_values = list(links or [])
    if mode == "application/json":
        link_values.insert(0, f'<{context_url(request)}>; rel="http://www.w3.org/ns/json-ld#context"; type="application/ld+json"')
    if link_values:
        headers["Link"] = ", ".join(link_values)
    if total is not None:
        headers["NGSILD-Results-Count"] = str(total)
    return JSONResponse(payload, media_type=mode, headers=headers)


@router.get("/entities")
def list_entities(request: Request, db: Session = Depends(get_db)):
    params = request.query_params
    parameters(request, {"type", "id", "attrs", "q", "limit", "offset", "options", "count", "dataset", "georel", "geometry", "coordinates", "geoproperty", "local"})
    mode = response_mode(request)
    limit = integer_param(params, "limit", 20, 0, 1000)
    offset = integer_param(params, "offset", 0, 0, 2147483647)
    if params.get("count", "false") not in {"true", "false"}:
        bad("count는 true 또는 false여야 합니다.")
    wants_count = params.get("count") == "true"
    if not limit and not wants_count:
        bad("limit=0에는 count=true가 필요합니다.")
    if params.get("local", "true") != "true":
        bad("이 서비스는 local=true만 지원합니다.")
    attrs, key_values = requested_attrs(params), options(params)
    statement = select(Record, Dataset).join(Dataset, Dataset.id == Record.dataset_id).where(Dataset.status == "ready")
    if params.get("type"):
        statement = statement.where(Dataset.entity_type.in_([t.strip().removeprefix(VOCAB) for t in params["type"].split(",")]))
    if params.get("id"):
        statement = statement.where(Record.entity_id.in_([i.strip() for i in params["id"].split(",")]))
    if params.get("dataset"):
        statement = statement.where(Dataset.id == params["dataset"])
    if params.get("q"):
        statement = build_q(statement, params["q"])
    statement = build_geo(statement, params)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) if wants_count else None
    rows = db.execute(statement.order_by(Record.id).offset(offset).limit(limit + 1 if limit else 0)).all()
    has_more = len(rows) > limit
    payload = [entity(record, dataset, attrs, key_values, mode, request) for record, dataset in rows[:limit]]
    links = []
    for relation, target_offset, include in [("next", offset + limit, has_more), ("prev", max(0, offset - limit), offset > 0 and limit > 0)]:
        if include:
            query = dict(params)
            query.pop("secret_key", None)
            query.update({"offset": target_offset, "limit": limit})
            links.append(f'<{public_url(request, "/ngsi-ld/v1/entities")}?{urlencode(query)}>; rel="{relation}"')
    return response(payload, request, mode, total, links)


@router.get("/entities/{entity_id:path}")
def get_entity(entity_id: str, request: Request, db: Session = Depends(get_db)):
    parameters(request, {"attrs", "options"})
    mode = response_mode(request)
    attrs, key_values = requested_attrs(request.query_params), options(request.query_params)
    row = db.execute(select(Record, Dataset).join(Dataset, Dataset.id == Record.dataset_id).where(Record.entity_id == entity_id, Dataset.status == "ready")).first()
    if not row:
        bad("엔터티를 찾을 수 없습니다.", 404)
    return response(entity(row[0], row[1], attrs, key_values, mode, request), request, mode)
