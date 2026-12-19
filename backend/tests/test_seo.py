def test_robots_sitemap_and_home_tags(client, school, db):
    r = client.get("/robots.txt")
    assert r.status_code == 200 and "Disallow: /api/" in r.text and "Sitemap:" in r.text
    sm = client.get("/sitemap.xml")
    assert sm.status_code == 200 and "<urlset" in sm.text and "/apply" in sm.text
    from app import seo
    page = '<html><head><title>x</title></head><body><div id="root"></div></body></html>'
    html = seo.render_index(db, page, "https://example.test", "")
    assert '"@type": ["School", "EducationalOrganization"]' in html and 'name="description"' in html
    assert "<h1>" in html and "og:title" in html and html.count("<title>") == 1
    assert "noindex" in seo.noindex(page)
    assert client.get("/api/health").headers.get("X-Robots-Tag") == "noindex"
