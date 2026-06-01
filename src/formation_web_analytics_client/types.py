from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Literal, Mapping, MutableMapping, Optional, Protocol, TypedDict

EventPayload = Dict[str, Any]


class PageContext(TypedDict, total=False):
    url: str
    path: str
    referrer: str
    title: str


class OutboundEvent(TypedDict, total=False):
    type: str
    site_id: str
    timestamp: str
    session_id: str
    anonymous_id: str
    user_id: Optional[str]
    url: str
    path: str
    referrer: str
    title: str
    payload: EventPayload


AnalyticsErrorKind = Literal["network_error", "http_error", "configuration_error"]
AnalyticsTransport = Literal["fetch", "client"]


class AnalyticsError(Exception):
    def __init__(
        self,
        message: str,
        *,
        kind: AnalyticsErrorKind,
        transport: AnalyticsTransport,
        event: OutboundEvent,
        status: Optional[int] = None,
        cause: Optional[BaseException] = None,
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.transport = transport
        self.event = event
        self.status = status
        self.cause = cause


class AnalyticsClient(Protocol):
    def page(self, payload: Optional[Mapping[str, Any]] = None) -> None: ...
    def event(self, event_type: str, payload: Optional[Mapping[str, Any]] = None) -> None: ...
    def identify(self, user_id: str, payload: Optional[Mapping[str, Any]] = None) -> None: ...
    def set_context(self, payload: Mapping[str, Any]) -> None: ...


OnError = Callable[[AnalyticsError], None]
PageContextProvider = Callable[[], Mapping[str, Any]]


@dataclass
class AnalyticsConfig:
    endpoint: str
    site_id: str
    auto_pageviews: bool = True
    debug: bool = False
    default_payload: MutableMapping[str, Any] = field(default_factory=dict)
    on_error: Optional[OnError] = None
    page_context_provider: Optional[PageContextProvider] = None
