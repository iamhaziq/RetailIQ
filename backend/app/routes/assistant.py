from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import User
from ..services import agent, auth, gemini

router = APIRouter(prefix="/api/assistant")


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=1000)


@router.post("")
def ask(
    body: Question,
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
):
    try:
        return agent.ask(session, body.question, user.user_id)
    except gemini.AIError as error:
        raise HTTPException(502, str(error))
