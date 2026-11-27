## Summary

<!-- The smallest view that shows the change: a short paragraph, plus pseudocode, a call tree or a `diff` if it helps. -->

## Evidence

<!-- A before and an after. For a change to the verifier: the failing test, then the passing one. Paste `python -m unittest -v test_extract.py` and its last lines. -->

## Merge Danger

- **Door**: one-way or two-way? One-way means a revert needs more than a plain revert, for example a changed JSON key that other tools read.
- **Blast radius**: what breaks if this is wrong, and who sees it? For example, a quote that used to be rejected now passes, or the reverse.
