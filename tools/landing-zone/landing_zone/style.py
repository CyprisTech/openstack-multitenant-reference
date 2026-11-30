"""Colours of the lines lz prints itself, for a terminal: never in a file, never with NO_COLOR.

The output of the tools (tofu runs with -no-color) is printed as they give it. Colours follow the
no-color.org convention: NO_COLOR set disables them; FORCE_COLOR set enables them without a
terminal; otherwise they are used only when the stream is a terminal.
"""

import os
import re
import sys

ANSI = re.compile(r"\x1b\[[0-9;]*m")
BOLD, DIM, GREEN, RED, YELLOW = "1", "2", "32", "31", "33"


def enabled(stream=None):
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR", "") not in ("", "0"):
        return True
    stream = stream or sys.stdout
    try:
        return stream.isatty()
    except (AttributeError, ValueError):
        return False


def paint(text, code, stream=None):
    return f"\x1b[{code}m{text}\x1b[0m" if enabled(stream) else text


def strip(text):
    """Text without colour codes: what a file keeps."""
    return ANSI.sub("", text)


def status(text, stream=None):
    """A status word or a line that says one: green when it went well, red when it did not."""
    if re.search(r"\b(failed|stopped|not started)\b|^Error|\berror\b", text):
        return paint(text, RED, stream)
    if re.search(r"^ok\b|^Apply complete|every step passed|\bok in\b", text):
        return paint(text, GREEN, stream)
    if re.search(r"^warning\b|\bnot-ported\b", text, re.IGNORECASE):
        return paint(text, YELLOW, stream)
    return text
