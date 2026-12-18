# Claude ↔ Codex 실시간 메시징 — 연구 취합 (261022)

자리·칸: 조사 A·B(Sol 6.1 medium) · C(Luna 6 high · Grok 4.6 low · Gemini 3.8F low) · 설계 D(Astra max) · 비판 E(Sol 6.1 max) · 변호 F(Gemini 4 Argon high). 원자료는 `out/`. 합계 약 $8.5(전량 비-claude).

## 결론
- **Codex→Claude: Claude 세션의 inbox 소켓에 게시**(공식 문서 `cross-session-messaging` + 설치본 2.1.302 정적 확인). 프레임: `{"type":"user","message":{"role":"user","content":"…"}}`, 선택적 `{"type":"auth","token":…}`(macOS는 선택). 주소 = 수신 세션의 `CLAUDE_CODE_MESSAGING_SOCKET` 또는 `/status` Peer address.
- **Claude→Codex: `codex queue --thread <UUID> --message …`** (앱 내 codex 0.162.0-alpha.17.2에 존재). 공유 app-server 데몬에 붙은 세션만 조건부. **Desktop 앱 스레드 도달은 미확인**(제어 소켓 `app-server-control.sock` 부재, 앱 전용 `ipc.sock`만).
- 둘 다 **실제 전달 시험은 안 했다**(읽기 전용 조사).
- 폐기: `codex mcp-server`(제거됨), `open-agent-bridge` 그대로 채택(무인증·CORS `*`·최신 세션 하나만 수신).

## 보완으로 채택할 구조 (변호 F, 설계 D에 겹침)
**보관증(Claim-Check)**: 서명된 전체 봉투는 핸드오프 편지 파일(0600)에 정본으로 쓰고, 실시간 소켓/`codex queue`에는 본문 없는 짧은 신호(id·경로·HMAC)만 보낸다. argv 본문 노출·줄 길이 제한·전달 불확실 폴백이 한꺼번에 해결된다.

## 비판 E의 상급 지적 (착수 전 확정할 것)
1. 발신 권한 등급 표현(Codex 권한 상태 → Claude 수신 정책), 수신자 자식 예외로 외부 편지를 재주입하는 구성 금지.
2. 같은 UID 공격: 소켓 토큰은 선택이라 브리지 서명만으로 막지 못한다 → 범위 밖이라고 명시하거나 키 귀속 정의.
3. held/refused/expired 영수증과 브리지 message_id의 대응. 불확실하면 재전송 중단.
4. 새 RPC 연결의 승인 요청을 기존 TUI/Desktop이 표시하는지 별도 시험.
5. 홉 제한은 원장에서 계보로 산정(대화 ID 바꿔도 발신자별 총량 제한).
6. 시험은 같은 이름 세션 둘 이상(다중 상주 오배달 검출), 운영 주소 거부.

## 사용자 결정이 필요한 것
- Codex 쪽 상주 에이전트가 **Desktop 앱 세션인지 CLI/TUI인지**(방향 Claude→Codex의 성패를 가른다).
- 시험용 Claude·Codex 세션을 띄워도 되는지(둘 다 격리·테스트 전용).
- 소유: 배선팀이 어댑터·원장·시험, 메타가 신원·승인 정책.
