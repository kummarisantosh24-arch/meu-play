# Meu Tube Premium subscriptions

The existing Flask app now handles memberships using the current SQLite database. `init_db()` creates `premium_orders` and `premium_payments` without dropping or rewriting existing tables. The server activates a membership only after Razorpay's payment signature is valid and an authenticated Razorpay API lookup reports a captured INR payment with the matching order and exact amount. Signed `payment.captured` webhooks are independently checked and reconciled; signed `payment.failed` webhooks mark pending orders failed.

Ad slots use the existing campaign review data: only campaigns marked both paid and approved, within their scheduled dates, can be shown. The server chooses no ad for an active Premium account, including on the home/search/watch routes, mini videos and pages using shared navigation. No ad is fabricated when there is no eligible campaign.

## Razorpay test setup on Render

Set these Render environment variables; never add credentials to source files:

- `MEUTUBE_RAZORPAY_TEST_MODE=1`
- `MEUTUBE_RAZORPAY_KEY_ID` — Razorpay test Key ID (starts with `rzp_test_`)
- `MEUTUBE_RAZORPAY_KEY_SECRET` — test Key Secret
- `MEUTUBE_RAZORPAY_WEBHOOK_SECRET` — a webhook secret configured in the Razorpay test dashboard

Configure the Razorpay webhook URL as `https://<your-site-host>/premium/webhook` and subscribe to `payment.captured` and `payment.failed`. Use Razorpay's test-mode checkout credentials and test payment instruments from its official documentation. The website displays the public Key ID in Checkout; the Key Secret and webhook secret remain server-only.

The plan amounts are server-defined: monthly 4900 paise, two months 9900 paise, and three months 10100 paise. Keep test mode enabled for deployment checks. Before accepting real payments, explicitly set `MEUTUBE_RAZORPAY_TEST_MODE=0`, configure matching live credentials and a live webhook secret, and test that production configuration separately.

## Changed files

- `app.py` — additive SQLite schema, payment order/verification/webhook routes, persistent subscription status and template context.
- `templates/premium.html` — responsive pricing and Razorpay Checkout.
- `templates/premium_success.html` and `templates/premium_failure.html` — verified outcome pages.
- `templates/profile.html` — Premium badge and membership / renewal section.
- `templates/_navigation.html` — Premium navigation link.
- `templates/_ad_slot.html` — shared, server-gated placement for eligible campaigns.
- `render.yaml` — names of the Razorpay environment variables (values remain private).
- `tests/test_premium.py` — payment, plan, webhook and renewal tests.
