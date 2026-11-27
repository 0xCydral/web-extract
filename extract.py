"""Extract candidate quotes from a URL or local files and verify them against the source.

Every returned quote must occur in whitespace-normalized, case-insensitive source text.
Fabricated, short, duplicate, and overlong quotes never reach the output.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

import requests

from llm_env import LLMClient, LLMError

JINA = "https://r.jina.ai/"
WINDOW = 18_000
OVERLAP = 2_000
MIN_QUOTE_CHARS = 25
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


def extract_quotes(text: str, question: str, client: LLMClient) -> dict:
    """Read source windows and return only mechanically verified, unique quotes."""
    normalized_source = norm(text)
    step = WINDOW - OVERLAP
    windows = [text[i:i + WINDOW] for i in range(0, max(len(text) - OVERLAP, 1), step)] or [text]
    quotes: list[str] = []
    seen: set[str] = set()
    dropped_fake = 0
    dropped_thin = 0
    failed = 0

    for window in windows:
        try:
            output = ask(client, window, question)
        except LLMError:
            failed += 1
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
                continue
            if len(quote) > MAX_QUOTE_CHARS:
                continue
            normalized_quote = norm(quote)
            if normalized_quote not in normalized_source:
                dropped_fake += 1
                continue
            if normalized_quote not in seen:
                seen.add(normalized_quote)
                quotes.append(quote)

    if failed == len(windows):
        raise AllWindowsFailed(f"every window failed ({failed}); no answer was produced")
    return {
        "windows": len(windows),
        "windows_failed": failed,
        "quotes": quotes,
        "dropped_not_in_source": dropped_fake,
        "dropped_too_short": dropped_thin,
    }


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

    if len(args.target) == 1:
        label, text = fetch(args.target[0])
    else:
        parts = []
        for target in args.target:
            source_label, body = fetch(target)
            parts.append(f"<file path='{source_label}'>\n{body}\n</file>")
        label = f"{len(args.target)} files"
        text = "\n\n".join(parts)

    try:
        result = extract_quotes(text, args.question, client)
    except AllWindowsFailed as exc:
        sys.exit(str(exc))

    if result["windows_failed"]:
        print(f"warning: {result['windows_failed']} of {result['windows']} windows failed; "
              "quotes may be incomplete", file=sys.stderr)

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
