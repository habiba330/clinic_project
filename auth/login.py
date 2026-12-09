
from datetime import datetime, timedelta, timezone
import os

import jwt
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr
from pwdlib import PasswordHash

from database import get_db_connection


router = APIRouter(prefix="/auth", tags=["Authentication"])

password_hasher = PasswordHash.recommended()

SECRET_KEY = os.environ.get("SECRET_KEY")
ALGORITHM = "HS256"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


@router.post("/login")
def login(user: LoginRequest):

    connection = get_db_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT user_id, name, email, password_hash, role
            FROM Users
            WHERE lower(email) = ?
        """, (str(user.email).lower(),))

        account = cursor.fetchone()

        if account is None:
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password"
            )

        if not password_hasher.verify(
            user.password,
            account["password_hash"]
        ):
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password"
            )

        if not SECRET_KEY:
            raise HTTPException(
                status_code=500,
                detail="Server security configuration error"
            )

        now = datetime.now(timezone.utc)

        payload = {
            "sub": str(account["user_id"]),
            "role": account["role"],
            "iat": now,
            "exp": now + timedelta(minutes=30)
        }

        access_token = jwt.encode(
            payload,
            SECRET_KEY,
            algorithm=ALGORITHM
        )

        return {
            "message": "Login successful",
            "access_token": access_token,
            "token_type": "bearer",
            "user": {
                "user_id": account["user_id"],
                "name": account["name"],
                "email": account["email"],
                "role": account["role"]
            }
        }

    finally:
        connection.close()