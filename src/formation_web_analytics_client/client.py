from __future__ import annotations

import logging
import re
import uuid
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping, MutableMapping, Optional
from urllib.parse import urlparse

from .transport import send_event
from .types import AnalyticsClient, AnalyticsConfig, AnalyticsError, EventPayload, OutboundEvent

LOGGER = logging.getLogger(__name__)
IDENTIFIER_PATTERN = re.compile(r"^[a-zA-Z0-9_.:-]{1,128}$")


@dataclass
class _State:
    anonymous_id: str
    session_id: str
    user_id: Optional[str] = None
    context: MutableMapping[str, Any] = field(default_factory=dict)


class _AnalyticsClientImpl:
    def __init__(self, config: AnalyticsConfig) -> None:
        self._config = _resolve_config(config)
        self._state = _State(
            anonymous_id=_generate_id(),
            session_id=_generate_id(),
        )

        if self._config.auto_pageviews:
            self.page()

    def page(self, payload: Optional[Mapping[str, Any]] = None) -> None:
        self._track(_page_event(self._config, self._state, payload))

    def event(self, event_type: str, payload: Optional[Mapping[str, Any]] = None) -> None:
        event = _custom_event(self._config, self._state, event_type, payload)
        if not _assert_valid_event_type(self._config, event):
            return
        self._track(event)

    def identify(self, user_id: str, payload: Optional[Mapping[str, Any]] = None) -> None:
        normalized_user_id = user_id.strip()
        if not normalized_user_id:
            _report_configuration_error(
                self._config,
                _identify_event(self._config, self._state, user_id, payload),
                "identify requires a non-empty user id",
            )
            return

        self._state.user_id = normalized_user_id
        self._track(_identify_event(self._config, self._state, normalized_user_id, payload))

    def set_context(self, payload: Mapping[str, Any]) -> None:
        self._state.context = {
            **self._state.context,
            **dict(payload),
        }

    setContext = set_context

    def _track(self, event: OutboundEvent) -> None:
        try:
            send_event(
                event,
                self._config.endpoint,
                debug=self._config.debug,
            )
        except Exception as error:
            analytics_error = _coerce_analytics_error(event, error)
            _report_error(self._config, analytics_error)
            if self._config.debug:
                LOGGER.warning("[formation-analytics] failed to send event: %s", error)


def create_analytics(
    config: Optional[AnalyticsConfig] = None,
    /,
    **kwargs: Any,
) -> AnalyticsClient:
    if config is not None and kwargs:
        raise TypeError("Pass either an AnalyticsConfig instance or keyword arguments, not both")

    if config is None:
        config = AnalyticsConfig(**kwargs)

    return _AnalyticsClientImpl(config)


createAnalytics = create_analytics


def _page_event(
    config: AnalyticsConfig,
    state: _State,
    payload: Optional[Mapping[str, Any]] = None,
) -> OutboundEvent:
    return _base_event(config, state, "page_view", payload)


def _custom_event(
    config: AnalyticsConfig,
    state: _State,
    event_type: str,
    payload: Optional[Mapping[str, Any]] = None,
) -> OutboundEvent:
    return _base_event(config, state, event_type, payload)


def _base_event(
    config: AnalyticsConfig,
    state: _State,
    event_type: str,
    payload: Optional[Mapping[str, Any]] = None,
) -> OutboundEvent:
    event: OutboundEvent = {
        "type": event_type,
        "site_id": config.site_id,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "session_id": state.session_id,
        "anonymous_id": state.anonymous_id,
        "user_id": state.user_id,
        "payload": {
            **config.default_payload,
            **state.context,
            **dict(payload or {}),
        },
    }
    event.update(_capture_page_context(config))
    return event


def _identify_event(
    config: AnalyticsConfig,
    state: _State,
    user_id: str,
    payload: Optional[Mapping[str, Any]] = None,
) -> OutboundEvent:
    return _custom_event(
        config,
        state,
        "identify",
        {
            **dict(payload or {}),
            "identified_user_id": user_id,
        },
    )


def _capture_page_context(config: AnalyticsConfig) -> dict[str, Any]:
    provider = config.page_context_provider
    if provider is None:
        return {}

    context = dict(provider())
    captured: dict[str, Any] = {}
    for key in ("url", "path", "referrer", "title"):
        value = context.get(key)
        if value is not None:
            captured[key] = value
    return captured


def _generate_id() -> str:
    return str(uuid.uuid4())


def _resolve_config(config: AnalyticsConfig) -> AnalyticsConfig:
    _validate_config(config)
    return AnalyticsConfig(
        endpoint=config.endpoint,
        site_id=config.site_id.strip(),
        auto_pageviews=config.auto_pageviews,
        debug=config.debug,
        default_payload=deepcopy(dict(config.default_payload)),
        on_error=config.on_error,
        page_context_provider=config.page_context_provider,
    )


def _validate_config(config: AnalyticsConfig) -> None:
    problems = []

    if not IDENTIFIER_PATTERN.match(config.site_id.strip()):
        problems.append("siteId must match /^[a-zA-Z0-9_.:-]{1,128}$/")

    parsed = urlparse(config.endpoint)
    if not parsed.scheme or not parsed.netloc:
        problems.append("endpoint must be a valid absolute URL")
    elif parsed.scheme not in {"http", "https"}:
        problems.append("endpoint must use http or https")

    if problems:
        raise ValueError(f"Invalid analytics config: {'; '.join(problems)}")


def _assert_valid_event_type(config: AnalyticsConfig, event: OutboundEvent) -> bool:
    if IDENTIFIER_PATTERN.match(str(event["type"]).strip()):
        return True

    _report_configuration_error(
        config,
        event,
        "event type must match /^[a-zA-Z0-9_.:-]{1,128}$/",
    )
    return False


def _report_configuration_error(
    config: AnalyticsConfig,
    event: OutboundEvent,
    message: str,
) -> None:
    _report_error(
        config,
        AnalyticsError(
            message,
            kind="configuration_error",
            transport="client",
            event=event,
        ),
    )


def _report_error(config: AnalyticsConfig, error: AnalyticsError) -> None:
    if config.on_error is not None:
        config.on_error(error)


def _coerce_analytics_error(event: OutboundEvent, error: Exception) -> AnalyticsError:
    if isinstance(error, AnalyticsError):
        return error

    return AnalyticsError(
        str(error) or "Analytics request failed",
        kind="network_error",
        transport="fetch",
        event=event,
        cause=error,
    )
