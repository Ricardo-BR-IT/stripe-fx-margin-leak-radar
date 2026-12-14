import pytest
from handler import execute_action, handle_webhook

# Sample payload used across multiple tests
BASE_PAYLOAD = {
    "monthly_gross_revenue_usd": 50000,
    "revenue_currency_breakdown": {"USD": 0.6, "EUR": 0.3, "BRL": 0.1},
    "current_payout_frequency": "daily",
    "stripe_fx_spread_pct": 0.5,
    "target_payout_currency": "USD",
    "average_transaction_size_usd": 250,
}


def test_calculate_fx_spread_leakage_basic():
    result = execute_action("calculate_fx_spread_leakage", BASE_PAYLOAD, {})
    assert isinstance(result, dict)
    assert result["leakage"] == 250.0
    breakdown = result["breakdown"]
    assert breakdown["total_revenue_usd"] == 50000.0
    assert breakdown["spread_pct"] == 0.5
    assert breakdown["leakage_usd"] == 250.0


def test_simulate_optimal_payout_batching_edge_cases():
    payload = {
        "monthly_gross_revenue_usd": 0,
        "stripe_fx_spread_pct": 10.0,
        "current_payout_frequency": "monthly",
        "average_transaction_size_usd": 0,
    }
    result = execute_action("simulate_optimal_payout_batching", payload, {})
    assert result["current_frequency"] == "monthly"
    assert result["recommended_frequency"] == "weekly"
    # 365 // 30 == 12 batches per year
    assert result["batches_per_year"] == 12
    # Leakage is zero, so savings must be zero
    assert result["estimated_savings_usd"] == 0.0


def test_generate_fx_savings_report_consistency():
    result = execute_action("generate_fx_savings_report", BASE_PAYLOAD, {})
    # Verify leakage matches the direct calculation
    leakage_direct = execute_action("calculate_fx_spread_leakage", BASE_PAYLOAD, {})["leakage"]
    assert result["leakage"] == leakage_direct

    # Batching info should reflect daily frequency with zero savings
    batching = result["batching"]
    assert batching["current_frequency"] == "daily"
    assert batching["recommended_frequency"] == "weekly"
    assert batching["estimated_savings_usd"] == 0.0

    # Total savings should equal the estimated savings from batching
    assert result["total_savings_usd"] == 0.0
    assert result["status"] == "recommendation"


def test_handle_webhook_invoice_failed_triggers_leakage():
    webhook_payload = {
        "data": {
            "object": {
                "monthly_gross_revenue_usd": 1000,
                "stripe_fx_spread_pct": 1.0,
                "current_payout_frequency": "daily",
                "average_transaction_size_usd": 100,
            }
        }
    }
    result = handle_webhook("invoice.payment_failed", webhook_payload, {})
    assert result["handled"] is True
    assert result["action"] == "calculate_fx_spread_leakage"
    # Expected leakage: 1000 * 1.0 / 100 = 10.0
    assert result["result"]["leakage"] == 10.0


def test_handle_webhook_unrecognized_event():
    result = handle_webhook("customer.created", {}, {})
    assert result["handled"] is False
    assert result["reason"] == "unrecognized event"


def test_execute_action_invalid_inputs():
    # Payload not a dict
    with pytest.raises(ValueError, match="payload must be a dict"):
        execute_action("calculate_fx_spread_leakage", "not a dict", {})

    # Unsupported action name
    with pytest.raises(ValueError, match="Unsupported action"):
        execute_action("unknown_action", {}, {})

    # Zero spread percentage should still compute correctly
    payload = {
        "monthly_gross_revenue_usd": 12345,
        "stripe_fx_spread_pct": 0.0,
        "current_payout_frequency": "weekly",
        "average_transaction_size_usd": 200,
    }
    result = execute_action("calculate_fx_spread_leakage", payload, {})
    assert result["leakage"] == 0.0
    assert result["breakdown"]["leakage_usd"] == 0.0