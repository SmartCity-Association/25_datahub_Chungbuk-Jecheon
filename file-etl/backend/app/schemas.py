import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

RESERVED = {"id", "type", "location", "@context", "createdAt", "modifiedAt", "observedAt", "datasetId", "sourceDataset"}


class LoginRequest(BaseModel):
    username: str = Field(max_length=100)
    password: str = Field(max_length=1000)


class AnalyzeRequest(BaseModel):
    sheet: str | None = None
    member: str | None = None
    header_row: int = Field(default=1, ge=1, le=10000)


class Mapping(BaseModel):
    source: str = Field(min_length=1, max_length=500)
    target: str = Field(min_length=1, max_length=120)
    data_type: Literal["string", "integer", "number", "boolean", "date", "datetime"] = "string"

    @field_validator("target")
    @classmethod
    def valid_target(cls, value):
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value) or value in RESERVED or value.startswith("__"):
            raise ValueError("표준 컬럼명은 영문/숫자/밑줄을 사용하고 예약어(id, type, location 등)는 피하세요.")
        return value


class DatasetRequest(AnalyzeRequest):
    upload_id: str
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    category: str = Field(default="기타", max_length=100)
    entity_type: str = Field(default="DataRecord", min_length=1, max_length=120, pattern=r"^[A-Za-z][A-Za-z0-9_]*$")
    mapping: list[Mapping] = Field(min_length=1, max_length=1000)
    latitude_column: str | None = None
    longitude_column: str | None = None
    source_crs: str | None = Field(default=None, max_length=16384)

    @model_validator(mode="after")
    def unique_columns(self):
        names = [m.target for m in self.mapping]
        if len(set(names)) != len(names):
            raise ValueError("표준 컬럼명은 중복될 수 없습니다.")
        sources = [m.source for m in self.mapping]
        if len(set(sources)) != len(sources):
            raise ValueError("원천 컬럼은 한 번만 매핑할 수 있습니다.")
        if bool(self.latitude_column) != bool(self.longitude_column):
            raise ValueError("위도와 경도 컬럼을 함께 선택하세요.")
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("데이터셋 이름을 입력하세요.")
        return self
