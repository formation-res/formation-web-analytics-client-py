import unittest
from unittest.mock import Mock, patch

from formation_web_analytics_client import AnalyticsConfig, AnalyticsError, create_analytics


class AnalyticsClientTests(unittest.TestCase):
    def setUp(self) -> None:
        self.page_context = {
            "url": "https://example.com/pricing?plan=pro",
            "path": "/pricing?plan=pro",
            "title": "Pricing",
            "referrer": "https://google.com",
        }

    def create_config(self, **overrides: object) -> AnalyticsConfig:
        config = AnalyticsConfig(
            endpoint="https://analytics.example.com/collect",
            site_id="marketing-site",
            auto_pageviews=False,
            page_context_provider=lambda: dict(self.page_context),
        )
        for key, value in overrides.items():
            setattr(config, key, value)
        return config

    @patch("formation_web_analytics_client.client.send_event")
    def test_persists_anonymous_and_session_ids(self, send_event: Mock) -> None:
        client = create_analytics(self.create_config())

        client.event("cta_click")

        first_event = send_event.call_args.args[0]
        self.assertIsInstance(first_event["anonymous_id"], str)
        self.assertIsInstance(first_event["session_id"], str)

        client.event("checkout_started")

        second_event = send_event.call_args.args[0]
        self.assertEqual(first_event["anonymous_id"], second_event["anonymous_id"])
        self.assertEqual(first_event["session_id"], second_event["session_id"])

    @patch("formation_web_analytics_client.client.send_event")
    def test_builds_page_view_events_from_context(self, send_event: Mock) -> None:
        client = create_analytics(self.create_config())

        client.page({"utm_source": "google"})

        body = send_event.call_args.args[0]
        self.assertEqual(body["type"], "page_view")
        self.assertEqual(body["path"], "/pricing?plan=pro")
        self.assertEqual(body["title"], "Pricing")
        self.assertEqual(body["referrer"], "https://google.com")
        self.assertEqual(body["payload"]["utm_source"], "google")

    @patch("formation_web_analytics_client.client.send_event")
    def test_propagates_identified_user_ids_to_future_events(self, send_event: Mock) -> None:
        client = create_analytics(self.create_config())

        client.identify("user-123", {"plan": "pro"})
        client.event("checkout_started")

        identify_call = send_event.call_args_list[0].args[0]
        event_call = send_event.call_args_list[1].args[0]
        self.assertEqual(identify_call["type"], "identify")
        self.assertEqual(event_call["user_id"], "user-123")

    @patch("formation_web_analytics_client.client.send_event")
    def test_includes_context_on_custom_events(self, send_event: Mock) -> None:
        client = create_analytics(self.create_config())

        client.event("checkout_started", {"step": "shipping"})

        body = send_event.call_args.args[0]
        self.assertEqual(body["url"], "https://example.com/pricing?plan=pro")
        self.assertEqual(body["path"], "/pricing?plan=pro")
        self.assertEqual(body["title"], "Pricing")
        self.assertEqual(body["referrer"], "https://google.com")

    @patch("formation_web_analytics_client.client.send_event")
    def test_merges_default_payload_context_and_event_payload_in_order(self, send_event: Mock) -> None:
        client = create_analytics(
            self.create_config(
                default_payload={
                    "locale": "en",
                    "plan": "free",
                }
            )
        )

        client.set_context(
            {
                "plan": "pro",
                "app_version": "1.0.0",
            }
        )
        client.event(
            "checkout_started",
            {
                "plan": "enterprise",
                "cta": "hero",
            },
        )

        body = send_event.call_args.args[0]
        self.assertEqual(
            body["payload"],
            {
                "locale": "en",
                "plan": "enterprise",
                "app_version": "1.0.0",
                "cta": "hero",
            },
        )

    def test_fails_fast_on_invalid_config(self) -> None:
        with self.assertRaisesRegex(ValueError, "Invalid analytics config"):
            create_analytics(
                AnalyticsConfig(
                    endpoint="not-a-url",
                    site_id="",
                )
            )

    @patch("formation_web_analytics_client.client.send_event")
    def test_reports_invalid_event_names_without_sending(self, send_event: Mock) -> None:
        errors = []
        client = create_analytics(self.create_config(on_error=errors.append))

        client.event("bad event name")

        send_event.assert_not_called()
        self.assertEqual(errors[0].kind, "configuration_error")
        self.assertEqual(errors[0].event["type"], "bad event name")

    @patch("formation_web_analytics_client.client.send_event")
    def test_reports_invalid_identify_calls_without_sending(self, send_event: Mock) -> None:
        errors = []
        client = create_analytics(self.create_config(on_error=errors.append))

        client.identify("   ")

        send_event.assert_not_called()
        self.assertEqual(errors[0].kind, "configuration_error")

    @patch("formation_web_analytics_client.client.send_event")
    def test_reports_transport_failures_through_on_error(self, send_event: Mock) -> None:
        event = {
            "type": "checkout_started",
            "site_id": "marketing-site",
            "timestamp": "2026-01-01T00:00:00Z",
            "session_id": "session",
            "anonymous_id": "anon",
        }
        send_event.side_effect = AnalyticsError(
            "Analytics request failed with status 500",
            kind="http_error",
            transport="fetch",
            event=event,
            status=500,
        )
        errors = []
        client = create_analytics(self.create_config(on_error=errors.append))

        client.event("checkout_started")

        self.assertEqual(errors[0].kind, "http_error")
        self.assertEqual(errors[0].transport, "fetch")
        self.assertEqual(errors[0].status, 500)
        self.assertEqual(errors[0].event["type"], "checkout_started")

    @patch("formation_web_analytics_client.client.send_event")
    def test_auto_pageviews_send_one_initial_page_view(self, send_event: Mock) -> None:
        create_analytics(self.create_config(auto_pageviews=True))

        self.assertEqual(send_event.call_count, 1)
        self.assertEqual(send_event.call_args.args[0]["type"], "page_view")
