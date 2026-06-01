from formation_web_analytics_client import create_analytics


analytics = create_analytics(
    endpoint="https://analytics.example.com/collect",
    site_id="marketing-site",
    auto_pageviews=False,
    page_context_provider=lambda: {
        "url": "https://example.com/pricing?plan=pro",
        "path": "/pricing?plan=pro",
        "title": "Pricing",
        "referrer": "https://google.com",
    },
)

analytics.identify("user-123", {"plan": "pro"})
analytics.event("checkout_started", {"step": "shipping"})
