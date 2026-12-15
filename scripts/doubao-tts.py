#!/usr/bin/env python3
"""通过豆包语音 HTTP 单向流式接口将文本合成为音频。"""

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
        self.exit(2, f"参数错误，{message}\n")


def parse_args(argv):
    parser = TTSParser(description=__doc__, allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("content", nargs="?", help="待朗读的原文，可含情感标签")
    source.add_argument("--input", type=Path, metavar="PATH", help="从 UTF-8 文本文件读取台词")
    parser.add_argument("--voice", help="音色 ID，默认按版本使用团子 3.0、Vivi 2.0 或灿灿 1.0")
    parser.add_argument("--output", type=Path, help="输出路径，默认在系统临时目录生成独立的 MP3 文件")
    parser.add_argument("--model", choices=DEFAULT_VOICES, default="3.0", help="模型版本，默认 3.0")
    parser.add_argument("--speed", type=float, default=1.0, help="语速倍率 0.5–2.0，默认 1")
    parser.add_argument("--volume", type=float, default=1.0, help="音量倍率 0.5–2.0，默认 1")
    parser.add_argument("--pitch", type=int, help="音高偏移 -12–12，限 3.0")
    parser.add_argument("--instruction", action="append", help="表达指令，可重复，限 3.0 / 2.0")
    parser.add_argument("--language", help="语种或方言代码，限 3.0，默认 auto")
    parser.add_argument("--sample-rate", type=int, choices=(8000, 16000, 22050, 24000, 32000, 44100, 48000))
    parser.add_argument("--bit-rate", type=int, choices=(64000, 160000), help="MP3 / Opus 码率")
    parser.add_argument("--no-fidelity-boost", action="store_true", help="使用完整的 82 个标签，限 3.0")
    parser.add_argument("--no-inline-tag", action="store_true", help="关闭情感标签解析，限 3.0")
    parser.add_argument("--resource-id", help="旧版模型资源 ID，例如 seed-icl-2.0")
    args = parser.parse_args(argv)
    if args.voice is None:
        args.voice = DEFAULT_VOICES[args.model]

    if args.input is not None:
        try:
            with args.input.open(encoding="utf-8-sig", newline="") as source_file:
                args.content = source_file.read(MAX_TEXT_3 + 1 if args.model == "3.0" else -1)
        except UnicodeDecodeError:
            parser.error(f"输入文件需要使用 UTF-8 编码，{args.input}")
        except OSError as exc:
            parser.error(f"无法读取输入文件，{exc}")
    if args.model == "3.0" and len(args.content) > MAX_TEXT_3:
        parser.error(f"3.0 单次请求最多 {MAX_TEXT_3} 字符")
    if not args.content.strip():
        parser.error("合成文本不能为空")
    if args.model == "3.0":
        if args.resource_id is not None:
            parser.error("--resource-id 仅适用于旧版接口")
    elif (
        args.pitch is not None or args.language is not None or args.no_inline_tag or args.no_fidelity_boost
    ):
        parser.error("--pitch、--language、--no-inline-tag 和 --no-fidelity-boost 仅适用于 3.0")
    if args.model == "1.0" and args.instruction:
        parser.error("1.0 不支持 --instruction")
    if not (0.5 <= args.speed <= 2 and 0.5 <= args.volume <= 2):
        parser.error("--speed 和 --volume 必须在 0.5–2.0 之间")
    if args.pitch is not None and not -12 <= args.pitch <= 12:
        parser.error("--pitch 必须在 -12–12 之间")

    args.format = FORMATS.get(args.output.suffix.lower()) if args.output is not None else "mp3"
    if not args.format:
        parser.error("--output 仅支持 .mp3、.pcm 或 .ogg")
    if args.format == "ogg_opus" and args.sample_rate not in (None, 48000):
        parser.error("Ogg Opus 仅支持 48000 Hz")
    args.sample_rate = args.sample_rate or (48000 if args.format == "ogg_opus" else 24000)
    if args.format == "pcm" and args.bit_rate is not None:
        parser.error("PCM 不支持 --bit-rate")
    if args.format == "mp3" and args.sample_rate == 8000 and args.bit_rate == 160000:
        parser.error("8000 Hz MP3 仅支持 64000 bps")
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
        raise SynthesisError(f"请设置 {SPEECH_KEY} 或补齐旧版凭据，缺少 {'、'.join(missing)}")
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
        return "响应格式异常"
    error = data.get("error", data)
    if isinstance(error, str) and error:
        return error
    if not isinstance(error, dict):
        return "服务端返回错误"
    fields = ("code", "request_id", "param", "message")
    return " ".join(str(error[k]) for k in fields if k in error) or "服务端返回错误"


def stream_audio(response, modern):
    # HTTPResponse 按行迭代，JSONL 事件可跨越多个 HTTP 数据块。
    ready = False
    for line in response:
        if not line.strip():
            continue
        event = json.loads(line)
        if not isinstance(event, dict):
            raise SynthesisError("无效的 JSONL 事件")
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
                    raise SynthesisError(f"3.0 音频流异常结束，{reason or '缺少结束原因'}")
                if event.get("is_final", True) is not True:
                    raise SynthesisError("3.0 结束事件的 is_final 标记无效")
                return
            if not ready or kind != "audio":
                raise SynthesisError("3.0 返回异常事件或缺少 ready")
            chunk = event.get("audio")
        else:
            code = event.get("code")
            if code == 20000000:
                return
            if code != 0:
                raise SynthesisError(error_detail(event))
            chunk = event.get("data")
            if chunk is None or chunk == "":  # 仅携带时间戳或用量
                continue
        if not isinstance(chunk, str):
            raise SynthesisError("音频数据格式错误")
        yield base64.b64decode(chunk, validate=True)
    raise SynthesisError("音频流中断，未收到结束事件")


def publish_audio(pending, out):
    """优先原子发布。在不支持硬链接的卷上用独占创建，保留已有文件。"""
    try:
        os.link(pending, out)
        return
    except OSError as exc:
        if exc.errno not in (errno.ENOTSUP, errno.ENOSYS, errno.EPERM, errno.EXDEV):
            raise

    # 复制时从创建之初就沿用源文件权限，避免在共享临时目录暴露音频。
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
        raise SynthesisError(f"目标已存在，请另选文件名 {out}")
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
                        detail = "服务端未返回 JSON 错误详情"
                    raise SynthesisError(f"HTTP {response.status} {detail}")
                for chunk in stream_audio(response, args.model == "3.0"):
                    temp.write(chunk)
            if temp.tell() == 0:
                raise SynthesisError("未收到音频数据")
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
        # 先完整脱敏，再截断，避免输出被截断的密钥前缀。
        for secret in sorted(values.values(), key=len, reverse=True):
            if secret:
                message = message.replace(secret, "***")
        print(f"合成失败，{message[:500]}", file=sys.stderr)
        return 1
    print(f"合成成功，TTS {args.model}，{args.format.upper()}，{args.sample_rate} Hz", file=sys.stderr)
    print(out.absolute())
    return 0


if __name__ == "__main__":
    sys.exit(main())
