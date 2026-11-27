"""The terminal view of an extraction, drawn with rich.

extract.py imports this module only when stdout is a TTY and --json is off. If rich is not
installed the import fails and the plain Markdown output runs instead, so pipes, CI and
machines without rich never depend on it.

Colour carries one meaning: green is verified, red is rejected. Every mark also has a word,
so the view stays readable under NO_COLOR.
"""
from __future__ import annotations

import re

from rich import box
from rich.console import Console, Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

MAX_WIDTH = 110
CONTEXT_CHARS = 90
HIGHLIGHT = "bold underline green"


def _marks(console: Console) -> tuple[str, str, str]:
    """Check, cross and separator, falling back to ASCII on a non-UTF-8 terminal."""
    if console.encoding.lower().replace("-", "") == "utf8":
        return "✓", "✗", "·"
    return "ok", "x", "-"


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _context(text: str, span: tuple[int, int]) -> Text:
    """About two lines of the source around the span, with the quote highlighted in place."""
    start, end = span
    a, b = max(0, start - CONTEXT_CHARS), min(len(text), end + CONTEXT_CHARS)
    before = re.sub(r"\s+", " ", text[a:start])
    after = re.sub(r"\s+", " ", text[end:b])
    if a > 0 and " " in before.lstrip():  # drop the word cut in half by the window
        before = before.lstrip().split(" ", 1)[1]
    if b < len(text) and " " in after.rstrip():
        after = after.rstrip().rsplit(" ", 1)[0]
    out = Text(overflow="fold")
    out.append(("…" if a > 0 else "") + before, style="dim")
    out.append(re.sub(r"\s+", " ", text[start:end]), style=HIGHLIGHT)
    out.append(after + ("…" if b < len(text) else ""), style="dim")
    return out


def _verified(console: Console, rec: dict, text: str, width: int) -> Panel:
    check, _, sep = _marks(console)
    title = Text.assemble((f"{check} verified", "bold green"), (f" {sep} {rec['match']}", "dim"))
    body = [Text(f'"{rec["quote"]}"', style="bold")]
    if rec["span"]:
        body += [Text(), _context(text, rec["span"])]
    return Panel(Group(*body), title=title, title_align="left", border_style="green",
                 box=box.ROUNDED, padding=(0, 1), width=width)


def _rejected(console: Console, rec: dict, width: int) -> Panel:
    _, cross, sep = _marks(console)
    title = Text.assemble((f"{cross} rejected", "bold red"), (f" {sep} {rec['reason']}", "dim"))
    return Panel(Text(rec["quote"] or "(empty)", style="red"), title=title, title_align="left",
                 border_style="red", box=box.ROUNDED, padding=(0, 1), width=width)


def _header(console: Console, sources: list[str], question: str, model: str) -> None:
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="dim")
    grid.add_column(overflow="fold")
    grid.add_row("source", Text("\n".join(sources)))
    grid.add_row("question", Text(question, style="bold"))
    if model:
        grid.add_row("model", Text(model))
    console.print()
    console.print(Text("web-extract", style="bold"))
    console.print(grid)
    console.print()


def _body(console: Console, result: dict, trail: list, text: str, elapsed: float) -> None:
    width = min(console.width, MAX_WIDTH)
    verified = [r for r in trail if r["verdict"] == "verified"]
    rejected = [r for r in trail if r["verdict"] == "rejected"]
    for rec in verified:
        console.print(_verified(console, rec, text, width))
    if rejected:
        console.print(Text.assemble(("rejected", "bold red"),
                                    ("  the model returned these, the verifier dropped them", "dim")))
        for rec in rejected:
            console.print(_rejected(console, rec, width))
    if not trail:
        console.print(Text("No quotes came back for this question.", style="dim"))
    _, _, sep = _marks(console)
    line = Text.assemble(
        (f"{len(verified)} verified", "bold green" if verified else "dim"),
        (f" {sep} ", "dim"),
        (f"{len(rejected)} rejected", "bold red" if rejected else "dim"),
        (f" {sep} {elapsed:.1f} s {sep} {_plural(result['windows'], 'window')}", "dim"))
    if result["windows_failed"]:
        line.append(f" {sep} {result['windows_failed']} failed", style="yellow")
    console.print()
    console.print(line)


def render(console: Console, sources: list[str], question: str, model: str, result: dict,
           trail: list, text: str, elapsed: float) -> None:
    """Print the whole human view: header, verified quotes in context, rejected quotes, summary."""
    _header(console, sources, question, model)
    _body(console, result, trail, text, elapsed)


class View:
    """The live view: header at once, a spinner with the current step, then the result."""

    def __init__(self, sources: list[str], question: str, model: str,
                 console: Console | None = None):
        self.console = console or Console()
        self.sources, self.question, self.model = sources, question, model
        self._status = None

    def __enter__(self) -> "View":
        _header(self.console, self.sources, self.question, self.model)
        self._status = self.console.status("starting", spinner="dots")
        self._status.start()
        return self

    def __exit__(self, *exc) -> None:
        self.stop()

    def stop(self) -> None:
        if self._status:
            self._status.stop()
            self._status = None

    def set(self, step: str) -> None:
        if self._status:
            self._status.update(step)

    def progress(self, event: str, k: int, n: int) -> None:
        if event == "chunked":
            self.set(f"chunking the source into {_plural(n, 'window')}")
        else:
            self.set(f"waiting on the model, window {k}/{n}")

    def show(self, result: dict, trail: list, text: str, elapsed: float) -> None:
        self.stop()
        _body(self.console, result, trail, text, elapsed)
