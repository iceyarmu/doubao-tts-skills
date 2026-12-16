#!/usr/bin/env python3
"""Synthesize text to audio via the Doubao Speech HTTP unidirectional streaming API."""

import argparse
import base64
import errno
import http.client
import json
import os
import shlex
import shutil
import sys
import tempfile
import uuid
from contextlib import closing
from pathlib import Path
from urllib.parse import quote

FORMATS = {".mp3": "mp3", ".pcm": "pcm", ".ogg": "ogg_opus"}
MAX_TEXT_3 = 10000
SPEECH_KEY = "VOLCENGINE_SPEECH_API_KEY"
APP_ID = "VOLCENGINE_APP_ID"
ACCESS_KEY = "VOLCENGINE_ACCESS_KEY"
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
DEFAULT_VOICES = {
    "3.0": "multi_female_tuanzi_v3_uranus_bigtts",
    "2.0": "zh_female_vv_uranus_bigtts",
    "1.0": "zh_female_cancan_mars_bigtts",
}


class SynthesisError(Exception):
    pass


class TTSParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, f"Invalid arguments: {message}\n")


def parse_args(argv):
    parser = TTSParser(description=__doc__, allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("content", nargs="?", help="Text to synthesize, optionally with emotion tags")
    source.add_argument("--input", type=Path, metavar="PATH", help="Read text from a UTF-8 file")
    parser.add_argument(
        "--voice", help="Voice ID (defaults to Tuanzi 3.0, Vivi 2.0, or Cancan 1.0 by model)"
    )
    parser.add_argument(
        "--output", type=Path, help="Output path (defaults to a unique MP3 file in the system temp dir)"
    )
    parser.add_argument("--model", choices=DEFAULT_VOICES, default="3.0", help="Model version (default: 3.0)")
    parser.add_argument("--speed", type=float, default=1.0, help="Speed multiplier, 0.5-2.0 (default: 1.0)")
    parser.add_argument("--volume", type=float, default=1.0, help="Volume multiplier, 0.5-2.0 (default: 1.0)")
    parser.add_argument("--pitch", type=int, help="Pitch offset, -12 to 12 (3.0 only)")
    parser.add_argument(
        "--instruction", action="append", help="Delivery instruction, repeatable (3.0 / 2.0 only)"
    )
    parser.add_argument("--language", help="Language or dialect code (3.0 only, default: auto)")
    parser.add_argument("--sample-rate", type=int, choices=(8000, 16000, 22050, 24000, 32000, 44100, 48000))
    parser.add_argument("--bit-rate", type=int, choices=(64000, 160000), help="Bit rate for MP3 / Opus")
    parser.add_argument("--no-fidelity-boost", action="store_true", help="Enable all 82 audio tags (3.0 only)")
    parser.add_argument(
        "--no-inline-tag", action="store_true", help="Disable inline emotion tag parsing (3.0 only)"
    )
    parser.add_argument("--resource-id", help="Legacy model resource ID, e.g. seed-icl-2.0")
    args = parser.parse_args(argv)
    if args.voice is None:
        args.voice = DEFAULT_VOICES[args.model]

    if args.input is not None:
        try:
            with args.input.open(encoding="utf-8-sig", newline="") as source_file:
                args.content = source_file.read(MAX_TEXT_3 + 1 if args.model == "3.0" else -1)
        except UnicodeDecodeError:
            parser.error(f"Input file must be UTF-8 encoded: {args.input}")
        except OSError as exc:
            parser.error(f"Unable to read input file: {exc}")
    if args.model == "3.0" and len(args.content) > MAX_TEXT_3:
        parser.error(f"Model 3.0 supports at most {MAX_TEXT_3} characters per request")
    if not args.content.strip():
        parser.error("Synthesis text cannot be empty")
    if args.model == "3.0":
        if args.resource_id is not None:
            parser.error("--resource-id is only supported for legacy models")
    elif (
        args.pitch is not None or args.language is not None or args.no_inline_tag or args.no_fidelity_boost
    ):
        parser.error("--pitch, --language, --no-inline-tag, and --no-fidelity-boost are only supported for 3.0")
    if args.model == "1.0" and args.instruction:
        parser.error("Model 1.0 does not support --instruction")
    if not (0.5 <= args.speed <= 2 and 0.5 <= args.volume <= 2):
        parser.error("--speed and --volume must be between 0.5 and 2.0")
    if args.pitch is not None and not -12 <= args.pitch <= 12:
        parser.error("--pitch must be between -12 and 12")

    args.format = FORMATS.get(args.output.suffix.lower()) if args.output is not None else "mp3"
    if not args.format:
        parser.error("--output only supports .mp3, .pcm, or .ogg")
    if args.format == "ogg_opus" and args.sample_rate not in (None, 48000):
        parser.error("Ogg Opus only supports 48000 Hz")
    args.sample_rate = args.sample_rate or (48000 if args.format == "ogg_opus" else 24000)
    if args.format == "pcm" and args.bit_rate is not None:
        parser.error("PCM does not support --bit-rate")
    if args.format == "mp3" and args.sample_rate == 8000 and args.bit_rate == 160000:
        parser.error("8000 Hz MP3 only supports 64000 bps")
    return args


def credentials():
    values = {name: os.getenv(name, "").strip() for name in (SPEECH_KEY, APP_ID, ACCESS_KEY)}
    if not any(values.values()) and ENV_FILE.is_file():
        for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.strip().removeprefix("export ").partition("=")
            if name.strip() in values:
                parts = shlex.split(value, comments=True)
                values[name.strip()] = parts[0] if parts else ""
    return values


def auth_headers(values):
    key = values[SPEECH_KEY]
    if key:
        return {"X-Api-Key": key}
    app = values[APP_ID]
    access = values[ACCESS_KEY]
    if not app or not access:
        missing = [name for name, value in ((APP_ID, app), (ACCESS_KEY, access)) if not value]
        raise SynthesisError(f"Set {SPEECH_KEY} or complete legacy credentials; missing {', '.join(missing)}")
    return {"X-Api-App-Id": app, "X-Api-Access-Key": access}


def build_request(args, values):
    headers = {"Content-Type": "application/json", **auth_headers(values)}
    request_id = str(uuid.uuid4())
    audio = {"format": args.format, "sample_rate": args.sample_rate}
    if args.format != "pcm":
        audio["bit_rate"] = args.bit_rate or 64000

    if args.model == "3.0":
        host = "voice.cn-beijing.volces.com"
        path = f"/api/v3/text-to-speech/{quote(args.voice, safe='')}/streaming"
        headers["X-Request-Id"] = request_id
        body = {
            "model_id": "doubao-seed-tts-3.0",
            "text": args.content,
            "language_code": args.language or "auto",
            "output_format": audio,
            "enable_inline_tag": not args.no_inline_tag,
            "voice_settings": {
                "speed": args.speed,
                "volume": args.volume,
                "pitch": args.pitch or 0,
                "instructions": args.instruction or [],
                "fidelity_boost": not args.no_fidelity_boost,
            },
        }
    else:
        host = "openspeech.bytedance.com"
        path = "/api/v3/tts/unidirectional"
        headers["X-Api-Request-Id"] = request_id
        headers["X-Api-Resource-Id"] = args.resource_id or f"seed-tts-{args.model}"
        audio["speech_rate"] = round(args.speed * 100) - 100
        audio["loudness_rate"] = round(args.volume * 100) - 100
        params = {"text": args.content, "speaker": args.voice, "audio_params": audio}
        if args.instruction:
            params["additions"] = json.dumps({"context_texts": args.instruction}, ensure_ascii=False)
        body = {"req_params": params}
    return host, path, headers, json.dumps(body, ensure_ascii=False).encode("utf-8")


def error_detail(data):
    if not isinstance(data, dict):
        return "Unexpected response format"
    error = data.get("error", data)
    if isinstance(error, str) and error:
        return error
    if not isinstance(error, dict):
        return "Server returned an error"
    fields = ("code", "request_id", "param", "message")
    return " ".join(str(error[k]) for k in fields if k in error) or "Server returned an error"


def stream_audio(response, modern):
    # HTTPResponse iterates line-by-line so JSONL events can span multiple HTTP chunks.
    ready = False
    for line in response:
        if not line.strip():
            continue
        event = json.loads(line)
        if not isinstance(event, dict):
            raise SynthesisError("Invalid JSONL event")
        if modern:
            kind = event.get("event")
            if kind == "error":
                raise SynthesisError(error_detail(event))
            if kind == "ready":
                ready = True
                continue
            if kind == "alignment":
                continue
            if kind == "final":
                reason = event.get("reason")
                if reason != "TTS_STREAM_FINAL_REASON_CLOSED":
                    raise SynthesisError(f"3.0 audio stream ended abnormally: {reason or 'missing reason'}")
                if event.get("is_final", True) is not True:
                    raise SynthesisError("Invalid is_final flag in 3.0 final event")
                return
            if not ready or kind != "audio":
                raise SynthesisError("Unexpected 3.0 event or missing ready event")
            chunk = event.get("audio")
        else:
            code = event.get("code")
            if code == 20000000:
                return
            if code != 0:
                raise SynthesisError(error_detail(event))
            chunk = event.get("data")
            if chunk is None or chunk == "":  # Carries only timestamps or usage metadata
                continue
        if not isinstance(chunk, str):
            raise SynthesisError("Invalid audio payload format")
        yield base64.b64decode(chunk, validate=True)
    raise SynthesisError("Audio stream interrupted before final event")


def publish_audio(pending, out):
    """Publish atomically when possible; fall back to exclusive create on volumes without hard links."""
    try:
        os.link(pending, out)
        return
    except OSError as exc:
        if exc.errno not in (errno.ENOTSUP, errno.ENOSYS, errno.EPERM, errno.EXDEV):
            raise

    # Preserve source permissions on creation so audio is not exposed in shared temp directories.
    mode = pending.stat().st_mode & 0o777
    target = None
    try:
        with (
            pending.open("rb") as source,
            open(out, "xb", opener=lambda path, flags: os.open(path, flags, mode)) as target,
        ):
            shutil.copyfileobj(source, target)
    except BaseException:
        if target is not None:
            out.unlink(missing_ok=True)
        raise


def synthesize(args, values):
    host, path, headers, body = build_request(args, values)
    out = args.output or Path(tempfile.gettempdir()) / f"doubao-tts-{uuid.uuid4().hex}.mp3"
    if os.path.lexists(out):
        raise SynthesisError(f"Output file already exists, choose another path: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, suffix=".part") as directory:
        pending = Path(directory) / "audio"
        with (
            pending.open("xb") as temp,
            closing(http.client.HTTPSConnection(host, timeout=300)) as connection,
        ):
            connection.request("POST", path, body=body, headers=headers)
            with connection.getresponse() as response:
                if response.status != 200:
                    try:
                        detail = error_detail(json.loads(response.read(65536)))
                    except ValueError:
                        detail = "Server did not return JSON error details"
                    raise SynthesisError(f"HTTP {response.status} {detail}")
                for chunk in stream_audio(response, args.model == "3.0"):
                    temp.write(chunk)
            if temp.tell() == 0:
                raise SynthesisError("No audio data received")
        if args.output is None:
            pending.chmod(0o600)
        publish_audio(pending, out)
        return out


def main(argv=None):
    args = parse_args(argv)
    values = {}
    try:
        values = credentials()
        out = synthesize(args, values)
    except (SynthesisError, OSError, http.client.HTTPException, ValueError) as exc:
        message = str(exc)
        # Redact full secrets before truncating so partial secret prefixes are never leaked.
        for secret in sorted(values.values(), key=len, reverse=True):
            if secret:
                message = message.replace(secret, "***")
        print(f"Synthesis failed: {message[:500]}", file=sys.stderr)
        return 1
    print(
        f"Synthesis succeeded: TTS {args.model}, {args.format.upper()}, {args.sample_rate} Hz",
        file=sys.stderr,
    )
    print(out.absolute())
    return 0


if __name__ == "__main__":
    sys.exit(main())
