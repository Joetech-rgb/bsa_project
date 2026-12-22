import re

from django import template
from django.utils.html import format_html

register = template.Library()

_STYLE = "color:inherit; text-decoration:underline dotted;"


def _dial(raw):
    s = re.sub(r"[^\d+]", "", raw or "")
    if s.startswith("+"):
        return "+" + re.sub(r"\D", "", s)
    d = re.sub(r"\D", "", s)
    if d.startswith("00"):
        return "+" + d[2:]
    if d.startswith("0") and len(d) == 10:
        return "+233" + d[1:]  # Ghana local format
    return d


@register.filter
def tel_link(value, empty="\u2014"):
    """Phone number as a tappable tel: link. Empty values show `empty`."""
    text = str(value).strip() if value is not None else ""
    if not text or text.lower() == "none":
        return empty
    dial = _dial(text)
    if len(re.sub(r"\D", "", dial)) < 7:
        return text
    return format_html('<a href="tel:{}" style="{}">{}</a>', dial, _STYLE, text)


@register.filter
def mail_link(value, empty="\u2014"):
    """Email address as a mailto: link. Non-emails are shown as plain text."""
    text = str(value).strip() if value is not None else ""
    if not text or text.lower() == "none":
        return empty
    if "@" not in text:
        return text
    return format_html('<a href="mailto:{}" style="{}">{}</a>', text, _STYLE, text)