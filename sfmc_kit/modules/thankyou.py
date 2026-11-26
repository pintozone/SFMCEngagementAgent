"""Email-click thank-you CloudPage: market/language-driven copy, click capture into a DE, friendly errors.

Objects (all reusable across campaigns; the email passes Campaign):
* CK_TY_Content   - copy per Market + Language (Market "*" = any market; IsMarketDefault = Y marks a market's default)
* CK_TY_Responses - one row per SubscriberKey + Campaign, with click count and first/last click dates
* CK_TY_ErrorLog  - insert failures (the visitor sees friendly copy instead)
* CK_TY_PageBlock - the page body (HTML block); the CloudPage holds only ContentBlockByKey("CK_TY_PageBlock")
"""
from __future__ import annotations

import html as htmlmod
import re
from pathlib import Path

from ..config import PROJECT_ROOT
from .data_extensions import DESpec, FieldSpec

CONTENT_DE = "CK_TY_Content"
RESPONSES_DE = "CK_TY_Responses"
ERRORS_DE = "CK_TY_ErrorLog"
PAGE_BLOCK = "CK_TY_PageBlock"
PREVIEW_FLAG = "CK_TY_Preview"     # attribute that makes the page skip the write (used by server-side verification)
FOLDER = "CampaignKit/ThankYou"
TEMPLATE = PROJECT_ROOT / "templates" / "cloudpages" / "thank_you.html"


def content_spec() -> DESpec:
    F = FieldSpec
    return DESpec(CONTENT_DE, CONTENT_DE, folder=FOLDER, description="Thank-you page copy per market and language", fields=[
        F("Market", "Text", 10, pk=True), F("Language", "Text", 10, pk=True), F("IsMarketDefault", "Text", 1),
        F("HtmlLang", "Text", 10), F("Dir", "Text", 3),
        F("Headline", "Text", 200), F("Body", "Text", 1000), F("CtaText", "Text", 100), F("CtaUrl", "Text", 500),
        F("ErrorHeadline", "Text", 200), F("ErrorBody", "Text", 1000),
        F("InvalidHeadline", "Text", 200), F("InvalidBody", "Text", 1000)])


def responses_spec() -> DESpec:
    F = FieldSpec
    return DESpec(RESPONSES_DE, RESPONSES_DE, folder=FOLDER, sendable=True,
                  description="Thank-you page clicks: one row per subscriber and campaign", fields=[
        F("SubscriberKey", "Text", 254, pk=True), F("Campaign", "Text", 50, pk=True), F("Market", "Text", 10),
        F("Language", "Text", 10), F("FirstName", "Text", 50), F("ClickCount", "Number"),
        F("FirstClickedDate", "Date"), F("LastClickedDate", "Date"), F("JobID", "Text", 50), F("Source", "Text", 20)])


def errors_spec() -> DESpec:
    F = FieldSpec
    return DESpec(ERRORS_DE, ERRORS_DE, folder=FOLDER, description="Thank-you page write failures", fields=[
        F("LogID", "Text", 36, pk=True), F("SubscriberKey", "Text", 254), F("Campaign", "Text", 50),
        F("Market", "Text", 10), F("Language", "Text", 10), F("ErrorMessage", "Text", 500), F("CreatedDate", "Date")])


_COPY = {
    # language: (headline, body, cta, error head, error body, invalid head, invalid body)
    "en": ("Thank you[, FirstName]!", "We've received your response. Our team will be in touch soon.",
           "Explore Aurora", "Sorry, something went wrong",
           "We couldn't save your response just now. Please try again in a few minutes.",
           "This link has expired", "Please use the link in the most recent email you received from us."),
    "da": ("Tak[, FirstName]!", "Vi har modtaget dit svar. Vi kontakter dig snarest.", "Udforsk Aurora",
           "Beklager, noget gik galt", "Vi kunne ikke gemme dit svar lige nu. Prøv igen om et par minutter.",
           "Linket er udløbet", "Brug venligst linket i den seneste e-mail fra os."),
    "sv": ("Tack[, FirstName]!", "Vi har tagit emot ditt svar. Vi hör av oss snart.", "Upptäck Aurora",
           "Något gick fel", "Vi kunde inte spara ditt svar just nu. Försök igen om några minuter.",
           "Länken har gått ut", "Använd länken i det senaste e-postmeddelandet från oss."),
    "de": ("Vielen Dank[, FirstName]!", "Wir haben Ihre Antwort erhalten und melden uns in Kürze bei Ihnen.",
           "Aurora entdecken", "Leider ist ein Fehler aufgetreten",
           "Ihre Antwort konnte gerade nicht gespeichert werden. Bitte versuchen Sie es in einigen Minuten erneut.",
           "Dieser Link ist abgelaufen", "Bitte verwenden Sie den Link aus unserer neuesten E-Mail."),
    "fr": ("Merci[, FirstName] !", "Nous avons bien reçu votre réponse. Nous vous recontacterons très bientôt.",
           "Découvrir Aurora", "Un problème est survenu",
           "Nous n'avons pas pu enregistrer votre réponse. Veuillez réessayer dans quelques minutes.",
           "Ce lien a expiré", "Veuillez utiliser le lien de notre e-mail le plus récent."),
}
# market, language, is market default, CTA URL path
_MARKETS = [("GB", "en", "Y", "uk"), ("US", "en", "Y", "us"), ("DK", "da", "Y", "dk"), ("SE", "sv", "Y", "se"),
            ("DE", "de", "Y", "de"), ("FR", "fr", "Y", "fr"), ("CH", "de", "Y", "ch-de"), ("CH", "fr", "N", "ch-fr"),
            ("*", "en", "N", ""), ("*", "da", "N", ""), ("*", "sv", "N", ""), ("*", "de", "N", ""), ("*", "fr", "N", "")]


def seed_content(site: str = "https://www.example.com/aurora") -> list[dict]:
    rows = []
    for market, lang, default, path in _MARKETS:
        h, b, cta, eh, eb, ih, ib = _COPY[lang]
        rows.append({"Market": market, "Language": lang, "IsMarketDefault": default, "HtmlLang": lang, "Dir": "ltr",
                     "Headline": h, "Body": b, "CtaText": cta, "CtaUrl": f"{site}/{path}" if path else site,
                     "ErrorHeadline": eh, "ErrorBody": eb, "InvalidHeadline": ih, "InvalidBody": ib})
    return rows


def render_page(brand: dict | None = None, default_campaign: str = "GENERAL", default_language: str = "en") -> str:
    brand = {"name": "AURORA MOTORS", "primary_color": "#0B3D91", "accent_color": "#00A884", **(brand or {})}
    values = {"content_de": CONTENT_DE, "responses_de": RESPONSES_DE, "errors_de": ERRORS_DE,
              "preview_flag": PREVIEW_FLAG, "default_campaign": default_campaign, "default_language": default_language,
              "footer_text": "Aurora Motors is a fictional brand used for demonstration.",
              **{f"brand_{k}": htmlmod.escape(str(v), quote=True) for k, v in brand.items()}}
    return re.sub(r"\{\{\s*(\w+)\s*\}\}", lambda m: values[m.group(1)], TEMPLATE.read_text())


def page_stub() -> str:
    return f'%%=ContentBlockByKey("{PAGE_BLOCK}")=%%'


def email_link(page_id: int | str, campaign: str) -> str:
    """AMPscript for an email button/link. Single quotes because it sits inside href="..."."""
    return ("%%=RedirectTo(CloudPagesURL(" + str(page_id) + ", 'SubscriberKey', _subscriberkey, "
            "'FirstName', AttributeValue('FirstName'), 'Market', AttributeValue('Market'), "
            "'Language', AttributeValue('Language'), 'Campaign', '" + campaign + "'))=%%")


def expected_copy(content: list[dict], market: str, lang: str, default_language: str = "en") -> tuple[dict | None, str]:
    """Python mirror of the page's fallback chain (for tests and verification)."""
    market = (market or "").strip().upper()
    lang = (lang or "").strip().lower()
    market = market if re.fullmatch(r"[A-Z]{2}", market) else ""
    lang = lang if re.fullmatch(r"[a-z]{2}", lang) else ""
    find = lambda pred: next((r for r in content if pred(r)), None)  # noqa: E731
    for label, pred in (
            ("market+language", lambda r: r["Market"] == market and r["Language"] == lang),
            ("market default", lambda r: r["Market"] == market and r["IsMarketDefault"] == "Y"),
            ("language default", lambda r: r["Market"] == "*" and r["Language"] == lang),
            ("global default", lambda r: r["Market"] == "*" and r["Language"] == default_language)):
        hit = find(pred)
        if hit:
            return hit, label
    return None, "built-in"


# ------------------------------------------------------------------------------------------ sample email
SAMPLE_EMAIL = "CK_TY_EM_Sample"
SAMPLE_DE = "CK_TY_SampleAudience"
PLACEHOLDER_URL = "https://www.example.com/aurora/thank-you-page-not-published-yet"


def sample_audience_spec() -> DESpec:
    F = FieldSpec
    return DESpec(SAMPLE_DE, SAMPLE_DE, sendable=True, folder=FOLDER,
                  description="Sample sendable audience for the thank-you page email (example.com addresses)", fields=[
        F("SubscriberKey", "Text", 50, pk=True), F("EmailAddress", "EmailAddress", required=True),
        F("FirstName", "Text", 50), F("Market", "Text", 10), F("Language", "Text", 10)])


def sample_audience_rows() -> list[dict]:
    people = [("Emma", "GB", "en"), ("Mads", "DK", "da"), ("Elsa", "SE", "sv"), ("Jonas", "DE", "de"),
              ("Chloé", "FR", "fr"), ("Luca", "CH", "fr"), ("Noah", "US", "en"), ("Aiko", "JP", "")]
    return [{"SubscriberKey": f"TY-SAMPLE-{i:02d}", "EmailAddress": f"{fn.lower().replace('é', 'e')}.ty@example.com",
             "FirstName": fn, "Market": m, "Language": l} for i, (fn, m, l) in enumerate(people, start=1)]


def sample_email_html(page_id: int | str | None, campaign: str, brand: dict | None = None) -> str:
    b = {"name": "AURORA MOTORS", "primary_color": "#0B3D91", "accent_color": "#00A884",
         "website": "https://www.example.com/aurora", **(brand or {})}
    e = {k: htmlmod.escape(str(v), quote=True) for k, v in b.items()}
    href = email_link(page_id, campaign) if page_id else PLACEHOLDER_URL
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e['name']}</title></head>
<body style="margin:0;padding:0;background:#f2f4f7;">
%%[
SET @FirstName = AttributeValue("FirstName")
IF Empty(@FirstName) THEN SET @FirstName = "there" ENDIF
]%%
<div style="display:none;max-height:0;overflow:hidden;">One click tells us you're interested. We'll take it from there.</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f2f4f7;">
  <tr><td align="center" style="padding:24px 0;">
    <table role="presentation" width="600" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:8px;overflow:hidden;font-family:Arial,Helvetica,sans-serif;">
      <tr><td style="background:{e['primary_color']};padding:18px 32px;">
        <a href="{e['website']}" alias="Logo" style="color:#ffffff;text-decoration:none;font-size:20px;font-weight:bold;letter-spacing:2px;">{e['name']}</a>
      </td></tr>
      <tr><td style="padding:32px;">
        <p style="margin:0 0 8px;color:#6b7280;font-size:14px;">Hi %%=v(@FirstName)=%%,</p>
        <h1 style="margin:0 0 12px;color:#111827;font-size:26px;line-height:1.25;">Curious about the all-electric Volt X?</h1>
        <p style="margin:0 0 24px;color:#374151;font-size:16px;line-height:1.6;">Let us know with one click and your local Aurora team will get in touch to arrange a test drive at a time that suits you.</p>
        <table role="presentation" cellpadding="0" cellspacing="0"><tr>
          <td style="background:{e['accent_color']};border-radius:6px;">
            <a href="{href}" alias="TY interested" style="display:inline-block;padding:14px 28px;color:#ffffff;font-weight:bold;text-decoration:none;font-size:16px;">Yes, I'm interested</a>
          </td></tr></table>
        <p style="margin:24px 0 0;color:#6b7280;font-size:13px;">No forms to fill in. We'll use the details we already have.</p>
      </td></tr>
      <tr><td style="background:#f9fafb;padding:20px 32px;color:#9ca3af;font-size:11px;line-height:1.6;">
        This email was sent to %%emailaddr%% by %%Member_Busname%%, %%Member_Addr%%, %%Member_City%%, %%Member_State%% %%Member_PostalCode%%.<br>
        <a href="%%profile_center_url%%" alias="Profile center" style="color:#9ca3af;">Update preferences</a> ·
        <a href="%%unsub_center_url%%" alias="Unsubscribe" style="color:#9ca3af;">Unsubscribe</a>
      </td></tr>
    </table>
  </td></tr>
</table>
</body>
</html>"""
