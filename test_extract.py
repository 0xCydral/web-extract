"""Offline tests for quote extraction and the command-line output."""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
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
            with self.assertRaisesRegex(extract.AllWindowsFailed, r"every window failed \(2\).*last error: offline"):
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


try:
    import extract_tui
    from rich.console import Console
except ImportError:  # the plain output must work without rich
    extract_tui = None

HERE = Path(__file__).resolve().parent
SOURCE = ("The output setting controls the filename used by the program.\n"
          "A second line describes the --report flag in detail for readers.")
EXACT = "The output setting controls the filename used by the program."
FOLDED = "a second line describes the --report flag"
FAKE = "The --report flag uploads every document to a public server."


def judged(*quotes: str) -> tuple[dict, list]:
    """Run the real verifier over SOURCE and return its result and per-quote trail."""
    trail: list = []
    answer = " ".join(f'"{q}"' for q in quotes)
    result = extract.extract_quotes(SOURCE, "What does --report do?", FakeClient(answer),
                                    trail=trail)
    return result, trail


class FakeTTY(io.StringIO):
    def isatty(self):
        return True


class VerifierTrailTests(unittest.TestCase):
    def test_trail_does_not_change_the_result(self):
        with_trail, _ = judged(EXACT, FAKE)
        without = extract.extract_quotes(SOURCE, "q", FakeClient(f'"{EXACT}" "{FAKE}"'))
        self.assertEqual(with_trail, without)

    def test_match_kind_tells_the_three_matches_apart(self):
        self.assertEqual(extract.match_kind(EXACT, SOURCE), "exact")
        self.assertEqual(extract.match_kind("The output  setting\ncontrols the filename", SOURCE),
                         "whitespace-normalised")
        self.assertEqual(extract.match_kind(FOLDED, SOURCE), "case-folded")

    def test_locate_finds_the_span_in_the_raw_source(self):
        start, end = extract.locate(FOLDED, SOURCE)
        self.assertEqual(SOURCE[start:end].lower(), FOLDED)
        self.assertIsNone(extract.locate(FAKE, SOURCE))

    def test_trail_records_rejection_reasons(self):
        _, trail = judged("too short to keep", FAKE)
        self.assertEqual([r["verdict"] for r in trail], ["rejected", "rejected"])
        self.assertIn("too short", trail[0]["reason"])
        self.assertEqual(trail[1]["reason"], "not found in the source")


@unittest.skipIf(extract_tui is None, "rich is not installed")
class HumanViewTests(unittest.TestCase):
    def render(self, **env) -> str:
        result, trail = judged(EXACT, FOLDED, FAKE)
        with patch.dict("os.environ", env):
            console = Console(record=True, width=100, force_terminal=True, file=io.StringIO())
            extract_tui.render(console, ["https://example.com/docs"], "What does --report do?",
                               "stub-model", result, trail, SOURCE, 1.25)
        return console.export_text()

    def test_header_names_source_question_and_model(self):
        text = self.render()
        for expected in ("https://example.com/docs", "What does --report do?", "stub-model"):
            self.assertIn(expected, text)

    def test_verified_quotes_show_how_they_matched_and_their_context(self):
        text = self.render()
        self.assertIn("verified · exact", text)
        self.assertIn("verified · case-folded", text)
        self.assertIn("A second line describes the", text)  # the source's casing, shown in context

    def test_rejected_quote_sits_in_its_own_section_with_the_reason(self):
        text = self.render()
        self.assertIn("rejected", text)
        self.assertIn("not found in the source", text)
        self.assertLess(text.index("verified · case-folded"), text.index(FAKE))

    def test_summary_line_counts_everything(self):
        self.assertIn("2 verified · 1 rejected · 1.2 s · 1 window", self.render())

    def test_no_color_drops_colour_codes_but_keeps_the_words(self):
        result, trail = judged(EXACT, FAKE)
        with patch.dict("os.environ", {"NO_COLOR": "1", "TERM": "xterm-256color"}):
            out = io.StringIO()
            console = Console(file=out, width=100, force_terminal=True)
            extract_tui.render(console, ["page.md"], "q", "m", result, trail, SOURCE, 0.5)
        self.assertNotRegex(out.getvalue(), r"\x1b\[[0-9;]*(3[0-7]|9[0-7]|38|48)")
        self.assertIn("verified", out.getvalue())

    def test_a_tty_run_draws_the_view_and_skips_the_markdown(self):
        client = FakeClient(f'"{EXACT}" "{FAKE}"')
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "page.md"
            source.write_text(SOURCE, encoding="utf-8")
            output = FakeTTY()
            with patch.object(extract.LLMClient, "from_env", return_value=client), \
                    patch.dict("os.environ", {"TERM": "xterm-256color"}), \
                    redirect_stdout(output):
                extract.main([str(source), "What does --report do?"])
        text = output.getvalue()
        self.assertIn("\x1b[", text)
        self.assertIn("verified", text)
        self.assertIn("rejected", text)
        self.assertNotIn("# What does --report do?", text)


class PlainOutputTests(unittest.TestCase):
    def test_a_tty_without_rich_falls_back_to_the_plain_output(self):
        client = FakeClient(f'"{EXACT}"')
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "page.md"
            source.write_text(SOURCE, encoding="utf-8")
            output = FakeTTY()
            with patch.object(extract.LLMClient, "from_env", return_value=client), \
                    patch.dict("sys.modules", {"extract_tui": None}), \
                    redirect_stdout(output):
                extract.main([str(source), "Which setting?"])
        self.assertNotIn("\x1b", output.getvalue())
        self.assertIn(f'> "{EXACT}"', output.getvalue())


class StubEndpointTests(unittest.TestCase):
    """Drive extract.py as a subprocess against a canned chat endpoint on 127.0.0.1."""

    def setUp(self):
        reply = f'"{EXACT}" "{FAKE}"'

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                body = json.dumps({"choices": [{"message": {"content": reply}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.source = Path(self.directory.name) / "page.md"
        self.source.write_text(SOURCE, encoding="utf-8")

    def run_extract(self, *args: str) -> subprocess.CompletedProcess:
        env = {**os.environ, "LLM_BASE_URL": f"http://127.0.0.1:{self.server.server_port}/v1",
               "LLM_MODEL": "stub-model", "NO_PROXY": "127.0.0.1"}
        return subprocess.run([sys.executable, str(HERE / "extract.py"), str(self.source), *args],
                              capture_output=True, env=env, cwd=HERE, timeout=60)

    def test_piped_output_is_plain_markdown(self):
        run = self.run_extract("What does --report do?")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertNotIn(b"\x1b", run.stdout)
        self.assertEqual(run.stdout.decode(), (
            f"# What does --report do?\n\nSource: {self.source}\n"
            "1 windows read | 1 verified quotes | 1 dropped as not in the source | "
            f"0 dropped as too short\n\n> \"{EXACT}\"\n\n"))

    def test_piped_json_has_the_documented_keys(self):
        run = self.run_extract("What does --report do?", "--json")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertNotIn(b"\x1b", run.stdout)
        payload = json.loads(run.stdout)
        self.assertEqual(list(payload), ["source", "question", "windows", "windows_failed",
                                         "quotes", "dropped_not_in_source", "dropped_too_short"])
        self.assertEqual(payload["quotes"], [EXACT])
        self.assertEqual(payload["dropped_not_in_source"], 1)


if __name__ == "__main__":
    unittest.main()
