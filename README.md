<div align="center">

<h1><picture>
  <source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/assets/banner-mobile-dark.svg">
  <source media="(max-width: 600px)" srcset="docs/assets/banner-mobile.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
  <img src="docs/assets/banner.svg" alt="web-extract banner with a highlighted source span flowing into a verified check" width="1600" style="width:100%;max-width:1600px;height:auto">
</picture></h1>

**Quotes from a web page or a file, each one verified character by character against the source before you see it.**

<a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License MIT"></a>
<img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10 or newer">
<img src="https://img.shields.io/badge/CI_runs_on-Ubuntu-E95420?style=for-the-badge&logo=ubuntu&logoColor=white" alt="CI runs on Ubuntu">
<a href="https://github.com/0xCydral/web-extract/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/0xCydral/web-extract/ci.yml?style=for-the-badge&label=CI" alt="CI status"></a>
<img src="https://img.shields.io/badge/Status-alpha-orange?style=for-the-badge" alt="Status: alpha">

</div>

> [!WARNING]
> web-extract is alpha. The quote check is deterministic, but the model still chooses which quotes to offer, and a real quote can answer the wrong question. Review every quote before you use it.

**Users:** [What this is](#what-this-is) · [Status](#status) · [How it works](#how-it-works) · [What you need](#what-you-need) · [Install](#install) · [Run it](#run-it) · [Troubleshooting and FAQ](#troubleshooting-and-faq) · [Contributing](#contributing) · [Legal](#legal)

**Developers:** [For developers](#for-developers)

## What this is

A language model asked for quotes can return text that is not in the source. web-extract keeps that text out of your results. It sends the page to a model in windows, then checks every quote the model returns against the source. A quote that is in the source comes back. A quote that is not shows up as rejected, with the reason.

The model is any server that answers an OpenAI-style chat-completions request. [`llm_env.py`](llm_env.py) posts the model name, one user message and a token limit to the endpoint you set, with an optional bearer key. A local vLLM, Ollama or llama.cpp server or a hosted API can fill that role. The demo below used vLLM, and the others are untested here.

The tool returns evidence spans, not a generated answer. You give it a URL or one or more local files and a question. It prints the quotes that support an answer, in a terminal view, as plain text or as JSON.

> [!IMPORTANT]
> The text you extract from is sent to the endpoint you configure. A URL also passes through the Jina reader at `r.jina.ai` first. Use a local endpoint and a local file to keep text on your machine. See [What leaves my machine](#troubleshooting-and-faq).

<p align="center"><a href="docs/assets/demo.gif"><picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/demo-poster.png">
  <img src="docs/assets/demo.gif" alt="web-extract answers a question about the nginx beginner's guide: two verified quotes shown in context and one rejected quote" width="920">
</picture></a></p>

This is a [vhs](https://github.com/charmbracelet/vhs) recording of a live run inside a Google Colab T4 session serving Qwen2.5-7B-Instruct-AWQ with vLLM 0.34.0. It was made with `vhs docs/demo.tape` on 2026-11-27, after a hidden warm-up request to the model. The page was fetched live. The recording then runs the same question with `--json`. Versions and server flags are in [`scripts/demo_run.txt`](scripts/demo_run.txt).

The question was "How do you stop nginx and wait for the worker processes to finish serving current requests?" The run read the nginx beginner's guide in one window and took 7.5 s. It returned two verified quotes and rejected one as too short. The rejected text was `nginx -s quit`, which is the real answer. See [Status](#status) for why.

## Status

Alpha. The tool runs end to end and its checks are covered by offline tests. The model's choice of quotes is the part you still have to review.

| Part | State |
|---|---|
| Quote verification | Deterministic. Covered by offline unit tests that use a fake model. |
| Quote selection | Up to the model. A verified quote can still be irrelevant. |
| Terminal view | Colour view on a terminal. Piped output and `--json` stay plain. |
| Releases | None yet. Install from a checkout. |
| Platforms | CI runs on Ubuntu with Python 3.12. Other systems are not tested. |

**A known trade-off: short answers are rejected.** A quote must be at least 25 characters long after trimming. The limit is `MIN_QUOTE_CHARS` in [`extract.py`](extract.py), and there is no flag for it. A short string matches in many places, so finding it in the source proves little. The prompt also tells the model to quote whole phrases, never single words. The cost is visible in the demo: `nginx -s quit` is the command the question asks about, and it was rejected. The verified quotes introduce the command, and the rejected line is the command itself. To get a short answer through, ask a question whose answer is a full sentence.

## How it works

<p align="center"><img src="docs/how-it-works.svg" alt="Flow diagram: a URL or local files become text, the text is cut into overlapping windows, the model is called once per window, and a verifier keeps quotes of 25 to 300 characters that are found in the source and are not duplicates. Kept quotes are returned, rejected ones are counted, and the output is a rich view on a terminal, plain text when piped, or JSON." width="880"></p>

1. **Read the source.** A URL is fetched through the Jina reader. A local file is read directly. Several targets are joined, each wrapped in a label.
2. **Cut it into windows.** Each window holds 18,000 characters and overlaps the next by 2,000.
3. **Ask the model.** Each window goes to your endpoint with the question. The prompt asks for exact quotes in double quotes, or the reply `NOTHING HERE`.
4. **Verify.** A quote must be 25 to 300 characters long and must occur in the source after case and whitespace are normalised. Repeats are dropped.
5. **Report.** Verified quotes are returned. Rejected ones are counted, and the terminal view lists each with its reason.

## What you need

| | |
|---|---|
| **Python** | 3.10 or newer. CI runs 3.12. |
| **OS** | The code has no system-specific parts. Only Linux is tested, in CI on Ubuntu. |
| **Model endpoint** | An OpenAI-compatible chat-completions URL and a model name. A local server needs no key. |
| **Network** | Access to the Jina reader for URLs, and to your model endpoint. Local files with a local endpoint need none. |
| **Packages** | `requests` and `rich`, installed with the package. Without `rich` the output stays plain. |
| **Input** | An HTTP(S) URL, or local files read as UTF-8 with undecodable bytes ignored. |

## Install

There is no release yet. Install from a source checkout:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
```

For an editable development install, use `python -m pip install -e .`.

## Run it

Set the endpoint. The client reads only these process environment variables. It does not load `.env` files or private configuration files.

| Variable | Required | Purpose |
|---|---|---|
| `LLM_BASE_URL` | Yes | Endpoint base such as `https://api.openai.com/v1`, or a full URL ending in `/chat/completions`. It must start with `http://` or `https://`. |
| `LLM_MODEL` | Yes | Model identifier accepted by that endpoint. |
| `LLM_API_KEY` | No | Bearer token for endpoints that need one. |

Set the key through your shell or a secret manager, and do not commit it. An unauthenticated local endpoint needs no key.

Then run it with a target and a question:

```bash
web-extract "https://example.com/docs" "Which option changes the output?" --json
```

Local files skip the Jina request:

```bash
web-extract ./README.md "How is the package installed?"
web-extract ./README.md ./docs/config.md "Which settings are required?" --json
```

Run `web-extract` with no arguments to print its usage.

### What comes back

Text output starts with the question and the source, then the verified quotes and the drop counts. `--json` prints this shape:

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

- **Terminal:** a colour view shows each verified quote in its source context, then the rejected quotes with a reason, then a summary line. Colour carries one meaning, green for verified and red for rejected, and every mark also has a word.
- **Piped, or with `--json`:** plain output. A pipe gets text. `--json` gets JSON, even on a terminal.
- **Counts:** `dropped_not_in_source` and `dropped_too_short` count rejected quotes. A quote over 300 characters is not counted. The terminal view lists it as rejected.

### When something fails

- Missing endpoint settings exit before any source request.
- A missing local path, or a non-200 answer from the Jina reader, exits with a nonzero status.
- A network error, a non-200 model answer, an invalid answer or an empty reply marks that window as failed.
- If every window fails, the command exits nonzero and prints no quotes.
- If only some windows fail, it prints a warning and returns the quotes from the others. The result may be incomplete.
- The reply `NOTHING HERE` is a successful window with no quotes.

## Troubleshooting and FAQ

> [!TIP]
> For a bad extraction, run again with `--json` and keep the output. It holds the window count, the quotes and both drop counts, and the [bad extraction form](https://github.com/0xCydral/web-extract/issues/new?template=bad-extraction.yml) asks for it.

<details>
<summary><b>It exits with <code>every window failed</code>, or with a missing setting.</b></summary>

Either the endpoint is unreachable or the model name is wrong. The message ends with `last error:` and the reason the last window failed, such as a refused connection or the endpoint's error for an unknown model. Check the settings against that reason. `LLM_BASE_URL is required` and `LLM_MODEL is required` mean a variable is unset or empty. A base URL without `http://` or `https://` is refused.

</details>

<details>
<summary><b>Every quote came back rejected.</b></summary>

The model paraphrased instead of copying. Only text that occurs in the source passes, apart from case and whitespace. Try a stronger model, or a narrower question that has a short, plain answer in the page. The `dropped_not_in_source` count shows how many quotes the model invented or reworded.

</details>

<details>
<summary><b>A correct answer was rejected as too short.</b></summary>

Quotes under 25 characters are rejected, even when they are right. See the trade-off under [Status](#status). Ask for a sentence, not a command or a name.

</details>

<details>
<summary><b>A long page takes a long time.</b></summary>

Each 18,000-character window is a separate model call, and the calls run one after another. About 100,000 characters make 7 windows. Each call can take up to 500 s before it counts as failed. A smaller or faster model shortens the wait.

</details>

<details>
<summary><b>The page came back empty, or without what I see in the browser.</b></summary>

The tool reads the text the Jina reader returns. A page that builds its content with scripts can come back thin or empty, and no quote can match text that is missing. Save the text you want to a file and pass the file instead.

</details>

<details>
<summary><b>The output is plain, with no colours or panels.</b></summary>

The colour view only runs on a terminal, and not with `--json`. In a pipe or a redirect you get plain text. Without `rich` installed you get plain text too. Setting `NO_COLOR` removes the colours and keeps the words.

</details>

<details>
<summary><b>Does a verified quote answer my question?</b></summary>

Not always. Verified means the text is in the source. It does not mean the text is relevant. The source can also carry instructions aimed at the model. The check blocks made-up spans, and it cannot make the model pick the right ones.

</details>

<details>
<summary><b>What leaves my machine?</b></summary>

Local file contents and source windows go to `LLM_BASE_URL`. For a URL, the address and the page also pass through `r.jina.ai` before the windows go to your model. The project adds no telemetry and reads no environment files. A local endpoint keeps text off hosted model services, and a hosted API sees every window. For a URL, Jina still sees the page unless you download it and pass the file. Read the privacy terms of both services before you send confidential text.

</details>

## Contributing

The most useful help is a report on an extraction that went wrong. Use the [bad extraction form](https://github.com/0xCydral/web-extract/issues/new?template=bad-extraction.yml) for that and the [bug report form](https://github.com/0xCydral/web-extract/issues/new?template=bug-report.yml) for crashes. For code changes, read [CONTRIBUTING.md](CONTRIBUTING.md).

## Legal

Respect each site's terms of use and its robots rules when you fetch a page. web-extract sends the page text to the endpoint you configure, so a hosted API sees that text. You are responsible for what you send.

web-extract is not affiliated with Jina, or with any model provider or site it can reach. Quotes belong to their sources. web-extract is licensed under the MIT license. See [LICENSE](LICENSE).

---

## For developers

Everything below is reference material for people who change the code.

### Repository layout

| Path | What it holds |
|---|---|
| `extract.py` | The command line, source fetching, windowing, the model prompt and the verifier. |
| `extract_tui.py` | The `rich` terminal view. `extract.py` imports it only on a terminal and without `--json`. |
| `llm_env.py` | The chat client, configured only by environment variables. |
| `researcher_guard.py` | An optional tool-hook guard. See below. |
| `test_extract.py` | Offline unit tests with a fake model client and temporary files. |
| `pyproject.toml`, `requirements.txt` | Package metadata and the `web-extract` command. |
| `docs/` | The banners, the how-it-works diagram, and the demo tape and recordings. |
| `scripts/demo_run.txt` | The facts of the recorded demo run. |
| `.github/` | The CI workflow, issue forms and the pull request template. |

### Constants

These are fixed in the code. Only the `LLM_` variables above are configurable.

| Name | Value | Effect |
|---|---|---|
| `WINDOW` | 18,000 | Characters per source window. |
| `OVERLAP` | 2,000 | Characters shared between neighbouring windows. |
| `MIN_QUOTE_CHARS` | 25 | Shortest quote that can pass, after trimming. |
| `MAX_QUOTE_CHARS` | 300 | Longest quote that can pass. |
| `JINA` | `https://r.jina.ai/` | Prefix for URL retrieval, with a 180 s timeout. |

The model call asks for up to 4,000 tokens and waits up to 500 s. The request body holds the model name, one user message and `max_tokens`. A bearer header is added only when `LLM_API_KEY` is set.

### How a quote is judged

The extractor first takes text inside straight double quotes. If the reply has none, it treats each nonempty line as a candidate. A candidate must be 25 to 300 characters after trimming. A shorter one is counted as too short. A longer one is ignored in the counts. A candidate is accepted when its normalised form occurs in the normalised source, where normalising lowercases and collapses whitespace. Unquoted prose is not trusted, since each line must still match. The first spelling of each normalised quote is kept.

Verification ignores case and collapses whitespace, so it is not a byte-for-byte comparison. The terminal view labels each verified quote `exact`, `whitespace-normalised` or `case-folded`.

### The optional guard

`researcher_guard.py` is a generic tool-hook policy. It permits only a direct call to `extract.py`, with targets, a question and an optional `--json`. It rejects shell expansion, operators, redirects and any other command. The extractor does not need it. `python3 researcher_guard.py --selftest` checks its rules.

### Tests

```bash
python -m pip install -e .
python -m unittest -v test_extract.py
python3 researcher_guard.py --selftest
```

The tests make no network requests. CI runs on Ubuntu with Python 3.12. It installs the package in a clean environment, runs the tests with and without `rich`, runs the guard self-test and checks the installed command's help output. See [`ci.yml`](.github/workflows/ci.yml).

### Rebuilding the demo

The demo needs [vhs](https://github.com/charmbracelet/vhs) and a model server on `127.0.0.1:8000`. The server command and versions are in [`scripts/demo_run.txt`](scripts/demo_run.txt). From the repository root:

```bash
vhs docs/demo.tape
```

That writes `docs/assets/demo.gif` and `docs/assets/demo-poster.png`. The tape sets the endpoint and model itself, and sends one hidden warm-up request before the visible run. It fetches the nginx page live, so the page text can change.

### Known limits

- **Relevance is not guaranteed.** A real quote can be irrelevant to the question.
- Source text can contain prompt injection. The verifier blocks fabricated spans and cannot make the model choose the right ones.
- The Jina reader returns converted page text, which can differ from the original HTML.
- Windows hold 18,000 characters with 2,000 of overlap, so large inputs need many model calls.
- Verification ignores case and collapses whitespace. It is not a byte-for-byte comparison.
- Straight double-quoted spans longer than 300 characters are not returned.
- Quotes under 25 characters are rejected, including correct ones.
- A failed window does not report its cause.

### Credits and licenses

web-extract is MIT licensed. See [LICENSE](LICENSE). Runtime dependencies are `requests` and `rich`. URL retrieval uses the Jina reader service, which is a separate service with its own terms. The banner's title letters are outlined from Mona Sans, an SIL Open Font License face. The demo was recorded with vhs.
