"""Search-engine basics for the public website: robots.txt, sitemap.xml, and the home page's title, description,
preview tags, school details (schema.org) and a plain-text copy of the page for crawlers that don't run scripts.
Portal pages get noindex."""
import json
import time
from datetime import date
from html import escape

from sqlalchemy import select
from sqlalchemy.orm import Session

PUBLIC_PATHS = {"": 1.0, "apply": 0.8}  # path -> sitemap priority
_cache: dict[str, tuple[float, str]] = {}


def robots(base: str) -> str:
    return "\n".join([
        "User-agent: *",
        "Allow: /$",
        "Allow: /apply",
        "Allow: /assets/",
        "Allow: /logo.svg",
        "Allow: /icon-512.png",
        "Disallow: /api/",
        "Disallow: /login",
        "Disallow: /register",
        "Disallow: /activate",
        "Disallow: /forgot-password",
        "Disallow: /verify",
        "Disallow: /apply/status",
        "",
        f"Sitemap: {base}/sitemap.xml",
        "",
    ])


def sitemap(base: str) -> str:
    today = date.today().isoformat()
    urls = "".join(f"<url><loc>{escape(base)}/{p}</loc><lastmod>{today}</lastmod><changefreq>weekly</changefreq>"
                   f"<priority>{pr}</priority></url>" for p, pr in PUBLIC_PATHS.items())
    return f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'


def _school(db: Session) -> dict:
    from .models import Grade, SchoolProfile, TransportRoute
    sp = db.scalar(select(SchoolProfile))
    name = (sp.name if sp else "") or "Margadarsi High School"
    village = (sp.village if sp else "") or "Bantumilli"
    district = (sp.district if sp else "") or "Krishna"
    state = (sp.state if sp else "") or "Andhra Pradesh"
    grades = [g.name for g in db.scalars(select(Grade).where(Grade.is_archived.is_(False)).order_by(Grade.order))]
    villages = []
    for r in db.scalars(select(TransportRoute).where(TransportRoute.status == "active", TransportRoute.is_archived.is_(False))):
        for rs in r.stops:
            if rs.stop and not rs.is_archived and rs.stop.name not in villages:
                villages.append(rs.stop.name)
    return {"name": name, "village": village, "mandal": (sp.mandal if sp else "") or village, "district": district, "state": state,
            "pincode": (sp.pincode if sp else "") or "", "phone": (sp.phone if sp else "") or "", "email": (sp.email if sp else "") or "",
            "board": (sp.board if sp else "") or "Andhra Pradesh State Board", "about": (sp.about if sp else "") or "",
            "address": (sp.address if sp else "") or f"{village}, {district} District, {state}",
            "grades": grades, "villages": villages[:40]}


def _head(s: dict, base: str, path: str, title: str, desc: str) -> str:
    url = f"{base}/{path}"
    ld = {
        "@context": "https://schema.org", "@type": ["School", "EducationalOrganization"], "name": s["name"],
        "alternateName": f"{s['name']}, {s['village']}", "url": f"{base}/", "logo": f"{base}/icon-512.png",
        "image": f"{base}/icon-512.png", "telephone": s["phone"] or None, "email": s["email"] or None,
        "description": desc,
        "address": {"@type": "PostalAddress", "streetAddress": s["address"], "addressLocality": s["village"],
                    "addressRegion": s["state"], "postalCode": s["pincode"] or None, "addressCountry": "IN"},
        "areaServed": [s["village"], f"{s['district']} District"] + s["villages"][:10],
    }
    ld = {k: v for k, v in ld.items() if v}
    ld["address"] = {k: v for k, v in ld["address"].items() if v}
    e = escape
    ld_json = json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")
    return (f'<meta name="description" content="{e(desc)}" />'
            f'<link rel="canonical" href="{e(url)}" />'
            f'<meta name="robots" content="index, follow" />'
            f'<meta property="og:type" content="website" /><meta property="og:site_name" content="{e(s["name"])}" />'
            f'<meta property="og:title" content="{e(title)}" /><meta property="og:description" content="{e(desc)}" />'
            f'<meta property="og:url" content="{e(url)}" /><meta property="og:image" content="{e(base)}/icon-512.png" />'
            f'<meta property="og:locale" content="en_IN" />'
            f'<meta name="twitter:card" content="summary" /><meta name="twitter:title" content="{e(title)}" />'
            f'<meta name="twitter:description" content="{e(desc)}" />'
            f'<script type="application/ld+json">{ld_json}</script>')


def _body(s: dict) -> str:
    e = escape
    classes = f"{s['grades'][0]} to {s['grades'][-1]}" if s["grades"] else "LKG to Class 10"
    villages = ", ".join(s["villages"])
    return f"""<main id="seo-static" style="max-width:860px;margin:0 auto;padding:24px;font-family:system-ui,sans-serif;line-height:1.6">
<h1>{e(s['name'])}, {e(s['village'])}</h1>
<p>{e(s['name'])} is a school in {e(s['village'])}, {e(s['mandal'])} Mandal, {e(s['district'])} District, {e(s['state'])}, teaching {e(classes)} under the {e(s['board'])}.</p>
{f"<p>{e(s['about'])}</p>" if s['about'] else ""}
<h2>Academics</h2><p>Classes {e(classes)}, with A and B sections, a daily timetable from 8:00 AM, regular formative and summative exams, online tests and a library.</p>
<h2>IIT Foundation from 2027-28</h2><p>Free foundation classes for every Class 6 student. A selection exam at the end of Class 6 (Maths, Physics, Chemistry, 300 marks) opens separate IIT sections for Classes 7 to 10, with scholarships of up to 80% on the IIT fee.</p>
<h2>School bus</h2><p>School buses with live GPS tracking for parents{f", covering {e(villages)}" if villages else ""}.</p>
<h2>Admissions</h2><p><a href="/apply">Apply online for admission</a>.</p>
<h2>Contact</h2><p>{e(s['address'])}{f"<br>Phone: {e(s['phone'])}" if s['phone'] else ""}</p>
</main>"""


def render_index(db: Session, index_html: str, base: str, path: str) -> str:
    key = f"{base}|{path}"
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    s = _school(db)
    where = f"{s['village']}, {s['district']} District, {s['state']}"
    if path == "apply":
        title = f"Admissions | {s['name']}, {s['village']}"
        desc = f"Apply online for admission to {s['name']}, {where}. LKG to Class 10, {s['board']}."
    else:
        title = f"{s['name']}, {s['village']} | LKG to Class 10 | {s['district']}, {s['state']}"
        desc = (f"{s['name']} in {where}: LKG to Class 10 under the {s['board']}, IIT Foundation from Class 6, "
                f"school buses with live tracking{', phone ' + s['phone'] if s['phone'] else ''}.")
    html = index_html.replace("<title>", _head(s, base, path, title, desc) + "<title>", 1)
    html = html.replace(html[html.index("<title>"):html.index("</title>") + 8], f"<title>{escape(title)}</title>", 1)
    html = html.replace('<div id="root"></div>', f'<div id="root">{_body(s)}</div>', 1)
    _cache[key] = (time.time(), html)
    return html


def noindex(index_html: str) -> str:
    return index_html.replace("<title>", '<meta name="robots" content="noindex, nofollow" /><title>', 1)
