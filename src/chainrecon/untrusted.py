"""Text ChainRecon did not write: imported label names, categories, upstream URLs,
explorer tags, memos (design.md decision 9).

Anyone can open a pull request to the label repositories or write a memo on chain,
so such text may hold markup, formulas or terminal control codes. Every output
passes it through the helper for its format: HTML is escaped, Markdown cannot
open a link, raw HTML or a new table row, a CSV cell cannot start a formula, XML
stays well-formed, and the terminal shows rich markup as text. URLs are shown as
text, never turned into links.
"""
import html as _html
import re

# C0 and C1 control codes (tab and newline kept): ESC would let a label recolour or
# rewrite the terminal; most of them are also not allowed in XML 1.0
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
# also not allowed in XML 1.0: lone surrogates and U+FFFE/U+FFFF
_XML_BAD = re.compile(r"[\ud800-\udfff￾￿]")
# ASCII punctuation CommonMark lets us backslash-escape and that can start markup:
# emphasis, code, links and images, raw HTML/autolinks, table cells
_MD_SPECIAL = re.compile(r"([\\`*_\[\]<>|~])")
# a spreadsheet runs a cell starting with one of these as a formula
FORMULA_START = ("=", "+", "-", "@", "\t", "\r", "\n")


def plain(v) -> str:
    """The text with control codes removed; None → ""."""
    return _CONTROL.sub("", "" if v is None else str(v))


def html(v) -> str:
    """For HTML text and attribute values."""
    return _html.escape(plain(v), quote=True)


def md(v) -> str:
    """For Markdown text and table cells: one line, markup characters escaped."""
    return _MD_SPECIAL.sub(r"\\\1", " ".join(plain(v).split()))


def md_code(v) -> str:
    """An inline code span holding the text (backticks cannot close it early)."""
    return "`" + " ".join(plain(v).replace("`", "'").split()) + "`"


def fence(text) -> str:
    """A fenced code block that the text cannot close."""
    body = plain(text).rstrip()
    runs = [len(m) for m in re.findall(r"`+", body)]
    ticks = "`" * max(3, max(runs, default=0) + 1)
    return f"{ticks}\n{body}\n{ticks}\n"


def csv(v):
    """A CSV cell a spreadsheet shows as text: text that would start a formula (also
    after leading spaces) gets a leading apostrophe. Numbers stay numbers."""
    if not isinstance(v, str):
        return v
    v = plain(v)
    if v.startswith(FORMULA_START) or v.lstrip(" \t\r\n").startswith(FORMULA_START):
        return "'" + v
    return v


def xml(v) -> str:
    """For XML text (GraphML/GEXF): escaped and free of characters XML forbids."""
    from xml.sax.saxutils import escape
    return escape(xml_text(v))


def xml_text(v) -> str:
    """The text with characters XML 1.0 forbids removed (escape it separately)."""
    return _XML_BAD.sub("", plain(v).replace("\t", " ").replace("\n", " "))


def rich(v) -> str:
    """For a string rich parses as markup: square brackets shown as text."""
    from rich.markup import escape
    return escape(plain(v))
