from __future__ import annotations

from datetime import datetime
from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    id: int
    email: str
    password_hash: str
    is_active: bool
    created_at: Optional[datetime] = None
