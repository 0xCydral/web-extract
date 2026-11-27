# web-extract

<p align="center"><picture>
  <source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/assets/banner-mobile-dark.svg">
  <source media="(max-width: 600px)" srcset="docs/assets/banner-mobile.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
  <img src="docs/assets/banner.svg" alt="web-extract banner with a highlighted source span flowing into a verified check" width="1600" style="width:100%;max-width:1600px;height:auto">
</picture></p>

Extract quotes from a URL or local files with an OpenAI-compatible model, then mechanically verify every returned quote against the source.

<p align="center"><a href="docs/assets/demo.gif"><picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/demo-poster.png">
  <img src="docs/assets/demo.gif" alt="web-extract runs a real Qwen2.5-7B model on a Tesla T4 Colab runtime and returns two overlapping spans from a generated source file" width="920">
</picture></a></p>

The demo shows one real run of `python3 extract.py scripts/demo_source.md "Where does the --report option write the generated summary?" --json`. A disposable Google Colab runtime served Qwen/Qwen2.5-7B-Instruct-AWQ with vLLM 0.34.0 on a Tesla T4. The run returned two spans and dropped none.

**Outcome:** two overlapping source spans passed verification, with zero failures. [Open the full-size demo](docs/assets/demo.gif). [Read the text equivalent](#demo-in-text). [See known limits](#known-limits).

<a id="demo-in-text"></a>
**Demo in text:** The model returned `"The --report option writes the generated summary to the chosen path."` and a shorter span, `"The generated summary to the chosen path."`. The shorter span overlaps the first, and it matches the source only after case folding. The run exited 0 in 5.842 s with empty stderr, one window, and zero failures. It dropped nothing, so this capture does not show rejection. The [transcript](scripts/demo_transcript.json) records the exact stdout, its SHA-256 hash, the fixture hash, and the provenance.

**Status: alpha.** The quote check is deterministic. Quote selection still needs human review.

## Features

- Reads HTTP(S) URLs through the Jina reader or reads local files directly.
- Accepts one or more files in a single request.
- Sends overlapping source windows to the configured chat model.
- Returns only source spans found in whitespace-normalized, case-insensitive source text.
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

The extractor first considers text inside straight double quotes. If the model returns no quoted spans, it checks each nonempty output line as a candidate instead. Eligible quotes contain 25 to 300 characters after trimming. Quotes below 25 characters are counted as too short. Overlong quotes are ignored. A quote is accepted only when its normalized form occurs in the normalized source. The first spelling of each normalized quote is kept.

Unquoted prose is not trusted: each line must still match the source. The tool returns evidence spans, not a generated answer.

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
