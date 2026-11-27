#!/usr/bin/env python3
"""Render the web-extract demo GIF from the recorded real-model transcript.

``python3 scripts/render_demo.py`` rebuilds docs/assets/demo.gif offline from
scripts/demo_transcript.json. ``--check`` validates the transcript against the
real-capture schema, decodes the GIF fully, and requires byte-for-byte
deterministic regeneration. ``--selftest`` runs offline assertions. The only
dependency is Pillow.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import io
import json
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
TRANSCRIPT = ROOT / "scripts" / "demo_transcript.json"
GIF = ROOT / "docs" / "assets" / "demo.gif"
POSTER = ROOT / "docs" / "assets" / "demo-poster.png"

SOURCE_FILE = "scripts/demo_source.md"
QUESTION = "Where does the --report option write the generated summary?"
DISPLAY_COMMAND = f'python3 extract.py {SOURCE_FILE} "{QUESTION}" --json'
SOURCE_SHA256 = "217b8e78aae79174b337deb14893aea7776cdb4c167fbc73ecf9089aded34aff"
STDOUT_SHA256 = "bb9a11733ddf57a4d8df9eb08d109795329c1a96a494867220396c4b8de8b749"
EVIDENCE_RESULT_SHA256 = "79e259b5cdd603ad17f82fd335a99ed4c98c72dd358833841d3c740530d358ed"
ELAPSED_S = 5.842
EXPECTED_QUOTES = [
    "The --report option writes the generated summary to the chosen path.",
    "The generated summary to the chosen path.",
]
PROVENANCE = {
    "kind": "real-model-terminal",
    "model": "Qwen/Qwen2.5-7B-Instruct-AWQ",
    "python": "3.13.16",
    "torch": "2.14.0+cu130",
    "vllm": "0.34.0",
    "gpu": "Tesla T4",
    "runtime": "disposable Google Colab runtime",
    "evidence_result_sha256": EVIDENCE_RESULT_SHA256,
}
TRANSCRIPT_KEYS = {
    "schema_version", "title", "display_command", "source_file", "source_sha256",
    "source_text", "question", "provenance", "stdout", "stdout_sha256", "stderr",
    "exit_code", "elapsed_s",
}
FORBIDDEN = (
    r"/home/", r"/Users/", r"/root/", r"[A-Za-z]:\\", r"https?://", r"127\.0\.0\.1",
    r"Bearer\s", r"LLM_API_KEY=", r"LLM_BASE_URL", r"LLM_MODEL", r"\bfake\b", r"demo-model",
)

WIDTH, HEIGHT = 920, 680
MARGIN = 28
INNER = WIDTH - 2 * MARGIN
FOOTER_Y = HEIGHT - 26
BODY_LIMIT = FOOTER_Y - 14
FINAL_HOLD_MS = 2600
COLORS = {
    "bg": (12, 17, 23),
    "panel": (20, 27, 35),
    "border": (43, 54, 68),
    "text": (225, 232, 240),
    "muted": (148, 161, 178),
    "blue": (96, 165, 250),
    "green": (83, 223, 131),
    "red": (255, 107, 107),
    "amber": (250, 189, 80),
}


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def font(size: int) -> ImageFont.FreeTypeFont:
    """Use Pillow's embedded font so output does not depend on host fonts."""
    return ImageFont.load_default(size=size)


def wrap_text(text: str, face: ImageFont.FreeTypeFont, width: int) -> list[str]:
    """Wrap text by rendered pixel width, including unusually long tokens."""
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if current and face.getlength(candidate) > width:
            lines.append(current)
            current = ""
        while face.getlength(word) > width:
            cut = 1
            while cut < len(word) and face.getlength(word[:cut + 1]) <= width:
                cut += 1
            if current:
                lines.append(current)
                current = ""
            lines.append(word[:cut])
            word = word[cut:]
        current = f"{current} {word}".strip()
    if current or not lines:
        lines.append(current)
    return lines


def draw_lines(draw: ImageDraw.ImageDraw, lines: list[str], x: int, y: int,
               face: ImageFont.FreeTypeFont, color: str, spacing: int = 6) -> int:
    for line in lines:
        draw.text((x, y), line, font=face, fill=COLORS[color])
        y += face.size + spacing
    return y


def label(draw: ImageDraw.ImageDraw, y: int, text: str) -> int:
    draw.text((MARGIN, y), text, font=font(13), fill=COLORS["muted"])
    return y + 22


def rule(draw: ImageDraw.ImageDraw, y: int) -> int:
    draw.line((MARGIN, y, WIDTH - MARGIN, y), fill=COLORS["border"], width=1)
    return y + 16


def base_frame(transcript: dict) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGB", (WIDTH, HEIGHT), COLORS["bg"])
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, WIDTH, 44), fill=COLORS["panel"])
    draw.line((0, 44, WIDTH, 44), fill=COLORS["border"], width=1)
    for index, color in enumerate(("red", "amber", "green")):
        x = 20 + index * 21
        draw.ellipse((x, 16, x + 11, 27), fill=COLORS[color])
    draw.text((WIDTH / 2, 22), "web-extract", font=font(15), fill=COLORS["muted"], anchor="mm")
    draw.text((MARGIN, 66), "REAL MODEL RUN", font=font(14), fill=COLORS["blue"])
    gpu = PROVENANCE["gpu"]
    draw.text((MARGIN, 90), f"{PROVENANCE['model']}  on  {gpu}", font=font(16), fill=COLORS["muted"])
    draw.text((WIDTH / 2, FOOTER_Y), "Recorded Colab capture  |  rendered offline from the transcript",
              font=font(12), fill=COLORS["muted"], anchor="mm")
    return image, draw


def page(transcript: dict, stage: int, typed: str | None = None) -> Image.Image:
    """Draw the demo screen at one stage. Sections append top to bottom, never over each other."""
    image, draw = base_frame(transcript)
    y = label(draw, 130, "COMMAND")
    command = transcript["display_command"] if typed is None else typed
    y = draw_lines(draw, wrap_text("$ " + command, font(17), INNER), MARGIN, y, font(17), "blue", 7)
    y += 16
    if stage >= 1:
        y = rule(draw, y)
        y = label(draw, y, "SOURCE")
        y = text_block(draw, f"{transcript['source_file']}  (generated fixture, not private)", y, font(16), "text")
        y += 10
        y = label(draw, y, "PROVENANCE")
        p = transcript["provenance"]
        for row in (
            f"Model  {p['model']}",
            f"Hardware  {p['gpu']}, {p['runtime']}",
            f"Stack  Python {p['python']}  |  torch {p['torch']}  |  vLLM {p['vllm']}",
        ):
            y = text_block(draw, row, y, font(15), "muted")
        y += 14
    quotes = json.loads(transcript["stdout"])["quotes"]
    if stage >= 2:
        y = label(draw, y, f"RETURNED SPANS  ({len(quotes)})")
    for index, quote in enumerate(quotes[:max(0, stage - 1)], start=1):
        y = text_block(draw, f'{index}. "{quote}"', y, font(16), "text")
        y += 8
    if stage >= 4:
        y += 4
        y = text_block(draw, "Span 2 overlaps span 1: same sentence, shorter. "
                             "It matches the source only after case folding.", y, font(15), "amber")
        y += 12
    if stage >= 5:
        y = rule(draw, y)
        y = label(draw, y, "RUN")
        r = json.loads(transcript["stdout"])
        stderr = "empty" if transcript["stderr"] == "" else "present"
        y = text_block(draw, f"elapsed {transcript['elapsed_s']} s  |  exit {transcript['exit_code']}"
                             f"  |  stderr {stderr}", y, font(15), "text")
        y = text_block(draw, f"windows {r['windows']}  |  windows_failed {r['windows_failed']}",
                       y, font(15), "text")
        y = text_block(draw, f"dropped_not_in_source {r['dropped_not_in_source']}"
                             f"  |  dropped_too_short {r['dropped_too_short']}", y, font(15), "text")
        y = text_block(draw, "Zero drops in this run, so this capture does not show rejection.",
                       y, font(15), "muted")
    if y > BODY_LIMIT:
        raise ValueError(f"layout overflows at stage {stage}: content ends at {y}, limit {BODY_LIMIT}")
    return image


def text_block(draw: ImageDraw.ImageDraw, text: str, y: int, face: ImageFont.FreeTypeFont,
               color: str) -> int:
    return draw_lines(draw, wrap_text(text, face, INNER), MARGIN, y, face, color)


def build_frames(transcript: dict) -> tuple[list[Image.Image], list[int]]:
    frames: list[Image.Image] = []
    durations: list[int] = []

    def add(image: Image.Image, duration: int) -> None:
        frames.append(image)
        durations.append(duration)

    command = transcript["display_command"]
    add(page(transcript, 0, typed=""), 500)
    for end in range(2, len(command) + 1, 2):
        add(page(transcript, 0, typed=command[:end]), 35)
    add(page(transcript, 0), 350)
    add(page(transcript, 1), 400)
    add(page(transcript, 2), 500)
    add(page(transcript, 3), 650)
    add(page(transcript, 4), 800)
    add(page(transcript, 5), FINAL_HOLD_MS)
    return frames, durations


def palette_colors() -> list[tuple[int, int, int]]:
    """Fixed palette: the theme colours plus grey steps for antialiased text."""
    base, top = COLORS["bg"], COLORS["text"]
    greys = [tuple(round(base[i] + (top[i] - base[i]) * step / 15) for i in range(3))
             for step in range(16)]
    return list(COLORS.values()) + greys


def encode_gif(transcript: dict) -> bytes:
    frames, durations = build_frames(transcript)
    flat = [component for color in palette_colors() for component in color]
    palette = Image.new("P", (1, 1))
    palette.putpalette(flat + [0] * (768 - len(flat)))
    indexed = [frame.quantize(palette=palette, dither=Image.Dither.NONE) for frame in frames]
    output = io.BytesIO()
    indexed[0].save(output, format="GIF", save_all=True, append_images=indexed[1:],
                    duration=durations, loop=0, optimize=True, disposal=1)
    return output.getvalue()


def verify_transcript(transcript: dict) -> None:
    if transcript.get("schema_version") != 2:
        raise ValueError("unsupported transcript schema: only real-capture schema 2 is accepted")
    if set(transcript) != TRANSCRIPT_KEYS:
        raise ValueError("transcript keys differ from the real-capture schema")
    if transcript["display_command"] != DISPLAY_COMMAND or transcript["question"] != QUESTION:
        raise ValueError("transcript does not record the evidence command and question")
    if transcript["source_file"] != SOURCE_FILE:
        raise ValueError("unexpected source file")
    if sha256_text(transcript["source_text"]) != SOURCE_SHA256:
        raise ValueError("source fixture does not match its pinned hash")
    if transcript["provenance"] != PROVENANCE:
        raise ValueError("provenance differs from the successful real-model run")
    if sha256_text(transcript["stdout"]) != STDOUT_SHA256 or transcript["stdout_sha256"] != STDOUT_SHA256:
        raise ValueError("stdout is not the byte-exact successful CLI output")
    if transcript["stderr"] != "" or transcript["exit_code"] != 0 or transcript["elapsed_s"] != ELAPSED_S:
        raise ValueError("captured CLI run did not exit cleanly in the recorded time")
    result = json.loads(transcript["stdout"])
    if result["windows"] != 1 or result["windows_failed"] != 0:
        raise ValueError("expected one window with zero failures")
    if result["dropped_not_in_source"] != 0 or result["dropped_too_short"] != 0:
        raise ValueError("this capture had zero drops; the transcript must not claim rejection")
    if result["quotes"] != EXPECTED_QUOTES:
        raise ValueError("quotes differ from the two real returned spans")
    source = normalize(transcript["source_text"])
    for quote in result["quotes"]:
        if normalize(quote) not in source:
            raise ValueError("returned quote is not in the source fixture")
    if normalize(EXPECTED_QUOTES[1]) not in normalize(EXPECTED_QUOTES[0]):
        raise ValueError("the shorter span must overlap the first span")
    serialized = json.dumps(transcript)
    if any(re.search(pattern, serialized) for pattern in FORBIDDEN):
        raise ValueError("transcript contains a path, URL, endpoint, credential, or fake-output marker")


def decode_gif(data: bytes) -> tuple[tuple[int, int], int, float, int, int]:
    with Image.open(io.BytesIO(data)) as image:
        size = image.size
        durations: list[int] = []
        for index in range(image.n_frames):
            image.seek(index)
            image.load()
            durations.append(int(image.info.get("duration", 0)))
        if image.info.get("loop") != 0:
            raise ValueError("GIF must loop forever")
    return size, image.n_frames, sum(durations) / 1000, durations[-1], len(data)


def render(transcript: dict) -> bytes:
    data = encode_gif(transcript)
    size, _, seconds, hold, byte_count = decode_gif(data)
    if not 800 <= size[0] <= 1000:
        raise ValueError(f"GIF width {size[0]} is outside 800-1000 px")
    if not 5 <= seconds <= 15:
        raise ValueError(f"GIF duration {seconds:.2f}s is outside 5-15 seconds")
    if not 2000 <= hold <= 3000:
        raise ValueError(f"final hold {hold}ms is outside 2-3 seconds")
    if byte_count >= 2 * 1024 * 1024:
        raise ValueError(f"GIF is {byte_count} bytes; limit is 2 MiB")
    return data


def selftest() -> None:
    transcript = json.loads(TRANSCRIPT.read_text(encoding="utf-8"))
    verify_transcript(transcript)

    def rejected(candidate: dict, what: str) -> None:
        try:
            verify_transcript(candidate)
        except ValueError:
            return
        raise AssertionError(f"transcript check accepted {what}")

    rejected({"schema_version": 1, "command": "x", "fake_model_reply": "x", "stdout": "x"},
             "the old schema-1 capture")
    extra = copy.deepcopy(transcript)
    extra["fake_model_reply"] = "x"
    rejected(extra, "an extra key outside the real-capture schema")
    tampered = copy.deepcopy(transcript)
    tampered["stdout"] = tampered["stdout"].replace('"dropped_not_in_source": 0', '"dropped_not_in_source": 1')
    rejected(tampered, "stdout edited after capture")
    unsafe = copy.deepcopy(transcript)
    unsafe["title"] += " /home/example"
    rejected(unsafe, "a private path")
    endpoint = copy.deepcopy(transcript)
    endpoint["title"] = "see http://127.0.0.1:8000"
    rejected(endpoint, "a URL or loopback endpoint")

    wrapped = wrap_text("A long sentence " * 30, font(17), 300)
    assert all(font(17).getlength(line) <= 300 for line in wrapped)
    for stage in range(6):
        page(transcript, stage)
    _, _, seconds, hold, _ = decode_gif(render(transcript))
    assert 5 <= seconds <= 15 and 2000 <= hold <= 3000
    print("render_demo selftest: ok (schema 2 accepted, old and tampered captures rejected, "
          "layout fits every stage, GIF timing)")


def write_poster() -> None:
    with Image.open(GIF) as gif:
        gif.seek(gif.n_frames - 1)
        gif.convert("RGB").save(POSTER, optimize=True)


def check_poster(actual: bytes) -> None:
    if not POSTER.exists():
        raise ValueError("docs/assets/demo-poster.png is missing; run python3 scripts/render_demo.py")
    with Image.open(io.BytesIO(actual)) as gif, Image.open(POSTER) as poster:
        gif.seek(gif.n_frames - 1)
        if poster.convert("RGB").tobytes() != gif.convert("RGB").tobytes():
            raise ValueError("demo-poster.png differs from the GIF's final frame")


def check() -> None:
    transcript = json.loads(TRANSCRIPT.read_text(encoding="utf-8"))
    verify_transcript(transcript)
    expected = render(transcript)
    actual = GIF.read_bytes()
    if actual != expected:
        raise ValueError("docs/assets/demo.gif differs from deterministic transcript rendering")
    size, frames, seconds, hold, byte_count = decode_gif(actual)
    check_poster(actual)
    digest = hashlib.sha256(actual).hexdigest()[:12]
    print(f"render_demo check: ok ({size[0]}x{size[1]}, {frames} frames, {seconds:.2f}s, "
          f"final hold {hold / 1000:.2f}s, {byte_count} bytes, sha256 {digest}, full decode, deterministic)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true", help="validate and fully decode the deterministic GIF")
    modes.add_argument("--selftest", action="store_true", help="run plain offline assertions")
    args = parser.parse_args()
    if args.selftest:
        selftest()
        return 0
    if args.check:
        check()
        return 0
    transcript = json.loads(TRANSCRIPT.read_text(encoding="utf-8"))
    verify_transcript(transcript)
    data = render(transcript)
    GIF.parent.mkdir(parents=True, exist_ok=True)
    GIF.write_bytes(data)
    write_poster()
    size, frames, seconds, hold, byte_count = decode_gif(data)
    print(f"demo.gif: {size[0]}x{size[1]}, {frames} frames, {seconds:.2f}s, "
          f"final hold {hold / 1000:.2f}s, {byte_count} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
