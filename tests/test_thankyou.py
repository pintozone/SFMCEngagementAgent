import re

from sfmc_kit import devtools as dt
from sfmc_kit import thankyou_service as tys
from sfmc_kit.client.mock import MockBackend
from sfmc_kit.modules import thankyou as ty


def test_page_renders_and_lints():
    html = ty.render_page()
    assert "{{" not in html and dt.lint_ampscript(html).ok
    assert 'Platform.Function.UpsertData("CK_TY_Responses"' in html and "catch (e)" in html
    assert 'LookupRows("CK_TY_Content", "Market", @market, "Language", @lang)' in html
    # no HTML-entity literals inside AMPscript strings (they break when SFMC decodes content)
    amp = "".join(re.findall(r"%%\[(.*?)\]%%", html, re.S))
    assert not re.search(r'"&(amp|lt|gt|quot);"', amp)


def test_copy_fallback_chain():
    c = ty.seed_content()
    assert ty.expected_copy(c, "DK", "da")[1] == "market+language"
    assert ty.expected_copy(c, "dk", "DA")[0]["Language"] == "da"
    row, how = ty.expected_copy(c, "CH", "")
    assert how == "market default" and row["Language"] == "de"
    assert ty.expected_copy(c, "CH", "fr")[0]["Headline"].startswith("Merci")
    assert ty.expected_copy(c, "JP", "de") == (next(r for r in c if r["Market"] == "*" and r["Language"] == "de"), "language default")
    assert ty.expected_copy(c, "ZZ", "pt")[1] == "global default"
    assert ty.expected_copy(c, "<script>", "en'")[1] == "global default"     # invalid input is ignored
    assert ty.expected_copy([], "DK", "da") == (None, "built-in")


def test_email_link_is_attribute_safe():
    link = ty.email_link(4321, "EVLAUNCH")
    assert link.startswith("%%=RedirectTo(CloudPagesURL(4321,") and '"' not in link and "'Campaign', 'EVLAUNCH'" in link


def test_setup_in_mock(tmp_path):
    be = MockBackend(tmp_path / "m.db")
    tys.setup(be, log=lambda s: None)
    assert len(be.read_rows(ty.CONTENT_DE)) == len(ty.seed_content())
    assert be.get_de(ty.RESPONSES_DE)["sendable"] and be.get_de(ty.ERRORS_DE)
    tys.setup(be, log=lambda s: None)   # idempotent
    assert len(be.read_rows(ty.CONTENT_DE)) == len(ty.seed_content())


def test_sample_email():
    placeholder = ty.sample_email_html(None, "TYSAMPLE")
    assert ty.PLACEHOLDER_URL in placeholder and dt.lint_ampscript(placeholder).ok
    linked = ty.sample_email_html(4321, "TYSAMPLE")
    assert "CloudPagesURL(4321," in linked and "'Campaign', 'TYSAMPLE'" in linked and dt.lint_ampscript(linked).ok
    rows = ty.sample_audience_rows()
    assert all(r["EmailAddress"].endswith("@example.com") for r in rows) and len({r["Market"] for r in rows}) >= 6
