"""Thank-you CloudPage: setup in the tenant and server-side verification of the copy fallbacks."""
from __future__ import annotations

import html as htmlmod
import re
from typing import Any, Callable

from .client.base import Backend
from .client.rest import SFMCError
from .modules import thankyou as ty
from .modules.assets import EmailSpec
from .modules.data_extensions import DESpec, FieldSpec

HARNESS_DE = "CK_TY_VerifyCases"
HARNESS_EMAIL = "CK_TY_VerifyHarness"

# FirstName doubles as the row identity in server-side previews (must be unique and visible in the headline)
CASES = [("Case01", "DK", "da"), ("Case02", "CH", "fr"), ("Case03", "CH", ""), ("Case04", "SE", "x1"),
         ("Case05", "JP", "en"), ("Case06", "JP", "de"), ("Case07", "ZZ", "pt"), ("Case08", "dk", "DA"),
         ("Case09", "", ""), ("Case10 <b>x</b>", "GB", "en")]


def setup(be: Backend, brand: dict | None = None, reseed: bool = False, log: Callable[[str], None] = print) -> dict:
    out = {}
    for spec in (ty.content_spec(), ty.responses_spec(), ty.errors_spec()):
        _, created = be.ensure_de(spec)
        out[spec.key] = "created" if created else "exists"
        log(f"  ✓ DE {spec.key} ({out[spec.key]})")
    existing = be.read_rows(ty.CONTENT_DE, max_rows=1000)
    seed = ty.seed_content()
    if reseed or not existing:
        be.upsert_rows(ty.CONTENT_DE, seed, ["Market", "Language"])
        log(f"  ✓ copy loaded: {len(seed)} market/language rows")
    else:
        log(f"  · copy left as is ({len(existing)} rows; use --reseed to reload the defaults)")
    res = be.upsert_block(ty.PAGE_BLOCK, ty.PAGE_BLOCK, ty.render_page(brand), ty.FOLDER)
    log(f"  ✓ page body {ty.PAGE_BLOCK} ({'created' if res['created'] else 'updated'})")
    return out


def verify(be: Backend, log: Callable[[str], None] = print, keep: bool = False) -> list[dict]:
    """Render the page's AMPscript server-side for each market/language case and compare the chosen copy.
    Uses a temporary sendable DE + email (page logic with RequestParameter read from attributes and the write
    skipped via the preview flag). Live only; cleans up unless keep=True."""
    if be.mode != "live":
        raise SFMCError("verify renders on SFMC; run it with --mode live")
    content = be.read_rows(ty.CONTENT_DE, max_rows=1000)
    F = FieldSpec
    spec = DESpec(HARNESS_DE, HARNESS_DE, sendable=True, folder=ty.FOLDER, description="temporary: thank-you page checks",
                  fields=[F("SubscriberKey", "Text", 50, pk=True), F("EmailAddress", "EmailAddress", required=True),
                          F("FirstName", "Text", 50), F("Market", "Text", 10), F("Language", "Text", 10),
                          F("Campaign", "Text", 50), F(ty.PREVIEW_FLAG, "Text", 1)])
    html = ty.render_page().replace("RequestParameter(", "AttributeValue(")   # email context has no URL parameters
    created = []
    try:
        if be.get_de(HARNESS_DE):
            be.delete_de(HARNESS_DE)
        be.create_de(spec); created.append("de")
        rows = [{"SubscriberKey": f"TY-VERIFY-{i:02d}", "EmailAddress": f"ty.verify{i:02d}@example.com",
                 "FirstName": fn, "Market": m, "Language": l, "Campaign": "VERIFY", ty.PREVIEW_FLAG: "1"}
                for i, (fn, m, l) in enumerate(CASES, start=1)]
        be.upsert_rows(HARNESS_DE, rows, ["SubscriberKey"])
        res = be.upsert_email(EmailSpec(HARNESS_EMAIL, HARNESS_EMAIL, "verify", "", html, ty.FOLDER)); created.append(("email", res["id"]))
        raw = be.read_rows(HARNESS_DE)
        rendered = be.preview_rows(HARNESS_EMAIL, HARNESS_DE, raw)  # type: ignore[attr-defined]
        results = []
        for pos, r in enumerate(raw):
            exp_row, exp_label = ty.expected_copy(content, r.get("Market") or "", r.get("Language") or "")
            got = rendered.get(pos, "")
            status = re.search(r'data-status="([^"]*)"', got)
            copy = re.search(r'data-copy="([^"]*)"', got)
            h1 = re.search(r"<h1>(.*?)</h1>", got, re.S)
            headline = htmlmod.unescape(h1.group(1).strip()) if h1 else ""
            fn = r.get("FirstName") or ""
            want = (exp_row["Headline"] if exp_row else "Thank you[, FirstName]!").replace("[, FirstName]", f", {fn}") \
                .replace("[FirstName]", fn)
            escaped = "<b>" not in got.split("<h1>")[-1].split("</h1>")[0] if "<b>" in fn else True
            ok = bool(got) and status and status.group(1) == "preview" and copy and copy.group(1) == exp_label \
                and headline == want and escaped
            results.append({"case": fn, "market": r.get("Market"), "language": r.get("Language"),
                            "expected": f"{exp_label}: {want}", "got": f"{copy.group(1) if copy else '?'}: {headline}",
                            "status": "ok" if ok else ("no render" if not got else "MISMATCH")})
        return results
    finally:
        if not keep:
            for item in reversed(created):
                try:
                    if item == "de":
                        be.delete_de(HARNESS_DE)
                    else:
                        be.delete_asset(item[1])
                except SFMCError as e:
                    log(f"  ! cleanup: {e}")


def build_sample(be: Backend, page_id: int | str | None, campaign: str, log: Callable[[str], None] = print) -> dict:
    """Sample sendable audience (example.com) + an email whose button opens the thank-you page."""
    spec = ty.sample_audience_spec()
    _, created = be.ensure_de(spec)
    be.upsert_rows(ty.SAMPLE_DE, ty.sample_audience_rows(), ["SubscriberKey"])
    log(f"  ✓ DE {ty.SAMPLE_DE} ({'created' if created else 'exists'}, {len(ty.sample_audience_rows())} sample subscribers)")
    html = ty.sample_email_html(page_id, campaign)
    res = be.upsert_email(EmailSpec(ty.SAMPLE_EMAIL, "Thank-you page sample", "%%=v(@FirstName)=%%, want a Volt X test drive?",
                                    "One click tells us you're interested. We'll take it from there.", html, ty.FOLDER))
    log(f"  ✓ email {ty.SAMPLE_EMAIL} ({'created' if res['created'] else 'updated'}; button → "
        f"{'CloudPage ' + str(page_id) if page_id else 'placeholder URL until the page ID is set'})")
    return {"email": res, "html": html}
