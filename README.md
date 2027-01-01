---
type: project
domain: code
status: active
program: agent-system
created: 260817
updated: 261220
author: <주소>
tags: []
---

# fanout — AI 하위 에이전트를 부르는 도구

## 🚨 뭔가 이상할 때

실패하면 도구가 아래 표에서 같은 증상의 줄을 보여 준다.
곧 같은 날 같은 증상으로 다시 부르려면 표대로 고친 뒤 `--ack-fix <사례번호>`를 붙여야 한다.
실패할 때 도구가 `🧭 사례 N`으로 알려 준다.
기본 출력은 짧다. 접힌 안내까지 보려면 `--verbose`를 붙인다.

`python3 src/fanout.py --version`을 `CHANGELOG.md` 맨 위 판과 비교한다. 낮으면 이미 고친 문제일 수 있으니 최신 사본(`/Users/<you>/Brain/Code/d260817_multivendor_cli_wiring/src/fanout.py`)으로 다시 부른다.

| 증상 | 할 일 | 하지 말 것 |
|---|---|---|
| grok `docker.sock … endpoint is a symlink … Refusing to start` · `stopReason: cancelled` | 사다리의 다른 칸을 쓴다(이 기기에서 grok 읽기 전용이 시작을 거부하는 경우). | 같은 조건으로 다시 부르기 |
| agy의 🛡 agy: 대신 `⚠️ agy: 커널 샌드박스를 못 세웠다` | macOS 기기에서 읽기 전용만 쓴다(isolated는 거절된다). | 다른 옵션으로 쓰기를 강제로 시키기 |
| 로그 0바이트 · 결과 폴더 없음 | `&`로 뒤에서 돌리지 말고 앞에서 다시 불러 화면의 오류를 읽는다. `--rank`는 1~5 중 하나인지 본다. | 종료 번호가 0인 것만 보고 성공으로 여기기 |
| codex에 --browser/--mcp를 주면 `본문 없음 · error: the argument '--approve-for-me' cannot be used with '--sandbox'` | 위 안내대로 판을 확인한다. | 옵션을 빼거나 `--dangerously-bypass-…`로 바꾸기 |
| `Eligibility check failed: Your current account is not eligible for Antigravity` · `Account verification is required for your personal Antigravity plan` | 사용자가 `agy logout` → `agy login`을 한다. 크롬에서 계정을 고른다. 「Google을 통해 다운로드한 앱인지 확인」을 거쳐 로그인한다. 또 막히면 오류의 `accounts.google.com/v3/signin/continue` 주소에서 본인 확인을 하고 다시 로그인한다. `agy login --status`가 `(Google AI Pro)`인지 확인한다. | 로그인·본인 확인을 대신 하거나 다른 계정으로 돌리기 |
| `본문 없음 · stderr: Reading additional input from stdin...` · `기대 산출 검증 실패` | 위 안내대로 판을 확인한다. `--expect-file`로 지정한 파일이 모두 있으면 화면에 답이 없어도 성공이다. 파일이 없으면 요청 글과 지정한 파일 이름을 맞춘다. | 파일이 이미 있는데 `--deadline`만 늘려 다시 부르기 |
| 직원(샌드박스) 안에서 codex가 `failed to refresh available models: Connection failed` · `workspace routing discovery failed` | 직원 샌드박스가 codex의 연결을 막는다(mimo는 된다). 되풀이하지 말고 도구가 알려 주는 mimo 명령으로 부른다. | 같은 호출을 여러 번 되풀이하기, 인터넷이 닫혔다고 단정하기 |
| `429 Too Many Requests` · `rate limit` | 짧은 시간에 너무 많이 불렀다. 도구가 자동으로 기다렸다 다시 부른다. 계속 나면 동시에 부르는 수를 줄이고 `scripts/ledger.py --rate-watch`로 확인한다. | 한도를 다 썼다고 보고 다른 AI로 바꾸기 |
| `모르는 모델이다:` 'X' | `python3 scripts/models_check.py --probe <벤더> X`로 확인한다. 쓸 수 있으면 `config/models.json`에 넣는다. | 모델 목록을 지우거나 다른 모델로 바꿔치기 |
| `does not support this model; version` N 이상 필요 · `not supported when using Codex with a ChatGPT account` | 모델 이름 철자부터 확인한다. 해당 AI의 실행 프로그램을 최신으로 올린다(codex는 ChatGPT.app). 프로그램 판을 기록한다. | 다른 모델로 몰래 바꾸기, 계정 문제라고 바로 믿기 |
| 결과물이 유난히 짧다(수십~수백 자) | 답을 직접 읽고 오류 문구인지 확인한다. | 그대로 다음 단계에 넘기기 |
| 비용이 `미제공` | `scripts/ledger.py`에서 실패 건수와 모델별 단가를 확인한다. | 비용을 0으로 계산하기 |
| 시간 초과(보통 1200초, 최상위 2400초) · 시간 초과인데 결과물 0자 | `scripts/ledger.py --timeout-watch`로 원인을 살핀다. `summary.json`의 `partial_raw`에서 남은 조각을 찾는다. 일을 쪼갠다. | 통째로 다시 부르거나 시간만 늘리기 |
| codex가 짧은 중간 보고로 끝났는데 판정 - | 위 안내대로 판을 확인한다. `summary.json`에서 성공·실패 기록을 본다. | 정상 결과로 사용하기 |
| `You've hit your individual spend limit` · `402 balance exhausted` | 한도를 다 썼다. 사용자에게 알리고 충전되거나 한도가 돌아올 때까지 기다린다. | AI가 고장 났다고 바로 믿기, 다른 AI로 몰래 바꾸기 |
| agy가 readonly-project인데 파일을 썼다 | 위 안내대로 판을 확인한다. agy의 `readonly-project`와 `--web`은 함께 쓰지 않는다. | 파일 쓰기가 막혔는지 확인하기 전에 원본 맡기기 |
| 호출이 오래 기다린다(`⏳ … 동시 호출 상한이 다 찼다`) · 자리 없이 통과했다는 경고 | 기기 전체 codex 동시 상한(12)이 찼다. `--slot-wait`를 **안 준** 호출은 기다린 시간도 `--deadline`에 들어 대기로 마감이 지나면 부르지 않고 「마감초과」로 돌려준다. **`--slot-wait`를 직접 준** 호출은 마감이 자리를 잡은 뒤부터 잰다. 대기 상한은 기본 900초, `--slot-wait 3600`(또는 환경변수 `FANOUT_SLOT_WAIT`)로 늘린다. 상한을 넘겨 통과한 호출은 대장에 `slot_passed`·`slot_wait_sec`로 남는다. |
| agy가 5분에서 끊긴다(`print timeout after 5m0s`) · --deadline보다 오래 걸렸다 | 최신 판에서 고쳐졌다. 위 안내대로 판을 확인한다. | AI를 바꾸거나 시간 제한만 늘리기 |
| 긴 정상 결과물이 `미완주 의심` | 최신 판에서 고쳐졌다. 위 안내대로 판을 확인한다. | 모든 의심 표지를 무시하기 |
| codex가 0초에 `Can't find codex in PATH` | 위 안내대로 판을 확인한다. 그래도 안 되면 `find /Applications/ChatGPT.app -name codex -type f`로 실행 파일을 찾아 알려 준다. | 한도를 다 썼거나 장애가 났다고 바로 믿기 |
| 거절 사유가 `WARN config: …`로만 보인다 | 위 안내대로 판을 확인한다. `--out` 폴더의 `<벤더>.stderr.txt`에서 오류 원문을 읽는다. | 원인을 모른 채 AI를 바꾸기 |
| `TypeError: 'str' object does not support item assignment` | 위 안내대로 판을 확인한다. | AI가 실패했다고 바로 믿고 다른 AI로 바꾸기 |
| AI가 웹·도구를 안 쓴 것 같다 · `⚠️ 웹 도구 호출 0건` | `summary.json`의 `web_trace`나 `--out`에 남은 도구 사용 기록을 본다. 웹 도구 호출이 0건이면 웹에서 가져온 자료가 없다. | 답에 있는 주소나 인용 개수만으로 판단하기 |
| X(트위터)가 로그인 벽·402로 막히거나 간접 수집만 된다 | `--x` 를 붙인다(grok이 X 검색 도구로 직접 찾고, 결과의 x.com 링크는 실존 대조가 붙는다) | codex·claude·agy 로 X 를 읽히려 되풀이하지 않는다 |
| `--tier` 가 사다리표를 못 찾는다(공개 저장소) | 표는 `config/ladder/` 스냅샷에 실려 있다(찍힌 회차는 `SNAPSHOT.txt`). 최신 표를 쓰려면 `FANOUT_TIERS=<audit 와 같은 모양의 뿌리 폴더>` 를 준다 | 표를 손으로 고치지 않는다 |
| codex가 `unexpected status 403 Forbidden`(wss://chatgpt.com/backend-api/codex)으로 재연결 5/5 실패한다 | 로그인·한도 문제가 아니다(`codex login status` 정상·한도 남음·상태 페이지 정상). 벤더 쪽 간헐 거부로 보인다. fanout이 알아서 쉬었다(15초→30초) 다시 건다(🐢 줄)·이 기기의 codex 동시 호출은 12개로 묶는다(`config/limits.json` `max_concurrent`, 근거: 대장 11,437건에서 동시 15개까지 실패 1~2%, 16개부터 5~12%). 자리가 다 차면 ⏳ 줄이 뜨고 빈자리를 기다린다. 웹소켓 끄기·`--ephemeral`·샌드박스·노력 옵션은 효과가 없었다 | 로그인을 다시 하거나 키를 만지지 않는다 |
| 샌드박스 안에서 codex가 `failed to refresh available models`로, claude가 `Not logged in`으로 죽는다 | `--via-spool`을 붙인다(샌드박스 밖 데몬 `src/spool.py --daemon`이 fanout만 대신 부른다. 샌드박스 안이면 자동). 읽기 전용·격리 모드만 된다 | 같은 호출을 되풀이하거나 샌드박스를 넓히지 않는다 |
| 샌드박스 안에서 안드로이드 서명·에뮬레이터·adb가 막힌다(종료 132, 서명 키를 못 읽음) | `python3 src/android_spool.py --app <앱이름> --apk <Brain/Code/ 아래 .apk> --tasks sign,install,test,screenshot` — 샌드박스 밖 데몬이 서명(키는 데몬만)·설치·실행 스모크·스크린샷을 하고 결과 폴더를 알려 준다. 데몬이 없으면 `--status` | 키 파일을 직접 읽거나 복사하려 하지 않는다. APK는 `Code/` 밖 경로를 받지 않는다. (실측: 에뮬레이터가 꺼진 상태에서 서명·부팅·설치·실행·스크린샷까지 약 130초) |

**반드시 지킬 것**

- 조사, 집필, 비판, 변호는 한 단계씩 따로 부른다.
- 호출마다 사다리 칸을 붙인다. 집필은 모델을 직접 고르되 `--level`·`--rank`는 붙인다.
- 파일을 쓰게 하려면 `isolated` 또는 `project`를 쓴다. 집필 단계에서 파일을 만들 때는 `--expect-file`을 붙인다.

`python3 src/fanout.py --caller "<내 주소>" --vendor codex --level -3 --stage research -p "벚꽃이 피는 조건을 알려 줘"`
프로젝트 폴더에서 실행한다.

codex, claude, agy, mimo에게 일을 맡길 수 있다.
요청 글(프롬프트)은 반드시 `-p "할 일"`로 준다. 옵션 없이 글만 주면 오류가 난다. 길면 파일에 담아 `--prompt-file <파일>`로 준다. **둘 중 하나만 쓴다** — 같이 주면 `-p`는 무시되고 파일 내용만 간다.
처음이면 `python3 src/fanout.py --plan "할 일" --caller "<내 주소>"`부터 쓴다. 알맞은 명령을 출력만 해 준다.

## 🔧 고치고 내보내는 법 (270101~ — 판 체제)
**`src/`·`config/`·`scripts/`는 제자리에서 고치지 않는다.** 볼트 프로젝트의 이 세 폴더는 `~/apps/fanout_rel/current`(읽기 전용 판)를 가리키는 **링크**다 — 부르는 길 `src/fanout.py`는 그대로다(데스크가 고칠 것 없음). 16:44 사고(제자리 수정 중 호출 136건이 `import spool`로 죽음)를 구조로 막은 것이다.
| 하고 싶은 일 | 명령 |
|---|---|
| 코드 고치기 | `~/dev/fanout-work`(git 작업본)에서 고치고 시험·커밋 |
| 내보내기 | `cd ~/dev/fanout-work && python3 scripts/release.py --release` — 문서 동기화 → 판 폴더 통째 생성 → 불러오기·`--version`·자체 시험(fanout·spool·slots·android_spool) 통과 → `current` 한 번에 교체 |
| 되돌리기 (한 명령) | `python3 scripts/release.py --rollback` |
| 지금 판·폴더 보기 | `python3 scripts/release.py --status` · `--check`(해시) · `--gc`(24시간 지난 옛 판 정리) |
| 판 바꾸기 스트레스 시험 | `python3 scripts/release_stress.py` (가짜 호출 100개 동안 열 번 교체 → 실패 0) |
- **이미 도는 호출은 시작한 판을 끝까지 쓴다**: 진입 파일이 시작할 때 자기 폴더의 **실제 경로**(링크 푼)를 잡는다. 옛 판은 24시간 안엔 치우지 않는다.
- 문서(README·CHANGELOG 등 위 6개)는 **볼트 폴더가 정본**이다 — 내보낼 때 작업본으로 자동 동기화된다. 산출물(`reports/`)은 판이 아니라 볼트 폴더에 쓴다(`FANOUT_PROJECT`).
- 기기 설정 `local.json`은 판 밖 `~/.config/fanout/local.json`.
- 판 바꾸는 일은 **도는 회차가 없을 때** 한다. 창구(`spool.py`)는 판을 새로 올린 뒤 재기동해야 새 판을 쓴다(도는 호출은 이어받는다).
- 볼트 링크를 처음 놓거나 되돌릴 때: `scripts/install_vault_links.py [--wait-quiet 분 | --revert]`.

## 무엇을 하려는가 → 이렇게 부른다

**① 조사**

```sh
python3 src/fanout.py --caller "<내 주소>" --vendor codex --level -3 --stage research --web --deadline 900 --write-mode isolated --out ./research -p "벚꽃이 피는 조건을 웹에서 조사해 줘. 출처 주소를 적어 줘."
```
웹에서 자료를 모아 `research` 폴더에 답을 남긴다. `--web`과 `--tier`를 함께 쓰면 `--deadline 초`가 꼭 있어야 한다.

**② 글쓰기(집필)**

```sh
python3 src/fanout.py --caller "<내 주소>" --vendor codex --model gpt-6.1-terra --effort medium --level -1 --rank 1 --stage write --write-mode readonly-project --project-dir ./research --out ./writing -p "조사 결과를 읽고 어린이용 설명 글을 써 줘."
```
조사 결과를 읽고 글을 쓴다. 사다리에는 글쓰기 점수가 없으므로 모델과 생각의 깊이(`--effort`)는 직접 고른다.

**③ 비판·검증**

```sh
python3 src/fanout.py --caller "<내 주소>" --vendor codex --level 2 --stage critic --write-mode readonly-project --project-dir . -p "research와 writing 폴더를 읽고 근거가 부족하거나 틀린 부분을 찾아 줘."
```
집필과 따로 부른다. 도구가 검증·비판에 맞는 사다리 칸을 골라 준다.

**④ 오래 걸리는 큰 일**

```sh
python3 src/fanout.py --caller "<내 주소>" --vendor codex --level -3 --stage research --web --deadline 900 --write-mode isolated --out ./part1 -p "서울의 봄 날씨를 조사해 줘. 조사 결과를 바로 01.md에 써 줘."
python3 src/fanout.py --caller "<내 주소>" --vendor codex --level -3 --stage research --web --deadline 900 --write-mode isolated --out ./part2 -p "부산의 봄 날씨를 조사해 줘. 조사 결과를 바로 02.md에 써 줘."
```
큰 일을 나눠 중간 결과를 바로 파일로 쓰게 한다. 시간이 다 되어 멈춰도 `<out>/files/<벤더>/`에 그때까지 쓴 파일이 모인다.

- `--deadline`은 다시 시도하는 시간까지 합친 전체 시간 제한이다. 시간 초과 때는 자동으로 다시 부르지 않는다.
- 레벨 +3 이상(`--level 3` 이상)은 단계마다 `CHECKPOINT.md`에 진행 기록을 쓰는 것이 기본이다. `readonly`는 `isolated`로 자동으로 바뀐다. `readonly-project`는 기록 없이 경고만 띄운다. 끄려면 `--no-checkpoint "사유"`를 붙인다. 끝나면 도구가 기록 경로를 알려 준다.
- 처음 쓰는 조합에 🆕가 뜨면 큰 일 전에 `--smoke`로 작은 시험부터 한다. ⏳는 동시에 돌릴 수 있는 수가 차서 도구가 기다린다는 뜻이다.

**⑤ 파일을 쓰게 하는 일**

```sh
python3 src/fanout.py --caller "<내 주소>" --vendor codex --model gpt-6.1-terra --effort medium --level -1 --rank 1 --stage write --write-mode isolated --expect-file guide.md --out ./result -p "컴퓨터 사용 안내를 써서 guide.md로 저장해 줘."
```
`result/files/codex/guide.md`로 파일을 받는다. 지정한 파일이 없으면 호출은 실패한다.

**⑥ 모델 고르기 — 사다리 레벨로 부르는 일 (이 절이 안내의 전부다)**

> 🔴 **일반 과업은 비용 등급(`--tier B1~B6`)이 아니라 레벨로 고른다.** B 등급은 **데스크(발행 호) 채점 전용**이다 — 일반 과업에 쓰면 「코덱스 위주」와 달리 Claude Opus가 잡힌다(261229 월렛 사고).
> 정본은 둘뿐이다. **무엇을 고를지** = [`generated/LADDER.md`](../d260810_multivendor_audit_harness/generated/LADDER.md)(레벨 +4~−5 × 1~5번) · **어떻게 부를지** = `python3 src/fanout.py --plan "할 일 한 줄"`(복붙할 명령을 준다).

```sh
python3 src/fanout.py --caller "<내 주소>" --vendor codex --level -3 --stage research -p "바나나, 사과, 딸기를 가나다순으로 정리해 줘."
```
- `--vendor` 하나 + `--level L` 이면 그 레벨에서 그 벤더의 첫 칸의 **모델·노력을 도구가 채운다**(🪑 줄이 어느 칸인지 보여 준다). 번호를 정하려면 `--rank N`(그 칸이 다른 벤더 것이면 거절하고 그 레벨의 칸 목록을 보여 준다). 벤더를 여럿 주면 벤더마다 `--model`·`--effort`를 칸 그대로 준다.
- 레벨: +4 최상위 난제(사용자가 지정할 때만) · +3 난제 · +2 확정 · +1 발행 판정 · 0 판단·집필 · −1 종합 · −2 정형 생성 · −3 대조·정독 · −4 조사 · −5 기계. 잘 모르겠으면 0.
- 일의 성격으로 벤더를 고를 땐(웹 UI 확인→agy, X 최신 반응→grok, 표·수식 편집→claude, 병합용 작은 패치→codex astra) `--plan "할 일"`이 기능 칸을 권한다.

## 부르기 전에 확인할 것

- [ ] `python3 src/fanout.py --quota`로 이 기기의 계정과 남은 한도를 봤나? 호출 시작 줄에도 `🧾 이 기기 계정·잔량`이 나온다.
- [ ] 조사(`--stage research`), 집필(`--stage write`), 비판(`--stage critic`), 변호(`--stage defense`)를 따로 불렀나? 집필 모델과 생각의 깊이는 직접 고른다. 집필마다 비판을 따로 부르고 글 속 숫자는 계산용 프로그램으로 다시 계산한다.
- [ ] 큰 일을 나눴나? 요청 글(프롬프트)이 2만 자를 넘으면 쪼갠다. **결과가 길 것 같아도(약 만 자 이상) 목차별로 나눠 부른다.** `max`는 한 호출에 길게 시키는 데 쓰지 말고 꼭 필요한 짧은 한 단계에만 쓴다. `max` 한 번에 5시간 한도의 3분의 1을 쓴 사고가 있었다. 2만 자 초과에 `xhigh`나 `max`를 쓰면 경고가 뜬다. 이때 잔량이 30% 미만이면 `--confirm-long`이 있어야 한다.
- [ ] 파일을 쓰게 할 때 `isolated` 또는 `project`를 골랐나? `readonly`와 `readonly-project`는 읽기만 한다. 읽기 전용에서 `--expect-file`이나 파일로 저장하라는 요청을 주면 시작 전에 멈춘다. `--expect-file`은 집필 단계(`--stage write`)에만 붙인다.
- [ ] `--level L`(+`--rank N`)을 붙였나? (`--tier B?`는 데스크 전용) 사다리에 없는 모델에만 `--no-ladder "사유"`를 붙인다. `--vendor`로 직접 부르면서 `--level`·`--rank`만 주면 시작 전에 거부된다(라벨뿐이라 모델·노력이 기본값으로 돈다) — `--tier B?`를 쓰거나 `--model`·`--effort`를 같이 준다. 칸을 정하지 않으면 호출을 거부한다.
- [ ] 요청 글(프롬프트) 파일의 맨 앞 `---` 줄을 뺐나?
- [ ] 실패했나? 짐작하지 말고 `--version`과 아래 표부터 본다.

## 모드 고르기

| 이럴 때 | 이 모드 | 결과가 어디 남나 |
|---|---|---|
| 질문만 한다. 자료는 요청 글에 넣는다. | `readonly` (기본) | 화면에 답이 나온다. |
| 기존 폴더의 파일을 읽기만 한다. | `--write-mode readonly-project --project-dir <폴더>` | 화면에 답이 나온다. 읽은 폴더에는 쓰지 못한다. |
| 새 파일을 만들어 받는다. | `--write-mode isolated --out <폴더>` | `<out>/files/<벤더>/`에 파일이 복사된다. |
| 기존 폴더의 파일을 고치거나 만든다. | `--write-mode project --project-dir <폴더>` | 지정한 폴더에 파일이 남는다. |

- 웹 조사는 `--web --write-mode isolated`로 부른다. codex가 인터넷 API나 주소에 접속하려면 `isolated` 또는 `project`에 `--allow-net`을 붙인다.
- grok은 `readonly`에서 파일을 읽지 못한다(읽으라는 요청이면 시작 전에 거부). 파일을 읽히려면 `readonly-project --project-dir <폴더>`.
- agy는 `project`를 쓸 수 없다. codex는 `readonly-project`와 `--allow-net`을 함께 쓸 수 없다.
- 파일을 고치고 커밋(변경 기록 남기기)까지 시키려면 `project`에 `--expect-commit`을 붙인다. git 워크트리에서는 `--expect-commit`을 빼고 호출 뒤 직접 `git -C <워크트리> commit`을 한다.
- 집필에서 파일을 쓰게 할 때 `--expect-file <파일명>`을 붙인다. 파일이 없으면 실패한다. 이 옵션이 없으면 파일을 못 써도 성공할 수 있다. 조사·비판·변호 단계에서 이 옵션을 붙이면 시작 전에 거절된다.
- `isolated`는 AI마다 다른 임시 폴더를 쓴다. `--out`이 없으면 그 임시 폴더에만 파일이 남는다.
- 시간 초과가 나도 지금까지 쓴 파일은 `--out`에 복사된다. fanout 자체를 강제 종료하면 `~/.brain_runs/fanout_ws_*/<벤더>/`에서 찾는다.
- `--out`을 주면 `<벤더>.txt`(답), `summary.json`(요약), `exit.json`(성공·실패 기록)이 남는다. `<벤더>`는 부른 AI 이름(codex·claude·agy·mimo)이다. 답과 성공·실패 기록을 같이 확인한다.

## 한도·계정 보기

`python3 src/fanout.py --quota`를 실행하면 이 기기가 쓰는 계정과 AI별 남은 한도를 볼 수 있다.

- 20% 아래 ⚠️ — 얼마 남지 않았다. 호출을 막지는 않는다.
- 5% 아래 🔴 — 곧 다 쓴다(소진 임박). 호출을 막지는 않는다.
- 0% — 한도를 모두 썼다. 사용자에게 알린다. 다른 AI로 몰래 바꾸지 않는다. 충전되거나 한도가 돌아올 때까지 기다린다. codex는 크레딧(추가로 쓸 수 있는 한도)이 남아 있으면 🟡로 계속 부를 수 있다.

## 더 알고 싶으면

- `docs/REFERENCE.md`
- `CHANGELOG.md`
- 모델 고르기: 위 ⑥절 (정본 `generated/LADDER.md` · `--plan`)
