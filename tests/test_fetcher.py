from pricing_intelligence_dashboard.agents.fetcher import _discover_pricing_links, _html_to_text


def test_html_to_text_strips_scripts_and_nav():
    html = """
    <html><head><style>.x{}</style></head>
    <body>
      <nav>menu</nav>
      <script>var x = 1;</script>
      <main><h1>Pricing</h1><p>Standard inspection: $400</p></main>
      <footer>© 2026</footer>
    </body></html>
    """
    text = _html_to_text(html)
    assert "Pricing" in text
    assert "Standard inspection: $400" in text
    assert "menu" not in text
    assert "var x" not in text
    assert "© 2026" not in text


def test_discover_pricing_links_keeps_same_host_and_keywords():
    html = """
    <a href="/pricing">See Pricing</a>
    <a href="/about">About</a>
    <a href="https://other.test/pricing">Outside</a>
    <a href="/services">Services</a>
    <a href="/pricing">Dup</a>
    """
    links = _discover_pricing_links(html, "https://acme.test/", limit=5)
    assert "https://acme.test/pricing" in links
    assert "https://acme.test/services" in links
    assert all("other.test" not in l for l in links)
    assert len(links) == 2


def test_discover_pricing_links_respects_limit():
    html = "".join(f'<a href="/pricing-{i}">Pricing {i}</a>' for i in range(10))
    links = _discover_pricing_links(html, "https://acme.test/", limit=3)
    assert len(links) == 3
