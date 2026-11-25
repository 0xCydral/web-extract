# web-extract

Extract quotes from a URL or local files with an OpenAI-compatible model, then mechanically verify every returned quote against the source.

<p align="center"><a href="docs/assets/demo.gif"><img src="docs/assets/demo.gif" alt="web-extract checks a real quote and a fabricated quote against a local source, then shows one verified quote and one dropped quote" width="920"></a></p>

Running `python3 extract.py demo-source.md "Which option writes a report?" --json` against a safe local fixture and fake loopback endpoint returns the verified `--report` quote and drops the fabricated quote with `dropped_not_in_source: 1`.

**Demo in text:** The fake model returns `"Reports are written only when --report is set."` and an invented quote about sending documents to a public server. The CLI keeps the first quote, drops the second, and reports `windows_failed: 0` and `dropped_too_short: 0`. The [sanitized transcript](scripts/demo_transcript.json) includes the exact capture command and output.

**Status: alpha.** The quote check is deterministic. Quote selection still needs human review.

## Features

- Reads HTTP(S) URLs through the Jina reader or reads local files directly.
- Accepts one or more files in a single request.
- Sends overlapping source windows to the configured chat model.
- Returns only quoted spans found in whitespace-normalized, case-insensitive source text.
- Counts fabricated and too-short quotes before dropping them.
- Removes normalized duplicate quotes.
- Produces readable Markdown or JSON.
- Includes offline unit tests and an optional command guard.

## Requirements

- Python 3.10 or newer.
- An OpenAI-compatible chat-completions endpoint and a model name.
- Network access for URL retrieval and for the configured model endpoint.
- `requests`, installed by the package.

A local model endpoint can avoid sending text to an external model provider. URL input still uses Jina unless the page is downloaded and passed as a local file.

## Install

From this repository:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
```

For an editable development install, use `python -m pip install -e .`.

## Configuration

The client reads only these process environment variables. It does not load `.env` files or private configuration files.

| Variable | Required | Purpose |
|---|---|---|
| `LLM_BASE_URL` | Yes | Endpoint base such as `https://api.openai.com/v1`, or a full URL ending in `/chat/completions`. |
| `LLM_MODEL` | Yes | Model identifier accepted by that endpoint. |
| `LLM_API_KEY` | No | Bearer token for endpoints that require authentication. |

Set the key through your shell or secret manager. Do not commit it. No credential is needed for an unauthenticated local endpoint.

## Quick start

Configure the three variables for your endpoint, then run:

```bash
web-extract "https://example.com/docs" "Which option changes the output?" --json
```

Local files skip the Jina request:

```bash
web-extract ./README.md "How is the package installed?"
web-extract ./README.md ./docs/config.md "Which settings are required?" --json
```

The installed command also supports `web-extract --help`.

## Input and output

Each target must be an existing local file or an HTTP(S) URL. Multiple files are wrapped in source labels before windowing.

Text output starts with the question and source label, followed by verified quotes and drop counts. JSON output has this shape:

```json
{
  "source": "README.md",
  "question": "How is the package installed?",
  "windows": 1,
  "windows_failed": 0,
  "quotes": [],
  "dropped_not_in_source": 0,
  "dropped_too_short": 0
}
```

Only text inside straight double quotes is considered. Eligible quotes contain 25 to 300 characters after trimming. Quotes below 25 characters are counted as too short. Overlong quotes are ignored. A quote is accepted only when its normalized form occurs in the normalized source. The first spelling of each normalized quote is kept.

The model's unquoted prose is discarded. The tool returns evidence spans, not a generated answer.

## Failure behavior

- Missing endpoint configuration exits before any source request.
- A missing local path or non-200 Jina response exits with a nonzero status.
- Network errors, non-200 model responses, invalid responses, and empty model replies mark that window as failed.
- If every window fails, the command exits nonzero and produces no quote result.
- If some windows fail, the command prints a warning and returns quotes from successful windows. Results may be incomplete.
- A model reply of `NOTHING HERE` is a successful window with no candidate quotes.

## Privacy

Local file contents and source windows are sent to `LLM_BASE_URL`. For URL targets, the requested URL and retrieved page pass through `r.jina.ai` before source windows go to the model endpoint. This project adds no telemetry and reads no environment files. Review the privacy terms of both services before sending confidential text.

## Known limits

- **Relevance is not guaranteed.** A real quote can be irrelevant to the question. Review every quote before using it.
- Source text can contain prompt injection. The verifier blocks fabricated spans, but it cannot make the model choose the right spans.
- Jina returns converted page text, which may differ from the original HTML.
- Windows contain 18,000 characters with 2,000 characters of overlap. Large inputs require multiple model calls.
- Verification ignores case and collapses whitespace. It is not a byte-for-byte comparison.
- Straight double-quoted spans longer than 300 characters are not returned.

## Development

```bash
python -m pip install -e .
python -m unittest -v test_extract.py
python3 researcher_guard.py --selftest
```

The unit tests use a fake model client and local temporary files. They make no network requests.

`researcher_guard.py` is optional. It implements a generic tool-hook policy that permits only direct calls to `extract.py`, with optional `--json`. It rejects shell expansion, operators, redirects, and other commands. It is not required to use the extractor.

CI installs the package in a clean GitHub-hosted environment, runs the offline tests, runs the guard selftest, and checks the installed command's help output.

## License

MIT. See [LICENSE](LICENSE).
