권장 설계는 **Codex→Claude: 기존 inbox 소켓**, **Claude→Codex: `codex queue`**를 연결하는 작은 로컬 브리지입니다.  
이는 **시험 구현 권고**이며, 현재 기기에서 양방향 전달에 성공했다는 뜻은 아닙니다.  
CLI/TUI부터 검증하고, Desktop은 별도로 판정해야 합니다. 특히 Codex 앱의 외부 접속 입구는 **미확인**입니다.  
`open-agent-bridge`는 참고하되, 무인증 연결과 세션 선택 문제를 해결하기 전에는 그대로 채택하지 않는 편이 좋습니다.  
이번에는 문서·도움말·설치본 코드만 읽었으며, 서버 기동·소켓 연결·메시지 전송·설정 변경은 하지 않았습니다.

| 후보 | 방향 | 실시간성 | 살아 있는 CLI/TUI | 살아 있는 Desktop | 필요한 것 | 위험·방어 |
|---|---|---|---|---|---|---|
| **권장: Claude inbox** | Codex→Claude | 유휴 시 새 턴, 실행 중 도구 호출 사이 | 문서상 가능 | inbox가 있는 **Claude Code 세션**이면 조건부 가능. 보류 승인 대화상자는 표시 불가 | 등록된 소켓 주소, 버전별 프레임 검증 | 권한 등급 위조·자식 프로세스 예외: 실제 발신 정책 확인, 수신 정책 유지 |
| **권장: `codex queue`** | Claude→Codex | 큐 등록. 소비 지연은 **미확인** | 해당 TUI를 소유한 서버에 연결되면 조건부 가능 | **미확인** | 정확한 UUID와 서버 endpoint | 오배달·본문의 argv 노출: 대상 허용 목록, 비밀값 금지, 데이터 봉투 |
| 대안: 승인된 Channels | Codex→Claude | 푸시, 바쁜 동안 큐잉 | 시작 시 활성화된 세션에 가능 | 활성화 방법·지원 범위 **미확인** | 승인된 플러그인과 `--channels` | 발신자 인증·허용 목록, permission relay 미사용 |
| 대안: 기존 App Server RPC | Claude→Codex | 유휴 `turn/start`, 실행 중 `turn/steer` | 같은 서버가 소유한 스레드이면 조건부 가능 | 앱이 접근 가능한 endpoint를 제공하는지 **미확인** | 초기화, 명시적 thread ID, 사용자 승인 UI | 광범위한 제어권: RPC 허용 목록·승인 응답 자동화 금지 |
| 공통 폴백: 편지＋감시 | 양방향 | 감시 주기 의존 | 감시 작업이 실행 중일 때 조건부 | 자동 깨우기는 **미확인** | 기존 핸드오프, 재등록 | 위조·중복·승인 우회: 동일 봉투·처리 원장·보류 상태 유지 |

위 표의 Desktop은 일반 Claude 채팅이 아닌 **Claude Code 세션**을 뜻합니다.

**조사 결과의 충돌은 다음처럼 정리됩니다.**

- C2·C3의 “기존 세션으로 들어가는 공식 경로가 없다”는 결론은 현재 문서와 맞지 않습니다. Claude는 스크립트의 inbox 게시를 공식적으로 설명합니다. 다만 공식 문서에서 **본문 프레임 전체 스키마는 확인하지 못했습니다**. 주소는 `CLAUDE_CODE_MESSAGING_SOCKET` 또는 `/status`의 `Peer address`로 얻습니다. 또한 `prompting` 수신자가 항상 승인 대기하는 것은 아닙니다. 발신 권한 등급과 `crossSessionInbound`가 함께 작용하며, Desktop의 보류 메시지는 승인 대화상자 없이 만료될 수 있습니다. [Claude 세션 메시징](https://code.claude.com/docs/en/cross-session-messaging)
- `codex queue`는 공식 명령입니다. 이번에도 [앱 내 실행 파일](/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex)의 `queue --help`로 확인했습니다. 그러나 명령의 존재가 **현재 Desktop 스레드 연결 성공**을 증명하지는 않습니다. A가 확인한 앱 IPC와 App Server 제어 소켓은 구분해야 합니다. [공식 queue 문서](https://learn.chatgpt.com/docs/developer-commands#codex-queue)
- C2·C3의 `codex mcp-server` 권고는 폐기해야 합니다. 현재 공식 문서는 해당 명령의 제거와 App Server로의 이전을 명시합니다. [제거 안내](https://learn.chatgpt.com/docs/mcp-server)
- B의 Channels 우선순위는 이번 목적에서는 조정할 만합니다. 기존 inbox가 더 직접적인 후보입니다. Channels는 승인 목록과 시작 시 활성화가 필요하지만, 조직 관리자는 내부 플러그인을 정식 허용할 수 있습니다. 개발용 목록 우회 플래그는 설계에서 제외합니다. [Channels 정책](https://code.claude.com/docs/en/channels)

**프레임과 API는 확인 수준을 나눠 사용해야 합니다.**

Claude [설치본 2.1.302](/Users/<you>/.local/share/claude/versions/2.1.302)을 정적으로 읽어 `type: "user"`, `message.content: string`, 선택적 `session_id`의 수신 세션 일치 검사를 확인했습니다. 이는 **설치본 구현 확인**이며 공개된 안정 규약이나 전달 시험 결과가 아닙니다. 발신 권한 메타데이터와 상태 응답 계약까지 검증한 뒤 어댑터를 고정해야 합니다.

Codex의 공식 호출 형태는 다음과 같습니다. **예시이며 실행하지 않았습니다.**

```text
codex queue --remote <등록된 endpoint> --thread <UUID> --message <직렬화한 봉투>
```

RPC 대안은 `initialize` 요청 → `initialized` 알림 후 사용합니다. Unix 전송도 단순 JSONL 소켓이 아니라 **HTTP Upgrade를 거치는 WebSocket**이며, App Server 프레임에는 `jsonrpc` 필드를 생략합니다.

```json
{"method":"turn/start","id":2,"params":{"threadId":"<등록 UUID>","input":[{"type":"text","text":"<데이터 봉투>"}]}}
```

실행 중 조향에는 `turn/steer`와 현재 턴에 일치하는 `expectedTurnId`가 필요합니다. 기본 설계는 현재 턴이 끝날 때까지 기다립니다. 승인·샌드박스 override는 보내지 않으며, 승인 요청을 사용자에게 표시할 수 없으면 진행하지 않습니다. [App Server 규약](https://learn.chatgpt.com/docs/app-server)

Channels 대안은 `capabilities.experimental["claude/channel"] = {}`를 선언하고 다음 MCP 알림을 보냅니다.

```json
{"method":"notifications/claude/channel","params":{"content":"<데이터 봉투>","meta":{"sender_id":"<검증 ID>","conversation_id":"<대화 ID>"}}}
```

전송 완료는 처리 완료가 아닙니다. 별도 수신 확인이 필요합니다. [Channels 프레임·전달 규약](https://code.claude.com/docs/en/channels-reference)

**구성은 레지스트리, 발신 CLI, 수신 어댑터, 처리 원장으로 제한합니다.**

레지스트리는 `이름 → 제품·세션 UUID·endpoint·세대 번호·만료 시각`을 저장합니다. 이름은 표시용이며 실제 라우팅은 UUID로 고정합니다. 프로젝트의 “최신 세션”을 추측하거나 세션 기록을 훑어 자동 등록하지 않습니다.

새 발신 명령은 예컨대 `bridge send --to <등록 이름> --stdin`으로 정의합니다. 양쪽 에이전트는 승인된 도구 호출로 이를 사용하고, 회신도 같은 경로를 사용합니다. 아래는 **브리지 자체 봉투 제안**입니다.

```json
{
  "version": 1,
  "message_id": "<UUID>",
  "conversation_id": "<UUID>",
  "reply_to": null,
  "sender": {"agent_id": "<등록 ID>", "session_id": "<UUID>"},
  "recipient": {"agent_id": "<등록 ID>", "session_id": "<UUID>"},
  "kind": "data",
  "body": "<비신뢰 본문>",
  "expires_at": "<UTC>",
  "hop_count": 0,
  "max_hops": 4,
  "auth": {"key_id": "<키 식별자>", "signature": "<검증값>"}
}
```

발신자 표시는 인증 결과로 어댑터가 생성합니다. 모델이 제출한 `sender`를 그대로 믿지 않습니다. 허용 목록은 **발신 세션→수신 세션 쌍**과 허용 메시지 종류를 지정합니다.

**승인과 실패 처리는 다음 원칙으로 고정합니다.**

- 수신 승인과 도구 실행 승인을 분리합니다. `hold/refuse`를 변경하거나 다른 경로로 재전달하지 않습니다. Claude 자신의 자식 프로세스로 검증된 메시지에는 기본 수신 규칙의 예외가 있으므로, 외부 편지를 그 예외로 통과시키는 구성과 수신 세션 토큰 재사용을 금지합니다.
- 상태는 `queued / delivered / processed / held / refused / expired / uncertain`으로 구분합니다. `(recipient, message_id)`를 영속적으로 중복 제거하고, 일시적 전송 실패만 동일 ID로 제한 재시도합니다.
- 전송 직후 장애처럼 결과가 불명확하면 `uncertain`으로 남깁니다. **정확히 한 번 처리됨을 보장한다고 주장하지 않습니다.**
- endpoint 부재 등 전송 장애는 같은 ID의 편지로 폴백합니다. 승인 보류·거부는 자동 감시기가 우회 소비하지 못하도록 유지합니다.
- hooks는 등록·완료 알림의 보조 수단입니다. Codex `Stop`의 사유는 새 사용자 프롬프트가 되므로 외부 본문을 넣지 않습니다. Claude `asyncRewake`는 종료 코드 `2`가 필요합니다. B가 조사한 기존 watcher의 기본 1,800초·종료 코드 `0`은 즉시 깨우기와 다릅니다. [Codex hooks](https://learn.chatgpt.com/docs/hooks), [Claude hooks](https://code.claude.com/docs/en/hooks)

**직접 구현을 우선할 이유는 범위와 라우팅 통제입니다.**

| 선택 | 장점 | 비용·판정 |
|---|---|---|
| 작은 자체 브리지 | 두 제품·명시적 UUID·승인 보존에 집중 | 버전 호환성, 인증, 재시도 구현을 직접 유지 |
| `open-agent-bridge` 채택 | 레지스트리·MCP·전달 상태 구현을 재사용 | 감사와 수정 필요. 현재 그대로 채택하지 않음 |

프로젝트 README는 **로컬 연결 무인증**, 같은 프로젝트의 Codex TUI가 둘이면 **최신 것만 수신**, tmux 폴백의 경쟁 상태를 명시합니다. 상주 에이전트 여러 개라는 요구와 직접 충돌합니다. Desktop 지원과 실제 승인 보존은 **미확인**입니다. [프로젝트 제한 사항](https://github.com/kevinArgueta96/open-agent-bridge#limitations)

채택 전 감사 체크리스트는 다음과 같습니다.

- **설치:** 커밋·의존성 고정, lifecycle 스크립트, 전역 설치, 설정 변경·자동 기동·제거 범위. 실제 설치 스크립트는 의존성 설치·빌드·전역 설치를 수행합니다. [설치 코드](https://github.com/kevinArgueta96/open-agent-bridge/blob/production/bin/install.sh)
- **네트워크:** 모든 listener·외부 요청·대시보드 접근, 인증, WebSocket Origin 검증, 본문·토큰 로그.
- **권한:** 자동 승인 응답, 정책 override, 자체 자식 메시지 예외, 개발 채널·PTY·별도 재개 폴백.
- **라우팅·복구:** 정확한 UUID, 재등록 탈취, PID 재사용, 재시작 후 중복·유실·잘못된 ACK.
- **공급망:** 업데이트 경로, 잠금 파일, 빌드 산출물 일치, 라이선스. **전체 코드 감사는 미실시**입니다.

**위험 방어는 텍스트 표지 밖에서도 작동해야 합니다.**

| 위험 | 방어·한계 |
|---|---|
| 프롬프트 주입 | 본문을 인용 데이터로 전달하고 system/developer 지시로 승격하지 않음. `kind:data`만으로 안전해지지는 않으며 도구 권한이 최종 경계 |
| 신원 위조 | 세션별 인증, 대상 포함 서명, 만료·재전송 검사. 이름·PID만으로 인증하지 않음 |
| 같은 macOS 사용자 내부 공격 | `0700/0600`은 다른 사용자만 차단. 같은 사용자 악성 프로세스가 키나 제품 소켓에 접근하는 위협까지 완전히 막는다는 보장은 없음 |
| 무한 핑퐁·비용 폭주 | 대화 전체 홉 제한 4 제안, ACK에 답장 금지, 속도·크기·시간 제한, 사용자 중지 스위치 |
| 권한의 간접 우회 | 자신에게 거부된 작업을 상대 세션에 대신 실행시키지 않음 |

**시험은 향후 승인된 시험용 Claude 하나와 Codex 하나로만 진행합니다.**

1. 가짜 봉투로 인증 실패·변조·만료·잘못된 대상·중복을 검사합니다. 통과 기준은 허용되지 않은 전달 0건입니다.
2. 시험 CLI/TUI 쌍에서 양방향 왕복을 검증합니다. 기존 세션 ID가 유지되고 메시지마다 새 세션이 생기지 않아야 합니다. 유휴 전달 지연과 모델 처리 시간을 별도로 측정합니다.
3. 실행 중·도구 승인 대기·수신 `hold/refuse` 상태를 검사합니다. 사용자 승인 전 실행 0건, 보류·거부 메시지의 우회 전달 0건이어야 합니다.
4. 연결 단절·재시작·중복·응답 루프를 시험합니다. 불확실 상태가 성공으로 표시되지 않고, 홉 제한과 편지 폴백이 작동해야 합니다.
5. CLI 시험을 끝낸 뒤 시험 쌍을 Desktop 조합으로 교체합니다. 동일 스레드 수신과 승인 처리가 입증된 조합만 지원으로 표시합니다.

| 단계 | 착수 범위·소유 후보 | 사용자 결정 |
|---|---|---|
| 1. 계약·감사 | **배선팀:** 프레임·버전·OSS 검토. **메타/보안 담당:** 신원·승인 정책 | 자체 구현 또는 수정 채택, 첫 허용 세션 쌍 |
| 2. 격리 시험 | **배선팀:** 어댑터·처리 원장·시험. **다른 팀:** 주입·오배달 검증 | 시험 세션 기동과 최소 설정 변경 허용, 지연·홉·보존 기준 |
| 3. 제한 적용 | **배선팀:** 감시·장애 복구. **메타:** 이름·핸드오프 규약. **각 팀:** 수신 책임 | 운영 대상별 등록, 필요한 재시작 시점, 미검증 Desktop 적용 보류 |

남은 **미확인**은 Claude inbox의 완전한 공식 프레임 계약, Codex queue의 실제 소비 시점, 현재 앱 endpoint 접근성, Desktop 조합별 왕복·승인 동작입니다.