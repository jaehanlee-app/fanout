**착수 가능 여부: 조건부 착수 가능** — 승인된 시험용 CLI/TUI 1쌍(Claude 1·Codex 1)으로 범위를 한정한 1·2단계(계약 확인·격리 시험)만 즉시 착수 가능하며, Desktop 세션 적용은 외부 제어 endpoint와 승인 대화상자 동작이 입증되기 전까지 보류해야 합니다.
본 설계안은 두 제품의 실제 설치본([2.1.302](file:///Users/<you>/.local/share/claude/versions/2.1.302), [codex](file:///Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex))에 이미 존재하는 로컬 통신 입구(`CLAUDE_CODE_MESSAGING_SOCKET`, `codex queue`)를 최소 범위로 잇는 가장 현실적인 시험 설계입니다.
권한 모드(`prompting`/`hold`)와 도구 실행 승인을 그대로 보존하고, 자식 프로세스 예외 악용과 무인증 브리지(`open-agent-bridge`)의 라우팅 결함을 선제 차단한 점에서 보안·정합성이 높습니다.
아래에서는 설치본 정적 분석·소켓 조회·공식 문서로 설계안의 핵심 근거를 보강하고, 예상 비판 방어와 잔여 약점 보완책, 설계를 뒤엎지 않는 경량화 대안을 제시합니다.

---

### 방법 후보 표 (방향·실시간성·생존 세션 적용·요구사항·위험)

| 후보 (방향) | 실시간성 | 받는 세션이 살아 있는 채로 되나 (CLI/TUI · Desktop) | 필요한 것 | 위험 및 방어 (데이터 봉투·신원·허용 목록) |
|---|---|---|---|---|
| **권장 1: Claude UDS Inbox**<br>(Codex → Claude) | **높음** (`[확인]` 유휴 시 즉시 새 턴, 실행 중 도구 호출 사이 큐잉) | **CLI/TUI:** 가능 (`[확인]` `/tmp/cc-socks/<pid>.sock` 활성 확인)<br>**Desktop:** Claude Code 세션이면 조건부 가능하나 보류(`hold`) 승인 UI 표시 불가 (`[확인]`) | 등록된 소켓 주소(`CLAUDE_CODE_MESSAGING_SOCKET` 또는 `/status`), 버전별 JSON 프레임 검증 | **위험:** 프롬프트 주입, 자식 토큰(`CLAUDE_CODE_MESSAGING_TOKEN`) 악용 시 승인 우회<br>**방어:** 어댑터가 검증된 발신 신원 태그 강제 부착, 발신→수신 세션 쌍 허용 목록, 자식 토큰 재사용 금지, [`crossSessionInbound`](file:///Users/<you>/.local/share/claude/versions/2.1.302) 수신 정책 유지 |
| **권장 2: `codex queue`**<br>(Claude → Codex) | **중간~높음** (`[설치본 구현 확인]` `thread/queue/add` 즉시 등록, 유휴 세션 즉시 깨움 지연은 **`[미확인]`**) | **CLI/TUI:** 공유 App Server 데몬 연결 세션이면 가능 (`[설치본 구현 확인]`)<br>**Desktop:** **`[미확인]`** (앱 전용 [ipc.sock](file:///Users/<you>/.codex/ipc/ipc.sock)만 확인됨) | 대상 스레드 UUID, 공유 App Server endpoint (`--remote`) | **위험:** 오배달, `--message` 인자의 프로세스 목록(`ps`/argv) 노출, 프롬프트 주입<br>**방어:** 명시적 UUID 허용 목록, 비밀값 금지·파일 포인터 오프로딩, 서명된 `kind:"data"` 봉투 |
| **대안 1: 승인된 Channels**<br>(Codex → Claude) | **높음** (`[확인]` MCP 알림 푸시, 바쁜 동안 큐잉) | **CLI/TUI:** 시작 시 `--channels`로 활성화된 세션에 가능 (`[확인]`)<br>**Desktop:** 활성화·지원 범위 **`[미확인]`** | 승인된 플러그인, `claude/channel` capability 선언 | **위험:** 외부 이벤트 주입, permission relay 악용<br>**방어:** `sender_id` 허용 목록 검증, `notifications/claude/channel/permission` 미사용, 개발용 우회 플래그 배제 |
| **대안 2: App Server RPC**<br>(Claude → Codex) | **높음** (`[확인]` 유휴 `turn/start`, 실행 중 `turn/steer`) | **CLI/TUI:** 같은 App Server가 소유한 스레드면 조건부 가능 (`[확인]`)<br>**Desktop:** 외부 접속 가능 endpoint 제공 여부 **`[미확인]`** | WebSocket `initialize`/`initialized`, 명시적 `threadId`, `expectedTurnId` | **위험:** 광범위한 세션 제어권 노출, 승인/샌드박스 설정 덮어쓰기<br>**방어:** RPC 메서드 허용 목록(`turn/start`로 제한), `approvalPolicy`/`sandboxPolicy` override 금지 |
| **공통 폴백: 파일 편지 + 감시**<br>(양방향) | **낮음** (`[확인]` 감시 주기 및 턴 종료 시점에 의존) | **CLI/TUI:** 감시 작업 실행 중이거나 훅(`Stop`/`asyncRewake`) 결합 시 조건부 가능<br>**Desktop:** 자동 깨우기 **`[미확인]`** | 기존 핸드오프 디렉터리, 감시 재등록 또는 종료 코드 `2` 훅 | **위험:** 파일 위조, 중복 소비, `hold/refuse` 우회 소비<br>**방어:** 동일 서명 봉투, `(recipient, message_id)` 영속 처리 원장, 보류/거부 상태 시 감시기 자동 소비 금지 |

---

### ① 설계안의 탄탄한 주장과 추가 보강 근거

설계안의 핵심 주장들은 웹 공식 문서뿐 아니라 로컬 바이너리 정적 분석 및 소켓 목록(`lsof -U`)으로 직접 뒷받침됩니다(이번 검증 역시 제약 1·2를 준수하여 읽기 전용으로만 수행함).

1. **Claude UDS Inbox 경로와 권한·보류 메커니즘 (`[확인]` · `[설치본 구현 확인]`)**
   - **근거 보강:** [Cross-Session Messaging 문서](https://code.claude.com/docs/en/cross-session-messaging)와 별개로, 현재 기기의 `lsof -U` 조회에서 다수의 활성 [claude](file:///Users/<you>/.local/bin/claude) 프로세스가 `/tmp/cc-socks/<pid>.sock`을 실제로 열고 있음을 확인했습니다.
   - [2.1.302](file:///Users/<you>/.local/share/claude/versions/2.1.302) 바이너리의 [`startCrossSessionInbox`](file:///Users/<you>/.local/share/claude/versions/2.1.302) 정적 분석 결과, 소켓은 `0600`(mode `384`)으로 생성되며 내부 로그 문자열에 외부 주입 형식이 명시되어 있습니다:
     `{ echo '{"type":"auth","token":"..."}'; echo '{"type":"user","message":{"role":"user","content":"hello"}}'; } | socat - UNIX-CONNECT:<sock>`
   - 특히 설계안이 짚은 **"`prompting` 수신자가 항상 승인 대기하는 것이 아니며, 자식 프로세스 예외가 존재한다"**는 주장은 [2.1.302](file:///Users/<you>/.local/share/claude/versions/2.1.302)의 게이트 함수(`E(e,n)`) 코드로 정확히 입증됩니다:
     - 토큰 생성기(`$zs`)는 피어용 `peerToken`(`~/.claude/sessions/<pid>.<hash>.key`)과 자식용 `childToken`(`CLAUDE_CODE_MESSAGING_TOKEN`)을 분리 발급합니다.
     - 수신 시 [`childTokenPresented`](file:///Users/<you>/.local/share/claude/versions/2.1.302) 또는 프로세스 조상 트리([`selfSentAncestry`](file:///Users/<you>/.local/share/claude/versions/2.1.302))가 확인되면 `selfSent: true`가 되어 `if (e?.selfSent) return {policy: "accept"}`로 **모드 불일치 검사를 건너뜁니다.** 설계안이 "자식 프로세스 예외 악용 및 토큰 재사용 금지"를 명시한 것은 구현과 정확히 부합하는 핵심 방어입니다.
     - 또한 수신기는 `skipSlashCommands: true, isMeta: true, skipAttachments: true`를 강제하고, 세션 종료 시(`IVt`) 보류(`held`) 메시지를 `expired`로 처리합니다.

2. **`codex queue` 채택 및 `codex mcp-server` 폐기 판단 (`[확인]` · `[설치본 구현 확인]`)**
   - **근거 보강:** 앱 내장 [codex](file:///Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex) (`0.162.0-alpha.17.2`)의 `--help` 및 `queue --help` 실행 결과, `codex mcp-server` 하위 명령은 존재하지 않으며([MCP Server 문서](https://learn.chatgpt.com/docs/mcp-server)), `codex queue --thread <THREAD> --message <TEXT> [--remote <ADDR>]`가 공식 지원됨을 확인했습니다([Developer Commands 문서](https://learn.chatgpt.com/docs/developer-commands#codex-queue)).
   - [codex](file:///Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex) 바이너리 정적 분석 결과, [`QueueCommand`](file:///Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex)는 공유 App Server에 `thread/queue/add` RPC([`ThreadQueueAddResponse`](file:///Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex))를 호출하고(`--no-daemon cannot be used with codex queue`), [queue_1.sqlite](file:///Users/<you>/.codex/queue_1.sqlite)의 `queued_items` 테이블과 `queued_thread_revisions` 트리거로 큐를 관리합니다.
   - 또한 `lsof -U`에서 Desktop 앱(`ChatGPT`)은 [ipc.sock](file:///Users/<you>/.codex/ipc/ipc.sock)과 `/tmp/codex-browser-use/*.sock`만 열고 있고 `app-server-control.sock`은 열지 않음이 확인되어, **앱 내부 IPC와 App Server 제어 소켓을 구분하고 Desktop을 `미확인`으로 분리한 설계안의 판단이 정확함**을 입증합니다.

3. **App Server RPC 및 Hooks/Channels 세부 규약 (`[확인]` · `[설치본 구현 확인]`)**
   - [codex](file:///Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex) 내 `tokio-tungstenite` 핸드셰이크 문자열(`MissingUpgradeWebSocketHeader`)과 [`TurnStartParams`](file:///Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex)·[`TurnSteerParams`](file:///Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex)(`expectedTurnId must not be empty`)는 Unix 소켓에서도 HTTP Upgrade 기반 WebSocket과 `expectedTurnId`가 필수라는 설계안의 서술([App Server 규약](https://learn.chatgpt.com/docs/app-server))을 확증합니다.
   - [Claude Hooks 문서](https://code.claude.com/docs/en/hooks)의 `asyncRewake`(종료 코드 `2`일 때만 깨움)와 [Channels 문서](https://code.claude.com/docs/en/channels-reference)의 `notifications/claude/channel` 규약 역시 [2.1.302](file:///Users/<you>/.local/share/claude/versions/2.1.302) 내장 문자열과 일치합니다.

---

### ② 예상되는 비판(보안·과장·시험 부족)에 대한 설계안의 선제 방어

1. **“실전송도 안 해보고 실시간 브리지가 된다고 과장한다”는 비판에 대하여:**
   - 설계안은 첫 문단부터 **“시험 구현 권고이며 현재 기기에서 양방향 전달에 성공했다는 뜻이 아니다”**라고 선을 그었습니다.
   - 또한 네트워크/프로세스 장애 시 **정확히 한 번(exactly-once) 처리됨을 보장한다고 주장하지 않고** `uncertain` 상태를 별도로 정의하여, 과장된 신뢰성 주장을 스스로 배제했습니다.

2. **“프롬프트 주입·권한 우회·무한 루프 위험이 크다”는 보안 비판에 대하여:**
   - **발신자 위조 및 프롬프트 주입 차단:** 모델이 작성한 `sender` 필드를 신뢰하지 않고 **어댑터가 인증 결과로 발신자 표지를 강제 생성**하며, `kind: "data"` 표지만으로 안전하다고 착각하지 않고 **최종 도구 실행 승인 경계**를 유지합니다.
   - **권한 우회 원천 봉쇄:** 수신 승인과 도구 실행 승인을 분리하고, Claude의 `hold/refuse` 상태를 다른 경로(폴백 감시기 등)로 우회 주입하지 못하게 막았으며, Codex 측에도 `approvalPolicy`/`sandboxPolicy` override 전송을 금지했습니다.
   - **동일 UID 한계 및 루프 통제:** macOS 단일 사용자 환경에서 `0700/0600`이 타 사용자만 막고 동일 UID 악성 프로세스는 막지 못한다는 운영체제 한계를 정직하게 명시했습니다. 핑퐁 폭주 역시 `max_hops: 4`와 ACK 답장 금지로 막았으며, [2.1.302](file:///Users/<you>/.local/share/claude/versions/2.1.302) 내부의 [`ownUdsHopToken`](file:///Users/<you>/.local/share/claude/versions/2.1.302) 기반 `peer_loop_guard`(`hop-loop`, `hop-runaway`, `rate-limited`, `duplicate`)와 결합되어 이중으로 방어됩니다.

3. **“검증 부재 / 왜 오픈소스(`open-agent-bridge`)를 바로 안 쓰는가”라는 비판에 대하여:**
   - 실전송 미실시는 **읽기 전용 제약(제약 1)**을 엄격히 지킨 결과이며, 대신 **승인된 시험 세션 1쌍에서의 5단계 격리 시험(가짜 봉투 차단 0건 → CLI 왕복 → 보류/승인 대기 우회 0건 → 단절/루프 → Desktop 분리 판정)**을 착수 게이트로 두었습니다.
   - `open-agent-bridge`는 무인증 로컬 연결과 “동일 프로젝트 내 최신 세션 하나만 수신”이라는 한계가 다수 상주 에이전트 요구사항과 정면 충돌하므로, 즉시 채택 대신 5대 감사 체크리스트를 제시한 것이 타당합니다.

---

### ③ 설계안의 실질적 약점 인정과 비파괴적 보완책

설계안의 골격(레지스트리·발신 CLI·수신 어댑터·처리 원장)을 바꾸지 않고 보완해야 할 실제 약점은 세 가지입니다.

1. **약점 1: `codex queue --message <봉투>` 호출 시 프로세스 인자(`argv`) 노출 및 공유 데몬 전제**
   - **인정:** 설계안 표에서 “본문의 argv 노출” 위험을 짚었으나, 본문 예시(`codex queue ... --message <직렬화한 봉투>`)대로 실행하면 같은 기기의 `ps` 조회에 메시지 본문과 서명이 노출됩니다. 또한 [codex](file:///Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex) 코드상 대상 TUI가 공유 `app-server` 데몬에 연결되어 있지 않으면(`--no-daemon`) `codex queue`가 실패하며, 큐 적재 후 유휴 세션의 즉시 깨움 시점은 여전히 **`[미확인]`**입니다.
   - **보완책:** `bridge send --stdin` 어댑터가 본문을 `0700` 디렉터리 내 `0600` 파일로 저장하고 `--message`에는 **본문 없는 짧은 봉투 헤더(파일 경로·`message_id`·HMAC)**만 넘기거나, 어댑터가 `codex` CLI 프로세스를 띄우는 대신 공유 App Server 소켓에 직접 `thread/queue/add` RPC 프레임을 전송해 `argv` 노출을 0으로 만듭니다.

2. **약점 2: Claude `prompting` 세션의 기본 `accept` 동작과 Desktop `hold` 무음 만료**
   - **인정:** [2.1.302](file:///Users/<you>/.local/share/claude/versions/2.1.302)의 [`crossSessionInbound`](file:///Users/<you>/.local/share/claude/versions/2.1.302) 게이트(`E(e,n)`)는 설정이 명시되지 않은 경우 `bypass` 수신자만 기본 `hold`(`no-mode-asserted`)하고, `prompting` 수신자는 `fromMode`가 없어도 기본 `accept`합니다(도구 실행 시에만 승인 대기). 반면 수신자가 `crossSessionInbound: "hold"`를 설정한 Desktop 세션이면 대화상자 없이 만료됩니다.
   - **보완책:** 레지스트리 등록 시 대상 Claude 세션의 `entrypoint`(CLI vs Desktop)와 `crossSessionInbound` 설정을 함께 기록하여, **Desktop이면서 `hold`인 대상은 브리지가 UDS 소켓 전송을 시도하지 않고 즉시 파일 편지로 폴백**하도록 어댑터 규칙을 한 줄 추가합니다.

3. **약점 3: Claude UDS 내부 프레임의 버전 종속성**
   - **인정:** `{"type":"user","message":{"role":"user","content":"..."}}` 및 선택적 `{"type":"auth","token":"..."}`(macOS에서는 `t9n()`이 `false`라 선택 사항이지만 향후 필수화 가능)는 비공개 내부 규약입니다.
   - **보완책:** 브리지 레지스트리에 Claude 버전([2.1.302](file:///Users/<you>/.local/share/claude/versions/2.1.302))을 기록하고, 버전 변경 감지 시 격리 시험 통과 전까지 자동으로 공통 폴백(편지+감시)으로 강등(graceful degradation)합니다.

---

### ④ 설계안을 뒤엎지 않는 단순화 대안: 「Claim-Check(보관증) 경량 브리지」

설계안의 4대 구성요소와 보안 봉투 규약을 그대로 유지하면서 구현·운영 복잡도를 크게 줄이는 방법입니다.

- **핵심 아이디어 (본문은 파일 편지에, 실시간 소켓에는 깨우기 신호만):**
  기존 대체 수단인 **파일 편지(핸드오프)**를 폐기하거나 별도 폴백으로 두지 않고, **모든 메시지의 정본(원장 겸 본문 저장소)**으로 일원화합니다.
  1. `bridge send --to <이름> --stdin`은 먼저 서명된 전체 JSON 봉투를 기존 핸드오프 경로(`0600`)에 원자적으로 기록합니다.
  2. 그 직후 수신 어댑터는 Claude inbox 소켓 또는 `codex queue`로 **본문을 뺀 150바이트 내외의 보관증(Claim-Check: `[DATA-NOTIFY id=<UUID> from=<등록ID> path=<편지경로> hmac=<서명>]`)**만 실시간 전송합니다.
- **얻는 이점:**
  - `codex queue --message`의 **`argv` 본문 노출 위험**과 Claude UDS의 **최대 줄 길이 제한(`message_too_large`)**이 동시에 사라집니다.
  - 실시간 소켓 전송이 실패하거나(`uncertain`), Desktop에서 `hold`로 만료되더라도 **정본 편지가 이미 디스크에 존재**하므로 별도의 폴백 재전송 로직 없이 기존 감시기(`inbox_watch.py`)가 그대로 수거할 수 있습니다.
  - 세션 탐색 역시 수동 레지스트리를 기본으로 하되, 내장 읽기 도구인 `claude agents --json`([2.1.302](file:///Users/<you>/.local/share/claude/versions/2.1.302) `--help`로 확인) 출력으로 죽은 세션만 자동 정리하면 브리지 코드량을 절반 이하로 줄일 수 있습니다.
