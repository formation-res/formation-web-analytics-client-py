from __future__ import annotations

import json
import logging
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .types import AnalyticsError, OutboundEvent

LOGGER = logging.getLogger(__name__)


def send_event(event: OutboundEvent, endpoint: str, debug: bool = False) -> None:
    body = json.dumps(event).encode("utf-8")
    request = Request(
        endpoint,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(request) as response:
            status = getattr(response, "status", None) or response.getcode()
            if not 200 <= int(status) < 300:
                raise AnalyticsError(
                    f"Analytics request failed with status {status}",
                    kind="http_error",
                    transport="fetch",
                    event=event,
                    status=int(status),
                )
    except HTTPError as error:
        raise AnalyticsError(
            f"Analytics request failed with status {error.code}",
            kind="http_error",
            transport="fetch",
            event=event,
            status=error.code,
            cause=error,
        ) from error
    except URLError as error:
        raise AnalyticsError(
            "Analytics request failed",
            kind="network_error",
            transport="fetch",
            event=event,
            cause=error,
        ) from error

    if debug:
        LOGGER.debug("[formation-analytics] sent via fetch %s", event)
