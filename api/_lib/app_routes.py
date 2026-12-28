"""Server-side app features moved from the original TanStack server functions: M-PESA, crypto, email."""
import hashlib
import hmac
import json
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

import mpesa
from supa import SupaError, client, current_user, require_admin, rest, rpc

log = logging.getLogger("ziidi")
router = APIRouter(prefix="/api")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def bad(msg: str):
    raise HTTPException(400, msg)


# ---------- M-PESA ----------
Amount = Field(gt=0, lt=1e9, allow_inf_nan=False)


class PayoutIn(BaseModel):
    phone: str
    amount: float = Amount
    remarks: Optional[str] = None
    occasion: Optional[str] = None


@router.post("/fn/mpesa/payout")
async def send_payout(data: PayoutIn, request: Request):
    user = await require_admin(request)
    msisdn = mpesa.normalise_phone(data.phone)
    if not mpesa.is_valid_msisdn(msisdn):
        bad("Enter a valid Safaricom number, e.g. 0712345678")
    amount = round(data.amount)
    if amount < 1:
        bad("Enter a valid amount")
    remarks = (data.remarks or "Payout").strip() or "Payout"
    row = await rest("POST", "mpesa_payouts", single=True, params={"select": "id"}, body={
        "phone": msisdn, "amount": amount, "remarks": remarks, "occasion": data.occasion,
        "status": "pending", "created_by": user["id"]})
    flt = {"id": f"eq.{row['id']}"}
    try:
        res = await mpesa.b2c(msisdn, amount, remarks, data.occasion or "", mpesa.resolve_callback_base())
        j = res["json"]
        accepted = res["ok"] and str(j.get("ResponseCode", "")) == "0"
        await rest("PATCH", "mpesa_payouts", params=flt, body={
            "status": "queued" if accepted else "failed", "conversation_id": j.get("ConversationID"),
            "originator_conversation_id": j.get("OriginatorConversationID") or res["originator"],
            "result_desc": j.get("ResponseDescription") or j.get("errorMessage"),
            "result_code": j.get("ResponseCode") or j.get("errorCode"), "raw_response": j})
        if not accepted:
            return {"ok": False, "id": row["id"],
                    "message": str(j.get("errorMessage") or j.get("ResponseDescription") or "M-PESA rejected the request")}
        return {"ok": True, "id": row["id"], "message": "Payout sent to M-PESA for processing"}
    except Exception as e:  # noqa: BLE001
        await rest("PATCH", "mpesa_payouts", params=flt, body={"status": "failed", "result_desc": str(e)})
        return {"ok": False, "id": row["id"], "message": str(e)}


@router.post("/fn/mpesa/balance")
async def check_balance(request: Request):
    user = await require_admin(request)
    row = await rest("POST", "mpesa_balance_checks", single=True, params={"select": "id"},
                     body={"status": "pending", "requested_by": user["id"]})
    flt = {"id": f"eq.{row['id']}"}
    try:
        res = await mpesa.account_balance(mpesa.resolve_callback_base())
        j = res["json"]
        accepted = res["ok"] and str(j.get("ResponseCode", "")) == "0"
        await rest("PATCH", "mpesa_balance_checks", params=flt, body={
            "status": "queued" if accepted else "failed", "conversation_id": j.get("ConversationID"),
            "originator_conversation_id": j.get("OriginatorConversationID") or res["originator"],
            "result_code": j.get("ResponseCode") or j.get("errorCode"),
            "result_desc": j.get("ResponseDescription") or j.get("errorMessage"), "raw_response": j})
        msg = ("Balance requested — M-PESA will report it in a few seconds" if accepted
               else str(j.get("errorMessage") or j.get("ResponseDescription") or "M-PESA rejected the request"))
        return {"ok": accepted, "id": row["id"], "message": msg}
    except Exception as e:  # noqa: BLE001
        await rest("PATCH", "mpesa_balance_checks", params=flt, body={"status": "failed", "result_desc": str(e)})
        return {"ok": False, "id": row["id"], "message": str(e)}


@router.get("/fn/mpesa/stk-status")
async def stk_status():
    c = mpesa.stk_config()
    return {"ready": c["ready"], "env": c["env"], "type": c["type"]}


class StkIn(BaseModel):
    amount: float = Amount
    phone: str


@router.post("/fn/mpesa/stk-deposit")
async def start_stk_deposit(data: StkIn, request: Request):
    user = await current_user(request)
    if not mpesa.stk_config()["ready"]:
        return {"ok": False, "configured": False, "message": "Instant M-PESA push is not configured yet."}
    msisdn = mpesa.normalise_phone(data.phone)
    if not mpesa.is_valid_msisdn(msisdn):
        return {"ok": False, "configured": True, "message": "Enter a valid Safaricom number, e.g. 0712345678"}
    amount = round(data.amount)
    if amount < 1:
        return {"ok": False, "configured": True, "message": "Enter a valid amount"}
    rows = await rest("GET", "deposit_settings", token=user["_token"], params={
        "select": "min_deposit,max_deposit,account_number,stk_enabled", "order": "updated_at.desc", "limit": "1"})
    s = rows[0] if rows else None
    if s and s.get("stk_enabled") is False:
        return {"ok": False, "configured": False, "message": "Automatic M-PESA prompt is currently switched off."}
    mn, mx = float((s or {}).get("min_deposit") or 0), float((s or {}).get("max_deposit") or 0)
    if mn and amount < mn:
        return {"ok": False, "configured": True, "message": f"Minimum deposit is KES {mn:,.0f}"}
    if mx and amount > mx:
        return {"ok": False, "configured": True, "message": f"Maximum deposit is KES {mx:,.0f}"}
    row = await rest("POST", "deposits", single=True, params={"select": "id"}, body={
        "user_id": user["id"], "amount": amount, "phone": msisdn, "status": "pending", "channel": "stk"})
    flt = {"id": f"eq.{row['id']}"}
    try:
        push = await mpesa.stk_push(msisdn, amount, "ZiiDi MMF", "ZiiDi deposit")
    except Exception as e:  # noqa: BLE001
        push = {"ok": False, "checkoutRequestId": None, "message": str(e)}
    if not push["ok"] or not push["checkoutRequestId"]:
        await rest("PATCH", "deposits", params=flt, body={"status": "rejected", "admin_note": push["message"],
                                                          "updated_at": now_iso()})
        return {"ok": False, "configured": True, "depositId": row["id"], "message": push["message"]}
    await rest("PATCH", "deposits", params=flt, body={
        "checkout_request_id": push["checkoutRequestId"], "merchant_request_id": push.get("merchantRequestId"),
        "updated_at": now_iso()})
    return {"ok": True, "configured": True, "depositId": row["id"], "checkoutRequestId": push["checkoutRequestId"],
            "message": push["message"] or "Enter your M-PESA PIN on your phone to complete the deposit"}


class ConfirmIn(BaseModel):
    depositId: uuid.UUID


@router.post("/fn/mpesa/stk-confirm")
async def confirm_stk_deposit(data: ConfirmIn, request: Request):
    user = await current_user(request)
    dep = await rest("GET", "deposits", single=True, params={
        "select": "id,user_id,status,checkout_request_id", "id": f"eq.{data.depositId}"})
    if not dep or dep["user_id"] != user["id"]:
        bad("Deposit not found")
    if dep["status"] != "pending":
        return {"status": dep["status"]}
    # Deposits are credited only when an admin approves (or rejects) them.
    return {"status": "pending"}


# ---------- Crypto (NOWPayments) ----------
def np_key() -> str:
    return (os.environ.get("NOWPAYMENTS_API_KEY") or "").strip()


@router.get("/fn/crypto/status")
async def crypto_status():
    return {"ready": bool(np_key())}


class CryptoIn(BaseModel):
    amount: float = Amount
    coin: Optional[str] = None


@router.post("/fn/crypto/deposit")
async def start_crypto_deposit(data: CryptoIn, request: Request):
    user = await current_user(request)
    tok = user["_token"]
    if not np_key():
        return {"ok": False, "message": "Crypto deposits are not configured yet."}
    amount = round(data.amount)
    if amount < 1:
        return {"ok": False, "message": "Enter a valid amount"}
    coin = "".join(ch for ch in (data.coin or "usdttrc20").lower() if ch.isalnum())
    if not coin:
        return {"ok": False, "message": "Choose a coin/network"}
    rows = await rest("GET", "deposit_settings", token=tok, params={
        "select": "min_deposit,max_deposit,crypto_enabled,crypto_kes_per_usd", "order": "updated_at.desc", "limit": "1"})
    s = rows[0] if rows else {}
    if s and s.get("crypto_enabled") is False:
        return {"ok": False, "message": "Crypto deposits are currently switched off."}
    mn, mx = float(s.get("min_deposit") or 0), float(s.get("max_deposit") or 0)
    if mn and amount < mn:
        return {"ok": False, "message": f"Minimum deposit is KES {mn:,.0f}"}
    if mx and amount > mx:
        return {"ok": False, "message": f"Maximum deposit is KES {mx:,.0f}"}
    rate = float(s.get("crypto_kes_per_usd") or 130) or 130
    amount_usd = max(1.0, round(amount / rate, 2))
    try:
        row = await rest("POST", "deposits", token=tok, single=True, params={"select": "id"}, body={
            "user_id": user["id"], "amount": amount, "phone": "crypto", "channel": "crypto", "status": "pending"})
    except SupaError as e:
        return {"ok": False, "message": str(e) or "Could not open the deposit"}
    flt = {"id": f"eq.{row['id']}"}
    await rest("PATCH", "deposits", token=tok, params=flt, body={"checkout_request_id": row["id"]})
    base = (os.environ.get("CRYPTO_CALLBACK_BASE_URL") or "https://ziiditrader.capital").strip().rstrip("/")
    r = await client.post("https://api.nowpayments.io/v1/payment", headers={"x-api-key": np_key()}, json={
        "price_amount": amount_usd, "price_currency": "usd", "pay_currency": coin, "order_id": row["id"],
        "order_description": f"ZiiDi deposit KES {amount:,}", "ipn_callback_url": f"{base}/api/public/pay/crypto-ipn"})
    j = r.json() if r.content else {}
    pay_address = j.get("pay_address") if isinstance(j.get("pay_address"), str) else ""
    if r.is_error or not pay_address:
        await rest("PATCH", "deposits", token=tok, params=flt,
                   body={"status": "failed", "admin_note": str(j.get("message") or "Crypto payment failed")})
        return {"ok": False, "message": str(j.get("message") or "Could not create the crypto deposit address")}
    return {"ok": True, "depositId": row["id"], "payAddress": pay_address, "payAmount": float(j.get("pay_amount") or 0),
            "payCurrency": str(j.get("pay_currency") or coin).upper(),
            "payinExtraId": "" if j.get("payin_extra_id") is None else str(j["payin_extra_id"]),
            "paymentId": "" if j.get("payment_id") is None else str(j["payment_id"]),
            "amountUsd": amount_usd, "rate": rate, "message": "Deposit address ready — send the exact amount to be credited"}


# ---------- Email (DEMO MODE: logged only, no provider configured) ----------
class NotifyIn(BaseModel):
    userId: str
    title: str
    body: str
    kind: Optional[str] = None
    idempotencyKey: Optional[str] = None
    reference: Optional[str] = None
    details: Optional[list] = None


@router.post("/fn/email/notify")
async def send_user_notification_email(data: NotifyIn, request: Request):
    user = await current_user(request)
    try:
        email = await rpc("notification_email_target", {"_user_id": data.userId}, token=user["_token"])
    except SupaError:
        email = None
    if not email:
        return {"sent": False, "reason": "no_email"}
    log.info("[DEMO MODE] notification email '%s' to %s not sent (no email provider configured)", data.title, email)
    return {"sent": True}


class BroadcastIn(BaseModel):
    title: str
    body: str
    test: Optional[bool] = False


UNDELIVERABLE = ("example.com", "example.org", "example.net", "admin.com", "test.com")


@router.post("/fn/email/broadcast")
async def broadcast_email(data: BroadcastIn, request: Request):
    user = await require_admin(request)
    title, body = data.title.strip(), data.body.strip()
    if not title or len(title) > 150:
        bad("Subject must be 1-150 characters")
    if not body or len(body) > 5000:
        bad("Message must be 1-5000 characters")
    if data.test:
        emails = [user.get("email")] if user.get("email") else []
    else:
        emails = [u["email"] for u in await rpc("admin_list_users", token=user["_token"]) if u.get("email")]

    def undeliverable(e: str) -> bool:
        d = e.split("@")[-1].lower() if "@" in e else ""
        return not d or d in UNDELIVERABLE or d.endswith((".local", ".test", ".invalid", ".localhost"))

    targets = sorted({e for e in emails if not undeliverable(e)})
    log.info("[DEMO MODE] broadcast '%s' to %d users not sent (no email provider configured)", title, len(targets))
    return {"total": len(targets), "sent": len(targets), "skipped": 0, "failed": 0, "rateLimited": 0,
            "invalid": len([e for e in emails if undeliverable(e)])}


# ---------- Public payment callbacks (Safaricom / NOWPayments) ----------
ACCEPTED = {"ResultCode": 0, "ResultDesc": "Accepted"}


async def _payload(request: Request) -> dict:
    try:
        return await request.json()
    except ValueError:
        return {}


@router.post("/public/pay/stk-callback")
async def stk_callback(request: Request):
    token = (os.environ.get("MPESA_CALLBACK_TOKEN") or "").strip()
    if token and not hmac.compare_digest(request.query_params.get("token", ""), token):
        raise HTTPException(401, "Invalid callback token")
    p = await _payload(request)
    cb = (p.get("Body") or {}).get("stkCallback") or p.get("stkCallback") or p
    cid = cb.get("CheckoutRequestID")
    if not isinstance(cid, str):
        return {"ResultCode": 0, "ResultDesc": "Ignored"}
    meta = {str(i.get("Name")): i.get("Value") for i in (cb.get("CallbackMetadata") or {}).get("Item") or []
            if isinstance(i, dict) and isinstance(i.get("Value"), (str, int, float))}
    # Record Safaricom's outcome for the admin; the deposit stays pending until an admin approves or rejects it.
    paid = str(cb.get("ResultCode", "")) == "0"
    note = (f"M-PESA confirmed payment (receipt {meta.get('MpesaReceiptNumber', '-')}, KES {meta.get('Amount', '-')})"
            if paid else f"M-PESA prompt not completed: {cb.get('ResultDesc') or 'no reason given'}")
    update = {"admin_note": note, "updated_at": now_iso()}
    if paid and meta.get("MpesaReceiptNumber"):
        update["mpesa_receipt"] = str(meta["MpesaReceiptNumber"])
    try:
        await rest("PATCH", "deposits", params={"checkout_request_id": f"eq.{cid}", "status": "eq.pending"}, body=update)
    except SupaError as e:
        log.error("[stk-callback] %s", e)
    return ACCEPTED


async def _update_by_conversation(table: str, result: dict, update: dict):
    if result.get("ConversationID"):
        flt = {"conversation_id": f"eq.{result['ConversationID']}"}
    elif result.get("OriginatorConversationID"):
        flt = {"originator_conversation_id": f"eq.{result['OriginatorConversationID']}"}
    else:
        return {"ResultCode": 0, "ResultDesc": "Ignored"}
    await rest("PATCH", table, params=flt, body=update)
    return ACCEPTED


@router.post("/public/pay/b2c-result")
async def b2c_result(request: Request):
    p = await _payload(request)
    r = p.get("Result") or p
    params = mpesa.flatten_result_params(r)
    code = str(r.get("ResultCode", ""))
    return await _update_by_conversation("mpesa_payouts", r, {
        "status": "completed" if code == "0" else "failed", "result_code": code, "result_desc": r.get("ResultDesc"),
        "transaction_id": r.get("TransactionID"), "receiver_name": params.get("ReceiverPartyPublicName"),
        "raw_result": p})


@router.post("/public/pay/b2c-timeout")
async def b2c_timeout(request: Request):
    p = await _payload(request)
    r = p.get("Result") or p
    if r.get("ConversationID"):
        await rest("PATCH", "mpesa_payouts", params={"conversation_id": f"eq.{r['ConversationID']}"},
                   body={"status": "timeout", "result_desc": "M-PESA request timed out", "raw_result": p})
    return ACCEPTED


@router.post("/public/pay/balance-result")
async def balance_result(request: Request):
    p = await _payload(request)
    r = p.get("Result") or p
    params = mpesa.flatten_result_params(r)
    code = str(r.get("ResultCode", ""))
    balances = mpesa.parse_balance_string(params["AccountBalance"]) if params.get("AccountBalance") else {}
    return await _update_by_conversation("mpesa_balance_checks", r, {
        "status": "completed" if code == "0" else "failed", "result_code": code,
        "result_desc": r.get("ResultDesc"), "raw_result": p, **balances})


@router.post("/public/pay/balance-timeout")
async def balance_timeout(request: Request):
    p = await _payload(request)
    r = p.get("Result") or p
    if r.get("ConversationID"):
        await rest("PATCH", "mpesa_balance_checks", params={"conversation_id": f"eq.{r['ConversationID']}"},
                   body={"status": "timeout", "result_desc": "M-PESA request timed out", "raw_result": p})
    return ACCEPTED


def _sort_deep(v):
    if isinstance(v, list):
        return [_sort_deep(x) for x in v]
    if isinstance(v, dict):
        return {k: _sort_deep(v[k]) for k in sorted(v)}
    return v


@router.post("/public/pay/crypto-ipn")
async def crypto_ipn(request: Request):
    raw = await request.body()
    try:
        payload = json.loads(raw)
    except ValueError:
        raise HTTPException(400, "Bad payload")
    secret = (os.environ.get("NOWPAYMENTS_IPN_SECRET") or "").strip()
    sig = request.headers.get("x-nowpayments-sig") or ""
    body = json.dumps(_sort_deep(payload), separators=(",", ":"), ensure_ascii=False)
    expected = hmac.new(secret.encode(), body.encode(), hashlib.sha512).hexdigest() if secret else ""
    if not secret or not hmac.compare_digest(expected, sig):
        raise HTTPException(401, "Invalid signature")
    order_id = payload.get("order_id") if isinstance(payload.get("order_id"), str) else ""
    status = str(payload.get("payment_status", "")).lower()
    if not order_id:
        return {"ok": True}
    # Record the crypto outcome for the admin; the deposit stays pending until an admin approves or rejects it.
    try:
        await rest("PATCH", "deposits", params={"checkout_request_id": f"eq.{order_id}", "status": "eq.pending"},
                   body={"admin_note": f"Crypto payment {status} (payment {payload.get('payment_id') or '-'})",
                         "updated_at": now_iso()})
    except SupaError as e:
        log.error("[crypto-ipn] %s", e)
    return {"ok": True}
