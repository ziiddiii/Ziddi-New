"""Safaricom Daraja (M-PESA) helpers. DEMO MODE simulates every call when no Daraja keys are set."""
import base64
import os
import re
import uuid
from datetime import datetime, timedelta, timezone

from supa import client

DEFAULT_CALLBACK_BASE = "https://ziiditrader.capital"


def env(k: str) -> str:
    return (os.environ.get(k) or "").strip()


def is_demo() -> bool:
    return env("DEMO_MODE").lower() == "true" and not env("MPESA_CONSUMER_KEY")


def resolve_callback_base() -> str:
    explicit = env("MPESA_CALLBACK_BASE_URL").rstrip("/")
    if explicit.startswith("https://") and "." in explicit:
        return explicit
    return DEFAULT_CALLBACK_BASE


def callback_token_query() -> str:
    token = env("MPESA_CALLBACK_TOKEN")
    return f"?token={token}" if token else ""


def normalise_phone(value: str) -> str:
    digits = re.sub(r"\D", "", value or "")
    if digits.startswith("254"):
        return digits
    if digits.startswith("0"):
        return "254" + digits[1:]
    if len(digits) == 9:
        return "254" + digits
    return digits


def is_valid_msisdn(msisdn: str) -> bool:
    return bool(re.fullmatch(r"254(7|1)\d{8}", msisdn))


def _base(production: bool) -> str:
    return "https://api.safaricom.co.ke" if production else "https://sandbox.safaricom.co.ke"


def _is_prod() -> bool:
    return env("MPESA_ENV").lower() == "production"


def b2c_config() -> dict:
    keys = ["MPESA_CONSUMER_KEY", "MPESA_CONSUMER_SECRET", "MPESA_SHORTCODE", "MPESA_INITIATOR_NAME",
            "MPESA_SECURITY_CREDENTIAL"]
    missing = [k for k in keys if not env(k)]
    if missing:
        raise ValueError(f"M-PESA is not configured yet. Missing: {', '.join(missing)}")
    return {k: env(k) for k in keys}


def stk_config() -> dict:
    shortcode = env("MPESA_STK_SHORTCODE") or env("MPESA_SHORTCODE")
    missing = [k for k, v in [("MPESA_CONSUMER_KEY", env("MPESA_CONSUMER_KEY")),
                              ("MPESA_CONSUMER_SECRET", env("MPESA_CONSUMER_SECRET")),
                              ("MPESA_STK_SHORTCODE", shortcode), ("MPESA_PASSKEY", env("MPESA_PASSKEY"))] if not v]
    return {
        "ready": not missing or is_demo(),
        "missing": missing,
        "env": "production" if _is_prod() else "sandbox",
        "type": "till" if env("MPESA_STK_TYPE").lower() == "till" else "paybill",
        "shortcode": shortcode,
        "partyB": env("MPESA_STK_PARTY_B") or shortcode,
    }


async def _token() -> str:
    auth = base64.b64encode(f"{env('MPESA_CONSUMER_KEY')}:{env('MPESA_CONSUMER_SECRET')}".encode()).decode()
    r = await client.get(f"{_base(_is_prod())}/oauth/v1/generate", params={"grant_type": "client_credentials"},
                         headers={"Authorization": f"Basic {auth}"})
    if r.is_error:
        raise ValueError(f"Daraja auth failed ({r.status_code}): {r.text[:300]}")
    tok = r.json().get("access_token")
    if not tok:
        raise ValueError("Daraja auth returned no access token")
    return tok


async def _post(path: str, body: dict) -> tuple[bool, dict]:
    token = await _token()
    r = await client.post(f"{_base(_is_prod())}{path}", json=body, headers={"Authorization": f"Bearer {token}"})
    try:
        data = r.json()
    except ValueError:
        data = {"raw": r.text[:500]}
    return r.is_success, data


def _demo(desc: str) -> dict:
    i = f"DEMO-{uuid.uuid4()}"
    return {"ok": True, "json": {"ResponseCode": "0", "ResponseDescription": desc, "ConversationID": i,
                                 "OriginatorConversationID": i}, "originator": i}


async def b2c(msisdn: str, amount: int, remarks: str, occasion: str, callback_base: str) -> dict:
    if is_demo():
        return _demo("DEMO MODE: payout simulated, no money sent")
    c = b2c_config()
    oid = str(uuid.uuid4())
    ok, data = await _post("/mpesa/b2c/v3/paymentrequest", {
        "OriginatorConversationID": oid, "InitiatorName": c["MPESA_INITIATOR_NAME"],
        "SecurityCredential": c["MPESA_SECURITY_CREDENTIAL"], "CommandID": "BusinessPayment",
        "Amount": amount, "PartyA": c["MPESA_SHORTCODE"], "PartyB": msisdn, "Remarks": remarks[:100],
        "QueueTimeOutURL": f"{callback_base}/api/public/pay/b2c-timeout",
        "ResultURL": f"{callback_base}/api/public/pay/b2c-result", "Occasion": (occasion or "")[:100]})
    return {"ok": ok, "json": data, "originator": oid}


async def account_balance(callback_base: str) -> dict:
    if is_demo():
        return _demo("DEMO MODE: balance check simulated")
    c = b2c_config()
    oid = str(uuid.uuid4())
    ok, data = await _post("/mpesa/accountbalance/v1/query", {
        "OriginatorConversationID": oid, "Initiator": c["MPESA_INITIATOR_NAME"],
        "SecurityCredential": c["MPESA_SECURITY_CREDENTIAL"], "CommandID": "AccountBalance",
        "PartyA": c["MPESA_SHORTCODE"], "IdentifierType": "4", "Remarks": "Balance check",
        "QueueTimeOutURL": f"{callback_base}/api/public/pay/balance-timeout",
        "ResultURL": f"{callback_base}/api/public/pay/balance-result"})
    return {"ok": ok, "json": data, "originator": oid}


def _stk_password(c: dict) -> tuple[str, str]:
    ts = (datetime.now(timezone.utc) + timedelta(hours=3)).strftime("%Y%m%d%H%M%S")
    return base64.b64encode(f"{c['shortcode']}{env('MPESA_PASSKEY')}{ts}".encode()).decode(), ts


async def stk_push(msisdn: str, amount: int, reference: str, description: str) -> dict:
    if is_demo():
        i = f"DEMO-{uuid.uuid4()}"
        return {"ok": True, "checkoutRequestId": i, "merchantRequestId": i,
                "message": "DEMO MODE: no real M-PESA prompt is sent. Your deposit is now waiting for admin approval."}
    c = stk_config()
    if c["missing"]:
        raise ValueError(f"M-PESA STK push is not configured yet. Missing: {', '.join(c['missing'])}")
    password, ts = _stk_password(c)
    ok, data = await _post("/mpesa/stkpush/v1/processrequest", {
        "BusinessShortCode": c["shortcode"], "Password": password, "Timestamp": ts,
        "TransactionType": "CustomerBuyGoodsOnline" if c["type"] == "till" else "CustomerPayBillOnline",
        "Amount": amount, "PartyA": msisdn, "PartyB": c["partyB"], "PhoneNumber": msisdn,
        "AccountReference": reference[:12], "TransactionDesc": description[:13],
        "CallBackURL": f"{DEFAULT_CALLBACK_BASE}/api/public/pay/stk-callback{callback_token_query()}"})
    return {
        "ok": ok and str(data.get("ResponseCode", "")) == "0",
        "checkoutRequestId": data.get("CheckoutRequestID"),
        "merchantRequestId": data.get("MerchantRequestID"),
        "message": data.get("CustomerMessage") or data.get("errorMessage") or data.get("ResponseDescription")
        or "M-PESA request failed",
    }


async def stk_query(checkout_request_id: str) -> dict:
    if is_demo() and checkout_request_id.startswith("DEMO-"):
        return {"resultCode": "0", "resultDesc": "DEMO MODE: simulated success"}
    c = stk_config()
    if c["missing"]:
        raise ValueError(f"M-PESA STK push is not configured yet. Missing: {', '.join(c['missing'])}")
    password, ts = _stk_password(c)
    _, data = await _post("/mpesa/stkpushquery/v1/query", {
        "BusinessShortCode": c["shortcode"], "Password": password, "Timestamp": ts,
        "CheckoutRequestID": checkout_request_id})
    return {"resultCode": str(data.get("ResultCode", "")),
            "resultDesc": str(data.get("ResultDesc") or data.get("errorMessage") or "")}


def flatten_result_params(result: dict) -> dict:
    items = (result or {}).get("ResultParameters", {}).get("ResultParameter")
    arr = items if isinstance(items, list) else ([items] if items else [])
    return {str(i["Key"]): str(i.get("Value", "")) for i in arr if isinstance(i, dict) and i.get("Key") is not None}


def parse_balance_string(value: str) -> dict:
    accounts = [chunk.split("|") for chunk in value.split("&")]
    utility = next((a for a in accounts if re.search("utility", a[0], re.I)), accounts[0])
    working = next((a for a in accounts if re.search("working", a[0], re.I)), accounts[0])

    def num(lst, i):
        return float(lst[i]) if len(lst) > i and lst[i] != "" else None

    return {"working_balance": num(working, 2), "available_balance": num(utility, 3) or num(utility, 2),
            "reserved_balance": num(utility, 4), "uncleared_balance": num(utility, 5)}
