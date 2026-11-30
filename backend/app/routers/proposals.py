from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Proposal
from ..schemas import ConfirmRequest
from ..services.catalog import proposal_snapshot
from ..services.proposals import cancel_proposal, confirmation_by_key, confirm_proposal

router = APIRouter(tags=["proposals"])


@router.get("/proposals/{proposal_id}")
def get_proposal(proposal_id: str, db: Session = Depends(get_db)) -> dict:
    proposal = db.get(Proposal, proposal_id)
    if proposal is None:
        raise HTTPException(status_code=404, detail="Proposal not found")
    return proposal_snapshot(proposal)


@router.post("/proposals/{proposal_id}/confirm")
def confirm(proposal_id: str, payload: ConfirmRequest, db: Session = Depends(get_db)) -> dict:
    return confirm_proposal(
        db,
        proposal_id,
        version=payload.version,
        idempotency_key=payload.idempotency_key,
    )


@router.post("/proposals/{proposal_id}/cancel")
def cancel(proposal_id: str, db: Session = Depends(get_db)) -> dict:
    return cancel_proposal(db, proposal_id)


@router.get("/confirmations/{idempotency_key}")
def get_confirmation(idempotency_key: str, db: Session = Depends(get_db)) -> dict:
    """Network-failure recovery: look up the result of a confirmation."""
    result = confirmation_by_key(db, idempotency_key)
    if result is None:
        raise HTTPException(status_code=404, detail="No confirmation for this key")
    return result
