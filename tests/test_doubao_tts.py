"""Offline contract tests. No credentials, external requests or generated audio required."""

import errno
import http.client
import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import unquote
from uuid import UUID

SKILL = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("tts", SKILL / "scripts/doubao-tts.py")
tts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tts)

KEY = {"VOLCENGINE_SPEECH_API_KEY": "new-secret"}
PAIR = {"VOLCENGINE_APP_ID": "app-id", "VOLCENGINE_ACCESS_KEY": "old-secret"}
VOICE = "未登记/voice ?#%"
TEXT = "[happy]你好！\n原文 'Hello'。"
READY = {"event": "ready"}
AUDIO = {"event": "audio", "audio": "YWJj"}
FINAL = {"event": "final", "is_final": True, "reason": "TTS_STREAM_FINAL_REASON_CLOSED"}
MODERN = [READY, AUDIO, {"event": "alignment"}, {"event": "audio", "audio": "ZA=="}, FINAL]
LEGACY = [{"code": 0, "data": "YWJj"}, {"code": 0, "data": "ZA=="}, {"code": 20000000}]


def response(events, status=200):
    # Exercise the real HTTP parser with JSON split across chunk boundaries.
    data = b"\n\n".join(
        item if isinstance(item, bytes) else json.dumps(item, ensure_ascii=False).encode()
        for item in events
    )
    wire = f"HTTP/1.1 {status} Test\r\nTransfer-Encoding: chunked\r\n\r\n".encode()
    for part in (data[:4], data[4:]):
        wire += f"{len(part):x}\r\n".encode() + part + b"\r\n"
    sock = Mock()
    sock.makefile.return_value = io.BufferedReader(io.BytesIO(wire + b"0\r\n\r\n"))
    result = http.client.HTTPResponse(sock)
    result.begin()
    return result


class TtsTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.out = Path(work.name) / "语音 文件.mp3"
        config = patch.object(tts, "ENV_FILE", self.out.parent / ".env")
        config.start()
        self.addCleanup(config.stop)
        network = patch("http.client.HTTPSConnection")
        self.connect = network.start()
        self.addCleanup(network.stop)
        self.connection = self.connect.return_value

    def invoke(self, *options, env=KEY, events=MODERN, status=200, content=TEXT):
        self.connection.getresponse.side_effect = lambda: response(events, status)
        self.stdout, self.stderr = io.StringIO(), io.StringIO()
        argv = ["--voice", VOICE, "--output", str(self.out), *options]
        if content is not None:
            argv.insert(0, content)
        with (
            patch.dict(os.environ, env, clear=True),
            redirect_stdout(self.stdout),
            redirect_stderr(self.stderr),
        ):
            return tts.main(argv)

    def test_content_only_and_input_only(self):
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.out.parent)
        Path("script.txt").write_text(TEXT, encoding="utf-8")
        tts.ENV_FILE.write_text('VOLCENGINE_SPEECH_API_KEY="local-key"\n', encoding="utf-8")
        self.connection.getresponse.side_effect = lambda: response(MODERN)
        temp_dir = Path.cwd() / "系统临时目录"
        temp_dir.mkdir()
        outputs = set()
        for argv in ([TEXT], ["--input", "script.txt"]):
            with (
                patch("tempfile.gettempdir", return_value=str(temp_dir)),
                patch.dict(os.environ, {}, clear=True),
                redirect_stdout(io.StringIO()) as stdout,
                redirect_stderr(io.StringIO()) as stderr,
            ):
                self.assertEqual(tts.main(argv), 0)
            output = Path(stdout.getvalue().strip())
            self.assertEqual(output.parent, temp_dir)
            self.assertEqual(output.suffix, ".mp3")
            if os.name == "posix":
                self.assertEqual(output.stat().st_mode & 0o777, 0o600)
            outputs.add(output)
            self.assertIn("Synthesis succeeded: TTS 3.0, MP3, 24000 Hz", stderr.getvalue())
            self.assertEqual(output.read_bytes(), b"abcd")
            request = self.connection.request.call_args
            self.assertIn("multi_female_tuanzi_v3_uranus_bigtts", request.args[1])
            self.assertEqual(request.kwargs["headers"]["X-Api-Key"], "local-key")
            self.assertEqual(json.loads(request.kwargs["body"])["text"], TEXT)
        self.assertEqual(len(outputs), 2)
        self.assertEqual(set(temp_dir.iterdir()), outputs)
        self.assertFalse(list(Path.cwd().glob("*.mp3")))

    @unittest.skipUnless(os.name == "posix", "POSIX file permissions")
    def test_copy_fallback_preserves_private_permissions(self):
        pending = self.out.parent / "pending"
        pending.write_bytes(b"audio")
        pending.chmod(0o600)
        with patch("os.link", side_effect=OSError(errno.ENOTSUP, "no hard links")):
            tts.publish_audio(pending, self.out)
        self.assertEqual(self.out.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.out.read_bytes(), b"audio")

    def test_default_output_failure_leaves_temp_directory_clean(self):
        self.connection.getresponse.return_value = response([READY, AUDIO])
        with (
            patch("tempfile.gettempdir", return_value=str(self.out.parent)),
            patch.dict(os.environ, KEY, clear=True),
            redirect_stdout(io.StringIO()) as stdout,
            redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(tts.main([TEXT]), 1)
        self.assertEqual(stdout.getvalue(), "")
        self.assertEqual(list(self.out.parent.iterdir()), [])

    def test_default_legacy_voices(self):
        for version, voice in (
            ("2.0", "zh_female_vv_uranus_bigtts"),
            ("1.0", "zh_female_cancan_mars_bigtts"),
        ):
            args = tts.parse_args([TEXT, "--model", version])
            self.assertEqual(args.voice, voice)

    def test_env_precedes_file(self):
        tts.ENV_FILE.write_text("VOLCENGINE_SPEECH_API_KEY=local-key", encoding="utf-8")
        self.assertEqual(self.invoke(env=PAIR), 0)
        self.assertNotIn("X-Api-Key", self.connection.request.call_args.kwargs["headers"])

    def test_file_input_preserves_text(self):
        path = self.out.parent / "旁白 稿件.txt"
        text = TEXT + "\r\n  第二段。\n"
        for model, encoding in (("3.0", "utf-8-sig"), ("2.0", "utf-8"), ("1.0", "utf-8")):
            with self.subTest(model=model):
                path.write_bytes(text.encode(encoding))
                events = MODERN if model == "3.0" else LEGACY
                self.assertEqual(
                    self.invoke("--input", str(path), "--model", model, content=None, events=events), 0
                )
                body = json.loads(self.connection.request.call_args.kwargs["body"])
                self.assertEqual(body.get("req_params", body)["text"], text)
                self.assertEqual(self.out.read_bytes(), b"abcd")
                self.out.unlink()

    def test_missing_or_conflicting_input(self):
        with self.assertRaises(SystemExit):
            self.invoke(content=None)
        with self.assertRaises(SystemExit):
            self.invoke("--input", "other.txt")
        self.connect.assert_not_called()

    def test_invalid_input_files(self):
        path = self.out.parent / "source.txt"
        for data in (None, b"", b" \n", b"\xff", b"x" * 10001):
            with self.subTest(data_size=None if data is None else len(data)):
                if data is not None:
                    path.write_bytes(data)
                with self.assertRaises(SystemExit) as error:
                    self.invoke("--input", str(path), content=None)
                self.assertEqual(error.exception.code, 2)
        self.connect.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_all_models_and_credentials(self):
        for version in ("3.0", "2.0", "1.0"):
            modern = version == "3.0"
            for env in (KEY, PAIR):
                with self.subTest(version=version, credentials=list(env)):
                    self.connect.reset_mock()
                    self.assertEqual(
                        self.invoke(
                            "--model",
                            version,
                            "--speed",
                            "1.2",
                            "--volume",
                            "0.5",
                            env=env,
                            events=MODERN if modern else LEGACY,
                        ),
                        0,
                    )
                    self.assertEqual(self.out.read_bytes(), b"abcd")
                    self.assertEqual(self.stdout.getvalue().strip(), str(self.out))
                    self.out.unlink()
                    self.connection.request.assert_called_once()
                    method, path = self.connection.request.call_args.args
                    self.assertEqual(method, "POST")
                    sent = self.connection.request.call_args.kwargs
                    headers = sent["headers"]
                    body = json.loads(sent["body"])
                    for secret in env.values():
                        self.assertNotIn(secret.encode(), sent["body"])
                    if env is KEY:
                        self.assertEqual(headers["X-Api-Key"], "new-secret")
                        self.assertFalse({"X-Api-App-Id", "X-Api-Access-Key"} & headers.keys())
                    else:
                        self.assertNotIn("X-Api-Key", headers)
                        self.assertEqual(headers["X-Api-App-Id"], "app-id")
                        self.assertEqual(headers["X-Api-Access-Key"], "old-secret")
                    if modern:
                        self.assertEqual(self.connect.call_args.args[0], "voice.cn-beijing.volces.com")
                        self.assertTrue(path.startswith("/api/v3/text-to-speech/"))
                        self.assertTrue(path.endswith("/streaming"))
                        self.assertEqual(unquote(path.split("/")[-2]), VOICE)
                        self.assertNotIn("X-Api-Resource-Id", headers)
                        UUID(headers["X-Request-Id"])
                        self.assertEqual(body["text"], TEXT)
                        self.assertEqual(body["voice_settings"]["speed"], 1.2)
                        self.assertTrue(body["voice_settings"]["fidelity_boost"])
                        self.assertTrue(body["enable_inline_tag"])
                    else:
                        self.assertEqual(self.connect.call_args.args[0], "openspeech.bytedance.com")
                        self.assertEqual(path, "/api/v3/tts/unidirectional")
                        self.assertEqual(headers["X-Api-Resource-Id"], "seed-tts-" + version)
                        UUID(headers["X-Api-Request-Id"])
                        params = body["req_params"]
                        self.assertEqual(params["speaker"], VOICE)
                        self.assertEqual(params["text"], TEXT)
                        self.assertEqual(params["audio_params"]["speech_rate"], 20)
                        self.assertEqual(params["audio_params"]["loudness_rate"], -50)

    def test_key_priority_and_default_model(self):
        self.assertEqual(self.invoke(env={**KEY, **PAIR}), 0)
        sent = self.connection.request.call_args.kwargs
        self.assertEqual(json.loads(sent["body"])["model_id"], "doubao-seed-tts-3.0")
        self.assertEqual(sent["headers"]["X-Api-Key"], "new-secret")
        self.assertNotIn("X-Api-Access-Key", sent["headers"])

    def test_missing_credentials(self):
        for env in ({}, {"VOLCENGINE_APP_ID": "id"}, {"VOLCENGINE_ACCESS_KEY": "secret"}):
            self.assertEqual(self.invoke(env=env), 1)
            self.assertIn("VOLCENGINE_SPEECH_API_KEY", self.stderr.getvalue())
        self.connect.assert_not_called()

    def test_modern_options(self):
        self.out = self.out.parent / "sub" / "file.ogg"
        self.assertEqual(
            self.invoke(
                "--no-fidelity-boost",
                "--language",
                "zh-CN",
                "--pitch",
                "-12",
                "--instruction",
                "慢慢说",
                "--instruction",
                "自然",
                "--bit-rate",
                "160000",
            ),
            0,
        )
        data = json.loads(self.connection.request.call_args.kwargs["body"])
        self.assertEqual(data["language_code"], "zh-CN")
        self.assertEqual(data["voice_settings"]["instructions"], ["慢慢说", "自然"])
        self.assertEqual(data["voice_settings"]["pitch"], -12)
        self.assertFalse(data["voice_settings"]["fidelity_boost"])
        self.assertEqual(
            data["output_format"], {"format": "ogg_opus", "sample_rate": 48000, "bit_rate": 160000}
        )

    def test_plain_pcm(self):
        self.out = self.out.with_suffix(".pcm")
        self.assertEqual(self.invoke("--no-inline-tag", "--sample-rate", "16000"), 0)
        data = json.loads(self.connection.request.call_args.kwargs["body"])
        self.assertEqual(data["text"], TEXT)
        self.assertFalse(data["enable_inline_tag"])
        self.assertEqual(data["output_format"], {"format": "pcm", "sample_rate": 16000})

    def test_custom_resource_and_instructions(self):
        self.assertEqual(self.invoke("--model", "2.0", "--resource-id", "seed-icl-2.0", events=LEGACY), 0)
        self.assertEqual(
            self.connection.request.call_args.kwargs["headers"]["X-Api-Resource-Id"], "seed-icl-2.0"
        )
        self.out.unlink()
        self.assertEqual(self.invoke("--model", "2.0", "--instruction", "轻快", events=LEGACY), 0)
        params = json.loads(self.connection.request.call_args.kwargs["body"])["req_params"]
        self.assertEqual(json.loads(params["additions"]), {"context_texts": ["轻快"]})

    def test_invalid_arguments(self):
        for options in (
            ["--speed", "nan"],
            ["--volume", "2.1"],
            ["--pitch", "13"],
            ["--model", "1.0", "--instruction", "test"],
            ["--model", "2.0", "--no-inline-tag"],
            ["--resource-id", "x"],
            ["--output", "a.wav"],
            ["--output", "a.ogg", "--sample-rate", "8000"],
            ["--sample-rate", "8000", "--bit-rate", "160000"],
            ["--output", "a.pcm", "--bit-rate", "64000"],
        ):
            with self.subTest(options=options), self.assertRaises(SystemExit) as error:
                self.invoke(*options)
            self.assertEqual(error.exception.code, 2)
        self.connect.assert_not_called()

    def test_bad_streams_leave_no_file(self):
        for events in (
            [READY, AUDIO],
            [READY, FINAL],
            [AUDIO, FINAL],
            [READY, b"not json"],
            [READY, AUDIO, {"event": "final", "reason": "FAILED"}],
            [READY, AUDIO, {**FINAL, "is_final": False}],
            [READY, {"event": "audio", "audio": "!!!"}, FINAL],
            [READY, AUDIO, {"event": "error", "error": {"code": "failed"}}],
        ):
            with self.subTest(events=events):
                self.assertEqual(self.invoke(events=events), 1)
                self.assertEqual(list(self.out.parent.iterdir()), [])
        for events in (
            LEGACY[:-1],
            [LEGACY[0], {"code": 401, "message": "denied"}],
            [LEGACY[0], {"code": 0, "data": []}, LEGACY[-1]],
        ):
            self.assertEqual(self.invoke("--model", "2.0", events=events), 1)
            self.assertEqual(list(self.out.parent.iterdir()), [])

    def test_final_reason_is_reported(self):
        self.assertEqual(self.invoke(events=[READY, AUDIO, {**FINAL, "reason": "CANCELLED"}]), 1)
        self.assertIn("CANCELLED", self.stderr.getvalue())
        self.assertEqual(self.stdout.getvalue(), "")

    def test_long_errors_redact_credentials_before_truncation(self):
        error = {"code": "denied", "message": "x" * 486 + "new-secret", "request_id": "trace-id"}
        self.assertEqual(self.invoke(events=[{"error": error}], status=403), 1)
        message = self.stderr.getvalue()
        self.assertNotIn("new-", message)
        self.assertIn("trace-id", message)
        self.assertIn("denied", message)

    def test_http_error_redacted_without_retry(self):
        error = {
            "error": {"code": "denied", "message": "new-secret old-secret app-id", "request_id": "trace-id"}
        }
        self.assertEqual(self.invoke(env={**KEY, **PAIR}, events=[error], status=403), 1)
        message = self.stderr.getvalue()
        self.assertIn("Synthesis failed", message)
        self.assertEqual(self.stdout.getvalue(), "")
        self.assertIn("403", message)
        self.assertIn("trace-id", message)
        self.assertNotIn("secret", message)
        self.assertNotIn("app-id", message)
        self.connection.request.assert_called_once()
        self.assertEqual(list(self.out.parent.iterdir()), [])

    def test_timeout_cleans_up(self):
        self.connection.request.side_effect = TimeoutError("timeout")
        self.assertEqual(self.invoke(), 1)
        self.assertEqual(list(self.out.parent.iterdir()), [])

    def test_existing_file_is_safe(self):
        self.out.write_bytes(b"original")
        self.assertEqual(self.invoke(), 1)
        self.connect.assert_not_called()
        self.assertEqual(self.out.read_bytes(), b"original")

    def test_concurrent_file_is_safe(self):
        self.connection.request.side_effect = lambda *a, **kw: self.out.write_bytes(b"other")
        self.assertEqual(self.invoke(), 1)
        self.assertEqual(self.out.read_bytes(), b"other")
        self.assertEqual(list(self.out.parent.iterdir()), [self.out])

    def test_output_without_hard_links(self):
        with patch("os.link", side_effect=OSError(errno.ENOTSUP, "no hard links")):
            self.assertEqual(self.invoke(), 0)
            self.assertEqual(self.out.read_bytes(), b"abcd")
            self.connection.request.assert_called_once()
            self.out.unlink()
            self.connection.request.side_effect = lambda *a, **kw: self.out.write_bytes(b"other")
            self.assertEqual(self.invoke(), 1)
            self.assertEqual(self.out.read_bytes(), b"other")

    def test_copy_failure_cleans_up_partial_output(self):
        with (
            patch("os.link", side_effect=OSError(errno.ENOTSUP, "no hard links")),
            patch("shutil.copyfileobj", side_effect=OSError(errno.ENOSPC, "disk full")),
        ):
            self.assertEqual(self.invoke(), 1)
        self.assertIn("disk full", self.stderr.getvalue())
        self.assertEqual(list(self.out.parent.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
