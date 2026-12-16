# Doubao TTS Skill

**English** · [简体中文](README.zh-CN.md) · [한국어](README.ko.md) · [日本語](README.ja.md)

Synthesize Chinese or multilingual text into speech with a single command, or let an Agent pick a voice, annotate emotions, and generate voiceovers. Uses Doubao Seed TTS 3.0 by default, with compatibility for 2.0 and 1.0. The script streams audio over HTTP unidirectional streaming and supports MP3, Ogg Opus, and raw PCM.

**Voices & Previews** — [3.0 (Default)](references/voices-3.0.md) · [2.0](references/voices-2.0.md) · [1.0](references/voices-1.0.md)

## Quick Start

You need Python 3.9 or later and a Doubao Speech account with text-to-speech enabled. The script uses only the Python standard library—no dependencies to install. Run all commands below from the repository root.

### 1. Configure Credentials

Add either set of credentials to a `.env` file alongside [SKILL.md](SKILL.md), or set environment variables with the same names.

**Option 1 · Speech API Key**

Get a Speech API Key from the [Doubao Speech Console](https://console.volcengine.com/speech/new/setting/apikeys?projectName=default). Volcengine Ark's `ARK_API_KEY` does not work with this script.

```dotenv
VOLCENGINE_SPEECH_API_KEY=your-speech-api-key
```

**Option 2 · App ID and Access Token**

Set `VOLCENGINE_ACCESS_KEY` to the **Access Token** from the legacy speech console.

```dotenv
VOLCENGINE_APP_ID=your-app-id
VOLCENGINE_ACCESS_KEY=your-access-token
```

The script reads process environment variables first. It only falls back to `.env` in the repository root when all three variables are empty, and never mixes credentials across sources. When both credential sets are present in the same source, Speech API Key takes precedence. `.env` is listed in [.gitignore](.gitignore); never share or commit real credentials.

### 2. Synthesize Your First Clip

```bash
python3 scripts/doubao-tts.py 'Hello, what a sunny day today.'
```

By default, this uses Tuanzi (团子) 3.0 at normal speed and writes a uniquely named MP3 file in the system temporary directory. On success, the terminal prints a brief status message and the absolute path to the temporary file.

```text
Synthesis succeeded: TTS 3.0, MP3, 24000 Hz
/tmp/doubao-tts-93c92cb5a4fa469086da05e149f61c9b.mp3
```

The temporary directory location varies by OS. The file remains readable after the script exits, though the OS may clean it up periodically. Specify `--output` when you want to keep the file. If an explicitly specified output file already exists, the script exits with an error and preserves the original file. Actual synthesis sends your text to Doubao Speech services and may incur charges.

## Using as an Agent Skill

The repository root is the Skill directory. Place the repository inside your Agent's Skills directory—naming the folder `doubao-tts` is recommended so the entry point is `doubao-tts/SKILL.md`. Keep the sibling `scripts/`, `references/`, and `agents/` directories intact. If you use a standalone copy, configure credentials in that copy or provide them via the Agent's process environment.

Here are a couple of ways to prompt your Agent:

> Please use $doubao-tts to voice narration.txt in a gentle, slightly slower female voice, preserving the original text, and save it to audio/intro.mp3.

> Please use $doubao-tts to add English emotion tags to this dialogue—return only the annotated text without generating audio.

When no voice is specified, the Agent filters the selected model's voice table by language, gender, and usage restrictions, then consults the listening impressions and casting suggestions in the Notes (`备注`) column. For example, for a 3.0 line comforting a friend, a cheerful, smiling best friend could use Tuanzi (团子), while a soft-spoken, reassuring boyfriend could use Xiaotian (小天). When no casting cues are present, the model's default voice is used.

### Automatic Script Enhancement for 3.0

This Skill integrates the [seedtts30-pe text enhancement guidelines](references/seedtts30-pe.md), so there is no need to install the official CLI. When generating 3.0 voiceovers, the Agent evaluates context, subtext, and tonal shifts to insert fitting English audio tags while keeping the original wording, punctuation, and line breaks intact. Calm, neutral passages may be left untagged.

> Please use $doubao-tts to enhance the line below without generating audio. Two people just learned the competition results—a light chuckle first, then excited celebration.
>
> We made the shortlist! We really made it!

One possible output is `[chuckles][excited]We made the shortlist! We really made it!`, where `[chuckles]` inserts a brief laugh and `[excited]` carries an excited delivery through both sentences.

Ask for "literal reading" (verbatim) to skip enhancement and disable tag parsing. To keep existing performance tags unchanged, ask to "use existing tags only"—the Agent will leave tag parsing enabled and submit the script as-is. These rules are not used for 1.0 or 2.0. When you only ask to polish a script, the Agent returns text only and makes no synthesis request.

When running the [Python script](scripts/doubao-tts.py) directly, omitting `--voice` uses the model's default voice. The script sends your text verbatim, and the server parses any existing tags.

## Common Commands

### Generate Narration from a File

```bash
python3 scripts/doubao-tts.py --input 'narration script.txt' \
  --speed 0.95 --output audio/intro.mp3
```

Provide either inline text or `--input` (mutually exclusive). Input files must be UTF-8 encoded (BOM allowed); line breaks and existing tags are preserved. Relative paths resolve from the current working directory, and missing output directories are created automatically. Model 3.0 accepts up to 10,000 characters per request, including tags—split longer scripts into segments.

### Specify Voice and Emotion

```bash
python3 scripts/doubao-tts.py '[surprised]You are back?[happy]Come on in!' \
  --voice multi_female_tuanzi_v3_uranus_bigtts \
  --instruction 'Natural and warm, like welcoming an old friend at the front door' \
  --output welcome.mp3
```

`--instruction` guides overall delivery, while bracketed tags control local emotion or insert non-verbal vocalizations such as laughter and sighs. Model 3.0's default high-fidelity mode supports 36 tags. To use extended tags such as `[reassuring]`, add `--no-fidelity-boost` to unlock all 82 tags. See the [Chinese/English tag reference and examples](references/audio-tags.md).

```bash
python3 scripts/doubao-tts.py '[reassuring]No need to rush, we will figure this out together.' \
  --no-fidelity-boost --output comfort.ogg
```

### Switch Models and Voices

| Model & Local Voice Catalog | Default Voice | Default Voice ID |
| --- | --- | --- |
| [3.0](references/voices-3.0.md) | Tuanzi (团子) | `multi_female_tuanzi_v3_uranus_bigtts` |
| [2.0](references/voices-2.0.md) | Vivi | `zh_female_vv_uranus_bigtts` |
| [1.0](references/voices-1.0.md) | Cancan (灿灿) | `zh_female_cancan_mars_bigtts` |

Search the corresponding local table by name, scenario, gender, or language, and click Preview (`试听`) to listen to the official sample. Pass the chosen voice ID to `--voice`. The script does not query or validate voices, nor does it infer the model version from a voice ID. Explicitly pass `--model` when using legacy voices.

```bash
python3 scripts/doubao-tts.py 'Here is the weather forecast for today.' \
  --model 2.0 --voice zh_female_vv_uranus_bigtts --output weather.mp3
```

## CLI Reference

| Option | Default | Usage |
| --- | --- | --- |
| `content` or `--input PATH` | One required | Pass text inline or read from a UTF-8 text file |
| `--output PATH` | Unique MP3 file in system temp dir | Extension sets format: `.mp3`, `.ogg`, or `.pcm` |
| `--model` | `3.0` | `3.0`, `2.0`, or `1.0` |
| `--voice` | Based on model | Full voice ID |
| `--speed`, `--volume` | `1.0` each | Speed and volume multiplier, range `0.5`–`2.0` |
| `--pitch` | `0` | 3.0 pitch shift, integer `-12` to `12` |
| `--language` | `auto` | 3.0 language or dialect code |
| `--instruction` | None | Delivery instruction for 3.0 / 2.0; repeatable |
| `--no-inline-tag` | Disabled | Disable 3.0 tag parsing (useful for reading bracketed text literally) |
| `--no-fidelity-boost` | Disabled | Disable 3.0 high-fidelity mode to enable extended tags |
| `--sample-rate` | `24000` Hz | `8000`, `16000`, `22050`, `24000`, `32000`, `44100`, or `48000`. Ogg Opus is fixed at `48000` Hz |
| `--bit-rate` | `64000` bps | `64000` or `160000` for MP3 and Opus. `8000` Hz MP3 only supports `64000`; omit for raw PCM |
| `--resource-id` | Based on legacy model | Legacy 1.0 / 2.0 only. Defaults to `seed-tts-1.0` and `seed-tts-2.0` |

## Output & Troubleshooting

On success, the script exits with code `0` and writes only the absolute output path to stdout so other programs can consume it easily. Status messages and errors go to stderr. Exit code `1` indicates a synthesis failure; exit code `2` indicates invalid arguments or an input file error.

- **Missing credentials:** Check whether only one legacy credential variable is set in your shell. As long as any of the three variables is non-empty, `.env` is ignored.
- **Authentication or voice errors:** Verify account permissions, model version, and voice ID. The script does not automatically switch credentials or fall back to another model. Include the error code and request ID when troubleshooting, and never share secret keys.
- **Tags not taking effect:** Make sure you are using 3.0 without `--no-inline-tag`, then check tag spelling and mode support.
- **Raw PCM files:** Raw PCM has no container header, so some media players cannot open it. Prefer MP3 or Ogg Opus for direct playback.

Viewing full CLI help and running the offline tests require no credentials.

```bash
python3 scripts/doubao-tts.py --help
python3 -m unittest discover -s tests
```

## Official References

[3.0 HTTP API](https://docs.volcengine.com/docs/zh/doubao-voice/seed-tts-3-0-http-streaming.md) · [Legacy HTTP API](https://docs.volcengine.com/docs/zh/doubao-voice/unidirectional-streaming-text-to-speech-http.md) · [Legacy Console Authentication](https://docs.volcengine.com/docs/zh/doubao-voice/old-version-console-authentication-reference-example.md) · [Emotion Tag Best Practices](https://docs.volcengine.com/docs/zh/doubao-voice/audio-emotion-tag-inline-best-practices.md)
