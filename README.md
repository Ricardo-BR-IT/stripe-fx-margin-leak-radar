# Stripe FX Margin Leak Radar (STRIPE)

Instantly quantify the exact dollar amount lost to Stripe's default FX spread vs. optimal payout timing. Recover an average of 1.8% of gross revenue by optimizing currency conversion windows and payout batching.

- **Live Cloud Console & OAuth Install:** https://www.cronorio.com.br/platform-hub/apps/stripe/stripe-fx-margin-leak-radar
- **REST Execution Endpoint:** `https://www.cronorio.com.br/platform-hub/api/stripe/stripe-fx-margin-leak-radar/execute`
- **Webhook Receiver:** `https://www.cronorio.com.br/platform-hub/webhooks/stripe/stripe-fx-margin-leak-radar`
- **Commercial License (Stripe / PIX):** https://www.cronorio.com.br/venture-studio/apps/stripe-fx-margin-leak-radar/checkout.php?plan=Pro&amount=79

## Run Tests Locally
```bash
pytest test_handler.py -v
```
