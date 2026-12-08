from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.interests import (
    InterestCreateRequest,
    InterestResponse,
    InterestSuggestionsResponse,
    InterestTryRequest,
    InterestTryResponse,
    InterestUpdateRequest,
)
from app.services.interest_service import (
    create_interest,
    delete_interest,
    get_interest_suggestions,
    list_interests,
    record_interest_try,
    update_interest,
)

router = APIRouter(prefix="/interests", tags=["interests"])


@router.get("", response_model=list[InterestResponse])
def read_interests(
    include_archived: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_interests(db, current_user.id, include_archived=include_archived)


@router.post("", response_model=InterestResponse, status_code=status.HTTP_201_CREATED)
def add_interest(
    payload: InterestCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return create_interest(db, current_user.id, payload)


@router.get("/suggestions", response_model=InterestSuggestionsResponse)
def read_interest_suggestions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_interest_suggestions(db, current_user)


@router.patch("/{interest_id}", response_model=InterestResponse)
def patch_interest(
    interest_id: str,
    payload: InterestUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return update_interest(db, current_user.id, interest_id, payload)


@router.delete("/{interest_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_interest(
    interest_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    delete_interest(db, current_user.id, interest_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{interest_id}/try", response_model=InterestTryResponse, status_code=status.HTTP_201_CREATED)
def log_interest_try(
    interest_id: str,
    payload: InterestTryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return record_interest_try(db, current_user.id, interest_id, payload)
