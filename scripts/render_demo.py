#!/usr/bin/env python3
"""Capture and render the local-only web-extract README demo.

Run ``python3 scripts/render_demo.py`` to regenerate the GIF from the transcript.
Run ``python3 scripts/render_demo.py --capture`` to rebuild the transcript with the
real CLI, a temporary source fixture, and a loopback-only fake chat endpoint,
then regenerate the GIF. ``--check`` validates and fully decodes the GIF and
requires byte-for-byte deterministic regeneration. The tool needs Pillow;
capture otherwise uses only the standard library plus the package's existing
requests dependency.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
TRANSCRIPT = ROOT / "scripts" / "demo_transcript.json"
GIF = ROOT / "docs" / "assets" / "demo.gif"
SOURCE_FILE = "demo-source.md"
QUESTION = "Which option writes a report?"
REAL_QUOTE = "Reports are written only when --report is set."
FAKE_QUOTE = "The --report flag sends private documents to a public server."
SOURCE_TEXT = f"# Demo guide\n\n{REAL_QUOTE}\n"
MODEL_REPLY = f'"{REAL_QUOTE}"\n"{FAKE_QUOTE}"'
COMMAND = f'python3 extract.py {SOURCE_FILE} "{QUESTION}" --json'
ACTION = (
    "Create a temporary local source, serve one fixed reply from a loopback-only "
    "OpenAI-compatible fake endpoint, and run the real CLI against that source."
)

WIDTH, HEIGHT = 920, 600
FINAL_HOLD_MS = 2800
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
               face: ImageFont.FreeTypeFont, color: str, width: int,
               spacing: int = 8) -> int:
    for line in lines:
        draw.text((x, y), line, font=face, fill=COLORS[color])
        y += face.size + spacing
    return y


def base_frame() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGB", (WIDTH, HEIGHT), COLORS["bg"])
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, WIDTH, 44), fill=COLORS["panel"])
    draw.line((0, 44, WIDTH, 44), fill=COLORS["border"], width=1)
    for index, color in enumerate(("red", "amber", "green")):
        x = 20 + index * 21
        draw.ellipse((x, 16, x + 11, 27), fill=COLORS[color])
    title = font(15)
    draw.text((WIDTH / 2, 22), "web-extract", font=title, fill=COLORS["muted"], anchor="mm")
    draw.text((28, 66), "LOCAL-ONLY WORKFLOW", font=font(14), fill=COLORS["blue"])
    draw.text((28, 91), "Safe fixture  ->  fake chat endpoint  ->  source check",
              font=font(16), fill=COLORS["muted"])
    footer = "No external network  |  No credentials  |  Synthetic source"
    draw.text((WIDTH / 2, 578), footer, font=font(12), fill=COLORS["muted"], anchor="mm")
    return image, draw


def command_frame(transcript: dict, typed: str | None = None) -> Image.Image:
    image, draw = base_frame()
    draw.text((28, 139), "COMMAND", font=font(13), fill=COLORS["muted"])
    command = transcript["command"] if typed is None else typed
    draw_lines(draw, wrap_text("$ " + command, font(17), WIDTH - 56),
               28, 162, font(17), "blue", WIDTH - 56, 7)
    return image


def source_frame(transcript: dict) -> Image.Image:
    image = command_frame(transcript)
    draw = ImageDraw.Draw(image)
    draw.line((28, 218, WIDTH - 28, 218), fill=COLORS["border"], width=1)
    draw.text((28, 242), "SOURCE", font=font(13), fill=COLORS["muted"])
    draw.text((28, 266), transcript["source_file"], font=font(17), fill=COLORS["text"])
    draw.text((28, 306), "ENDPOINT", font=font(13), fill=COLORS["muted"])
    draw.text((28, 330), "127.0.0.1  |  fake OpenAI-compatible server",
              font=font(16), fill=COLORS["text"])
    return image


def reply_frame(transcript: dict, count: int) -> Image.Image:
    image = source_frame(transcript)
    draw = ImageDraw.Draw(image)
    draw.text((28, 382), "MODEL REPLY (FAKE)", font=font(13), fill=COLORS["amber"])
    quotes = re.findall(r'"([^"]*)"', transcript["fake_model_reply"])
    y = 408
    for index, quote in enumerate(quotes[:count], start=1):
        lines = wrap_text(f'{index}. "{quote}"', font(16), WIDTH - 56)
        y = draw_lines(draw, lines, 28, y, font(16), "text", WIDTH - 56, 6)
    return image


def checking_frame(transcript: dict, dots: int) -> Image.Image:
    image = reply_frame(transcript, 2)
    draw = ImageDraw.Draw(image)
    label = "CHECKING BOTH QUOTES AGAINST " + transcript["source_file"]
    draw.text((28, 524), label + "." * dots, font=font(15), fill=COLORS["muted"])
    return image


def result_frame(transcript: dict) -> Image.Image:
    result = json.loads(transcript["stdout"])
    image, draw = base_frame()
    draw.rounded_rectangle((28, 132, WIDTH - 28, 548), radius=12,
                           fill=COLORS["panel"], outline=COLORS["border"], width=1)
    draw.text((52, 156), "SOURCE CHECK COMPLETE", font=font(20), fill=COLORS["green"])
    draw.text((52, 199), f'{len(result["quotes"])} verified quote',
              font=font(15), fill=COLORS["muted"])
    y = 235
    for quote in result["quotes"]:
        y = draw_lines(draw, wrap_text(f'> "{quote}"', font(20), WIDTH - 104),
                       52, y, font(20), "text", WIDTH - 104, 9)
    draw.line((52, 329, WIDTH - 52, 329), fill=COLORS["border"], width=1)
    counts = (
        ("dropped_not_in_source", result["dropped_not_in_source"], "red"),
        ("dropped_too_short", result["dropped_too_short"], "muted"),
        ("windows_failed", result["windows_failed"], "muted"),
    )
    y = 352
    for label, value, color in counts:
        draw.text((52, y), label, font=font(17), fill=COLORS[color])
        value_text = str(value)
        value_width = font(19).getlength(value_text)
        draw.text((WIDTH - 52 - value_width, y - 1), value_text,
                  font=font(19), fill=COLORS[color])
        y += 39
    draw.text((52, 487), "Only text found in the source reaches the result.",
              font=font(15), fill=COLORS["muted"])
    return image


def build_frames(transcript: dict) -> tuple[list[Image.Image], list[int]]:
    frames: list[Image.Image] = []
    durations: list[int] = []

    def add(image: Image.Image, duration: int) -> None:
        frames.append(image)
        durations.append(duration)

    add(base_frame()[0], 500)
    command = transcript["command"]
    for end in range(2, len(command) + 1, 2):
        add(command_frame(transcript, command[:end]), 35)
    add(command_frame(transcript), 350)
    add(source_frame(transcript), 300)
    add(reply_frame(transcript, 0), 300)
    add(reply_frame(transcript, 1), 650)
    add(reply_frame(transcript, 2), 650)
    for dots in range(1, 9):
        add(checking_frame(transcript, dots % 3 + 1), 90)
    add(result_frame(transcript), FINAL_HOLD_MS)
    return frames, durations


def encode_gif(transcript: dict) -> bytes:
    frames, durations = build_frames(transcript)
    palette = Image.new("P", (1, 1))
    swatches = list(COLORS.values())
    palette.putpalette([component for color in swatches for component in color] + [0] * (768 - 3 * len(swatches)))
    indexed = [frame.quantize(palette=palette, dither=Image.Dither.NONE) for frame in frames]
    output = io.BytesIO()
    indexed[0].save(output, format="GIF", save_all=True, append_images=indexed[1:],
                    duration=durations, loop=0, optimize=True, disposal=1)
    return output.getvalue()


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def expected_output(transcript: dict) -> str:
    source = normalize(transcript["source_text"])
    quotes: list[str] = []
    seen: set[str] = set()
    dropped = 0
    too_short = 0
    for match in re.findall(r'"([^"]*)"', transcript["fake_model_reply"]):
        quote = match.strip()
        if len(quote) < 25:
            too_short += 1
        elif len(quote) <= 300 and normalize(quote) in source and normalize(quote) not in seen:
            seen.add(normalize(quote))
            quotes.append(quote)
        elif len(quote) <= 300 and normalize(quote) not in source:
            dropped += 1
    payload = {
        "source": transcript["source_file"],
        "question": transcript["question"],
        "windows": 1,
        "windows_failed": 0,
        "quotes": quotes,
        "dropped_not_in_source": dropped,
        "dropped_too_short": too_short,
    }
    return json.dumps(payload, ensure_ascii=False, indent=1) + "\n"


def verify_transcript(transcript: dict) -> None:
    if transcript.get("schema_version") != 1:
        raise ValueError("unsupported transcript schema")
    if transcript.get("command") != COMMAND or transcript.get("action") != ACTION:
        raise ValueError("transcript does not record the exact demo command and action")
    if transcript.get("source_file") != SOURCE_FILE or transcript.get("question") != QUESTION:
        raise ValueError("unexpected source or question")
    if transcript.get("source_text") != SOURCE_TEXT or transcript.get("fake_model_reply") != MODEL_REPLY:
        raise ValueError("fixture or fake reply differs from the safe capture recipe")
    result = json.loads(transcript["stdout"])
    if result["quotes"] != [REAL_QUOTE] or result["dropped_not_in_source"] != 1:
        raise ValueError("demo must keep one real quote and drop one fabricated quote")
    if result["dropped_too_short"] != 0 or result["windows_failed"] != 0:
        raise ValueError("unexpected drop or window failure count")
    if transcript["stdout"] != expected_output(transcript):
        raise ValueError("stdout is not the exact output implied by the fixture and reply")
    if transcript.get("stderr") != "" or transcript.get("exit_code") != 0:
        raise ValueError("captured CLI run did not exit cleanly")
    capture = transcript.get("capture", {})
    if capture.get("rebuild_command") != "python3 scripts/render_demo.py --capture":
        raise ValueError("missing exact transcript-capture rebuild command")
    serialized = json.dumps(transcript)
    forbidden = (r"/home/", r"/Users/", r"/root/", r"[A-Za-z]:\\", r"https?://", r"Bearer\s", r"LLM_API_KEY=")
    if any(re.search(pattern, serialized) for pattern in forbidden):
        raise ValueError("transcript contains a path, external URL, or credential material")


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


def capture() -> dict:
    requests_seen: list[dict] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            if self.path != "/v1/chat/completions" or self.headers.get("Authorization"):
                self.send_error(400)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(length))
                prompt = payload["messages"][0]["content"]
            except (ValueError, KeyError, IndexError, TypeError):
                self.send_error(400)
                return
            if payload.get("model") != "demo-model" or SOURCE_TEXT.strip() not in prompt or QUESTION not in prompt:
                self.send_error(400)
                return
            requests_seen.append(payload)
            body = json.dumps({"choices": [{"message": {"role": "assistant", "content": MODEL_REPLY}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with tempfile.TemporaryDirectory(prefix="web-extract-demo-") as directory:
            work = Path(directory)
            shutil.copyfile(ROOT / "extract.py", work / "extract.py")
            shutil.copyfile(ROOT / "llm_env.py", work / "llm_env.py")
            (work / SOURCE_FILE).write_text(SOURCE_TEXT, encoding="utf-8")
            environment = {
                "PATH": os.environ.get("PATH", ""),
                "PYTHONUNBUFFERED": "1",
                "NO_PROXY": "127.0.0.1,localhost",
                "no_proxy": "127.0.0.1,localhost",
                "LLM_BASE_URL": f"http://127.0.0.1:{server.server_port}/v1",
                "LLM_MODEL": "demo-model",
            }
            completed = subprocess.run(
                ["python3", "extract.py", SOURCE_FILE, QUESTION, "--json"],
                cwd=work, env=environment, capture_output=True, text=True, timeout=15,
            )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
    if completed.returncode != 0 or completed.stderr:
        raise RuntimeError(f"CLI capture failed: exit {completed.returncode}: {completed.stderr.strip()}")
    if len(requests_seen) != 1:
        raise RuntimeError(f"expected one fake-endpoint request, saw {len(requests_seen)}")
    return {
        "schema_version": 1,
        "title": "One verified quote, one fabricated quote dropped",
        "command": COMMAND,
        "action": ACTION,
        "source_file": SOURCE_FILE,
        "source_text": SOURCE_TEXT,
        "question": QUESTION,
        "fake_model_reply": MODEL_REPLY,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
        "exit_code": completed.returncode,
        "capture": {
            "rebuild_command": "python3 scripts/render_demo.py --capture",
            "working_directory": "A temporary directory created and removed by the script.",
            "endpoint": "One HTTP server bound only to 127.0.0.1 on an ephemeral port.",
            "credentials": "None; the child environment omits LLM_API_KEY.",
            "cleanup": "The temporary source, copied CLI files, and endpoint are removed when capture finishes.",
        },
    }


def selftest() -> None:
    transcript = json.loads(TRANSCRIPT.read_text(encoding="utf-8"))
    verify_transcript(transcript)
    broken = copy.deepcopy(transcript)
    broken["stdout"] = broken["stdout"].replace('"dropped_not_in_source": 1', '"dropped_not_in_source": 0')
    try:
        verify_transcript(broken)
    except ValueError:
        pass
    else:
        raise AssertionError("transcript check accepted an incorrect drop count")
    unsafe = copy.deepcopy(transcript)
    unsafe["action"] += " /home/example"
    try:
        verify_transcript(unsafe)
    except ValueError:
        pass
    else:
        raise AssertionError("transcript check accepted a private path")
    wrapped = wrap_text("A long sentence " * 30, font(17), 300)
    assert all(font(17).getlength(line) <= 300 for line in wrapped)
    _, _, seconds, hold, _ = decode_gif(render(transcript))
    assert 5 <= seconds <= 15 and 2000 <= hold <= 3000
    print("render_demo selftest: ok (transcript, wrapping, safety, GIF timing)")


def check() -> None:
    transcript = json.loads(TRANSCRIPT.read_text(encoding="utf-8"))
    verify_transcript(transcript)
    expected = render(transcript)
    actual = GIF.read_bytes()
    if actual != expected:
        raise ValueError("docs/assets/demo.gif differs from deterministic transcript rendering")
    size, frames, seconds, hold, byte_count = decode_gif(actual)
    digest = hashlib.sha256(actual).hexdigest()[:12]
    print(f"render_demo check: ok ({size[0]}x{size[1]}, {frames} frames, {seconds:.2f}s, "
          f"final hold {hold / 1000:.2f}s, {byte_count} bytes, sha256 {digest}, full decode, deterministic)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true", help="validate and fully decode the deterministic GIF")
    modes.add_argument("--capture", action="store_true", help="recapture with the real CLI and fake loopback endpoint")
    modes.add_argument("--selftest", action="store_true", help="run plain offline assertions")
    args = parser.parse_args()
    if args.capture:
        transcript = capture()
        verify_transcript(transcript)
        TRANSCRIPT.write_text(json.dumps(transcript, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        data = render(transcript)
        GIF.parent.mkdir(parents=True, exist_ok=True)
        GIF.write_bytes(data)
        result = json.loads(transcript["stdout"])
        print(f"capture: 1 loopback request, exit 0, {len(result['quotes'])} verified quote, "
              f"{result['dropped_not_in_source']} dropped_not_in_source")
        print(f"wrote: scripts/demo_transcript.json and docs/assets/demo.gif")
        return 0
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
    size, frames, seconds, hold, byte_count = decode_gif(data)
    print(f"demo.gif: {size[0]}x{size[1]}, {frames} frames, {seconds:.2f}s, "
          f"final hold {hold / 1000:.2f}s, {byte_count} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
