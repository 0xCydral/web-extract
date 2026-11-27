"""Extract candidate quotes from a URL or local files and verify them against the source.

Every returned quote must occur in whitespace-normalized, case-insensitive source text.
Fabricated, short, duplicate, and overlong quotes never reach the output.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import pathlib
import re
import sys
import time

import requests

from llm_env import LLMClient, LLMError

JINA = "https://r.jina.ai/"
WINDOW = 18_000
OVERLAP = 2_000
MIN_QUOTE_CHARS = 25  # a shorter string matches in many places, so finding it proves little
MAX_QUOTE_CHARS = 300


class AllWindowsFailed(RuntimeError):
    """No source window produced a usable model response."""


def fetch(target: str) -> tuple[str, str]:
    """Return a label and text from a local file or a URL through the Jina reader."""
    path = pathlib.Path(target)
    if path.is_file():
        return str(path), path.read_text(encoding="utf-8", errors="ignore")
    if not target.startswith(("http://", "https://")):
        sys.exit(f"not a file and not a URL: {target}")
    try:
        response = requests.get(JINA + target, timeout=180)
    except requests.RequestException as exc:
        sys.exit(f"URL retrieval failed: {exc}")
    if response.status_code != 200:
        sys.exit(f"r.jina.ai returned {response.status_code} for {target}")
    return target, response.text


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def ask(client: LLMClient, text: str, question: str) -> str:
    prompt = (f"Below is part of one web page.\n\n{text}\n\n"
              f"Question: {question}\n\n"
              "Answer using ONLY this text. For every claim, quote the exact substring from the "
              "text that supports it, in double quotes. Copy it character for character. Do not "
              "tidy, reword, or shorten it. Quote whole phrases, never single words. "
              "If this part of the page does not answer the question, reply exactly: NOTHING HERE")
    result = client.chat([{"role": "user", "content": prompt}], max_tokens=4000, timeout=500)
    if not result.strip():
        raise LLMError("model returned an empty response")
    return result


def locate(quote: str, text: str) -> tuple[int, int] | None:
    """Return the span of `quote` in the raw source, tolerating case and whitespace differences."""
    start = text.find(quote)
    if start >= 0:
        return start, start + len(quote)
    words = quote.split()
    if not words:
        return None
    found = re.search(r"\s+".join(map(re.escape, words)), text, re.IGNORECASE)
    return found.span() if found else None


def match_kind(quote: str, text: str) -> str:
    """How a verified quote matches the source: exact, whitespace-normalised or case-folded."""
    if quote in text:
        return "exact"
    if re.sub(r"\s+", " ", quote).strip() in re.sub(r"\s+", " ", text):
        return "whitespace-normalised"
    return "case-folded"


def extract_quotes(text: str, question: str, client: LLMClient, *,
                   progress=None, trail: list | None = None) -> dict:
    """Read source windows and return only mechanically verified, unique quotes.

    `progress(event, k, n)` is called with "chunked" and then "window" before each model call.
    `trail`, when given, collects one record per judged quote for the terminal view; the
    returned dict is the same with or without it.
    """
    normalized_source = norm(text)
    step = WINDOW - OVERLAP
    windows = [text[i:i + WINDOW] for i in range(0, max(len(text) - OVERLAP, 1), step)] or [text]
    quotes: list[str] = []
    seen: set[str] = set()
    dropped_fake = 0
    dropped_thin = 0
    failed = 0

    def judge(quote: str, verdict: str, reason: str = "") -> None:
        if trail is not None:
            ok = verdict == "verified"
            trail.append({"quote": quote, "verdict": verdict, "reason": reason,
                          "match": match_kind(quote, text) if ok else "",
                          "span": locate(quote, text) if ok else None})

    if progress:
        progress("chunked", 0, len(windows))
    for number, window in enumerate(windows, 1):
        if progress:
            progress("window", number, len(windows))
        try:
            output = ask(client, window, question)
        except LLMError as exc:
            failed += 1
            last_error = exc
            continue
        if output.upper().startswith("NOTHING HERE"):
            continue
        candidates = re.findall(r'"([^"]*)"', output)
        if not candidates:
            candidates = [line.strip() for line in output.splitlines() if line.strip()]
        for match in candidates:
            quote = match.strip()
            if len(quote) < MIN_QUOTE_CHARS:
                dropped_thin += 1
                judge(quote, "rejected", f"too short (under {MIN_QUOTE_CHARS} characters)")
                continue
            if len(quote) > MAX_QUOTE_CHARS:
                judge(quote, "rejected", f"too long (over {MAX_QUOTE_CHARS} characters)")
                continue
            normalized_quote = norm(quote)
            if normalized_quote not in normalized_source:
                dropped_fake += 1
                judge(quote, "rejected", "not found in the source")
                continue
            if normalized_quote not in seen:
                seen.add(normalized_quote)
                quotes.append(quote)
                judge(quote, "verified")

    if failed == len(windows):
        raise AllWindowsFailed(f"every window failed ({failed}); no answer was produced; last error: {last_error}")
    return {
        "windows": len(windows),
        "windows_failed": failed,
        "quotes": quotes,
        "dropped_not_in_source": dropped_fake,
        "dropped_too_short": dropped_thin,
    }


def human_view(targets: list[str], question: str, client):
    """The rich terminal view, or None: off a TTY, or when rich is not installed."""
    if not sys.stdout.isatty():
        return None
    try:
        import extract_tui
    except ImportError:
        return None
    return extract_tui.View(targets, question, getattr(client, "model", ""))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Extract source-verified quotes from a URL or files.")
    parser.add_argument("target", nargs="+", help="one URL, or one or more local file paths")
    parser.add_argument("question")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)

    try:
        client = LLMClient.from_env()
    except LLMError as exc:
        sys.exit(str(exc))

    view = None if args.json else human_view(args.target, args.question, client)
    trail: list = []
    started = time.monotonic()
    with view or contextlib.nullcontext():
        if len(args.target) == 1:
            if view:
                view.set("fetching the source")
            label, text = fetch(args.target[0])
        else:
            parts = []
            for target in args.target:
                if view:
                    view.set(f"reading {target}")
                source_label, body = fetch(target)
                parts.append(f"<file path='{source_label}'>\n{body}\n</file>")
            label = f"{len(args.target)} files"
            text = "\n\n".join(parts)

        try:
            result = extract_quotes(text, args.question, client,
                                    progress=view.progress if view else None,
                                    trail=trail if view else None)
        except AllWindowsFailed as exc:
            sys.exit(str(exc))

    if view:
        view.show(result, trail, text, time.monotonic() - started)
    if result["windows_failed"]:
        print(f"warning: {result['windows_failed']} of {result['windows']} windows failed; "
              "quotes may be incomplete", file=sys.stderr)

    if view:
        return
    if args.json:
        print(json.dumps({"source": label, "question": args.question, **result},
                         ensure_ascii=False, indent=1))
        return

    print(f"# {args.question}\n\nSource: {label}")
    print(f"{result['windows']} windows read | {len(result['quotes'])} verified quotes | "
          f"{result['dropped_not_in_source']} dropped as not in the source | "
          f"{result['dropped_too_short']} dropped as too short\n")
    for quote in result["quotes"]:
        print(f'> "{quote}"\n')


if __name__ == "__main__":
    main()
