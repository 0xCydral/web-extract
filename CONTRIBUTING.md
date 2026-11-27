# Contributing

The most useful contribution is a report on an extraction that went wrong.

## Report a problem

- A wrong, missing or unexpectedly rejected quote: use the [bad extraction form](https://github.com/0xCydral/web-extract/issues/new?template=bad-extraction.yml). Attach the `--json` output of the same run.
- A crash or an error: use the [bug report form](https://github.com/0xCydral/web-extract/issues/new?template=bug-report.yml).

Check the [troubleshooting section](README.md#troubleshooting-and-faq) first. An unreachable endpoint and a wrong model name both show up as `every window failed`.

## Change the code

1. Keep a pull request to one change.
2. Add or update a test in `test_extract.py`. A change to how a quote is judged needs a test that shows the quote it moves.
3. Run `python -m unittest -v test_extract.py` and `python3 researcher_guard.py --selftest`. Both must pass. They need no network and no model.
4. Tests use a fake model client. Do not add a test that calls a real endpoint or a real site.
5. Use [Conventional Commits](https://www.conventionalcommits.org/), for example `fix: keep the first spelling of a repeated quote`.

The verifier stays mechanical. A quote reaches the output only when it occurs in the source, so no change should let model text through unchecked.

## Set up

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m unittest -v test_extract.py
```

The layout of the repository is described in the [README](README.md#repository-layout).
