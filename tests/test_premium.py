import hashlib
import hmac
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import app
import database
from security import hash_password


class PremiumSubscriptionTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "videos.db"
        self.patches = [
            patch.object(app, "DB_PATH", self.db_path),
            patch.object(app, "BACKUP_DB_PATH", Path(self.temp_dir.name) / "videos_backup.db"),
            patch.object(app, "RECOVERED_DB_PATH", Path(self.temp_dir.name) / "videos_recovered.db"),
            patch.object(database, "PRIMARY_DB", self.db_path),
            patch.object(database, "BACKUP_DB", Path(self.temp_dir.name) / "videos_backup.db"),
            patch.object(database, "RECOVERED_DB", Path(self.temp_dir.name) / "videos_recovered.db"),
            patch.object(database, "CORRUPT_DB", Path(self.temp_dir.name) / "videos.db.corrupt"),
            patch.dict(
                os.environ,
                {
                    "MEUTUBE_RAZORPAY_KEY_ID": "rzp_test_example",
                    "MEUTUBE_RAZORPAY_KEY_SECRET": "test-key-secret",
                    "MEUTUBE_RAZORPAY_WEBHOOK_SECRET": "test-webhook-secret",
                },
            ),
            patch.dict(app.app.config, {"TESTING": True}),
        ]
        for context in self.patches:
            context.start()
            self.addCleanup(context.stop)
        app.init_db()
        with app.get_db() as db:
            self.user_id = db.execute(
                """
                INSERT INTO users (username, email, password_hash)
                VALUES (?, ?, ?)
                """,
                ("premium-test", "premium@example.test", hash_password("test-password")),
            ).lastrowid
            db.execute(
                "INSERT INTO terms_acceptances (user_id, policy_version) VALUES (?, ?)",
                (self.user_id, app.POLICY_VERSION),
            )
        self.client = app.app.test_client()
        self.client.get("/premium")
        with self.client.session_transaction() as session:
            session["user_id"] = self.user_id
            session["accepted_policy_version"] = app.POLICY_VERSION
            self.csrf_token = session["csrf_token"]

    def tearDown(self):
        self.temp_dir.cleanup()

    def _create_order(self, plan_id):
        return self.client.post(
            "/premium/order",
            json={"plan_id": plan_id},
            headers={"X-CSRF-Token": self.csrf_token},
        )

    def _verify_payment(self, local_order_id, gateway_order_id, payment_id, secret="test-key-secret"):
        signature = hmac.new(
            secret.encode(),
            f"{gateway_order_id}|{payment_id}".encode(),
            hashlib.sha256,
        ).hexdigest()
        return self.client.post(
            "/premium/verify",
            json={
                "local_order_id": local_order_id,
                "razorpay_payment_id": payment_id,
                "razorpay_signature": signature,
            },
            headers={"X-CSRF-Token": self.csrf_token},
        )

    def test_plans_render_and_database_migration_preserves_existing_users(self):
        with app.get_db() as db:
            db.execute(
                "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
                ("before-migration", "before@example.test", "existing-hash"),
            )
        app.init_db()
        page = self.client.get("/premium")
        self.assertEqual(page.status_code, 200)
        for text in (b"\xe2\x82\xb949", b"\xe2\x82\xb999", b"\xe2\x82\xb9101", b"\xe2\x82\xb933.67", b"\xe2\x82\xb9147", b"\xe2\x82\xb946"):
            self.assertIn(text, page.data)
        with closing(sqlite3.connect(self.db_path)) as db:
            self.assertEqual(
                db.execute(
                    "SELECT email FROM users WHERE username = 'before-migration'"
                ).fetchone()[0],
                "before@example.test",
            )
            tables = {
                row[0] for row in db.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
        self.assertIn("premium_orders", tables)
        self.assertIn("premium_payments", tables)

    def test_all_plans_create_exact_orders_and_activate_only_captured_payments(self):
        order_counter = 0
        payment_responses = {}

        def razorpay_request(method, path, payload=None):
            nonlocal order_counter
            if method == "POST" and path == "/orders":
                order_counter += 1
                order_id = f"order_test_{order_counter}"
                self.assertEqual(payload["amount"], list(app.PREMIUM_PLANS.values())[order_counter - 1]["amount_paise"])
                return {
                    "id": order_id,
                    "amount": payload["amount"],
                    "currency": "INR",
                }
            if method == "GET" and path.startswith("/payments/"):
                return payment_responses[path.rsplit("/", 1)[-1]]
            self.fail(f"Unexpected Razorpay request: {method} {path}")

        fixed_now = datetime(2026, 11, 5, 12, 0, tzinfo=timezone.utc)
        with patch.object(app, "_utc_now", return_value=fixed_now), patch.object(
            app, "_razorpay_request", side_effect=razorpay_request
        ):
            for index, (plan_id, plan) in enumerate(app.PREMIUM_PLANS.items(), start=1):
                with self.subTest(plan=plan_id):
                    created = self._create_order(plan_id)
                    self.assertEqual(created.status_code, 200)
                    order = created.get_json()
                    self.assertEqual(order["amount"], plan["amount_paise"])
                    payment_id = f"pay_test_{index}"
                    payment_responses[payment_id] = {
                        "id": payment_id,
                        "order_id": order["order_id"],
                        "amount": plan["amount_paise"],
                        "currency": "INR",
                        "status": "captured",
                    }
                    verified = self._verify_payment(
                        order["local_order_id"], order["order_id"], payment_id
                    )
                    self.assertEqual(verified.status_code, 200)
                    self.assertTrue(verified.get_json()["success"])

        with app.get_db() as db:
            purchases = db.execute(
                """
                SELECT plan_id, amount_paise, purchased_at, expires_at
                FROM premium_payments WHERE user_id = ?
                ORDER BY id
                """,
                (self.user_id,),
            ).fetchall()
        self.assertEqual(
            [(row["plan_id"], row["amount_paise"]) for row in purchases],
            [
                (plan_id, plan["amount_paise"])
                for plan_id, plan in app.PREMIUM_PLANS.items()
            ],
        )
        self.assertEqual(
            datetime.fromisoformat(purchases[-1]["expires_at"]),
            fixed_now + timedelta(days=180),
        )
        profile = self.client.get("/profile")
        self.assertIn(b"PREMIUM", profile.data)
        self.assertIn(b"Renew or change plan", profile.data)
        self.client.get("/logout")
        self.client.post(
            "/login",
            data={"email": "premium@example.test", "password": "test-password"},
        )
        self.assertIn(b"PREMIUM", self.client.get("/profile").data)

    def test_invalid_signature_and_uncaptured_payment_do_not_activate(self):
        def create_order(_method, path, payload=None):
            return {"id": "order_test_bad", "amount": payload["amount"], "currency": "INR"}

        with patch.object(app, "_razorpay_request", side_effect=create_order):
            order = self._create_order("monthly").get_json()

        with patch.object(app, "_razorpay_request") as gateway:
            rejected = self.client.post(
                "/premium/verify",
                json={
                    "local_order_id": order["local_order_id"],
                    "razorpay_payment_id": "pay_test_bad",
                    "razorpay_signature": "not-a-valid-signature",
                },
                headers={"X-CSRF-Token": self.csrf_token},
            )
        self.assertEqual(rejected.status_code, 400)
        gateway.assert_not_called()

        gateway_payment = {
            "id": "pay_test_authorized",
            "order_id": order["order_id"],
            "amount": 4900,
            "currency": "INR",
            "status": "authorized",
        }
        with patch.object(app, "_razorpay_request", return_value=gateway_payment):
            rejected = self._verify_payment(
                order["local_order_id"], order["order_id"], "pay_test_authorized"
            )
        self.assertEqual(rejected.status_code, 400)
        with app.get_db() as db:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM premium_payments").fetchone()[0],
                0,
            )

    def test_signed_webhook_confirms_capture_and_is_idempotent(self):
        with patch.object(
            app,
            "_razorpay_request",
            return_value={"id": "order_test_webhook", "amount": 9900, "currency": "INR"},
        ):
            order = self._create_order("two_months").get_json()
        webhook = {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_test_webhook",
                        "order_id": order["order_id"],
                        "status": "captured",
                    }
                }
            },
        }
        raw_body = json.dumps(webhook, separators=(",", ":")).encode()
        signature = hmac.new(
            b"test-webhook-secret", raw_body, hashlib.sha256
        ).hexdigest()
        headers = {"X-Razorpay-Signature": signature, "Content-Type": "application/json"}
        captured_payment = {
            "id": "pay_test_webhook",
            "order_id": order["order_id"],
            "amount": 9900,
            "currency": "INR",
            "status": "captured",
        }
        with patch.object(app, "_razorpay_request", return_value=captured_payment) as gateway:
            response = self.client.post("/premium/webhook", data=raw_body, headers=headers)
            replay = self.client.post("/premium/webhook", data=raw_body, headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(gateway.call_count, 2)
        with app.get_db() as db:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM premium_payments").fetchone()[0],
                1,
            )

        invalid = self.client.post(
            "/premium/webhook",
            data=raw_body,
            headers={"X-Razorpay-Signature": "invalid"},
        )
        self.assertEqual(invalid.status_code, 400)

    def test_paid_approved_campaigns_are_hidden_for_active_premium_members(self):
        with app.get_db() as db:
            db.execute(
                """
                INSERT INTO ad_campaigns
                    (user_id, campaign_name, advertiser_name, category,
                     description, destination_url, contact_email, currency,
                     amount_minor, payment_status, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'paid', 'approved')
                """,
                (
                    self.user_id,
                    "Test sponsor",
                    "Test Advertiser",
                    "other",
                    "A campaign visible to free viewers.",
                    "https://advertiser.example.test/",
                    "ads@example.test",
                    "INR",
                    4900,
                ),
            )
        for path in ("/", "/mini-videos"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"Sponsored", response.data)
            self.assertIn(b"Test sponsor", response.data)

        order_id = "a" * 32
        now = datetime.now(timezone.utc)
        purchase_time = now.isoformat()
        expiry_time = (now + timedelta(days=30)).isoformat()
        with app.get_db() as db:
            db.execute(
                """
                INSERT INTO premium_orders
                    (id, user_id, plan_id, amount_paise, duration_days,
                     razorpay_order_id, payment_id, status, created_at, updated_at)
                VALUES (?, ?, 'monthly', 4900, 30, ?, ?, 'paid', ?, ?)
                """,
                (
                    order_id,
                    self.user_id,
                    "order_verified_member",
                    "pay_verified_member",
                    purchase_time,
                    purchase_time,
                ),
            )
            db.execute(
                """
                INSERT INTO premium_payments
                    (user_id, order_id, razorpay_order_id, payment_id, plan_id,
                     amount_paise, purchased_at, expires_at)
                VALUES (?, ?, ?, ?, 'monthly', 4900, ?, ?)
                """,
                (
                    self.user_id,
                    order_id,
                    "order_verified_member",
                    "pay_verified_member",
                    purchase_time,
                    expiry_time,
                ),
            )

        for path in ("/", "/mini-videos"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertNotIn(b"Sponsored", response.data)
            self.assertNotIn(b"Test sponsor", response.data)


if __name__ == "__main__":
    unittest.main()
