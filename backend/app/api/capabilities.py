import json
from functools import lru_cache
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, TypeAdapter

from app.core.config import ROOT
from app.schemas import Module

router = APIRouter(tags=["Capabilities"])


class Capability(BaseModel):
    id: Module
    name: str
    phase: int
    kind: Literal["url", "text", "file"]
    executable: bool = True


@router.get("/capabilities", response_model=list[Capability])
@lru_cache
def capabilities():
    """Read the versioned catalogue of available scan modules."""
    items = json.loads((ROOT / "shared/capabilities.json").read_text(encoding="utf-8"))
    return TypeAdapter(list[Capability]).validate_python(items)
