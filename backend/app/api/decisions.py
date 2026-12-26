"""POST /api/agents/{agent_id}/decision. Decisions are insert-only (BR-21)."""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from app.api.agents import history_for
from app.db import models as m
from app.db.session import get_db
from app.engine import rules_config as cfg
from app.engine.cleaning import normalise_agent_id

router = APIRouter(prefix="/api", tags=["decisions"])


class DecisionIn(BaseModel):
    decision: Literal["Keep", "Disable", "Retire"]
    reviewer: str = Field(max_length=100)
    note: Optional[str] = Field(None, max_length=2000)

    @field_validator("reviewer")
    @classmethod
    def reviewer_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("reviewer name is required")
        return v

    @model_validator(mode="after")
    def keep_needs_note(self):
        note = (self.note or "").strip()
        self.note = note or None
        if self.decision == "Keep" and len(note) < cfg.MIN_KEEP_NOTE_LENGTH:
            raise ValueError(f"a Keep decision needs a note of at least {cfg.MIN_KEEP_NOTE_LENGTH} characters")
        return self


@router.post("/agents/{agent_id}/decision", status_code=201)
def record_decision(agent_id: str, body: DecisionIn, db: Session = Depends(get_db)):
    """Adds a row. An earlier decision is never changed. The newest row is the current decision."""
    agent_id = normalise_agent_id(agent_id)
    if db.get(m.Agent, agent_id) is None:
        raise HTTPException(404, "agent not found")
    db.add(m.Decision(agent_id=agent_id, decision=body.decision, note=body.note, reviewer=body.reviewer))
    db.commit()
    history = history_for(db, agent_id)
    return {"agent_id": agent_id, "current_decision": history[0], "decisions": history}
