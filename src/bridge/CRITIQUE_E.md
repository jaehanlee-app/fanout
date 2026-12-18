**판정: 조건부 — 읽기 전용 계약 감사만 착수 가능. 실제 배선은 발신자 인증, 보류·거부 상태 추적, 승인 UI의 동작을 확정한 뒤 별도로 허가받아야 합니다.**  
기능·명령의 존재 주장은 대체로 맞습니다. 양방향 전달 성공과 승인 보존은 여전히 **미확인**입니다.  
이번 검토에서도 서버 기동·소켓 연결·메시지 전송·설정 변경은 하지 않았습니다.

| 후보 | 방향 | 실시간성 | 살아 있는 수신 세션 | 필요한 것 | 위험·방어 |
|---|---|---|---|---|---|
| Claude inbox | Codex→Claude | 문서상 유휴 새 턴·도구 호출 사이 | CLI 가능 조건 존재. Desktop 실제 조합 미확인 | 활성 inbox, 버전별 프레임·권한 계약 | 자식 예외·발신 등급 혼동. 외부 발신 신원 검증, 세션 쌍 허용 목록 |
| `codex queue` | Claude→Codex | 등록 가능, 소비 지연 미확인 | 해당 서버의 기존 세션 조건부. Desktop 미확인 | 고정 실행 파일·endpoint·UUID | 사용자 입력으로 전달되는 주입 위험. 인증된 출처 표시·수신 정책 필요 |
| Channels | Codex→Claude | 푸시·큐잉 | 시작 시 활성화된 세션. Desktop 미확인 | 허용 플러그인·지원 프로토콜 | 알림의 `sender_id`는 자체 인증이 아님. 알림 전 발신자 검사 |
| App Server RPC | Claude→Codex | `turn/start`·`turn/steer` | 같은 서버의 대상 스레드 조건부. Desktop 미확인 | 초기화·대상 확인·승인 처리 경로 | 넓은 제어권. 메서드와 매개변수 모두 제한 |
| 편지＋감시 | 양방향 | 감시·재등록 의존 | 감시가 살아 있을 때 조건부 | 기존 편지함·처리 원장 | 위조·중복·보류 우회. 동일 인증·허용 목록·보류 정책 적용 |

`codex queue`의 존재와 `codex mcp-server` 제거는 각각 [공식 명령 문서](https://learn.chatgpt.com/docs/developer-commands#codex-queue), [제거 안내](https://learn.chatgpt.com/docs/mcp-server)와 일치합니다. 아래는 심각도순 지적입니다. **정적 확인은 실제 전달 시험을 뜻하지 않습니다.**

1. **상 · 미확인 — “발신 권한 메타데이터”**  
   기본 권장 경로의 핵심 계약이 아직 비어 있습니다. Claude는 발신 권한 등급과 검증된 자기 자식 여부에 따라 수신을 다르게 처리합니다. Codex의 권한 상태를 어느 등급으로 표현할지는 인용 문서로 입증되지 않았습니다. 단순 `type:user` 프레임 확인만으로 승인 보존을 결론낼 수 없습니다. [Claude 수신 규칙](https://code.claude.com/docs/en/cross-session-messaging#control-inbound-messages)  
   **수정:** 등급의 근거·변경 시점·미확인 처리 규칙을 먼저 명세하십시오. 수신 Claude의 자식으로 외부 편지를 재주입하는 구성도 검사해야 합니다. 토큰 미사용만으로 자식 예외를 피했다고 볼 수 없습니다.

2. **상 · 확인＋추론 — “세션별 인증”**  
   같은 사용자 공격의 한계를 적었지만 운영 조건으로 연결하지 않았습니다. macOS의 Claude 소켓 인증 토큰은 선택 사항이며, 브리지 서명은 제품 소켓에 직접 접근하는 다른 프로세스를 통제하지 못합니다. 공용 서명기가 호출자의 세션 신원을 어떻게 증명하는지도 없습니다. [소켓의 인증 경계](https://code.claude.com/docs/en/cross-session-messaging#the-sessions-inbox-socket)  
   **수정:** 키 발급·등록·폐기와 호출자 귀속을 정의하십시오. 다른 세션의 키·소켓 접근을 막는 실행 경계를 검증하거나, 악성 동일 UID 프로세스는 방어 범위 밖이라고 명시해야 합니다.

3. **상 · 설계 추론 — “본문을 인용 데이터로 전달”**  
   `kind:data`와 인용 표지만으로 요구사항이 충족되지는 않습니다. 특히 `turn/start`·`turn/steer`는 사용자 입력을 넣는 API입니다. Claude의 내장 세션 메시지 보호 설명을 Codex 입력에도 그대로 적용할 근거가 없습니다. [App Server 입력 의미](https://learn.chatgpt.com/docs/app-server#lifecycle-overview)  
   **수정:** 수신 측의 상위 지시에 외부 메시지의 지위를 고정하고, 승인 응답·설정 변경 요구·거부 작업 재위임을 수락하지 않도록 하십시오. 인증된 발신자의 본문도 비신뢰 데이터로 취급해야 합니다.

4. **상 · 정적 확인＋미확인 — “held / refused / expired”**  
   상태 이름은 있지만 관측 계약이 없습니다. 설치본에는 `peer_message_status`와 `orig_msg_id` 처리 코드가 존재합니다. 따라서 “영수증이 전혀 없다”는 결론도 부정확하지만, 본문 속 브리지 `message_id`가 그 계약과 연결된다는 증거도 없습니다. 근거: [Claude 설치본]( /Users/<you>/.local/share/claude/versions/2.1.302)의 바이트 오프셋 `242889671`, `242913928`.  
   **수정:** 제품 영수증과 브리지 ID의 대응·인증을 정의하십시오. 쓰기 성공이나 모델 답장을 수신 정책의 승인으로 간주하면 안 됩니다. **미전달이 입증된 경우만 자동 폴백**하고, 불확실한 경우는 재전송을 멈춰야 합니다.

5. **상 · 미확인 — “사용자 승인 UI”**  
   새 RPC 연결에서 발생한 승인 요청을 기존 TUI/Desktop이 표시·처리한다는 보장은 확인되지 않았습니다. 공식 문서는 서버가 클라이언트에 요청하고 클라이언트가 결정한다고 설명합니다. [승인 프로토콜](https://learn.chatgpt.com/docs/app-server#approvals)  
   **수정:** 다중 연결에서 승인 요청의 전달 대상과 응답 권한을 시험 항목으로 분리하십시오. RPC 허용 목록은 메서드뿐 아니라 매개변수도 제한하고, 승인 응답은 검증된 사용자 조작에만 연결해야 합니다.

6. **상 · 저장소 정적 확인 — “감사와 수정 필요”**  
   재사용 위험을 더 구체적으로 적어야 합니다. 읽힌 `registry/server.ts`에는 CORS `*`, 연결별 전체 이벤트 전달, 자기 신고 ID로 기존 연결 대체, 호출자가 제출한 ACK 주체 수용이 있습니다. 내용 노출·등록 탈취·상태 위조를 검토해야 합니다. [소스의 해당 처리](https://raw.githubusercontent.com/kevinArgueta96/open-agent-bridge/production/src/registry/server.ts)  
   **수정:** 접속 인증 외에도 메시지·이벤트·ACK별 권한 검사와 등록 소유권 검증이 필요합니다. 이는 정적 발견이며 공격 성공을 시험한 것은 아닙니다.

7. **중 · 설계 추론 — “대화 전체 홉 제한 4”**  
   모델이 새 `conversation_id`로 다시 보내거나 `hop_count`를 초기화하는 경우의 강제 규칙이 없습니다. 서명만으로 정상 자격증명을 가진 발신자의 반복 발신을 막지는 못합니다. 근거는 제시된 봉투 구조와 새 사용자 입력을 받는 [RPC 의미](https://learn.chatgpt.com/docs/app-server#lifecycle-overview)입니다.  
   **수정:** 대화 계보와 홉 수를 브리지가 원장에서 산정하고, 대화 ID를 바꿔도 적용되는 발신자별 총량 제한을 두십시오. ACK는 모델에 전달하지 않는 제어 메시지로 분리하는 편이 안전합니다.

8. **중 · 문서 확인 — “승인된 Channels”**  
   승인 목록과 시작 옵션만으로 수신 준비가 증명되지는 않습니다. 현재 문서는 v2 MCP 런타임의 특정 프로토콜 협상 제한을 설명하며, 등록되지 않은 채널 알림은 오류 없이 버려질 수 있다고 명시합니다. [등록 제한](https://code.claude.com/docs/en/channels#restrict-which-channel-plugins-can-run), [전달 규약](https://code.claude.com/docs/en/channels-reference#notification-format)  
   **수정:** 지원 프로토콜·실제 채널 등록·수신 준비 상태를 별도 조건으로 추가하십시오. `meta.sender_id`는 인증 결과로만 생성해야 합니다.

9. **중 · 미확인 — “기존 세션 ID가 유지”**  
   동일 UUID는 동일한 살아 있는 프로세스·사용자 화면에 도착했다는 충분조건이 아닙니다. 기록을 재개해도 같은 ID를 사용할 수 있습니다. Desktop을 미확인으로 남긴 것은 적절하지만, 시험 판정은 더 엄격해야 합니다. [스레드 생명주기](https://learn.chatgpt.com/docs/app-server#lifecycle-overview)  
   **수정:** 서버 인스턴스·세대·대상 화면과 스레드의 연결을 함께 확인하고, 종료된 세션을 자동 재개해 통과시키지 마십시오.

10. **중 · 설계 결손 — “Claude 하나와 Codex 하나”**  
    이 구성으로는 핵심 요구인 다중 상주 세션의 오배달을 검출할 수 없습니다. 저장소도 같은 프로젝트의 여러 Codex 세션 문제를 인정합니다. [제한 사항](https://github.com/kevinArgueta96/open-agent-bridge#limitations)  
    **수정:** 같은 프로젝트·같은 이름의 Claude 둘/Codex 둘, 재시작·재개·승인 대기·급속 턴 전환을 포함하십시오. 운영 endpoint·키·편지함과 분리하고 운영 대상 주소를 거부해야 합니다. 표본 수, 전달 지연 기준, 비대상 수신 0건, 승인 전 실행 0건, 불확실 상태의 성공 표시 0건을 사전에 고정하십시오.

11. **중 · 판단 근거 부족 — “직접 구현을 우선”**  
    범위 통제는 타당한 이유지만 유지비·안전성의 우월성을 입증하지는 않습니다. 로컬 [앱 내 codex](/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex)의 `--version`은 `0.162.0-alpha.17.2`였고, 공식 문서는 App Server의 실험적 지위를 명시합니다. [지원 상태](https://learn.chatgpt.com/docs/app-server#protocol)  
    **수정:** 커밋·실행 파일 버전을 고정하고 자체 구현과 수정 채택에 같은 계약 시험을 적용한 뒤 비교하십시오. 순서는 위협 모델·수신 정책 → 오프라인 모형 → 허가된 격리 시험이어야 합니다. 배선팀·메타의 적합성은 조직 근거가 없어 **미확인**이며, 등록·키 폐기·운영 중지의 최종 책임자도 필요합니다.