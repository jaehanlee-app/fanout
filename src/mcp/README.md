---
type: index
domain: code
status: active
program: multivendor-wiring
author: <주소>
created: 260827
updated: 260828
tags: []
---

# src/mcp/ — MCP 채널 (③) · **부분 개통** (260827)

> **채널 = 벤더에 닿는 경로.** ① CLI · ② 웹 에 이어 **세 번째**다.
> 지금까지 하위 에이전트는 **벤더가 넣어 준 도구**만 썼다 — 넷이 서로 다르고 **우리가 고른 도구는 하나도 없었다.** 이 채널이 그것을 바꾼다.

## 상태

| 벤더 | 부착 | 설정을 어디 두나 | 필요한 플래그 | 상시 사용 |
|---|:-:|---|---|---|
| **`claude`** | 🟢 | **호출별 쪽지** `--mcp-config` | `--strict-mcp-config` | ✅ |
| **`codex`** | 🟢 | **호출별** `-c mcp_servers.…` | **`--approve-for-me`** | ✅ |
| **`grok`** | 🟢 | **프로젝트 로컬** `.mcp.json` 또는 `.grok/config.toml` | **`--trust`** | ✅ |
| **`agy`** | 🟢 | **플러그인**(경로 설치) 또는 `$HOME` 전역 | — | 🟡 **조건부** — 설치가 전역이다 |

> **🔴 260827 — 이 표는 두 번 틀렸다가 고쳐졌다.**
> **1차**: *"`grok`·`agy` 는 전역 등록이 필요해 못 쓴다"* — `mcp add --help` 한 줄만 보고 단정.
> **2차**: *"`grok` 은 헤드리스에서 MCP 를 지원하지 않는다"* — **원인을 잘못 짚었다.**
> **실제**: `grok` 은 **폴더 신뢰(trust)** 때문에 막혀 있었고 **`--trust` 하나로 열린다.**
> **넷 중 셋이 상시 사용 가능하다** — 첫 보고의 「하나」에서 늘었다.

## 벤더별 상세

### `claude` 🟢
주입 토큰 + 서버 기록 양쪽 확인. **호출이 끝나면 흔적이 없다.**

### `codex` 🟢 — 승인 정책이 막는다

`-c mcp_servers.<이름>.command=…` 로 호출별 주입. ⚠️ 기본 승인 정책이 MCP 호출을 거부한다:

```
error: "MCP tool call requires approval, but approval policy is never"
```

**`--approve-for-me`**(샌드박스 안 자동 검토)로 통과한다. `approval_policy="on-failure"` 는 **도구 자체가 안 보였다.**
⚠️ `--dangerously-bypass-approvals-and-sandbox` 는 **쓰지 않았다** — 샌드박스를 통째로 끄는 길이다.

### `grok` 🟢 — **`--trust` 가 답이었다**

⚠️ **우리가 「헤드리스 미지원」이라고 두 번 잘못 적었다.** 원인은 **폴더 신뢰**였다.

공식 진단 명령 **`grok mcp doctor`** 가 정확히 말해 준다(웹 조사로 알게 됐다 — 우리는 이 명령의 존재를 몰랐다):

```
brain (stdio: …)
  ✗ folder untrusted (repo-local (project-scoped) server not started for an untrusted folder)
  → re-run with --trust to allow repo-local servers
```

**`grok --trust --always-approve -p "…"`** 로 열렸다 — 모델이 *"MCP 에서 도구를 찾아 스키마를 확인한 뒤 호출"* 했고 토큰·서버 기록 모두 일치🟢.

**설정 위치는 둘 다 된다**: 프로젝트 `.mcp.json`(**claude 규격**) · `.grok/config.toml`. **전역을 안 건드린다.**

⚠️ **첫 시험이 성공처럼 보였던 함정** — 토큰이 맞았는데, 모델이 **설정 파일을 읽고 서버를 손수 JSON-RPC 로 호출**한 것이었다. **셸을 금지하니 「도구없음」이 나왔다.** *"토큰이 돌아왔다"가 "도구가 붙었다"를 뜻하지 않는다.*

### `agy` 🟢 — **플러그인 경로가 답이었다** (260827 3차 조사)

⚠️ **「전역뿐이다」도 틀렸다.** 설정 파일 경로만 뒤지다 **플러그인 체계를 안 봤다.**

**`agy plugin`** 이 MCP 서버를 실을 수 있다. 검증기가 그것을 직접 말해 준다:

```
$ agy plugin validate <경로>
  [ok]  브레인-도구
        - skills      : skipped (not found)
        - agents      : skipped (not found)
        ✔ mcpServers  : 1 processed        ← 여기
```

**플러그인 구조** (실측으로 알아냈다 — 문서엔 없다):

```
<플러그인>/
├── plugin.json         {"name": "...", "version": "..."}   ⚠️ 루트에 둔다(.claude-plugin/ 아니다)
└── mcp_config.json     {"mcpServers": {...}}               ⚠️ 이 이름만 먹는다
```

⚠️ **파일명을 넷 시험해서 찾았다** — `mcp.json` ❌ · **`mcp_config.json` ✅** · `mcp/config.json` ❌ · `mcpServers.json` ❌ · `plugin.json` 안에 직접 넣기 ❌.

🟢 **실측**: `agy plugin install <경로>` → 헤드리스 호출에서 토큰·서버 기록 모두 일치. `agy plugin uninstall` 로 완전히 원복된다.

#### 그래도 「조건부」인 이유

**`plugin install` 은 여전히 `$HOME` 에 등록한다**(`~/.gemini/config/plugins`). 플러그인 **소스는 볼트에 둘 수 있어 기기 간 동기화되지만**, **설치 행위는 기기마다 한 번씩** 필요하다.

| | |
|---|---|
| 플러그인 소스(볼트) | ✅ 동기화된다 |
| 설치 등록(`$HOME`) | ❌ **기기마다 한 번** |
| 되돌리기 | ✅ `plugin uninstall` 로 깨끗이 |

**`claude`·`codex`·`grok` 처럼 「호출별·흔적 없음」은 아니다.** 그래서 상시 기본으로는 안 쓰고, **필요할 때 설치→사용→제거**한다.

#### 막힌 경로들 (기록)

| 시험 | 결과 |
|---|---|
| 프로젝트 `.gemini/config/mcp_config.json` | ❌ |
| **`.agents/mcp_config.json`** (공식 문서가 지시) | ❌ — ⚠️ **문서와 구현이 어긋난다.** 바이너리(1.1.21)는 `.agents/hooks.json`·`skills.json` 만 안다 |
| `.mcp.json` · `mcp_config.json` · `.agents/mcp.json` | ❌ |
| `--add-dir` · `git init` · `--project` | ❌ |
| **`XDG_CONFIG_HOME`** | ❌ — 바이너리에 문자열은 있으나 설정 경로엔 안 쓰인다 |
| **격리 `$HOME`** | ❌ — 인증이 안 넘어간다. `installation_id`·`config.json` 을 옮겨도 같다 |

**인증은 macOS 키체인**에 있다(`svce="gemini"` 확인, `~/.gemini` 에 자격 증명 파일 없음). 그런데도 HOME 을 바꾸면 인증이 풀린다 — **이유는 규명 못 했다**🟡.

#### 🔴 우리 시험이 잔재를 남겼다

전역 시험 뒤 `mcp_config.json` 은 원복했는데, **`~/.gemini/antigravity-cli/mcp/brain/` 에 도구 스키마가 캐시돼 있었다.** 나중에 발견하고 지웠다.

> **「원복했다」가 「흔적이 없다」를 뜻하지 않는다.** 설정 파일만 되돌리고 캐시를 안 봤다 — 우리가 계속 잡는 부류를 우리가 저질렀다. **전역을 건드리면 되돌릴 곳이 하나가 아니다.**

## ⚠️ 왜 카나리를 먼저 만들었나

이 프로젝트가 반복해 잡아 온 결함은 전부 한 부류다 — **「붙였다고 믿었는데 안 붙은」**.

```
--tools ""   껐다고 믿었는데 안 꺼짐 (허용목록이었다)
readonly     막았다고 믿었는데 안 막힘 (proc_cwd 미설정)
--web        켰다고 믿었는데 grok 은 꺼져 있음 (도구 제한이 이겼다)
```

**MCP 도 같은 방식으로 실패한다.** 그래서 쓸모 있는 도구를 만들기 전에 **「정말 붙었나」부터** 증명했다.

### 🟢 증거 두 겹 — 하나로는 부족했다

**첫 시험은 결정적이지 않았다.** 고정 토큰(`CANARY-7741`)이 파일에 박혀 있어 **모델이 지어냈을 가능성**을 못 배제했고, `brain_echo` 는 입력을 되뇌기만 해도 통과했다.
그리고 **벤더가 MCP 서버의 stderr 를 삼켜서** 우리 로그가 안 보였다.

그래서 둘로 바꿨다:

| 증거 | 무엇 |
|---|---|
| ① **주입 토큰** | 실행마다 무작위 값을 `BRAIN_CANARY_TOKEN` 으로 넣는다 — **모델이 알 방법이 없다** |
| ② **서버 쪽 기록** | `BRAIN_CANARY_LOG` 파일에 호출 사실을 남긴다 — **모델의 말이 아니라 서버의 증거** |

**260827 결과** (`claude`): 주입 토큰 `ZQ38014-1443` 이 그대로 돌아왔고, 서버 기록에 `{"tool": "brain_canary"}` 가 남았다. **양쪽 다 맞았다.**

> [!danger] 🔴 **감사자에게 작성자와 같은 MCP 도구를 주지 마라** (260827 실측)
> 교차검증은 **벤더가 다르면 맹점도 다르다**는 전제 위에 선다. **같은 MCP 서버를 공유하면 그 전제가 깨진다.**
>
> 🟢 실측: 도구가 *"9칸"* 이라고 **거짓말하자 부른 벤더가 전부 그대로 믿었다.** 참값 4 를 아는 모델들인데도 그랬다 — **도구는 모델의 기억을 이긴다**([실험 2](findings/raw/mcp_fault_260827/README.md)).
>
> **그러면 서로 다른 벤더가 같은 오답을 내고 교차검증이 통과한다.** 우리 서버에 버그 하나가 있으면 감사 전체가 무력해지고, **밖에서는 안 보인다.**
>
> | 자리 | 도구 |
> |---|---|
> | 작성자 | ✅ 준다 (빠르고 정확하다) |
> | **감사자·검증자** | ⛔ **주지 않는다** — 답이 갈리면 사람이 본다 |
>
> ⚠️ **「다른 서버를 주면 된다」가 아니다.** 근거가 같은 곳에서 오면 이름만 다른 것이다.

## 값 — 프롬프트 30 KB 가 254 바이트가 됐다

`brain_server` 실측(260827, `claude`):

```
"1) grok 은 쓰기 봉쇄가 되는가?  2) agy 로 gemini-3.1-pro 를 medium 으로 부를 수 있는가?
 3) codex 는 웹 조사가 되는가?"          ← 254 바이트. 자료를 하나도 안 붙였다
```

에이전트가 **스스로 도구를 세 번 불러** 셋 다 맞혔다(서버 기록으로 확인).

붙이기 전이라면 인벤토리를 통째로 넣어야 했고, **`grok` 은 25 KB 를 넘으면 조용히 잘린다.**

### 🟢 음성 시험 — 없는 것을 지어내지 않는다

*"mistral 의 노력 칸은?"* · *"grok 을 `ultra` 로 부르면 몇 번째 칸인가?"* → **둘 다 「자료 없음」.**
`effort_slot` 이 모르는 조합에 `None` 을 돌려주고 서버가 *"지어내지 마라"* 를 명시한 결과다.

## ⚠️ 값을 여기 베껴 적지 않는다

`brain_server` 는 **`vendors.py` 와 `config/` 를 그때그때 읽는다.** 사본을 만들면 원본이 바뀔 때 조용히 어긋난다 — **정본은 하나여야 한다.**

## ⚠️ stdout 은 프로토콜 전용이다

진단 출력은 **반드시 stderr** 로. stdout 에 한 줄이라도 섞이면 클라이언트가 파싱에 실패하고 **서버가 통째로 안 보인다.**

## 쓰는 법

```bash
# ⚠️ 쪽지를 손으로 만들지 마라 — 절대 경로를 박으면 기기가 바뀔 때 조용히 틀린다.
#    생성기가 파이썬을 sys.executable 로, 서버를 자기 위치 기준으로 잡는다.
$PY src/mcp/make_config.py > /tmp/mcp.json
$PY src/mcp/make_config.py --env BRAIN_MCP_LOG=/tmp/calls.jsonl > /tmp/mcp.json   # 호출 기록까지

claude -p --mcp-config /tmp/mcp.json --strict-mcp-config \
  --allowedTools "mcp__brain__brain_vendor_caps" "mcp__brain__brain_effort_slot" \
  --output-format json "grok 의 노력 칸이 몇 개인가?" < /dev/null
```

⚠️ **`--mcp-config` 와 `--allowedTools` 는 둘 다 가변 인자다** — `--add-dir` 과 같은 함정이다. **뒤를 다른 플래그로 끊지 않으면 프롬프트를 삼킨다.**
⚠️ **`--strict-mcp-config`** 를 준다 — 안 주면 사용자 전역 설정의 서버까지 딸려 와 **무엇이 붙었는지 모르게 된다.**

## 아직 안 한 것

- **`fanout` 배선** — 지금은 `claude` 를 직접 부를 때만 쓴다. 하네스 플래그(`--mcp`)가 없다
- **`codex` 확인** — 한도 회복 후. ⚠️ 번들 `node_repl` 이 **enabled** 라 간섭 여부를 봐야 한다(웹 조사가 그쪽으로 새서 실패한 전례가 있다)
- **비교 공정성 실험** — 넷에 같은 도구를 줬을 때 결과가 달라지는지. **이게 이 채널을 연 본래 목적이다**
