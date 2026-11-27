"""Offline tests for quote extraction and the command-line output."""
from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import extract
from llm_env import LLMError


class FakeClient:
    def __init__(self, *responses: str | Exception):
        self.responses = iter(responses)

    def chat(self, messages, *, max_tokens, timeout):
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response


class ExtractQuotesTests(unittest.TestCase):
    def test_returns_a_quote_present_in_normalized_source(self):
        source = "The OUTPUT setting controls the filename.\nUse it before publishing."
        result = extract.extract_quotes(source, "Which setting controls the filename?",
                                        FakeClient('"the output setting controls the filename"'))

        self.assertEqual(result["quotes"], ["the output setting controls the filename"])
        self.assertEqual(result["dropped_not_in_source"], 0)
        self.assertEqual(result["windows_failed"], 0)

    def test_counts_and_drops_a_fabricated_quote(self):
        source = "The output setting controls the filename used by the program."
        result = extract.extract_quotes(
            source, "Which setting controls the filename?",
            FakeClient('"The output setting controls the color used by the program."'))

        self.assertEqual(result["quotes"], [])
        self.assertEqual(result["dropped_not_in_source"], 1)

    def test_counts_and_drops_a_too_short_quote(self):
        source = "The page also contains the literal value not_live for disabled integrations."
        result = extract.extract_quotes(source, "What value marks a disabled integration?",
                                        FakeClient('"not_live"'))

        self.assertEqual(result["quotes"], [])
        self.assertEqual(result["dropped_too_short"], 1)

    def test_accepts_verbatim_unquoted_lines_and_drops_fabricated_prose(self):
        source = ("Reports are written only when --report is set.\n"
                  "Run the offline checks before tagging a release.")
        response = ("Reports are written only when --report is set.\n"
                    "Run the offline checks before tagging a release.\n"
                    "The --report flag sends private documents to a public server.")
        result = extract.extract_quotes(source, "What does --report do?",
                                        FakeClient(response))

        self.assertEqual(result["quotes"], [
            "Reports are written only when --report is set.",
            "Run the offline checks before tagging a release.",
        ])
        self.assertEqual(result["dropped_not_in_source"], 1)
        self.assertEqual(result["dropped_too_short"], 0)
        self.assertEqual(result["windows_failed"], 0)

    def test_removes_duplicates_after_normalization(self):
        source = "The output setting controls the filename used by the program."
        response = ('"The output setting controls the filename used by the program." '
                    '"the   OUTPUT setting controls the filename used by the program."')
        result = extract.extract_quotes(source, "Which setting controls the filename?",
                                        FakeClient(response))

        self.assertEqual(result["quotes"],
                         ["The output setting controls the filename used by the program."])

    def test_reports_all_windows_failed_without_returning_quotes(self):
        source = "x" * 80
        client = FakeClient(LLMError("offline"), LLMError("offline"))
        with patch.object(extract, "WINDOW", 40), patch.object(extract, "OVERLAP", 0):
            with self.assertRaisesRegex(extract.AllWindowsFailed, r"every window failed \(2\)"):
                extract.extract_quotes(source, "What does the passage say?", client)


class CommandLineTests(unittest.TestCase):
    def test_json_output_contains_only_verified_quotes_and_drop_counts(self):
        quote = "The output setting controls the filename used by the program."
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "page.md"
            source.write_text(quote, encoding="utf-8")
            client = FakeClient(f'"{quote}" "This sentence was fabricated entirely."')
            output = io.StringIO()
            with patch.object(extract.LLMClient, "from_env", return_value=client), \
                    patch("extract.sys.argv", ["web-extract", str(source), "Which setting?", "--json"]), \
                    redirect_stdout(output):
                extract.main()

        payload = json.loads(output.getvalue())
        self.assertEqual(payload["source"], str(source))
        self.assertEqual(payload["question"], "Which setting?")
        self.assertEqual(payload["quotes"], [quote])
        self.assertEqual(payload["dropped_not_in_source"], 1)
        self.assertEqual(payload["windows_failed"], 0)


if __name__ == "__main__":
    unittest.main()
