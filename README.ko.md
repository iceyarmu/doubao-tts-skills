# Doubao TTS Skill

[English](README.md) · [简体中文](README.zh-CN.md) · **한국어** · [日本語](README.ja.md)

명령 한 줄로 중국어 및 다국어 텍스트를 음성으로 합성하거나, Agent가 음색을 고르고 감정을 태깅해 더빙을 생성할 수 있습니다. 기본적으로 Doubao Seed TTS 3.0을 사용하며 2.0과 1.0도 호환됩니다. 스크립트는 HTTP 단방향 스트리밍 API로 오디오를 수신하며 MP3, Ogg Opus, 원시(raw) PCM을 지원합니다.

**음색 목록 및 미리듣기** — [3.0 (기본값)](references/voices-3.0.md) · [2.0](references/voices-2.0.md) · [1.0](references/voices-1.0.md)

## 빠른 시작

Python 3.9 이상과 음성 합성 서비스가 활성화된 Doubao Speech 계정이 필요합니다. 스크립트는 Python 표준 라이브러리만 사용하므로 별도의 의존성을 설치할 필요가 없습니다. 아래 명령은 모두 저장소 루트 디렉터리에서 실행합니다.

### 1. 자격 증명 설정

[SKILL.md](SKILL.md)와 같은 위치의 `.env` 파일에 아래 두 가지 자격 증명 중 하나를 입력하거나, 동일한 이름의 환경 변수를 설정하세요.

**방법 1 · Speech API Key**

[Doubao 음성 콘솔](https://console.volcengine.com/speech/new/setting/apikeys?projectName=default)에서 음성 서비스용 API Key를 발급받으세요. Volcengine Ark의 `ARK_API_KEY`는 이 스크립트에서 사용할 수 없습니다.

```dotenv
VOLCENGINE_SPEECH_API_KEY=your-speech-api-key
```

**방법 2 · App ID 및 Access Token**

`VOLCENGINE_ACCESS_KEY`에는 구버전 음성 콘솔의 **Access Token**을 입력합니다.

```dotenv
VOLCENGINE_APP_ID=your-app-id
VOLCENGINE_ACCESS_KEY=your-access-token
```

스크립트는 프로세스 환경 변수를 우선 읽습니다. 세 변수가 모두 비어 있을 때만 저장소 루트의 `.env`를 읽으며, 서로 다른 출처의 자격 증명을 섞어 채우지 않습니다. 같은 출처에 두 자격 증명이 모두 있으면 Speech API Key가 우선 적용됩니다. `.env`는 [.gitignore](.gitignore)에 포함되어 있으니 실제 자격 증명을 공유하거나 커밋하지 마세요.

### 2. 첫 음성 합성하기

```bash
python3 scripts/doubao-tts.py '안녕하세요, 오늘 햇살이 정말 좋네요.'
```

기본값으로 Tuanzi(团子) 3.0과 보통 말속도를 사용해 시스템 임시 디렉터리에 고유한 이름의 MP3 파일을 생성합니다. 합성에 성공하면 터미널에 간단한 상태 메시지와 임시 파일의 절대 경로가 출력됩니다.

```text
Synthesis succeeded: TTS 3.0, MP3, 24000 Hz
/tmp/doubao-tts-93c92cb5a4fa469086da05e149f61c9b.mp3
```

임시 디렉터리 위치는 OS에 따라 다릅니다. 스크립트 종료 후에도 파일은 읽을 수 있지만 시스템이 주기적으로 정리할 수 있습니다. 파일을 계속 보관하려면 `--output`을 지정하세요. 명시한 출력 파일이 이미 존재하면 스크립트는 오류를 반환하고 기존 파일을 유지합니다. 실제 합성을 실행하면 텍스트가 Doubao 음성 서비스로 전송되며 요금이 발생할 수 있습니다.

## Agent Skill로 사용하기

저장소 루트가 곧 Skill 디렉터리입니다. 저장소를 Agent의 Skills 디렉터리에 배치하세요. 진입 경로가 `doubao-tts/SKILL.md`가 되도록 디렉터리 이름을 `doubao-tts`로 두는 것을 권장합니다. 같은 수준의 `scripts/`, `references/`, `agents/` 디렉터리도 함께 유지해야 합니다. 별도 사본을 사용하는 경우 해당 사본에 자격 증명을 설정하거나 Agent의 프로세스 환경 변수로 전달하세요.

Agent에게 다음과 같이 요청할 수 있습니다.

> $doubao-tts로 narration.txt를 부드럽고 약간 느린 여성 목소리로 더빙해 줘. 원문은 유지하고 audio/intro.mp3로 저장해 줘.

> $doubao-tts로 이 대화에 영어 감정 태그를 붙여 줘. 오디오는 생성하지 말고 태그가 붙은 텍스트만 반환해 줘.

음색을 지정하지 않으면 Agent가 선택한 모델 버전의 음색 표에서 언어, 성별, 사용 제한을 기준으로 필터링한 뒤, 비고(`备注`) 열의 청취 특징과 역할 추천을 참고해 음색을 고릅니다. 예를 들어 3.0으로 친구를 위로하는 대사를 더빙할 때, 밝고 웃음기 있는 친한 친구 역할에는 Tuanzi(团子)를, 차분하게 다독이는 남자친구 역할에는 Xiaotian(小天)을 선택할 수 있습니다. 선별 단서가 없으면 해당 버전의 기본 음색을 사용합니다.

### 3.0 대사 자동 보강

이 Skill에는 [seedtts30-pe 텍스트 보강 규칙](references/seedtts30-pe.md)이 통합되어 있어 공식 CLI를 설치할 필요가 없습니다. 3.0 더빙 시 Agent는 문맥, 행간의 의미, 어조 전환을 파악해 적절한 영어 태그를 삽입하며 원문, 문장부호, 줄바꿈은 그대로 유지합니다. 차분한 단락에는 태그를 붙이지 않을 수도 있습니다.

> $doubao-tts로 오디오는 생성하지 말고 아래 대사만 보강해 줘. 두 사람이 방금 대회 결과를 확인하고 가볍게 웃은 뒤 신나게 소식을 전하는 장면이야.
>
> 우리 본선에 올랐어! 진짜 올랐다고!

가능한 출력 예시는 `[chuckles][excited]우리 본선에 올랐어! 진짜 올랐다고!`입니다. `[chuckles]`는 짧은 웃음소리를 넣고, `[excited]`는 이어지는 두 문장을 들뜬 어조로 유지합니다.

"원문 그대로 읽기(직독)"를 요청하면 보강을 건너뛰고 태그 해석을 끕니다. 기존 연기 효과를 유지하고 싶다면 "기존 태그만 사용"이라고 요청하면 Agent가 태그 해석을 켠 상태로 대사를 수정 없이 전달합니다. 이 규칙은 1.0과 2.0에는 적용되지 않습니다. 대사 다듬기만 요청하면 Agent는 텍스트만 반환하고 합성 요청을 보내지 않습니다.

[Python 스크립트](scripts/doubao-tts.py)를 직접 실행할 때 `--voice`를 생략하면 해당 버전의 기본 음색이 사용됩니다. 스크립트는 텍스트를 그대로 전송하며 기존 태그는 서버에서 해석합니다.

## 자주 쓰는 명령

### 파일로 내레이션 생성

```bash
python3 scripts/doubao-tts.py --input '내레이션 원고.txt' \
  --speed 0.95 --output audio/intro.mp3
```

본문 인자와 `--input` 중 하나만 지정해야 합니다. 입력 파일은 UTF-8 인코딩(BOM 허용)을 사용하며 줄바꿈과 기존 태그가 유지됩니다. 상대 경로는 현재 작업 디렉터리를 기준으로 해석되며 출력 디렉터리는 자동으로 생성됩니다. 3.0은 태그를 포함해 요청당 최대 10,000자까지 지원하므로 긴 원고는 나누어 합성하세요.

### 음색과 감정 지정

```bash
python3 scripts/doubao-tts.py '[surprised]돌아왔어?[happy]어서 들어와!' \
  --voice multi_female_tuanzi_v3_uranus_bigtts \
  --instruction '현관에서 오랜 친구를 반기듯 자연스럽게' \
  --output welcome.mp3
```

`--instruction`은 전체 표현 방식을 제어하고, 대괄호 태그는 국소적인 감정을 조절하거나 웃음·한숨 같은 비언어 발성을 삽입합니다. 3.0의 기본 고충실도(high-fidelity) 모드는 36개 태그를 지원합니다. `[reassuring]` 같은 확장 태그를 쓰려면 `--no-fidelity-boost`를 추가해 전체 82개 태그를 활성화하세요. 자세한 내용은 [중·영문 태그 대조표 및 예시](references/audio-tags.md)를 참고하세요.

```bash
python3 scripts/doubao-tts.py '[reassuring]조급해하지 마, 같이 방법을 찾아보자.' \
  --no-fidelity-boost --output comfort.ogg
```

### 모델 및 음색 전환

| 모델 및 로컬 음색 목록 | 기본 음색 | 기본 음색 ID |
| --- | --- | --- |
| [3.0](references/voices-3.0.md) | Tuanzi (团子) | `multi_female_tuanzi_v3_uranus_bigtts` |
| [2.0](references/voices-2.0.md) | Vivi | `zh_female_vv_uranus_bigtts` |
| [1.0](references/voices-1.0.md) | Cancan (灿灿) | `zh_female_cancan_mars_bigtts` |

이름, 시나리오, 성별 또는 언어로 로컬 음색 표를 검색하고 미리듣기(`试听`)를 클릭해 공식 샘플 음성을 들어보세요. 고른 음색 ID를 `--voice`에 전달합니다. 스크립트는 음색을 조회·검증하거나 ID로 모델을 추론하지 않으므로 구버전 음색을 쓸 때는 `--model`을 명시적으로 지정하세요.

```bash
python3 scripts/doubao-tts.py '오늘의 날씨를 전해드리겠습니다.' \
  --model 2.0 --voice zh_female_vv_uranus_bigtts --output weather.mp3
```

## 옵션 빠른 참조

| 옵션 | 기본값 | 설명 |
| --- | --- | --- |
| `content` 또는 `--input PATH` | 둘 중 하나 필수 | 대사를 직접 전달하거나 UTF-8 텍스트 파일에서 읽기 |
| `--output PATH` | 시스템 임시 디렉터리의 고유 MP3 파일 | 확장자로 형식 결정(`.mp3`, `.ogg`, `.pcm` 지원) |
| `--model` | `3.0` | `3.0`, `2.0`, `1.0` 중 선택 |
| `--voice` | 모델에 따라 자동 선택 | 전체 음색 ID 전달 |
| `--speed`, `--volume` | 각각 `1.0` | 말속도 및 음량 배율, 범위 `0.5`~`2.0` |
| `--pitch` | `0` | 3.0 음높이 오프셋, 정수 `-12`~`12` |
| `--language` | `auto` | 3.0 언어 또는 방언 코드 |
| `--instruction` | 없음 | 3.0·2.0 표현 지시문, 여러 번 지정 가능 |
| `--no-inline-tag` | 비활성화 | 3.0 태그 해석 끄기(대괄호가 포함된 원문을 그대로 읽을 때 유용) |
| `--no-fidelity-boost` | 비활성화 | 3.0 고충실도 모드 끄고 확장 태그 활성화 |
| `--sample-rate` | `24000` Hz | `8000`, `16000`, `22050`, `24000`, `32000`, `44100`, `48000` 지원. Ogg Opus는 `48000` Hz 고정 |
| `--bit-rate` | `64000` bps | MP3 및 Opus에서 `64000` 또는 `160000` 선택. `8000` Hz MP3는 `64000`만 지원하며 원시 PCM에서는 생략 |
| `--resource-id` | 구버전 모델에 따라 자동 선택 | 1.0·2.0 전용. 기본값은 각각 `seed-tts-1.0`, `seed-tts-2.0` |

## 출력 및 문제 해결

합성에 성공하면 종료 코드 `0`을 반환하며, 다른 프로그램에서 쉽게 읽어갈 수 있도록 표준 출력(stdout)에는 파일의 절대 경로만 출력합니다. 상태 메시지와 오류는 표준 오류(stderr)로 출력됩니다. 합성 실패 시 종료 코드는 `1`, 인자 또는 입력 파일 오류 시에는 `2`입니다.

- **자격 증명 누락** 오류가 나면 현재 터미널에 구버전 자격 증명 변수 중 하나만 설정되어 있지 않은지 확인하세요. 세 변수 중 하나라도 비어 있지 않으면 `.env`를 읽지 않습니다.
- **인증 또는 음색 오류**가 발생하면 계정 권한, 모델 버전, 음색 ID를 확인하세요. 스크립트는 자격 증명을 자동으로 바꾸거나 모델을 다운그레이드하지 않습니다. 문의·진단 시에는 오류 코드와 요청 ID를 함께 확인하되 키는 절대 공유하지 마세요.
- **태그가 적용되지 않으면** 3.0을 사용 중인지, `--no-inline-tag`를 넘기지 않았는지 확인한 뒤 태그 철자와 모드 지원 여부를 점검하세요.
- **원시 PCM 파일**에는 파일 헤더가 없어 일부 플레이어에서 열리지 않을 수 있습니다. 바로 재생하려면 MP3 또는 Ogg Opus로 출력하는 것을 권장합니다.

전체 도움말 확인과 오프라인 테스트 실행에는 자격 증명이 필요하지 않습니다.

```bash
python3 scripts/doubao-tts.py --help
python3 -m unittest discover -s tests
```

## 공식 참고 문서

[3.0 HTTP API](https://docs.volcengine.com/docs/zh/doubao-voice/seed-tts-3-0-http-streaming.md) · [구버전 HTTP API](https://docs.volcengine.com/docs/zh/doubao-voice/unidirectional-streaming-text-to-speech-http.md) · [구버전 콘솔 인증](https://docs.volcengine.com/docs/zh/doubao-voice/old-version-console-authentication-reference-example.md) · [감정 태그 모범 사례](https://docs.volcengine.com/docs/zh/doubao-voice/audio-emotion-tag-inline-best-practices.md)
