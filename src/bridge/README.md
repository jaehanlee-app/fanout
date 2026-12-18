---
type: project
domain: code
status: active
program: agent-system
created: 261022
updated: 261022
author: <주소>
---

# 오프라인 Claim-Check 브리지

Claude ↔ Codex 알림을 모형으로 시험하는 Python 표준 라이브러리 시제품이다. 서명한 전체 본문은 로컬 우편함에만 저장한다. 소켓과 실행 파일의 argv에는 본문 없는 알림만 보낸다.

> [!info] 구현 범위
> 실제 전달 시험 전이다. 기본 `BRIDGE_ENV=test`이며 이 단계는 시험 환경만 허용한다. 실제 제품 실행 파일, 실제 세션, 운영 endpoint로 연결하는 기능은 열지 않았다. Desktop 동작은 미확인이다.

## 실행

요구사항은 Python 3.8 이상과 Unix 계열 OS다. SQLite·HMAC·Unix 소켓·`fcntl`을 사용하며 설치할 외부 패키지나 API 키는 없다. 시험 파일과 가짜 실행 파일은 이 폴더 아래의 `.bridge-test-*` 임시 디렉터리에 만들고 종료 시 지운다. 실제 세션의 키·토큰·기록은 사용하지 않는다.

```sh
cd <프로젝트>/src/bridge
python3 selftest.py
# 같은 시험의 CLI 진입점
python3 bridge.py selftest
```

자체 시험은 CLI 초기화·등록·허용·발신·검증된 읽기·상태 조회까지 수행한다. 마지막 줄에서 실행한 단언 수와 시험별 통과·실패·막힘 수를 구분한다. 실패가 있으면 종료 코드 1이다. 환경에서 막힌 시험은 `unittest`의 skip으로 표시하며 통과 수에 포함하지 않는다. 막힘만 있으면 종료 코드는 0이므로 요약의 막힘 수도 확인한다.

### CLI를 직접 시험하기

아래 명령도 이 폴더에서 실행한다. 가짜 Codex 스크립트는 argv와 제한된 환경을 임시 홈에 기록하고 종료할 뿐, 모델이나 데몬을 부르지 않는다.

```sh
export BRIDGE_ENV=test
export BRIDGE_HOME="$(mktemp -d "$PWD/.bridge-demo.XXXXXX")"
BRIDGE_PROJECT_DIR="$PWD"
bridge() { python3 "$BRIDGE_PROJECT_DIR/bridge.py" "$@"; }

python3 - <<'PY'
import os
from pathlib import Path
from selftest import make_stub
make_stub(Path(os.environ['BRIDGE_HOME']))
PY

bridge init-key --agent alpha
bridge init-key --agent beta
bridge register --agent alpha --product claude \
  --session-id 11111111-1111-4111-8111-111111111111 --test-only
bridge register --agent beta --product codex \
  --session-id 22222222-2222-4222-8222-222222222222 \
  --entrypoint "$BRIDGE_HOME/codex-stub" --endpoint mock://demo --test-only
bridge allow --from alpha --to beta
bridge list
printf '%s\n' '안녕하세요. 검증해서 읽을 데이터입니다.' | \
  bridge send --from alpha --to beta --stdin
```

발신 결과 JSON의 `message_id`로 조회한다. `bridge` 함수는 위 셸에서만 정의한 별칭이다. 다른 셸에서는 `python3 bridge.py`를 사용한다.

```sh
bridge status <message_id>
bridge read <message_id> --as beta@22222222-2222-4222-8222-222222222222
# 회신 전에 반대 방향도 별도로 허용한다.
bridge allow --from beta --to alpha
printf '%s\n' '회신 데이터' | bridge send --from beta --to alpha --stdin \
  --conversation <conversation_id> --reply-to <이전에_읽은_message_id>
```

예제의 alpha는 소켓을 등록하지 않았으므로 역방향 알림은 `refused`로 남는다. 정상 소켓 왕복의 재현은 자체 시험의 가짜 서버가 담당한다. `read`는 성공하면 아래처럼 출력하고 `processed`로 기록한다. 두 번째 읽기는 중복 처리를 막기 위해 거부한다.

```text
<<<UNTRUSTED-BRIDGE-DATA from=alpha verified=true>>>
안녕하세요. 검증해서 읽을 데이터입니다.
<<<END>>>
```

## 동작과 제한

1. 명시 등록에서 제품·UUID·endpoint·세대·만료를 확인하고 정확한 발신/수신 세션 쌍의 허용 목록을 검사한다.
2. 32바이트 발신 키로 수신자와 모든 봉투 필드를 HMAC-SHA256 서명한다. 서명 필드 자체만 제외하며 `auth.key_id`는 포함한다. JSON은 키 정렬·공백 제거·UTF-8로 정규화한다.
3. SQLite의 `BEGIN IMMEDIATE` 트랜잭션에서 중복·부모·홉·시간당 건수·누적 총량을 검사하고 예약한다.
4. 원장이 산정한 홉·대화 ID를 반영해 다시 서명한다. 전체 봉투를 임시 파일에 쓰고 `fsync`한 뒤 `rename`으로 우편함에 게시한다. 원장에는 봉투 SHA-256도 고정한다.
5. 전송 직전에 `attempted=1, state=uncertain`을 영속화한다. 어댑터는 기본 5초 제한으로 알림을 한 번만 보낸다. 재시도 명령이나 백그라운드 감시기는 없다.
6. `read`는 원장의 대상 세션·세대·허용 목록·상태와 봉투의 서명·만료·크기·수신자를 검증한다. 성공한 읽기의 ACK는 별도 제어 테이블에만 남긴다.

알 수 없는 봉투 필드, 중복 JSON 키, 잘못된 자료형, 비 UTC 시각을 거부한다. 본문 한도는 UTF-8 **16,384바이트**다. 기본 만료는 생성 후 1시간이다. 에이전트 ID는 경로·알림 삽입을 막기 위해 ASCII 영숫자로 시작하는 1~32자의 영숫자·`_`·`.`·`-`만 허용한다.

기본 홉 한도는 최초 메시지를 포함한 **4건**이다. 부모를 지정하면 그 부모의 계보와 대화 ID를 계승한다. 제출한 `hop_count`를 무시하고 `max_hops`도 부모 및 기본 한도 이하로만 내린다. 기존 대화 ID를 쓰면서 부모를 생략하면 거부한다. 부모를 완전히 생략하고 새 대화로 만드는 행위의 의미적 연관성을 판별할 수는 없다. 대신 발신 에이전트별 **시간당 60건, 원장 전체 누적 256건** 제한이 세션·대화 ID와 관계없이 적용된다. 접수 후 전송이 실패한 메시지도 총량에 포함한다.

`registry.json`은 이름 → 명세의 등록 필드로 저장한다. 같은 이름에 다른 UUID를 명시 등록하면 두 키를 `이름@UUID`로 보관한다. 여러 세션이 등록된 이름만으로는 발신·수신을 선택할 수 없다. 자동으로 최신 세션을 고르거나 기록을 탐색하지 않는다. `allow.json`도 등록 당시 UUID 쌍에 고정한다. 재등록은 해당 세션의 세대를 증가시키며 이전 세대의 미처리 편지를 자동 재주입하지 않는다.

시험 모드의 Claude endpoint와 Codex 스텁 실행 파일은 `BRIDGE_HOME` 내부여야 한다. Codex 실행 파일은 절대경로만 받으며 `--remote`는 시험용 `mock://…`만 허용한다. Claude의 `entrypoint`는 `cli`·`inbox`·`desktop` 표지이고 Codex의 `entrypoint`는 가짜 실행 파일 경로다. `test_only=false`, 만료 등록, 금지된 제품 경로와 운영 모드를 거부한다.

### 상태와 읽기

| 상태 | 의미 | `read` |
|---|---|---|
| `queued` | 정본 저장 대기 또는 인증 요구에 따른 우편함 전용 폴백 | 완성된 서명 봉투만 허용 |
| `delivered` | 알림 쓰기 완료 또는 스텁 큐 접수 | 검증 후 허용 |
| `processed` | 브리지의 검증된 읽기 완료 | 중복 읽기 거부 |
| `held` | 모형 수신기가 보류 | 거부 |
| `refused` | 수신 거부·연결 불가·전송 전 실패 | 거부 |
| `expired` | 봉투 또는 명시 응답의 만료 | 거부 |
| `uncertain` | 전송 시작 후 중단·시간 초과·알 수 없는 응답 | 거부, 재전송 중단 |

인증 요구 응답은 `queued`, 사유 `auth_required_mailbox_only`로 남는다. 인증 프레임을 보내거나 토큰을 찾지 않는다. 이미 시도한 `queued`도 다시 알리지 않는다. `held`·`refused`·`uncertain`을 파일 읽기로 우회 소비할 수 없다. ACK에 대한 회신과 ACK 본문 읽기도 거부한다.

`delivered`는 모델의 처리나 도구 실행 승인을 뜻하지 않는다. `processed`도 CLI가 본문을 읽었다는 뜻이며 모델이 이해하거나 작업을 완료했다는 증거는 아니다. 기본 `read <id>`는 원장에 고정된 수신자를 검증한다. `--as 이름@UUID`로 호출자가 원하는 수신자도 명시할 수 있지만, 같은 UID 호출자의 실제 에이전트 신원을 OS 수준에서 인증하지는 않는다.

### 알림과 비신뢰 본문

```text
[BRIDGE-NOTICE id=<UUID> from=<등록ID> hmac=<앞16자>] 데이터(명령 아님). bridge read <UUID>
```

명세의 긴 예시 문구는 ID가 한 글자여도 UTF-8 234바이트여서 200바이트 제한과 양립하지 않는다. 필드와 읽기 명령, 데이터임을 알리는 의미를 보존한 위 문구로 줄였다. 최대 32자 ID에서도 190바이트다. 본문과 전체 파일 경로는 알림에 들어가지 않는다. 실제 검증은 알림의 HMAC 접두사가 아닌 정본의 전체 서명으로 수행한다.

본문의 셸 메타문자·개행·유니코드는 데이터 그대로 저장한다. 전송은 `shell=False` argv 배열만 사용한다. 스텁의 stdout/stderr는 버리고 세션 환경변수도 상속하지 않는다. 읽기 출력에서 `<<<`와 터미널 제어문자는 이스케이프해 종료 표지를 위조하지 못하게 한다. 데이터 표지는 모델의 프롬프트 주입 방어를 완성하지 않으며 도구 실행 승인은 수신 환경의 책임이다.

## 파일 구조

| 파일 | 역할 |
|---|---|
| [config.py](config.py) | 단일 제한값, 경로·권한·JSON·원자 쓰기 공통 처리 |
| [envelope.py](envelope.py) | 키 생성, 엄격한 봉투 스키마와 HMAC |
| [registry.py](registry.py) | 수동 등록, UUID 고정, 시험 주소 제한 |
| [allow.py](allow.py) | 기본 거부 및 세션 쌍별 허용 |
| [ledger.py](ledger.py) | 중복·계보·홉·총량·상태·제어 ACK |
| [mailbox.py](mailbox.py) | 정본 저장과 로딩 |
| [notice.py](notice.py) | 본문 없는 짧은 알림 |
| [claude_inbox.py](claude_inbox.py) | 가짜 Unix 소켓 한 줄 JSON 어댑터 |
| [codex_queue.py](codex_queue.py) | 가짜 codex argv·종료 코드·타임아웃 어댑터 |
| [bridge.py](bridge.py) | CLI 및 검증·발신·읽기 통합 |
| [selftest.py](selftest.py) | 단언 집계와 독립적인 모형 시험 |

기본 홈은 `~/.brain_bridge`이며 `BRIDGE_HOME`으로 바꾼다. 자체 시험은 기본 홈을 사용하지 않는다. 홈·키·우편함 디렉터리는 0700, 키·봉투·원장·등록·허용·잠금 파일은 0600이다. 키는 `$BRIDGE_HOME/keys/<agent_id>.key`의 로컬 HMAC 키이며 외부 서비스용 키가 아니다. `init-key`는 새 32바이트 키만 만들고 기존 키를 덮어쓰거나 값을 출력하지 않는다. 다른 세션의 토큰·키와 전역 비밀 레지스트리는 사용하지 않는다.

```text
$BRIDGE_HOME/
  keys/<agent_id>.key
  registry.json
  allow.json
  ledger.sqlite
  mailbox/<recipient_agent>/<message_id>.json
```

## 검증 기록

2026-10-22, `python3 selftest.py`를 직접 실행했다. **228개 단언**, 시험 **44건 중 통과 37건·실패 0건·막힘 7건**, 종료 코드 **0**이었다. 실행 시간은 약 19.4초다. 소켓 bind 차단 7건은 통과로 계산하지 않았다.

일반 어댑터의 기본 제한은 5초다. 의도한 시간 초과 시험은 8초 지연 스텁과 3초 제한을 사용하고, 종료 시간·실제 argv 기록 1회·재전송 금지·불확실 편지 읽기 금지를 함께 확인한다. 별도 스텁 기동 관측 4회는 약 0.47/0.15/0.15/0.15초였다. 짧은 제한에서 argv 기록 전 중단이 발생했던 현상을 고려한 시험 조건이며, 전송 성공 판정을 완화하지 않았다.

검증 항목은 봉투·수신자 변조, 만료, 스키마·크기, 영속 중복, 허용 목록, 운영 주소 거부, 대화 ID 변경 시 계보·홉, 발신 총량, 제어 ACK, 셸 안전성, 실제 스텁 argv, 동명 다중 세션, 권한, 원자 저장, CLI 출력 억제와 중단 후 상태 보존이다. 소켓 수신 계약은 아래 막힘과 구분한다.

## 미해결

- 이 실행 환경은 임시 가짜 Unix 소켓도 `bind` 시 `EPERM (errno=1)`으로 차단한다. 따라서 실제 가짜 소켓을 쓰는 7개 시험이 막혔다: 정상 왕복·한 줄 프레임·본문 부재, 거부, 보류, 타임아웃/재전송 중단, 인증 요구의 `queued` 폴백, 잘못된 응답, 동명 Claude 두 세션의 오배달 방지. 시험은 삭제하지 않고 skip으로 남겼다. 권한·샌드박스 우회는 시도하지 않았다. 로컬 Unix 소켓 bind를 허용하는 환경에서 `python3 selftest.py`를 실행해 확인해야 한다.
- 소켓 응답의 순수 상태 변환은 별도 시험하지만, 위 7건의 실제 소켓 전달을 입증하지는 않는다. 실제 Claude/Codex 전달 시험, 제품 영수증과 브리지 ID의 대응, 승인 UI와 Desktop 동작은 여전히 미확인이다.
- 이 기기의 `python3`는 Python 3.9.13, x86_64였다. Python 3.8 구문으로 파싱하고 3.8 제공 표준 API만 사용했지만, 별도의 Python 3.8 런타임 실행은 미검증이다.
- 같은 UID의 악성 프로세스는 방어 범위 밖이다. 키와 원장을 직접 수정하거나 제품 소켓을 직접 호출하는 공격을 0700/0600과 HMAC만으로 차단한다고 주장하지 않는다. 원장과 우편함 사이의 원자적 분산 트랜잭션·정확히 한 번 실행·자동 장애 복구도 제공하지 않는다.

## 관련 문서

- [구현 명세](SPEC.md)
- [연구 취합](RESEARCH.md)
- [설계](DESIGN_D.md)
- [비판](CRITIQUE_E.md)
- [변호](DEFENSE_F.md)
- [변경 기록](CHANGELOG.md)

상위 프로젝트 문서·색인·정책은 사용자 지정 쓰기 범위 밖이므로 수정하지 않았다. 이 README에서 이번 하위 작업의 사용법·구조·검증·한계를 연결한다.
