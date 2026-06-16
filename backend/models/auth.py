"""Authentication and user models."""

from pydantic import BaseModel
from typing import Optional


class User(BaseModel):
    id: int
    username: str
    full_name: str
    role: str                    # telecaller, loan_officer, manager, auditor, admin
    branch_id: Optional[int] = None
    is_active: bool = True
