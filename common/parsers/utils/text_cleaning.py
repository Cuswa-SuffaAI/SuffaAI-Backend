"""
text_cleaning.py — helpers to convert Markdown into clean, embedding-friendly text.

Goals:
- Remove YAML frontmatter
- Strip images (they add noise to embeddings)
- Convert Markdown links [text](url) -> text
- Preserve fenced code blocks verbatim (we stash them and restore later)
- Normalize line breaks / collapse excessive blank lines

Usage:
from utils.text_cleaning import clean_markdown_text
clean_text = clean_markdown_text(markdown_string)
"""
from __future__ import annotations
import re
from typing import Dict, Tuple

# --- Regex patterns -----------------------------------------------------------
# YAML frontmatter: --- \n ... \n --- at the top of the file
_FRONTMATTER_RE = re.compile(r"^---[\s\S]*?---\s*", re.MULTILINE)

# Markdown links: [label](url) -> keep just label
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")

# Images: ![alt](url) -> drop entirely (embeddings don’t benefit)
_IMG_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")

# Code fences: ``` ... ``` (we want to preserve verbatim)
_CODE_FENCE_RE = re.compile(r"```[\s\S]*?```", re.MULTILINE)

# Collapse 3+ newlines to 2
_MULTI_NEWLINES_RE = re.compile(r"\n{3,}")


def _strip_frontmatter(text: str) -> str:
    """Remove leading YAML frontmatter if present."""
    return _FRONTMATTER_RE.sub("", text, count=1)


def _preserve_code_fences(text: str) -> Tuple[str, Dict[str, str]]:
    """Replace each fenced code block with a unique placeholder and stash it.
    This prevents downstream cleaners from altering code content/formatting.
    """
    stash: Dict[str, str] = {}

    def _repl(match: re.Match[str]) -> str:
        key = f"<CODEBLOCK_{len(stash)}>"
        stash[key] = match.group(0)
        return key

    return _CODE_FENCE_RE.sub(_repl, text), stash


def _restore_code_fences(text: str, stash: Dict[str, str]) -> str:
    for key, code in stash.items():
        text = text.replace(key, code)
    return text


def _remove_images(text: str) -> str:
    return _IMG_RE.sub("", text)


def _md_links_to_text(text: str) -> str:
    """Convert [text](url) to just 'text' using a function to avoid backref escaping issues."""
    return _MD_LINK_RE.sub(lambda m: m.group(1), text)


def _normalize_newlines(text: str) -> str:
    # Standardize Windows CRLF to LF
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Collapse too many blank lines
    text = _MULTI_NEWLINES_RE.sub("\n\n", text)
    return text.strip()


def clean_markdown_text(md: str) -> str:
    """Main entry — clean a Markdown string while preserving fenced code blocks."""
    # 1) Strip YAML frontmatter (if any)
    md = _strip_frontmatter(md)

    # 2) Temporarily stash fenced code blocks so they’re not modified
    md, stash = _preserve_code_fences(md)

    # 3) Remove images and convert links to plain text
    md = _remove_images(md)
    md = _md_links_to_text(md)

    # 4) Normalize newlines / spacing
    md = _normalize_newlines(md)

    # 5) Restore code fences verbatim
    md = _restore_code_fences(md, stash)

    return md
