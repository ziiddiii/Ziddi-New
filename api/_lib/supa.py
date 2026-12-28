"""Minimal Supabase REST helpers (PostgREST + GoTrue) used by the server-side app features."""
import os
from typing import Any, Optional

import httpx
from fastapi import HTTPException, Request

client = httpx.AsyncClient(timeout=30.0)


def _base() -> str:
    return os.environ["SUPABASE_API_URL"].rstrip("/")


def _headers(token: Optional[str]) -> dict:
    service = os.environ["SUPABASE_SERVICE_KEY"]
    anon = os.environ["SUPABASE_ANON_KEY"]
    if token:
        return {"apikey": anon, "Authorization": f"Bearer {token}"}
    return {"apikey": service, "Authorization": f"Bearer {service}"}


class SupaError(Exception):
    pass


async def rest(method: str, table: str, *, token: Optional[str] = None, params: Optional[dict] = None,
               body: Any = None, single: bool = False) -> Any:
    headers = {**_headers(token), "Prefer": "return=representation"}
    if single:
        headers["Accept"] = "application/vnd.pgrst.object+json"
    r = await client.request(method, f"{_base()}/rest/v1/{table}", params=params, json=body, headers=headers)
    if r.status_code == 406 and single:
        return None
    if r.is_error:
        raise SupaError(r.json().get("message", r.text) if r.content else str(r.status_code))
    return r.json() if r.content else None


async def rpc(name: str, args: Optional[dict] = None, *, token: Optional[str] = None) -> Any:
    r = await client.post(f"{_base()}/rest/v1/rpc/{name}", json=args or {}, headers=_headers(token))
    if r.is_error:
        raise SupaError(r.json().get("message", r.text) if r.content else str(r.status_code))
    return r.json() if r.content else None


async def current_user(request: Request) -> dict:
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        raise HTTPException(401, "Unauthorized: No authorization header provided")
    token = auth[7:]
    r = await client.get(f"{_base()}/auth/v1/user", headers={"apikey": os.environ["SUPABASE_ANON_KEY"],
                                                             "Authorization": f"Bearer {token}"})
    if r.status_code != 200:
        raise HTTPException(401, "Unauthorized: Invalid token")
    user = r.json()
    user["_token"] = token
    return user


async def require_admin(request: Request) -> dict:
    user = await current_user(request)
    ok = await rpc("has_role", {"_user_id": user["id"], "_role": "admin"}, token=user["_token"])
    if not ok:
        raise HTTPException(403, "Forbidden: admin access required")
    return user
