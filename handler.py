#!/usr/bin/env python3
# handler.py
# Stripe FX Margin Leak Radar – core backend logic

import json
import hmac
import hashlib
import re
import math
import datetime
from decimal import Decimal, ROUND_HALF_UP
from urllib.parse import urlencode
from typing import Dict, Any, Optional

try:
    import httpx  # optional live API sync
except ImportError:  # pragma: no cover
    httpx = None  # type: ignore


# --------------------------------------------------------------------------- #
# Helper utilities
# --------------------------------------------------------------------------- #

def _round(value: float, places: int = 2) -> float:
    """Round a float to a given number of decimal places."""
    return float(Decimal(value).quantize(Decimal(f"1.{'0'*places}"), rounding=ROUND_HALF_UP))


def _mod11(number: str) -> bool:
    """Validate CPF/CNPJ using Mod‑11 algorithm."""
    digits = [int(d) for d in re.sub(r"\D", "", number)]
    if len(digits) not in (11, 14):
        return False
    weights = list(range(len(digits) - 1, 1, -1))
    sum_prod = sum(d * w for d, w in zip(digits[:-2], weights))
    check = (sum_prod * 10) % 11
    if check == 10:
        check = 0
    return check == digits[-2]


def _crc16_ccitt(data: bytes) -> int:
    """Compute CRC‑16‑CCITT (XModem) checksum."""
    crc = 0x0000
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = (crc << 1) ^ 0x1021
            else:
                crc <<= 1
            crc &= 0xFFFF
    return crc


def _verify_hmac(secret: str, payload: bytes, signature: str) -> bool:
    """Verify Stripe webhook signature using HMAC‑SHA256."""
    expected = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


# --------------------------------------------------------------------------- #
# Stripe API client placeholder
# --------------------------------------------------------------------------- #

class StripeClient:
    """Minimal authenticated client using httpx when access_token is present."""

    def __init__(self, access_token: str):
        if httpx is None:
            raise RuntimeError("httpx is required for live API calls")
        self.client = httpx.Client(
            headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/x-www-form-urlencoded"}
        )

    def get(self, url: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        resp = self.client.get(url, params=params)
        resp.raise_for_status()
        return resp.json()

    def post(self, url: str, data: Dict[str, Any]) -> Dict[str, Any]:
        resp = self.client.post(url, data=urlencode(data))
        resp.raise_for_status()
        return resp.json()


# --------------------------------------------------------------------------- #
# Core domain calculations
# --------------------------------------------------------------------------- #

def _calculate_leakage(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Compute FX spread leakage for the given monthly revenue."""
    revenue = payload["monthly_gross_revenue_usd"]
    spread_pct = payload["stripe_fx_spread_pct"]
    leakage = _round(revenue * spread_pct / 100)
    breakdown = {
        "total_revenue_usd": _round(revenue),
        "spread_pct": spread_pct,
        "leakage_usd": leakage,
    }
    return {"leakage": leakage, "breakdown": breakdown}


def _simulate_batching(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Estimate savings by batching payouts."""
    freq = payload["current_payout_frequency"]
    avg_tx = payload["average_transaction_size_usd"]
    leakage = _calculate_leakage(payload)["leakage"]

    days_per_batch = {"daily": 1, "weekly": 7, "monthly": 30}.get(freq, 1)
    batches = 365 // days_per_batch
    # Savings = leakage * (1 - (batches / 365))
    savings = _round(leakage * (1 - batches / 365))
    return {
        "current_frequency": freq,
        "recommended_frequency": "weekly",
        "batches_per_year": batches,
        "estimated_savings_usd": savings,
    }


def _generate_report(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Generate a comprehensive savings report."""
    leakage_info = _calculate_leakage(payload)
    batching_info = _simulate_batching(payload)
    total_savings = _round(batching_info["estimated_savings_usd"])
    report = {
        "leakage": leakage_info["leakage"],
        "batching": batching_info,
        "total_savings_usd": total_savings,
        "status": "recommendation",
    }
    return report


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #

def execute_action(action: str, payload: Dict[str, Any], tenant_ctx: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute a supported action for the Stripe FX Margin Leak Radar.

    Parameters
    ----------
    action : str
        One of ["calculate_fx_spread_leakage",
                "simulate_optimal_payout_batching",
                "generate_fx_savings_report"].
    payload : dict
        Input data containing revenue, currency breakdown, etc.
    tenant_ctx : dict
        Tenant context; may contain 'access_token' for live API calls.

    Returns
    -------
    dict
        Structured result of the action.
    """
    if not isinstance(payload, dict):
        raise ValueError("payload must be a dict")

    # Optional live API sync
    if tenant_ctx.get("access_token") and httpx:
        stripe = StripeClient(tenant_ctx["access_token"])
        # Example: fetch account details (not used in calculations)
        _ = stripe.get("https://api.stripe.com/v1/account")

    if action == "calculate_fx_spread_leakage":
        return _calculate_leakage(payload)
    if action == "simulate_optimal_payout_batching":
        return _simulate_batching(payload)
    if action == "generate_fx_savings_report":
        return _generate_report(payload)

    raise ValueError(f"Unsupported action: {action}")


def handle_webhook(event_type: str, payload: Dict[str, Any], tenant_ctx: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handle incoming Stripe webhook events.

    Parameters
    ----------
    event_type : str
        Stripe event type string.
    payload : dict
        Event payload.
    tenant_ctx : dict
        Tenant context; may contain 'access_token'.

    Returns
    -------
    dict
        Result indicating handling status and any action output.
    """
    result: Dict[str, Any] = {"handled": False, "event_type": event_type}

    # Basic event classification
    if event_type.startswith("invoice.") and event_type.endswith("_failed"):
        # Example: trigger dunning logic or compute leakage
        action_result = execute_action(
            "calculate_fx_spread_leakage",
            payload.get("data", {}).get("object", {}),
            tenant_ctx,
        )
        result.update({"handled": True, "action": "calculate_fx_spread_leakage", "result": action_result})
    elif event_type in ("payment_intent.succeeded", "charge.succeeded"):
        # On successful payment, update usage meter (simplified)
        usage = payload.get("data", {}).get("object", {}).get("amount_received", 0) / 100
        result.update({"handled": True, "action": "record_usage", "usage_usd": _round(usage)})
    else:
        # Unhandled event types are ignored
        result.update({"handled": False, "reason": "unrecognized event"})

    return result