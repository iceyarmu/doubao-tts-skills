# Doubao TTS Skill

[English](README.md) · [简体中文](README.zh-CN.md) · [한국어](README.ko.md) · **日本語**

コマンド 1 行で中国語や多言語テキストを音声合成できるほか、Agent に話者（音色）の選定・感情タグ付け・ナレーション生成を任せることもできます。デフォルトでは Doubao Seed TTS 3.0 を使用し、2.0 と 1.0 にも対応しています。スクリプトは HTTP 単方向ストリーミング API で音声を受信し、MP3、Ogg Opus、生 PCM をサポートします。

**音色一覧と試聴** — [3.0（デフォルト）](references/voices-3.0.md) · [2.0](references/voices-2.0.md) · [1.0](references/voices-1.0.md)

## クイックスタート

Python 3.9 以上と、音声合成サービスを有効化した Doubao Speech アカウントを用意してください。スクリプトは Python 標準ライブラリのみを使用するため、追加パッケージのインストールは不要です。以下のコマンドはすべてリポジトリのルートディレクトリから実行します。

### 1. 認証情報の設定

[SKILL.md](SKILL.md) と同じ階層に `.env` ファイルを作成し、以下のいずれか一方の認証情報を記入してください。同じ名前の環境変数を直接設定することもできます。

**方法 1 · Speech API Key**

[Doubao 音声コンソール](https://console.volcengine.com/speech/new/setting/apikeys?projectName=default)から音声サービス用の API Key を取得してください。Volcengine Ark の `ARK_API_KEY` はこのスクリプトでは使用できません。

```dotenv
VOLCENGINE_SPEECH_API_KEY=your-speech-api-key
```

**方法 2 · App ID と Access Token**

`VOLCENGINE_ACCESS_KEY` には旧版音声コンソールの **Access Token** を指定します。

```dotenv
VOLCENGINE_APP_ID=your-app-id
VOLCENGINE_ACCESS_KEY=your-access-token
```

スクリプトはプロセス環境変数を優先して読み込みます。3 つの変数がすべて空の場合にのみリポジトリルートの `.env` を参照し、異なるソース間で認証情報を補完することはありません。同一ソース内に両方の認証情報が揃っている場合は Speech API Key が優先されます。`.env` は [.gitignore](.gitignore) に登録済みです。実際の認証情報を共有したりコミットしたりしないでください。

### 2. 最初の音声を合成する

```bash
python3 scripts/doubao-tts.py 'こんにちは、今日は日差しが気持ちいいですね。'
```

デフォルトでは Tuanzi（团子）3.0 と標準速度を使用し、OS の一時ディレクトリに一意なファイル名の MP3 を生成します。合成に成功すると、端末に簡潔なステータスと一時ファイルの絶対パスが表示されます。

```text
Synthesis succeeded: TTS 3.0, MP3, 24000 Hz
/tmp/doubao-tts-93c92cb5a4fa469086da05e149f61c9b.mp3
```

一時ディレクトリの場所は OS によって異なります。スクリプト終了後もファイルは読み取れますが、OS により定期的に削除される場合があります。長期保存する場合は `--output` を指定してください。明示的に指定したファイルが既に存在する場合、スクリプトはエラー終了し既存ファイルを保護します。実際に合成を実行するとテキストが Doubao 音声サービスへ送信され、料金が発生する場合があります。

## Agent Skill として使う

リポジトリのルートディレクトリがそのまま Skill ディレクトリです。Agent の Skills ディレクトリに配置してください。エントリーポイントが `doubao-tts/SKILL.md` になるよう、ディレクトリ名は `doubao-tts` を推奨します。同階層の `scripts/`、`references/`、`agents/` もそのまま保持してください。独立したコピーを使う場合は、そのコピー内に認証情報を設定するか、Agent のプロセス環境変数経由で渡してください。

Agent には例えば次のように依頼できます。

> $doubao-tts を使って narration.txt を優しく少しゆっくりめの女性の声で読み上げてください。原文はそのまま残し、audio/intro.mp3 に出力してください。

> $doubao-tts を使ってこの会話に英語の感情タグを付けてください。音声は生成せず、タグ付け後のテキストだけ返してください。

音色が指定されていない場合、Agent は選択されたモデルバージョンの音色表から言語・性別・利用制限で絞り込み、備考（`备注`）欄の試聴印象や配役提案を参考に選びます。例えば 3.0 で友人を励ますセリフを当てるとき、明るく笑顔の親友なら Tuanzi（团子）、穏やかに寄り添う恋人なら Xiaotian（小天）を選ぶといった判断ができます。選音の手がかりがない場合は、そのバージョンのデフォルト音色を使用します。

### 3.0 の台本自動強化

この Skill には [seedtts30-pe テキスト強化ルール](references/seedtts30-pe.md)が統合されているため、公式 CLI を別途インストールする必要はありません。3.0 での読み上げ時、Agent は文脈・行間・トーンの変化を踏まえて適切な英語タグを挿入します。原文・句読点・改行は維持され、落ち着いた箇所にはタグを付けないこともあります。

> $doubao-tts で音声は生成せず、下のセリフだけ強化してください。2 人が大会の結果を知った直後で、軽く笑ってから興奮して報告する場面です。
>
> 入選したよ！本当に入選したんだ！

出力例は `[chuckles][excited]入選したよ！本当に入選したんだ！` のようになります。`[chuckles]` で軽い笑い声を挿入し、`[excited]` で続く 2 文を弾んだ調子に保ちます。

「原文そのまま読み上げ」と指示すれば強化をスキップし、タグ解析を無効化します。既存の演技タグをそのまま活かしたい場合は「既存のタグのみ使用」と伝えれば、Agent はタグ解析を有効にしたまま台本を変更せずに送信します。この強化ルールは 1.0 と 2.0 では適用されません。台本の調整のみ依頼した場合、Agent はテキストのみを返し合成リクエストは行いません。

[Python スクリプト](scripts/doubao-tts.py)を直接実行する場合、`--voice` を省略するとそのバージョンのデフォルト音色が使われます。スクリプトはテキストをそのまま送信し、既存タグはサーバー側で解析されます。

## よく使うコマンド

### ファイルからナレーションを生成する

```bash
python3 scripts/doubao-tts.py --input 'ナレーション 原稿.txt' \
  --speed 0.95 --output audio/intro.mp3
```

本文引数と `--input` はどちらか一方を指定します。入力ファイルは UTF-8 エンコーディング（BOM 付き可）に対応し、改行や既存タグも保持されます。相対パスはカレント作業ディレクトリ基準で解決され、存在しない出力ディレクトリは自動作成されます。3.0 はタグを含め 1 回あたり最大 10,000 文字まで対応しているため、長文原稿は分割して合成してください。

### 音色と感情を指定する

```bash
python3 scripts/doubao-tts.py '[surprised]おかえり！[happy]早く入って！' \
  --voice multi_female_tuanzi_v3_uranus_bigtts \
  --instruction '玄関先で旧友を迎えるように自然で温かく' \
  --output welcome.mp3
```

`--instruction` で全体の表現方針を指定し、角括弧タグで局所的な感情や笑い声・ため息などの非言語音声を挿入できます。3.0 のデフォルト高忠実度モードでは 36 個のタグに対応しています。`[reassuring]` などの拡張タグを使う場合は `--no-fidelity-boost` を付けると全 82 個のタグが利用できます。詳細は[中英タグ対照表と使用例](references/audio-tags.md)を参照してください。

```bash
python3 scripts/doubao-tts.py '[reassuring]焦らないで、一緒に考えよう。' \
  --no-fidelity-boost --output comfort.ogg
```

### モデルと音色を切り替える

| モデルとローカル音色一覧 | デフォルト音色 | デフォルト音色 ID |
| --- | --- | --- |
| [3.0](references/voices-3.0.md) | Tuanzi（团子） | `multi_female_tuanzi_v3_uranus_bigtts` |
| [2.0](references/voices-2.0.md) | Vivi | `zh_female_vv_uranus_bigtts` |
| [1.0](references/voices-1.0.md) | Cancan（灿灿） | `zh_female_cancan_mars_bigtts` |

名前・シーン・性別・言語で対応するローカル一覧を検索し、試聴（`试听`）リンクから公式サンプル音声を再生できます。選んだ音色 ID を `--voice` に渡してください。スクリプトは音色の照会・検証を行わず、ID からモデルを推測することもしません。旧モデルの音色を使う場合は `--model` を明示的に指定してください。

```bash
python3 scripts/doubao-tts.py 'それでは今日の天気をお伝えします。' \
  --model 2.0 --voice zh_female_vv_uranus_bigtts --output weather.mp3
```

## オプション早見表

| オプション | デフォルト値 | 用途 |
| --- | --- | --- |
| `content` または `--input PATH` | いずれか必須 | セリフを直接渡すか、UTF-8 テキストファイルから読み込む |
| `--output PATH` | OS の一時ディレクトリ内の固有 MP3 ファイル | 拡張子で形式を決定（`.mp3`、`.ogg`、`.pcm` に対応） |
| `--model` | `3.0` | `3.0`、`2.0`、`1.0` から選択 |
| `--voice` | モデルに応じて自動選択 | 完全な音色 ID を指定 |
| `--speed`、`--volume` | ともに `1.0` | 話速・音量の倍率（範囲 `0.5`〜`2.0`） |
| `--pitch` | `0` | 3.0 のピッチ補正（整数 `-12`〜`12`） |
| `--language` | `auto` | 3.0 の言語または方言コード |
| `--instruction` | なし | 3.0・2.0 向けの表現指示（複数回指定可） |
| `--no-inline-tag` | 無効 | 3.0 のタグ解析を無効化（角括弧を含む原文を文字通り読む場合に有効） |
| `--no-fidelity-boost` | 無効 | 3.0 の高忠実度モードを無効化し、拡張タグを有効化 |
| `--sample-rate` | `24000` Hz | `8000`、`16000`、`22050`、`24000`、`32000`、`44100`、`48000` を選択可能。Ogg Opus は `48000` Hz 固定 |
| `--bit-rate` | `64000` bps | MP3・Opus では `64000` または `160000` を選択可能。`8000` Hz の MP3 は `64000` のみ対応、生 PCM では省略 |
| `--resource-id` | 旧モデルに応じて自動選択 | 1.0・2.0 専用。デフォルトはそれぞれ `seed-tts-1.0`、`seed-tts-2.0` |

## 出力とトラブルシューティング

合成に成功すると終了コード `0` で終了し、他プログラムから扱いやすいよう標準出力には出力ファイルの絶対パスのみを出力します。ステータスメッセージやエラーは標準エラーに出力されます。合成失敗時の終了コードは `1`、引数や入力ファイルのエラー時は `2` です。

- **認証情報不足**と表示される場合は、現在のシェルに旧版認証情報の片方だけが設定されていないか確認してください。3 つの環境変数のうち 1 つでも空でない場合、`.env` は読み込まれません。
- **認証エラーや音色エラー**が出る場合は、アカウント権限・モデルバージョン・音色 ID を確認してください。スクリプトは認証情報の自動切り替えやモデルのフォールバックを行いません。調査時はエラーコードとリクエスト ID を確認し、シークレットキーは共有しないでください。
- **タグが反映されない**場合は、3.0 を使用していることと `--no-inline-tag` を指定していないことを確認したうえで、タグの綴りとモード対応を確認してください。
- **生 PCM ファイル**にはヘッダーが含まれないため、一部のプレーヤーで再生できません。そのまま再生する場合は MP3 または Ogg Opus を推奨します。

全ヘルプの表示とオフラインテストの実行には認証情報は不要です。

```bash
python3 scripts/doubao-tts.py --help
python3 -m unittest discover -s tests
```

## 公式リファレンス

[3.0 HTTP API](https://docs.volcengine.com/docs/zh/doubao-voice/seed-tts-3-0-http-streaming.md) · [旧版 HTTP API](https://docs.volcengine.com/docs/zh/doubao-voice/unidirectional-streaming-text-to-speech-http.md) · [旧版コンソール認証](https://docs.volcengine.com/docs/zh/doubao-voice/old-version-console-authentication-reference-example.md) · [感情タグ ベストプラクティス](https://docs.volcengine.com/docs/zh/doubao-voice/audio-emotion-tag-inline-best-practices.md)
