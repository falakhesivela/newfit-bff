from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
import os
import secrets
from jose import JWTError, jwt
from fastapi import HTTPException

load_dotenv()


def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    to_encode["exp"] = datetime.now(timezone.utc) + timedelta(
        minutes=int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
    )
    to_encode["type"] = "access"

    encoded_jwt = jwt.encode(
        to_encode, os.getenv("SECRET_KEY"), algorithm=os.getenv("ALGORITHM")
    )
    return encoded_jwt


def create_refresh_token(data: dict) -> str:
    to_encode = data.copy()
    to_encode["jti"] = secrets.token_urlsafe(16)
    to_encode["exp"] = datetime.now(timezone.utc) + timedelta(
        minutes=int(os.getenv("REFRESH_TOKEN_EXPIRE_MINUTES", "10080"))
    )
    to_encode["type"] = "refresh"
    encoded_jwt = jwt.encode(
        to_encode, os.getenv("SECRET_KEY"), algorithm=os.getenv("ALGORITHM")
    )
    return encoded_jwt


def verify_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(
            token, os.getenv("SECRET_KEY"), algorithms=[os.getenv("ALGORITHM")]
        )
        return payload
    except JWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid token") from exc
