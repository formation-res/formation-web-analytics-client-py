import json
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

from formation_web_analytics_client.transport import send_event
from formation_web_analytics_client.types import AnalyticsError


class TransportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.event = {
            "type": "page_view",
            "site_id": "site",
            "timestamp": "2026-01-01T00:00:00Z",
            "session_id": "session",
            "anonymous_id": "anon",
        }

    @patch("formation_web_analytics_client.transport.urlopen")
    def test_posts_json_payload(self, urlopen: Mock) -> None:
        response = Mock()
        response.status = 202
        urlopen.return_value.__enter__.return_value = response

        send_event(self.event, "https://analytics.example.com/collect")

        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://analytics.example.com/collect")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.headers["Content-type"], "application/json")
        self.assertEqual(json.loads(request.data.decode("utf-8")), self.event)

    @patch("formation_web_analytics_client.transport.urlopen")
    def test_raises_network_error_when_request_fails(self, urlopen: Mock) -> None:
        urlopen.side_effect = URLError("network down")

        with self.assertRaises(AnalyticsError) as context:
            send_event(self.event, "https://analytics.example.com/collect")

        self.assertEqual(context.exception.kind, "network_error")
        self.assertEqual(context.exception.transport, "fetch")

    @patch("formation_web_analytics_client.transport.urlopen")
    def test_raises_http_error_for_non_ok_response(self, urlopen: Mock) -> None:
        urlopen.side_effect = HTTPError(
            url="https://analytics.example.com/collect",
            code=400,
            msg="bad request",
            hdrs=None,
            fp=None,
        )

        with self.assertRaises(AnalyticsError) as context:
            send_event(self.event, "https://analytics.example.com/collect")

        self.assertEqual(context.exception.kind, "http_error")
        self.assertEqual(context.exception.transport, "fetch")
        self.assertEqual(context.exception.status, 400)
