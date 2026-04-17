from pricing_intelligence_dashboard.models import Competitor, ExtractedPricing, ServicePrice


def test_service_price_defaults():
    s = ServicePrice(service_name="Standard", category="standard_inspection")
    assert s.base_price is None
    assert s.price_min is None


def test_extracted_pricing_roundtrip():
    p = ExtractedPricing(
        company_name="Acme",
        services=[
            ServicePrice(
                service_name="Standard",
                category="standard_inspection",
                base_price=400,
            )
        ],
        source_url="https://acme.test/",
        confidence="high",
    )
    j = p.model_dump_json()
    p2 = ExtractedPricing.model_validate_json(j)
    assert p2 == p


def test_competitor_requires_valid_url():
    c = Competitor(company_name="Acme", website="https://acme.test/")
    assert str(c.website).startswith("https://acme.test")
