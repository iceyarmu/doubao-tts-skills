# 豆包 TTS Skill

[English](README.md) · **简体中文** · [한국어](README.ko.md) · [日本語](README.ja.md)

用一行命令把中文或多语种文本合成为语音，也可以让 Agent 选音色、标注情绪并生成配音。默认使用豆包 Seed TTS 3.0，兼容 2.0 和 1.0。脚本通过 HTTP 单向流式接口接收音频，支持 MP3、Ogg Opus 和裸 PCM。

**音色列表与试听**　[3.0（默认）](references/voices-3.0.md) · [2.0](references/voices-2.0.md) · [1.0](references/voices-1.0.md)

## 快速开始

准备 Python 3.9 或更高版本，以及已开通语音合成服务的豆包语音账号。脚本只用 Python 标准库，无需安装依赖。以下命令均从仓库根目录运行。

### 1. 配置凭据

在与 [SKILL.md](SKILL.md) 同级的 `.env` 文件中填入以下任一组凭据。也可以直接设置同名环境变量。

**方式一 · Speech API Key**

从[豆包语音控制台](https://console.volcengine.com/speech/new/setting/apikeys?projectName=default)获取语音服务的 API Key。方舟的 `ARK_API_KEY` 不适用于此脚本。

```dotenv
VOLCENGINE_SPEECH_API_KEY=your-speech-api-key
```

**方式二 · App ID 和 Access Token**

`VOLCENGINE_ACCESS_KEY` 填写旧版语音控制台的 **Access Token**。

```dotenv
VOLCENGINE_APP_ID=your-app-id
VOLCENGINE_ACCESS_KEY=your-access-token
```

脚本优先读取进程环境。只有三个变量均为空时才读取仓库根目录的 `.env`，不会跨来源补齐凭据。同一来源中两组凭据都可用时，优先使用 Speech API Key。`.env` 已列入 [.gitignore](.gitignore)，请勿分享或提交真实凭据。

### 2. 合成第一段语音

```bash
python3 scripts/doubao-tts.py '你好，今天阳光真好。'
```

默认使用团子 3.0 和正常语速，在系统临时目录生成唯一命名的 MP3 文件。合成成功后，终端会显示简短状态和临时文件的绝对路径。

```text
Synthesis succeeded: TTS 3.0, MP3, 24000 Hz
/tmp/doubao-tts-93c92cb5a4fa469086da05e149f61c9b.mp3
```

临时目录位置因系统而异。脚本退出后文件仍可读取，但系统可能定期清理。需要长期保留时，请指定 `--output`。显式指定的文件已存在时，脚本会报错并保留原文件。实际合成会将文本发送至豆包语音服务，并可能产生费用。

## 作为 Agent Skill 使用

仓库根目录就是 Skill 目录。将仓库放入 Agent 的 Skills 目录，目录名建议使用 `doubao-tts`，确保入口路径为 `doubao-tts/SKILL.md`。保留同级的 `scripts/`、`references/` 和 `agents/`。若使用独立副本，请在该副本中配置凭据，或通过 Agent 的进程环境提供凭据。

可以这样向 Agent 提出需求。

> 请用 $doubao-tts 把旁白.txt 配成温柔、略慢的女声，保留原文，输出到 audio/intro.mp3。

> 请用 $doubao-tts 给这段对话添加英文情感标签，只返回标注后的文本，不生成音频。

没有指定音色时，Agent 会在所选版本的音色表中按语种、性别和使用限制筛选，再参考「备注」中的试听特点和角色建议选音。例如，用 3.0 配一段安慰朋友的台词，轻快带笑的闺蜜可以选团子，低声宽慰的男友可以选小天。缺少选音线索时使用该版本的默认音色。

### 3.0 自动增强台词

Skill 已整合 [seedtts30-pe 文本增强规则](references/seedtts30-pe.md)，无需安装官方 CLI。3.0 配音时，Agent 会结合上下文、潜台词和语气转折，选择合适的英文标签。原文、标点和换行保持不变。平静的段落可以不加标签。

> 请用 $doubao-tts 只增强下面的台词，不生成音频。两人刚刚得知比赛结果，先轻笑，再兴奋地报喜。
>
> 我们入围了！真的入围了！

一种可能的输出是 `[chuckles][excited]我们入围了！真的入围了！`。其中 `[chuckles]` 插入一声轻笑，`[excited]` 让后续两句保持兴奋的语气。

要求「原文直读」即可跳过增强并关闭标签解析。如果希望保留已有的表演效果，可以说「只使用已有标签」，Agent 会开启解析并原样提交台词。1.0 和 2.0 不启用这套规则。只要求优化台词时，Agent 仅返回文本，不发起合成请求。

直接运行 [Python 脚本](scripts/doubao-tts.py) 时，省略 `--voice` 会使用该版本的默认音色。脚本原样提交文本，由服务端解析已有标签。

## 常用命令

### 从文件生成旁白

```bash
python3 scripts/doubao-tts.py --input '旁白 稿件.txt' \
  --speed 0.95 --output audio/intro.mp3
```

正文和 `--input` 二选一。输入文件使用 UTF-8 编码，可带 BOM，换行和已有标签都会保留。相对路径以当前工作目录为准，输出目录会自动创建。3.0 单次最多提交 10000 个字符，包含标签，超长稿件请分段合成。

### 指定音色和情绪

```bash
python3 scripts/doubao-tts.py '[surprised]你回来啦？[happy]快进来！' \
  --voice multi_female_tuanzi_v3_uranus_bigtts \
  --instruction '像在家门口迎接老朋友一样自然' \
  --output welcome.mp3
```

`--instruction` 控制整体表达，方括号标签控制局部情绪或插入笑声、叹气等人声。3.0 默认高保真模式支持 36 个标签。使用 `[reassuring]` 等扩展标签时，加上 `--no-fidelity-boost` 即可使用全部 82 个标签。详见[中英文标签对照及示例](references/audio-tags.md)。

```bash
python3 scripts/doubao-tts.py '[reassuring]别着急，我们一起想办法。' \
  --no-fidelity-boost --output comfort.ogg
```

### 切换模型和音色

| 模型与本地音色表 | 默认音色 | 默认音色 ID |
| --- | --- | --- |
| [3.0](references/voices-3.0.md) | 团子 | `multi_female_tuanzi_v3_uranus_bigtts` |
| [2.0](references/voices-2.0.md) | Vivi | `zh_female_vv_uranus_bigtts` |
| [1.0](references/voices-1.0.md) | 灿灿 | `zh_female_cancan_mars_bigtts` |

按名称、场景、性别或语言搜索对应的本地表格，点击「试听」可播放官方样音。选好后将音色 ID 传给 `--voice`。脚本不查询或校验音色，也不会从 ID 推断模型。使用旧版音色时请明确传入版本。

```bash
python3 scripts/doubao-tts.py '下面播报今天的天气。' \
  --model 2.0 --voice zh_female_vv_uranus_bigtts --output weather.mp3
```

## 参数速查

| 参数 | 默认值 | 用法 |
| --- | --- | --- |
| `content` 或 `--input PATH` | 必选其一 | 直接传入台词或读取 UTF-8 文本文件 |
| `--output PATH` | 系统临时目录中的独立 MP3 文件 | 文件后缀决定格式，支持 `.mp3`、`.ogg`、`.pcm` |
| `--model` | `3.0` | 可选 `3.0`、`2.0`、`1.0` |
| `--voice` | 随模型选择 | 传入完整音色 ID |
| `--speed`、`--volume` | 均为 `1.0` | 语速和音量倍率，范围 0.5–2.0 |
| `--pitch` | `0` | 3.0 音高偏移，整数 -12 至 12 |
| `--language` | `auto` | 3.0 语种或方言代码 |
| `--instruction` | 无 | 3.0、2.0 的表达指令，可重复传入 |
| `--no-inline-tag` | 不启用 | 关闭 3.0 标签解析，适合照读带方括号的原文 |
| `--no-fidelity-boost` | 不启用 | 关闭 3.0 高保真模式，启用扩展标签 |
| `--sample-rate` | 24000 Hz | 可选 8000、16000、22050、24000、32000、44100、48000。Ogg Opus 固定 48000 Hz |
| `--bit-rate` | 64000 bps | MP3 和 Opus 可选 64000 或 160000。8000 Hz MP3 仅支持 64000，裸 PCM 请省略 |
| `--resource-id` | 随旧版模型选择 | 仅 1.0、2.0 可指定。默认分别为 `seed-tts-1.0`、`seed-tts-2.0` |

## 输出与排错

脚本成功时退出码为 `0`，标准输出只有文件绝对路径，方便其他程序读取。状态提示和错误信息写到标准错误。合成失败时退出码为 `1`，参数或输入文件错误时为 `2`。

- 提示**缺少凭据**时，检查当前终端是否只设置了一个旧版凭据。只要有任一凭据非空，脚本就不会读取 `.env`。
- 遇到**鉴权或音色错误**时，检查账号权限、模型版本和音色 ID。脚本不会自动切换凭据或降级模型。排查时可提供错误码和请求 ID，请勿附上密钥。
- 如果**标签未生效**，请确认使用 3.0、未传 `--no-inline-tag`，再核对标签拼写和适用模式。
- **裸 PCM 文件**不含文件头，部分播放器无法识别。需要直接播放时，优先输出 MP3 或 Ogg Opus。

查看完整帮助和运行离线测试均无需凭据。

```bash
python3 scripts/doubao-tts.py --help
python3 -m unittest discover -s tests
```

## 官方参考

[3.0 HTTP 接口](https://docs.volcengine.com/docs/zh/doubao-voice/seed-tts-3-0-http-streaming.md) · [旧版 HTTP 接口](https://docs.volcengine.com/docs/zh/doubao-voice/unidirectional-streaming-text-to-speech-http.md) · [旧版控制台鉴权](https://docs.volcengine.com/docs/zh/doubao-voice/old-version-console-authentication-reference-example.md) · [情感标签最佳实践](https://docs.volcengine.com/docs/zh/doubao-voice/audio-emotion-tag-inline-best-practices.md)
