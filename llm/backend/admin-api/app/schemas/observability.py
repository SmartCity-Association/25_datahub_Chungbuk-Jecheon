from __future__ import annotations

from pydantic import BaseModel, Field


class ExternalLink(BaseModel):
    key: str
    label: str
    category: str
    url: str
    open_in: str = Field(default="new_tab")


class ExternalLinkListResponse(BaseModel):
    links: list[ExternalLink]
