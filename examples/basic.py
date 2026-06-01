from formation_web_analytics_client import create_analytics


analytics = create_analytics(
    endpoint="https://analytics.example.com/collect",
    site_id="marketing-site",
    auto_pageviews=False,
)

analytics.page()
analytics.event("cta_click", {"label": "hero-demo-button"})
