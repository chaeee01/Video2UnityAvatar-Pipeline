"""HTTP 요청 · 응답 모양 — Pydantic. 요청은 extra="forbid"(정의 밖 칸은 422).

본문으로 바꿀 수 없는 것: 실행용 인터프리터 · 데이터 뿌리 · 실제 데이터 뿌리 · 레포 · 모델 · 프롬프트 판 · 상한 · 승인 주체(by)
· 대기 · 기록 경로 · 계획 내용(argv · env). 모두 서버 시작 인자이거나 코드가 정한다 — 아래 모델에 칸이 없다.
결정 기록의 형식은 eval/handoff/schema.json(handoff_decision/2)이 정한다 — 여기 모델은 HTTP 응답 모양일 뿐이다.
"""
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

RUN_PATTERN = r"^run_[A-Za-z0-9_]{1,64}$"
NAME_PATTERN = r"^[A-Za-z0-9_]{1,64}$"
HANDOFFS = ("S5", "G4-edges", "G4-sweep", "G4-ground")


class HandoffCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run: str = Field(pattern=RUN_PATTERN, description="run 이름만 — 경로는 서버가 <데이터 뿌리>/runs/ 에 붙인다")
    handoff: Optional[Literal["S5", "G4-edges", "G4-sweep", "G4-ground"]] = None
    character: Optional[str] = Field(default=None, pattern=NAME_PATTERN)


class ApprovalIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]
    plan_id: str = Field(pattern=r"^[0-9a-f]{12}$")
    plan_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    code: str = Field(min_length=1, max_length=64, description="서버 터미널에 찍힌 일회용 승인 코드")
    note: Optional[str] = Field(default=None, max_length=500)


class HandoffOut(BaseModel):
    id: str
    run: str
    handoff: Optional[str]
    state: str
    created_at: str
    updated_at: str
    expires_at: Optional[str] = None
    plan_id: Optional[str] = None
    plan_hash: Optional[str] = None
    decision: Optional[Dict[str, Any]] = None
    usage: Optional[Dict[str, Any]] = None
    tool_calls: Optional[List[Dict[str, Any]]] = None
    records: List[str] = []
    approval: Optional[Dict[str, Any]] = None
    execution: Optional[Dict[str, Any]] = None
    last_refusal: Optional[str] = None
    code_failures: int = 0
    error: Optional[str] = None
    history: List[Dict[str, Any]] = []


class PlanOut(BaseModel):
    id: str
    plan_id: str
    plan_hash: str
    action: Dict[str, Any]
    steps: List[Dict[str, Any]]
    dry: List[Dict[str, Any]]
    model_summary: Optional[str]
    screen: str
    expires_at: str
