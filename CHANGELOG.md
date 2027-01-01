---
type: project
domain: code
status: active
program: agent-system
created: 260817
updated: 261020
author: <주소>
tags: []
---

# CHANGELOG — d260817_multivendor_cli_wiring

> 의미 있는 변경마다 **맨 위에 날짜별로 누적**한다. 항목 헤딩은 ISO `## YYYY-MM-DD`(기계 수확·정렬 — [LOGGING](../../_meta/LOGGING.md) §2가 1순위 수확 신호로 읽는다).

## 2027-01-02 (3) — 2.63.0 · X 검색 위임·레벨 0 실측·Grok 몫 경보(team-infra 270102): ① `--plan` 이 **X 검색이면 명령 대신 맡는 자리를 먼저 알려 준다**(시장 X→`<주소>` · 그 밖 X→`<주소>` · 새 부업→`<주소>`; 이 셋이 부르면 Grok 명령). 일반 웹 검색은 codex 그대로. 걸리는 말을 고쳤다(`X에서 … 글/검색/찾…`, `X검색`·트위터·최신 반응/소식) — 「X축」·「x값」·「X에서 Y를 빼면」·`NEXT`는 안 걸리는 시험. ② **레벨 0 실측**(같은 20과제, codex 1번 칸 vs Gemini 3번 칸): 합격 codex 80% · Gemini 75%, 걸린 시간 9.2초 대 14.1초; 종류별 정리 60/60 · 번역 60/60 · 분류 100/100 · **초안 100/80(격차 20%p>10%p) → 레벨 0 초안만 끔**(`plan_prefer.off_levels`). ③ **Grok 주간 몫**: `limits.json grok_share`(trenddesk 50% · raw-x 25% · sidebiz-scout 25%) · `scripts/grok_share_alert.py` 가 6시간 페이지 빌드마다 돌아 **자기 몫의 80%를 넘긴 직원에게만** 편지(창마다 한 번, 대장 $ 비율 안분)

## 2027-01-02 (2) — 2.62.1 · 2.62.0 의 `--plan` Gemini 우선이 실제로는 안 켜졌다 — `plan_prefer` 를 `guards` 하위 키에서 찾았다(최상위). 고치고, 사다리표를 읽을 수 있으면 Gemini 를 권하는지 단언하게 시험을 강화했다(전엔 codex·Gemini 어느 쪽이나 통과하는 약한 단언)

## 2027-01-02 — 2.62.0 · Gemini·Grok 활용 조정(team-infra·사용자 지시 270102): ① **Gemini 샌드박스 오류의 까닭**: 직원 샌드박스 안 호출이 agy 자체 샌드박스와 겹쳐 「Operation not permitted」로 0초에 죽음(12/29 boardgame·1/1 lodging-affiliate) → 샌드박스 안 agy 는 대행 창구로 보내고(`spool.wanted`), 그렇게 죽으면 창구로 되돌린다. ② **`--plan` 이 Gemini 를 먼저 권한다**(`config/limits.json` `plan_prefer`, 정리·번역·분류·초안 종류, 그 레벨 사다리에 Gemini 칸이 있을 때만, 비판·변호 자리 제외). 켜기 전 실측 `scripts/gemini_eval.py` 20과제(종류 4×5, 기계 채점, 레벨 -1 codex 1번 칸 vs Gemini 2번 칸): **합격률 codex 80% · Gemini 80%, 종류별 격차 0%p(기준 10%p), 걸린 시간 5.7초 대 13.0초(Gemini 2.3배 느림)** → 4종 모두 켬. 그림·화면 읽기는 fanout 이 이미지를 못 넘겨 못 쟀다. ③ 직접 grok 을 고르면(X·웹 검색이 아닐 때) 「검색용으로 아낀다」 한 줄(막지 않음)

## 2027-01-01 (7) — 2.61.0 · **원자 내보내기(판 체제)** — 제자리 수정으로 호출이 죽던 구조를 없앴다(team-infra 지시). 작업은 볼트 밖 git 작업본 `~/dev/fanout-work`; `scripts/release.py` 가 `git archive` 로 **판 폴더를 통째로** 만들어(`~/apps/fanout_rel/releases/<버전>-<커밋>/`, 읽기 전용·MANIFEST) 불러오기·`--version`·자체 시험 4종을 통과시킨 뒤 `current` 링크를 **한 번에**(`os.replace`) 바꾼다. 되돌리기 `--rollback` 한 명령. 볼트의 src·config·scripts 는 `current` 링크 — 부르는 길 그대로. 도는 호출은 시작한 판을 끝까지(실제 경로 고정 + 옛 판 24시간 보존). 시험: `release_stress.py` 가짜 호출 100개·판 교체 10번 실패 0. 같이: 스냅샷에 relevel.tsv 포함, 산출물은 `FANOUT_PROJECT`, `local.json` 은 `~/.config/fanout/`

## 2027-01-01 (6) — 2.60.2 · 긴 프롬프트: 창구 `MAX_PROMPT` 40만→60만 자(거시 유로존 판단 입력 495,501자). 🔴 **명령줄 한계 실측**: macOS 는 명령줄+환경 합계 1MiB 라 한글 34만 자(UTF-8 1MB)쯤부터 `Argument list too long`(33만 자 통과·49.5만 자 실패) — 창구 한도만 올리면 codex 호출이 E2BIG 로 죽는다. 그래서 **codex 는 프롬프트가 UTF-8 20만 바이트를 넘으면 `codex exec -` 표준입력으로 받는다**(`FANOUT_STDIN_PROMPT_MIN` 으로 조절, 시험용 1000 바이트로 실호출 확인 — 답 정상). 표준입력을 못 쓰는 벤더(claude·grok·agy·mimo)에 90만 바이트 넘는 프롬프트가 가면 E2BIG 대신 까닭이 적힌 오류. 창구 자식은 이미 프롬프트를 파일로 받는다. 60만 자 실호출(토큰 수십만)은 하지 않았다

## 2027-01-01 (5) — 2.60.1 · 창구가 `--seat-mode`(deep|light|same)·`--plan-file`/`--plan-ticket` 을 받는다(데스크 시험 회차 셋이 거절로 멈춤 — team-infra 승인, 권한을 넓히는 옵션이 아니다). 통과표는 부르는 쪽이 파일에서 **해시만** 꺼내 `plan_ticket`(8자리 16진)으로 보내고 경로는 안 보낸다; 진짜인지는 창구의 fanout.py 가 기존대로 확인. 데스크 실행 프로그램들이 fanout 에 넘기는 옵션 전체(조사 목록)를 시험이 한 번에 대조한다. spool 36

## 2027-01-01 (4) — 2.60.0 · 창구로 불러도 `--slot-wait` 등 옵션이 사라지지 않는다(team-infra 실측: 동시 3~4건 중 1건이 「벽시계 상한 90초 도달 — 대기 153초」로 실패): 창구가 `slot_wait`·`timeout`·`retries`·`rate_retry`·`max_turns`·`no_retry`·`no_verify`·`retry_timeouts`·`verbose`·`allow_unlisted_model`·`x_search` 를 요청에 싣고(정수 범위 검사) 실행 명령에 넘긴다. 부르는 쪽 응답 대기·자식 상한도 slot_wait 만큼 늘린다. **`--slot-wait` 를 직접 준 호출은 마감을 자리를 잡은 뒤부터 잰다**(안 준 호출은 대기도 마감에 든다). 일부러 막는 옵션은 `BLOCKED`(까닭 표)에 두고 **조용히 버리지 않고 까닭과 함께 오류로 알린다**. 사용자가 안 준 기본값은 요청에 싣지 않는다. 시험: fanout 옵션 ↔ 창구 목록 대조(새 옵션이 생기면 받을지 막을지 정하기 전엔 시험이 실패한다) · spool 30 · fanout 464. 같은 판에 2.59.2(재기동 때 도는 호출 이어받기: 자식을 새 세션·출력 파일로) 포함. `scripts/call_stages.py` 추가(호출 한 건 단계별 시간)

## 2027-01-01 (3) — 2.59.2 · 창구가 다시 켜져도 도는 호출을 잃지 않는다(team-infra 실측: 재기동 때 도는 8건이 끊겨 처음부터 돌았다 — launchd 가 자식까지 끈 것): 자식 fanout 을 **새 세션**(start_new_session)으로 띄우고 출력은 **파일**(work/<id>/stdout·stderr)로 받는다 → 창구가 죽어도 자식이 같이 죽지 않고 파이프가 끊겨 죽지도 않는다. 새 창구는 pid 가 산 요청을 이어받아 끝나면 파일에서 결과(화면 출력 포함)를 모아 쓴다. 시험 1개 추가(spool 23)

## 2027-01-01 (2) — 2.59.1 · 볼트 밖 사본(team-infra 안): `scripts/publish_spool_copy.py` — 창구가 도는 코드(src·scripts·config·사다리표 스냅샷)를 `~/apps/fanout/` 으로 복사·해시 기록·읽기 전용 잠금(`--restart` 로 창구 재기동, `--check` 로 원본과 같은지 점검). 사본에서 띄운 창구로 codex 호출 1건 끝까지 성공(exit 0) · 창구 launchd 본보기 `scripts/launchd/com.board-mail.fanout-spool.plist`(경로 `__HOME__` 자리표시)

## 2027-01-01 — 2.59.0 · 대행 창구 동시 수·자리 대기(team-infra 지시 2건): ① 창구 동시 2→**8**(config `run_limits.spool.max_concurrent`, 재시작 없이 조정) · 한 caller 는 **3까지** · 창구를 다시 켜도 집어 간 요청을 잃지 않는다(죽은 것은 req 로 되돌려 다시 돌리고, 도는 것은 이어받아 결과를 모은다) · 창구가 부른 fanout 도 slots.py 자리를 잡아 기기 전체 codex 는 12 이하(실측 자리 12 점유) · 짧은 호출 8건 동시 → 8/8 성공 ② 자리 대기 상한을 호출이 정한다(`--slot-wait`·`FANOUT_SLOT_WAIT`·limits `slot_wait_sec`, 기본 900) · 상한을 넘겨 통과한 호출은 경고를 찍고 대장 `slot_passed`·`slot_wait_sec` 로 남긴다 · **기다린 시간은 `--deadline` 에서 깎인다**(확인·문서화) — 대기 뒤 남은 시간으로 한 시도 상한을 다시 자르고, 대기 중 마감이 지났으면 부르지 않는다(전엔 대기 뒤에도 원래 상한으로 돌아 마감을 넘길 수 있었다) ③ 시험이 실제 단가표의 한시 프로모(12/31 만료)에 기대 날짜가 지나며 깨지던 것을 고정 단가로 고침. fanout 463 · spool 22 · slots 5

## 2026-12-31 — 2.58.0 · 직원별 클로드 비용 순위(team-infra·사용자 지시): `scripts/claude_spenders.py` — 세션 기록의 직접 대화+원장의 fanout 클로드를 **직원(세션 이름의 주소)별**로 합쳐 정가 환산 $ 순위·지난주 대비·24시간·원인 한 줄·타 벤더 fanout 칸을 낸다. 두 번 세기 방지(fanout 자식 세션은 직접 집계에서 뺌), 주차별 `reports/spenders_<주시작>.md` 보존, 공간 화면에 6시간마다 게시. 실측(맥미니, 12/25~12/31): 합계 $1,507, **캐시 쓰기의 99%가 1시간짜리 — 「5분 넘게 쉬면 다시 쓴다」는 틀렸다**: 1시간 넘게 쉰 뒤 대화 전체 재쓰기가 캐시 쓰기 $957 중 $858(전체의 57%) · 직원 이름 규칙은 `SPENDERS_NAME_REGEX`

## 2026-12-30 (2) — 2.57.1 · `--level/--rank` 자동 채움 경고 정정(월렛 실측): 모델은 처음부터 채워져 호출됐다(대장·`requested_model` = 칸의 모델) — **틀린 것은 경고였다**: 「라벨뿐이다: 실제 모델은 설정 기본값」 경고가 채우기 **전에** 계산돼 채운 줄 모르고 떴다. 채우기를 `apply_ladder_fill()` 로 빼 경고보다 먼저 부른다. 벤더를 하나 주지 않은 `--rank` 만의 호출은 채우지 않는다(이미 정해진 벤더 목록과 어긋나는 것을 막음). `summary.json` 의 `model: None` 은 **벤더가 보고한 모델**이 없다는 뜻이다 — 부른 모델은 `requested_model`. 시험 3개 추가(fanout 461) · r24 사다리로 확인(레벨 −1·0 1번)

## 2026-12-30 — 2.57.0 · 잔량·초기화 일정 뷰어(team-infra·사용자 지시): ① 홈페이지 내 공간(`@proj_multivendor-wiring` stats 화면) 맨 위에 **벤더별 사용 %·남음 %·다음 초기화(서울 시각)·읽은 때** 표 + 최근 7일 벤더별 호출·추정 $ — 6시간마다 `--quota` 를 새로 조회해 그린다(값은 각 벤더 화면·API 그대로, 추정 안 함) ② grok 사용량 화면이 「1월 3일 (일) at 오후 9:52 초기화」(연도 없음) 형식으로 바뀌어 초기화 시각을 못 읽던 것 고침(`grok_web.mjs`) ③ `reset_dt` 가 `Jan 1, 2027 at 4pm` 도 읽는다(claude 주간 초기화가 해를 넘기면 안 읽혔다). 실측 12/30: claude 3종·codex 주간+크레딧·agy 2그룹×(주간·5h)·grok 3칸·mimo 월간 모두 읽힘 · **grok Premium 주간 95% 사용(남음 5%, 1/3 21:52 초기화)** · codex 5시간 창 없음(주간만) · agy「Claude and GPT」는 초기화 시각 미제공. 모델 점검: 새로 열린 모델 없음(claude opus-5-7·fable-5-3·haiku-5-6·codex gpt-6.4-sol·grok-4.8 모두 없음/거절). 벤더 CLI: claude-code 2.1.311→2.1.352, grok-build 1.0.77→2.0.31(큰 판 — 시험 전 올리지 않음). quota 70

## 2026-12-29 (2) — 2.56.0 · 일반 과업은 비용 등급(B?)이 아니라 사다리 레벨로(team-infra·월렛 사고): ① `--vendor V --level L [--rank N]` 이면 사다리 칸(`ladder.tsv` = LADDER.md 같은 회차)의 모델·노력을 **도구가 채운다**(🪑 줄) — 번호가 다른 벤더 칸이면 거절하고 그 레벨의 칸 목록을 보여 준다 ② 거부문·`--plan` 이 `--tier B?` 를 권하지 않는다(`--plan` 은 `--vendor codex --level L`·코덱스 위주) · 레벨 칸 목록은 `desk_tiers.tsv`(데스크 표) 대신 `ladder.tsv`(LADDER.md 와 같은 표) ③ 문서: README ⑥절을 「모델 고르기」 한 절로(정본 둘 = LADDER.md · `--plan`) · README 예시의 `--tier B?` → `--level` · QUICKSTART 보정 · `LADDER_BY_TASK.md`(B 등급을 일반 과업에 권하던 문서)와 그 생성 스크립트는 `_archive/` 로 은퇴(삭제 아님). guards 59 · seats 17 · fanout 458

## 2026-12-29 — 2.55.2 · 「같은 날 같은 증상」 거부(fix_gate)가 무인 회차를 통째로 막은 사고 고침(desk 보고·주식 12/30호 빈칸 3,391·거부 약 24,000건): 원인 둘 — ① 내가 12/25에 README 표에 넣은 사례 25(codex 403, 간헐 거부)가 「일시적 증상」 목록에 없어 한 건 실패가 그날 그 호출자 전체를 막았다 → 403 Forbidden·Reconnecting·connection·접속·간헐을 일시적 증상으로(확인 플래그 요구 안 함) ② 거부가 호출자 단위라 병렬 대량 회차의 **다른 프롬프트**까지 막았다 → 실패한 프롬프트(해시)의 재호출만 막는다. 거부 시행일은 팀장이 긴급히 2099 로 미뤄 둔 것을 **2027-01-01** 로 되돌려 둔다(전날까지 desk 에 알림). guards 59·fanout 458

## 2026-12-25 (9) — 2.55.1 · 공개판 `--tier` 사다리표 경로(team-infra·mbp 실측): 사다리표를 **환경변수 `FANOUT_TIERS`(audit 모양의 뿌리 폴더) → 형제 audit → 같이 실린 `config/ladder/` 스냅샷** 순으로 찾는다. 스냅샷 = generated/{desk_tiers.tsv,ladder.tsv,LADDER.md}·scripts/joint_fit.py·config/tables 최신 models csv(68KB·칸 이름 정규화에 필요). `scripts/sync_ladder_snapshot.py --dest <폴더>` 가 공개 동기화 때 복사(audit 파일은 읽기만). 형제 폴더 없는 위치에서 `--tier B1` 실호출 통과. 공개 저장소엔 스냅샷이 실린다

## 2026-12-25 (8) — 2.55.0 · codex 속도 조절(team-infra 지시): ① 계정 전체 동시 호출 상한 — `src/slots.py` 파일 잠금 자리, 기본 codex 12(`limits.json max_concurrent`·근거: 대장 11,437건에서 동시 15개까지 실패 1~2%, 16~19개 5%·20~23개 7%·24~27개 12%). 자리 없으면 ⏳ 기다림·15분 넘으면 통과(교착 방지)·폴더 못 쓰면 통과 ② codex 웹소켓 403 을 「속도」 갈래로 — 기존 쉬었다 다시 걸기(15초·30초 지수)가 받는다. ③ 정정: 앞서 「codex exec 1,600여 개」는 pgrep 출력에 프롬프트 줄바꿈이 섞인 **잘못된 셈** — 실제는 41개. 대장상 실패는 시간대에 따라 3%→12%로 늘었다(동시 수 하나로 설명되지 않음). fanout 458 · slots 4

## 2026-12-25 (7) — 2.54.3 · codex 403 진단: 로그인·한도·상태 페이지 정상인데 웹소켓 403 Forbidden 간헐 실패(한 줄 호출 8회 중 4회). 웹소켓 기능 플래그 끄기·--ephemeral·샌드박스·노력·env 정리 모두 무관. 실패 시 🧭 힌트 출력(guards.codex_403_hint) + README 「이상할 때」 항목. guards 56

## 2026-12-25 (6) — 2.54.2 · 시험·청소 바로잡기: ① seats 자체 시험이 audit 의 살아 있는 등급표 대신 고정 표(`config/fixtures/desk_tiers_fixture.tsv`)를 쓴다(audit 이 사다리를 고칠 때마다 깨졌다) ② 대행 창구 청소 — fanout 창구는 `% 600 == 0` 조건이라 3일 청소가 거의 안 돌았다 → 1시간마다 시간 기준으로, 안드로이드 창구도 같은 청소 추가(서명 APK·스크린샷이 쌓인다). 자체 시험 seats 14 · android_spool 15

## 2026-12-25 (5) — 2.54.1 · 안드로이드 창구 냉부팅 경로 실측: launchd 데몬이 떠 있는 채 에뮬레이터가 꺼진 상태에서 요청 1건 → 서명·에뮬레이터 부팅(이번에 띄움)·설치·실행·스크린샷 전부 통과, 130.5초. README 줄에 반영

## 2026-12-25 (4) — 2.54.0 · 안드로이드 대행 창구 `src/android_spool.py`(team-infra·사용자 「만들어라」): 샌드박스 안 직원이 서명 키·에뮬레이터·adb 에서 막히던 것(종료 132)을 샌드박스 밖 launchd 데몬(`com.board-mail.android-spool`)이 대신한다. 직원은 `--app 앱 --apk 경로 --tasks sign,install,test,screenshot` 만 낸다(어느 벤더 직원이든 같다). 데몬: zipalign·apksigner 서명 → 에뮬레이터(이미 켜져 있으면 그대로, 없으면 `ci36` 을 띄움) → 설치 → 실행 스모크(프로세스·크래시 로그) → 스크린샷. 서명 키는 `~/.config/<앱>/{upload.jks,storepass}`(700/600), 없으면 데몬이 만들고 값은 어디에도 출력 안 함. APK 는 `Brain/Code/*` 아래만(심볼릭 링크 우회 거부). 첫 손님 boardgame: 서명·설치·실행·스크린샷 전부 통과(에뮬레이터는 이미 켜져 있었다 — 냉부팅 경로는 실호출 미확인). 자체 시험 14. 같이: audit 사다리 r23 에 맞춰 agy 기본 칸을 `gemini-helium|low` 로(옛 hydrogen 은 사다리에 없다), seats 자체 시험 고정값에 새 모델 추가

## 2026-12-25 (3) — 2.53.2 · 4벤더 최신 모델 확인·추가(team-infra·사용자): 새로 실호출로 통과해 허용 목록에 넣은 것 — claude `claude-opus-5-6`·`claude-sonnet-5-6`(노력 5칸) · agy `gemini-helium`(low·medium·high; xhigh 는 목록에 있으나 실호출이 한 번 실패해 닫아 둠). 없는 것으로 확인: claude fable-5-3·fable-5-4·opus-5-7·sonnet-5-7·haiku-5-6 · codex gpt-6.4-astra·6.4-sol·6.4-luna·6.3-sol·6.3-terra·6.3-luna(ChatGPT 계정에서 미지원 — codex 최신은 여전히 gpt-6.3-astra) · grok 4.8·5·4.7-fast(grok 목록은 4.7·4.7-build-fast·4.6·4.5 그대로) · mimo `mimo-v2.6-pro-ultraspeed`(400) · agy `gemini-pro-orchestrator`(모델이 아님). 또 `models_check.py --probe` 가 12/22 사다리 거부로 막혀 있던 것을 `--no-ladder` 로 고침. 단가표(pricing)는 claude 가 벤더 보고값이라 건드리지 않음 — 사다리 좌표는 audit 측정 대기

## 2026-12-25 (2) — 2.53.1 · grok X 검색을 「웹 도구 호출 0건」으로 잘못 경고하던 것 고침(desk 실측): 웹 도구 집계(`WEB_TOOL_RE`)에 `x_keyword_search`·`x_semantic_search`·`x_user_search`·`x_thread` 를 넣었다. 자체 시험 추가(extract 37)

## 2026-12-25 — 2.53.0 · `--x` X 직접 검색 기본 내장(team-infra·사용자): ① `--x` = grok·grok-4.7·`--web`·기한 600 고정 + 「X 검색 도구(x_keyword_search·x_semantic_search)를 써라」 머리말 자동, 사다리 칸을 안 줬으면 기능 칸 x_signal 로 기록 ② 결과의 x.com/…/status/<id> 를 fxtwitter 공개 API 로 대조해 본문 끝에 실존·날짜 / `⚠ 확인 실패` 를 붙인다 ③ codex·claude·agy 가 X 과제(x.com 링크·트윗·X 검색)로 불리면 「X 직접 검색은 grok 만 된다 — `--x`」 경고 ④ README 「이상할 때」 표에 증상 한 줄. 실호출: 링크 2/2 실존. 알려진 잡음: `--x` 호출에 「웹 도구 호출 0건」 경고가 같이 뜬다(X 도구는 웹 도구로 안 센다)

## 2026-12-24 — 2.52.3 · README 의 「🚨 뭔가 이상할 때」(증상별 대응·하면 안 되는 것)를 맨 위로 올렸다(사용자 261224: 주의사항은 프롬프트가 아니라 깃헙에). 내용은 그대로, 자리만

## 2026-12-23 (1) — 2.52.2 · 대행 창구가 데스크 판단기 호출의 절반을 거부하던 것 고침(team-infra: 416건 중 208건): 데스크 판단기는 caller 를 환경변수 `BRAIN_CALLER` 로 넘기는데 창구 클라이언트가 `--caller` 만 봤다 → 직접 호출과 같게 `--caller` → `BRAIN_CALLER` → `FANOUT_CALLER` 순으로 채운다. caller 모양 제한(`proj:`·`role:` 만)을 풀어 일반 이름도 받는다. `--seats`·`--prefer`·`--max-chars` 도 통과. 시험: `CODEX_SANDBOX=seatbelt BRAIN_CALLER=desk_core --tier B1` 3건 무실패. spool 자체 시험 19

## 2026-12-22 (2) — 2.52.1 · 실제 직원 샌드박스에서 창구가 안 탄 것 고침(team-infra): ① 샌드박스 감지에 codex 가 박는 표지(`CODEX_SANDBOX`·`CODEX_SANDBOX_NETWORK_DISABLED`)를 추가(대장 폴더를 쓸 수 있어도 샌드박스다) ② `--tier` 호출도 codex 로 갈 수 있으니 창구 대상 ③ 감지가 빗나가도, codex `routing discovery failed`·claude `Not logged in` 으로 죽으면 데몬이 살아 있을 때 같은 호출을 창구로 다시 맡긴다\n
## 2026-12-22 (1) — 2.52.0 · 대행 창구(spool) — 샌드박스 안 상주 직원이 codex·claude 를 못 부르는 문제(team-infra 급): 직원 쪽 `fanout --via-spool`(샌드박스 안이면서 codex·claude 를 부르면 자동)이 요청을 `~/.brain_runs/fanout_spool/req/<id>.json` 에 쓰면, 샌드박스 밖 데몬(`src/spool.py --daemon`, launchd `com.board-mail.fanout-spool`)이 `fanout.py` 만 실행하고 `res/<id>.json` 에 결과를 쓴다. 안전: 셸 없음 · 구조화 필드만(자유 인자 없음) · 값 모양 검증 · readonly·isolated 만 · 동시 2개 · 프롬프트는 글로 실어 보냄. 받지 않는 것(`--allow-net`·`--browser`·`--mcp`·`--allow-bash`·`project` 모드)은 직원 쪽에서 먼저 거부. 또 12/22 사다리 거부 시행으로 자체 시험이 걸려 시험 중엔 그 검사를 건너뛴다. 자체 시험 spool 18 · fanout 457

## 2026-12-21 (2) — 2.51.3 · agy 호출이 남기는 Antigravity 대화를 호출이 끝나면 지운다(team-infra: 일회용 대화 399개·324MB 쌓임). agy 출력의 `init` 이벤트에서 **그 호출이 만든 대화 id 만** 뽑아 `agy conversations clean -y <id>` — 상주 직원 대화는 대상 아님. 시간 초과 경로도 같다. `FANOUT_KEEP_AGY_CONV=1` 이면 남긴다. 실호출: 새 대화 id 가 사라지고 직원 대화 3개는 그대로

## 2026-12-21 (1) — 2.51.2 · 시작 전에 막는다 2가지(team-infra 261221): ① `--vendor X` 만 주고 `--level`·`--rank` 를 주면(칸·모델 없이) 라벨뿐이라 설정 기본값으로 돌았다 — 이제 시작 전에 거부하고 그 레벨의 칸 이름을 알려 준다 ② grok `readonly` 에서 파일을 읽으라는 프롬프트는 `read_file` 승인 대기로 0자 취소됐다(재현) — 시작 전에 거부, `readonly-project --project-dir` 안내(그 방식은 실호출 통과)

## 2026-12-20 (15) — 2.51.1 · 후보 두 칸 과업 맞대결(합성 12건·$4.69·한 파일 `guards.py` 변이/명세): 막힌 오류 진단 agy neon medium 6/6 vs codex astra max 6/6(비용 −30%) → neon 확정 · 병합용 작은 패치 codex astra high 6/6 vs claude opus-5-5 high 4/5 → **astra 로 교체**(claude 칸 폐기)

## 2026-12-20 (14) — 2.51.0 · 네 벤더가 모두 쓰이게 1단계: `config/routes.json` 「기능으로 고르는 칸」 5개(웹 UI→agy · X 최신 반응→grok · 표·수식 편집→claude · 막힌 오류 진단→agy · 병합용 작은 패치→claude) — `--plan` 이 권하고 `LADDER_BY_TASK.md` 에 실린다. 사다리(desk_tiers)는 건드리지 않았다(감사팀 몫) · 후보 칸은 다음 relevel 에서 비교 · 세 벤더 실호출 통과

## 2026-12-20 (13) — 2.50.3 · 빈약한 PATH 의 직원 셸(agy 상주)에서 「실행 파일 없음: claude」 — 벤더 CLI 를 못 찾으면 알려진 폴더(/opt/homebrew/bin·/usr/local/bin·~/.local/bin·~/.npm-global/bin·~/.grok/bin)를 더 찾고, 자식 프로세스 PATH 에도 덧붙인다(claude 는 `env node` 로 돈다). PATH=/usr/bin:/bin 에서 claude·mimo 실호출 통과

## 2026-12-20 (12) — 2.50.2 · grok 해지 되돌림: 구독은 살아 있다(첫 화면 광고 배너 오독). `guards.cancelled_vendors` 를 비웠다 · README 표·`LADDER_BY_TASK.md` 의 grok 문구 정정

## 2026-12-20 (11) — 2.50.1 · 직원 샌드박스 안 codex 연결 실패: 원인은 샌드박스의 소켓 제한(모의 시험에서 같은 오류 재현, mimo는 통과) · 고칠 수 없어 실패 때 mimo 명령 안내 + 직원 안 `--plan` 이 mimo 권유

## 2026-12-20 (10) — 2.50.0 · 글을 고쳤다: README 새로 쓰기(150줄 이내·두괄식·상황별 예시·한 장 실패 표) · `LADDER_BY_TASK.md` · 옛 README 는 `docs/REFERENCE.md` (team-infra `rewrite-docs`, 사용자 「안 읽는 건 글의 문제」)
- 초안 codex(gpt-6.2-sol high) → 적대 비판 claude(opus xhigh, 직접 실행해 17결함) → 재작성 codex → 맹검 시험. 이상할 때 표는 3칸(증상·할 일·하지 말 것)이고 증상 칸 백틱 조각으로 도구가 자동 매칭한다(`guards.load_trouble_table` 3칸 지원).
- `--plan` 은 통과표 문구를 빼고 발급도 안 한다(통과표 의무 철회). 실패 안내 `--ack-fix` 시작일을 12/29 로 바로잡음.
- 예약 보고 launchd `com.brain.wiring-guard-report` 등록(매일 08:00 · 12/22·12/28·월요일만 동작).

## 2026-12-20 (9) — 2.49.2 · 통과표 철회(기본 꺼짐) · +3 이상 중간 기록 기본 · 샌드박스 직원(코덱스 상주)도 fanout 이 돈다 (team-infra `rewrite-docs`·`amend`·`codex-staff-fanout`)
- `--no-checkpoint 사유`: 레벨 +3 이상(또는 B5~B7)은 기본으로 `CHECKPOINT.md` 진행 기록을 켠다(readonly → isolated 로 바꿔 기록 파일 하나를 쓰게 · 끝나면 경로 출력).
- 샌드박스(workspaceWrite)에서: 작업 폴더·대장은 `$TMPDIR/brain_runs` 로 물러나며 한 번만 알린다(`BRAIN_RUN_BASE` 로 지정 가능 · `scripts/ledger_merge.py` 로 본 대장에 합침) · 하위 codex 의 `~/.codex` 쓰기가 막히면 `CODEX_HOME` 그림자(auth.json·config.toml 은 심볼릭 링크만)로 돈다 · `Operation not permitted` 는 「샌드박스」 종류로 분류해 재시도하지 않는다. `sandbox-exec` 로 직원 샌드박스를 흉내 내 자체 시험·실호출 확인.
- 시험: guards 46 · fanout 457 · vendors 91(정상·샌드박스 두 환경).

## 2026-12-20 (8) — 2.49.1 · 통과표 필수 12/29 로 (team-infra 결정) · 예약 보고 스크립트
- `guards.plan_required_from` 12/29 (사다리 자리 12/22 는 그대로). 통과표 경고도 `guard_rejects.jsonl`(kind=plan_warn)에 남겨 12/28 에 「표 없는 호출자 수」를 센다.
- `scripts/ladder_report.py`(12/22 사다리 거부 호출자 · 12/28 통과표 없는 호출자 · 월요일 주간 실패 측정) + launchd plist `com.brain.wiring-guard-report`(매일 08:00, 해당일이 아니면 아무것도 안 함).

## 2026-12-20 (7) — 2.49.0 · 읽기에 기대지 않고 강제한다 (team-infra `261220_team-infra-to-wiring_force-plan`)
- ① `--plan "할 일"` 이 통과표(`--plan-ticket <해시>`, 24시간, 호출자 주소 일치)를 낸다. 표 없는 호출은 **2026-12-22 부터 거부**(그 전 경고) — `limits.json guards.plan_required_from`. 자동 스크립트는 `--plan --plan-fixed` 로 만료 없는 표를 한 번 받아 `--plan-file` 에 고정. `--smoke` 는 면제.
- ② 실패하면 표의 사례 번호를 출력하고(일시적 증상 429·타임아웃 등은 제외), 같은 날 같은 호출자가 다시 부르면 `--ack-fix <번호>` 없이는 거부(같은 날짜부터).
- ③ `scripts/known_failures.py` — 최근 7일 실패·시작 단계 거부 수와 호출자 상위 5. 모든 도구 거부가 `~/.brain_runs/guard_rejects.jsonl` 에 남는다. 자체 시험은 통과표·거부 기록을 임시 폴더로 격리한다.
- 시험: guards 40 · fanout 457 · vendors 91.

## 2026-12-20 (6) — 2.48.0 · 읽을 필요가 없게: 맨 위 한 화면 · `--plan` · 조용한 출력 (team-infra `261220_team-infra-to-wiring_short-docs`, 사용자 원문 「직원들이 안 읽고 대충 한다」)
- README·QUICKSTART 맨 위 = 한 화면(10줄): `--plan` 한 줄 + 「이것만」 3줄. 나머지는 전부 「📚 부록」 아래로.
- `fanout --plan "<할 일>"`: 등급·단계·모드·분량을 골라 **복붙할 명령을 출력**(실행 안 함). 거친 열쇠말 번역(애매하면 B3) — 칸·순서는 도구가 사다리표에서 고른다.
- 정상 호출 출력 접기: 첫 시도 줄·codex 페이스·비밀 환경변수 차단·최악 소요·'추정' 주석·0%p 변화 등 늘 같은 안내를 가린다(경고·오류·🧭·표는 그대로). 전부 보려면 `--verbose`(또는 `FANOUT_VERBOSE=1`).
- 시험: guards 29 · fanout 457 · vendors 91.

## 2026-12-20 (5) — README 「이상할 때」 agy 자격 실패 행에 복구 절차 (team-infra `261220_team-infra-to-wiring_agy-restored`)
- agy 복구 확인(시험 호출 성공). 행에 logout→login→크롬 확인→본인 확인→status 절차 추가. 실패 자동 매칭(2.47.0)이 이 행을 바로 출력한다. 코드 변경 없음(2.47.2 그대로).

## 2026-12-20 (4) — 2.47.2 · grok 구독 해지 — 부르면 한 줄로 바로 멈춘다 (team-infra `261220_team-infra-to-wiring_grok-cancelled`)
- `config/limits.json guards.cancelled_vendors` 에 grok 등록 → fanout 이 grok 을 고르면 「🛑 grok: 구독 해지됨」 한 줄 출력, 다른 벤더가 남으면 그것만 부르고 없으면 종료 2(재시도 없음). 다시 쓰게 되면 그 항목만 지운다.

## 2026-12-20 (3) — 2.47.1 · 🔴 2.47.0 이 시작 단계에서 죽던 것 (`--confirm-long` 도움말의 `30%` · commoditydesk·homepage-design 신고)
- 원인: 2.47.0 이 추가한 옵션 도움말에 `30% 아래` 라고 썼는데 argparse 는 `%` 를 서식 문자로 읽는다 — 새 파이썬(3.14)은 옵션을 등록하는 순간 `badly formed help string` 으로 죽고, 3.9 는 `--help` 에서만 죽었다. 고침: `30%%`.
- **왜 못 잡았나**: 내 시험이 3.9(시스템 python3) 로만 돌았고 `--help` 를 그려 보지 않았다. 이제 자체 시험이 `--help` 를 실제로 그린다(457개 단언). 3.14 로 `--help`·실호출 확인.
- 시행일·동작은 2.47.0 과 같다.

## 2026-12-20 (2) — 2.47.0 · 규칙을 문서가 아니라 도구가 지키게 한다 (사용자 지시 · team-infra 전달 `261220_team-infra-to-wiring_rules-in-tool`)
- 새 `src/guards.py`(자체 시험 23개) + `fanout.py` 연결. 여섯 가지: ① 사다리 자리 없음 거부(`--no-ladder "사유"` 면 통과 · **시행 2026-12-22**, 그 전 경고 · `limits.json guards.ladder_enforce_from`) ② 쓰기 시키는데 readonly 모드면 시작 전 정지(`--expect-file` 확정, 프롬프트 문장은 간단 탐지) ③ max/xhigh+2만자↑ 「나눠 부르라」·잔량<30% 면 `--confirm-long` 요구 ④ 시작 줄에 계정(로그인 방식)·잔량(이메일 안 찍음) ⑤ 실패 시 README 「뭔가 이상할 때」 표에서 같은 증상 줄을 찾아 대응 즉시 출력 ⑥ `--stage research|write|critic|defense`(대장에 `stage`·`no_ladder` 남김, 비집필 단계에 `--expect-file` 거절).
- QUICKSTART 맨 위에 「도구가 막는 것」 표. README 이상할 때 표에 agy 자격 실패 행.
- 시험: vendors 91 · guards 23 · fanout 455. 실호출로 거부·경고·통과 각각 확인(codex 6.2-sol).
- ⚠️ 영향: 최근 7일 호출 68,667건 중 10,754건(16%)이 자리 없이 불렸다 — tokendesk 6,107·travel-assistant 3,583·stockdesk 580·commoditydesk 358·macrodesk 59·homepage-design 22 등. 시행일부터 이 호출자들은 `--level/--rank` 또는 `--no-ladder` 를 붙여야 한다.

## 2026-12-20 — 2.46.5 · 도구 쪽 보강 2건(TFM 사고 261220, team-infra 요청)
- **① `---` 앞머리 프롬프트**: codex 는 프롬프트가 `-` 로 시작하면 옵션으로 읽어 0초에 죽었다(261005 propertydesk 신고와 같은 뿌리). 프롬프트가 `-` 로 시작할 때만 `--` 로 옵션 끝을 알린다(`vendors._prompt_tail`). 실호출: `---\ntitle…` 프롬프트 파일 → 1시도·응답 OK. 평소 명령줄은 그대로. ⚠️ claude·agy·grok 의 같은 조합은 시험하지 않았다(agy 는 아래 계정 문제로 못 불렀다).
- **② 사다리 자리 경고**: `--level`·`--rank`·`--tier` 가 다 없으면 「대장에서 레벨을 못 가른다」 경고 한 줄(막지 않는다, `missing_ladder_warning`).
- 시험: vendors 91 · fanout 460(경고 개수 단언을 3으로, 새 단언 5개). 실호출로 경고 있음·없음 둘 다 확인.
- 🔴 **겸사 발견**: agy 호출이 `Eligibility check failed: Your current account is not eligible for Antigravity` 로 3시도 모두 실패한다(261220 맥미니). 코드 문제가 아니라 계정 쪽이다 — 사용자 확인 필요(재로그인 등, 내가 손대지 않는다).

## 2026-12-19 (2) — 2.46.4 · codex `--browser`/MCP 호출이 `--sandbox` 충돌로 즉시 실패하던 것
- 증상(travel-assistant 신고, 호텔 가격 수집 25곳 막힘): `error: the argument '--approve-for-me' cannot be used with '--sandbox <SANDBOX_MODE>'` — codex CLI 0.177.4 에서 둘이 같이 못 간다. write-mode 가 `--sandbox` 를 항상 붙이므로 MCP(`--browser`·`--mcp`) codex 호출이 전부 죽었다.
- 고침: `--approve-for-me` 대신 같은 뜻의 설정 키 `-c approval_policy="on-request" -c approvals_reviewer="auto_review"`(바이너리의 키 이름으로 확인). 샌드박스는 그대로.
- 시험: 실호출(`codex gpt-6.2-sol --write-mode project --browser`, example.com 열기) 통과 — 첫 시도는 429(속도 제한), 재시도에서 14자 응답. 자체 시험 vendors 89 · fanout 455 · seats 14(vendors 단언 하나를 새 설정 키 기준으로 바꿨다).
- 겸사: `seats` 자체 시험이 사다리 r22(`sol 6.2|xhigh` 칸)를 못 풀어 실패 중이어서 시험의 모델 표에 `gpt-6.2-sol` 을 넣었다(코드 아님).

## 2026-12-19 — QA r55: 막대 그림의 $ 눈금을 왼쪽에 고정 (페이지 스크립트만)
- 오른쪽 끝에서 시작하면 $ 눈금이 화면 밖으로 밀리던 것을, 눈금은 스크롤 상자 밖에 고정하고 막대만 밀리게 했다. 옛 검증 기록의 호스트 이름은 「맥미니」로 바꿨다.

## 2026-12-18 (3) — 홈페이지 QA r54·디자인 권고 반영 (페이지 스크립트만)
- 맨 위에 「fanout 대장 $ · 직접 대화(그림자) 추정 $ — 따로 셈」 한 줄(페이지·공간 소개·미리보기 그림 모두). 그림자 구간은 주황 3px 선·옅은 바탕으로 구분하고 실패 갈래 위로 올렸다.
- 기기 이름은 「맥미니」로 표기하고 측정 파일 이름도 `macmini.json` 으로(사람 이름 조각 제거). 일별 막대는 최근 날짜가 먼저 보이게 자동으로 오른쪽 끝에 두고 「가로로 밀면 이전 날짜」 안내를 붙였다.

## 2026-12-18 (2) — 그림자(직접 대화) 사용량을 홈페이지에 + 하루 1회 측정
- `scripts/shadow_refresh.py` 신설: `shadow_usage.py` 를 최근 60일로 돌려 `~/.brain_runs/shadow/<기기>.json` 을 남기고 페이지를 다시 만든다. launchd `com.brain.wiring-shadow`(매일 05:10, mmi 가동).
- `build_stats_page.py` 에 「직접 대화(그림자)」 구간: 벤더별 표·일별 막대·모델별 상위 10. fanout 대장과 **합치지 않는다**. 첫 값(맥미니, 10/19~12/18): claude 직접 대화 $5,778 대 대장 $345(그림자 94%), codex 직접 $18 대 대장 $2,452(1%). 정가 환산 추정이며 구독 청구액이 아니다.
- 한계: 이 기기 기록만. mba·mbp 는 각 기기에서 `shadow_refresh.py` 를 돌려 JSON 을 이 폴더에 두면 페이지가 합쳐 읽는다(전달 길은 미정 — mbp 코드 전달 문제와 같은 부류).
- fanout 코드 저장소(GitHub)는 사용자 결정 대기 — 로컬 git(main, 태그 v2.46.3)까지만 준비, 푸시 안 함.

## 2026-12-18 — 홈페이지 공간 첫 화면 미리보기 그림
- `build_stats_page.py` 가 `preview.png`(숫자 3칸: 최근 N일 호출·추정 $·오늘 + 일별 비용 막대, PIL)를 같이 만들고 `index.md` 머리말에 `app_preview: preview.png` 를 단다. 6시간 자동 갱신 때 그림도 갱신. 대장이 38일치뿐이라 「60일」이 아니라 있는 날 전부(38일)다.

## 2026-12-17 — Gemini 4 단가 재대조 (표만)
- neon·carbon·hydrogen 은 구글 공식 문서와 일치(261211 입력분). `gemini-4-argon` 만 옛 도입가($2/$10)를 Carbon 값($4/$20/$0.20)으로 고침 — 구글이 같다고 명시, 폐지·차단 모델이라 옛 대장 재계산용.

## 2026-12-15 — 홈페이지 사용량 페이지 디자인 r2 (코드: build_stats_page.py)
- 제목 아래 「호출 수·사용량·실패를 보는 화면 · 마지막 생성 시각」, 「사용량이며 잔량이 아님·보고값과 추정값은 별도」 주의 줄, 수동 명령은 아래로. 12/14 QA r3(가로 스크롤 상자·글자 13px)와 함께 6시간 자동 갱신에 유지된다.
- fanout·표 변경 없음. tfm-oss의 `gemini-4-argon` 노력 거절 보고는 이미 261206 차단 표시가 있어 회신만(낡은 2.43.0 사본이 원인).

## 2026-12-14 — codex 6.3 등재 (코드 변경 없음 · 표만)
- 🟢 `gpt-6.3-astra`(CLI 0.177.4 모델 캐시 1순위) 실호출 통과(`low`·`max`). 같은 캐시의 `gpt-6.2-sol`·`gpt-6.2-astra` 도 통과. 셋 다 `config/models.json` 에 등재 — 전엔 「모르는 모델」로 막혔다.
- 단가(261214 오후 공식값으로 교체): 6.3-astra·6.2-astra 입력 $8·출력 $40·캐시읽기 $0.40·쓰기 $10, 272K 초과는 $16/$60/$0.80/$20. 6.2-sol $2/$10/$0.10/$2.50, 초과 $4/$15/$0.20/$5. 출처: developers.openai.com 모델 페이지·pricing 표(집계처 값은 short 구간이 같았다).
- 안 한 것: 노력 `persistent`(6.3-astra 전용, 캐시에만 있음)는 fanout 이 거절한다 — 칸으로 안 넣었다. `ultra` 는 260910 결론대로 칸 아님.

## 2026-12-13 — 홈페이지 사용량·비용 페이지
- `scripts/build_stats_page.py` 추가: 대장에서 벤더·caller·모델·일별·실패 갈래를 뽑아 한 파일 HTML로 만든다(`_meta/site/@proj_multivendor-wiring/`). 합계는 `ledger.py --by vendor`와 일치(호출 367,158 · 추정 $2,233.67 codex). 6시간마다 자동 갱신: `scripts/launchd/com.brain.wiring-stats-page.plist`(mmi 가동).

## 2026-12-12 (3) — 2.46.3 · `--expect-file` 이 만들어졌으면 「본문 없음」은 성공 (team-infra 결함 보고 · audit 실측)
- 증상: codex `--write-mode isolated --expect-file` 호출이 프롬프트의 「다른 말은 하지 마라」 때문에 답변 본문이 비어 `본문 없음`으로 실패 판정 → 3번 재시도(audit 리포트 #7: 6건 전부, 공짜 재실행 12회분). 파일은 매번 써졌다.
- 수정: 한 시도가 `본문 없음`으로 끝나도 `--expect-file` 이 **전부 만들어져 있으면** 성공으로 본다(`ℹ️` 줄 · `empty_body_ok`). 파일이 없으면 종전대로 실패·재시도. 자체 시험 455단언(+2). 실호출: 「답변에 아무 말도 하지 마라」 프롬프트가 1시도 성공(6.3초).
- 안 고친 것: audit 6건 중 `s2_ch2`(2시도)·파일 이름이 다른 건(`01_21번_….md` vs 기대 이름)은 기대 파일이 없으면 여전히 🔴다 — 프롬프트 파일명 문제.

## 2026-12-12 (2) — 리포트 발행 (인프라 팀 연작 #6)
- [`Report/261212_MultiVendorWiring_FalseSuccessIllusions_Report.md`](../../Report/261212_MultiVendorWiring_FalseSuccessIllusions_Report.md) — 260827 이후 「표시와 실제가 어긋난」 착시 셋(거절 기억 오분류 · allow-net 무시 · 중첩 샌드박스). 집필 codex·가독성 Gemini(agy).

## 2026-12-12 — 2.46.2 시험 보강
- 자체 시험의 커널 카나리 단언을 **바깥이 이미 샌드박스(codex 브리지)일 때 건너뛴다.** 원인: 중첩 `sandbox-exec` 가 `sandbox_apply: Operation not permitted`(rc=71)로 거부돼 정상 프로필이 떨어진 것으로 보였다. 도구 코드는 안 바꿨다.

## 2026-12-11 (3) — 2.46.2 · 검토 미확인 4건을 실험으로 확인 → 2건 수리
- **U1 확인(결함)**: `is_deterministic_rejection` 이 「HTTP 404 … model not found in cache, retry later」·「unknown model … temporarily unavailable, 503」·「effort value limit reached」 같은 **일시적 오류도 선택 거절로 보고 6시간 막았다**(실험 9문장 중 5문장). 일시 신호(429·502·503·504·temporar·rate limit·retry later·unavailable·stale·timeout·connection·quota·sandbox)가 있으면 기억하지 않도록 고쳤다. **U2**(쓰기 모드·`--web` 미구분 키)는 위 `sandbox` 제외로 가장 흔한 경로(모드 탓 거절)를 막았고 키 분리는 안 했다(거절이 모드 탓일 근거 없음). **U3 확인**: codex 한도 10초 캐시가 프로세스 안뿐이라 병렬 프로세스는 각자 app-server 를 띄웠다 → `~/.brain_runs/codex_quota_live.json` 파일 캐시(10초) 추가(두 번째 호출 0.0초). **U4**: 기억 파일이 dict 가 아니면 빈 것으로 본다.
- 원장 빈 날: 11/09·11/10 은 codex 자체 DB(`state_5.threads`)도 0건 — 호출이 없었다. 12/09 는 DB 가 12/04 에서 끊겨 교차 못 했으나 12/08 19:31 → 12/10 10:26 사이에 기록이 없고 12/10(10건)·12/11 은 정상 기록 — 쓰기 고장 흔적 없음(stockdesk·tokendesk 가 12/08~10 에 안 돌았다). 11/28 semidesk codex 금액 누락은 248행 중 **1행**(`gpt-6-luna`, 입력 1,683,176 토큰, tool 2.43.0)뿐이고 현행 코드로 다시 환산하면 $0.0634 가 나온다 — 당시 원인은 **미확정**(가격표를 못 읽은 순간적 실패로 추정, 증거 없음). 장부는 추가 전용이라 고치지 않았다.

## 2026-12-11 (2) — 2.46.1 · 코드 적대 검토(`reports/review_2_44_to_2_46_261211.md`)에서 재현된 결함 5건 수리
- D1 `--tier` 가 엉뚱한 칸(벤더 기본 칸)의 거절 기억에 막히던 것 — `--tier` 면 사전 검사를 건너뛴다(seats.select 가 칸마다 거른다). D2 웹 레인 안전선이 `--tier` 실행 중 대체(grok·agy)에서 빠지던 것 — `--tier --web` 도 `--deadline` 필수·600초 상한. D3 노력을 떼는 모델의 거절 기억 키(`…|-`)가 어긋나 못 막던 것. D6 거절 기억 파일 잠금(`fcntl`) 추가.
- quota D4 `codex_quota_live` 가 알림 줄과 응답이 한꺼번에 오면 응답을 놓치고 None 을 내던 것 — 파이프를 직접 읽고 줄을 자른다(가짜 서버 4종으로 확인) · D5 app-server 를 종료까지 기다리고 안 죽으면 kill.
- 안 고친 것: U1~U4(추론뿐 — 실증 전).

## 2026-12-11 — 2.46.0 · 웹 레인(`--web` 의 agy·grok) 안전선 · gemini-4 단가 · 비용 지수 대조 스크립트 (team-infra 261211 지시 · 팀장 승인)
- **웹 레인 기본 안전선**(audit 261114 제안 2 · 팀장 승인): `--web` 으로 agy·grok 을 부르면 ① `--deadline` 이 **필수**(없으면 호출 전 거절) ② 시도당 상한 **600초**(모델별 표가 더 크면 600으로 깎는다). 풀려면 `--no-web-guard`. 시간 초과 무재시도는 이미 기본이다. 실호출: `--vendor grok --web --deadline 120 --smoke` 통과, 마감 없이 걸면 거절 확인. 자체 점검 448단언.
- `config/pricing.json` agy: `gemini-4-hydrogen` $1.50/$7.50(캐시 0.075) · `gemini-4-neon` $3/$15(0.15) · `gemini-4-carbon` $4/$20(0.20) 추가 — **공식 페이지**(aistudio.google.com/docs/pricing, 옛 ai.google.dev 주소가 301) Paid·Standard 값, 출력은 thinking 포함, 구간 단가 없음. 2차 출처가 말한 「12/1 인상」은 공식 페이지에 없다. argon 은 12/15 부터 carbon 단가로 라우팅된다고 공식 표기(칸은 이미 차단).
- `scripts/cost_index_vs_ledger.py` 신설 — 비용 지수 대 대장 칸별 표(audit 요청). mmi 대장엔 desk-core 표준 실험 행이 4건뿐이라 K 는 261009 값(0.0571)을 쓴다. 산출 `reports/cost_index_vs_ledger_261211.tsv`.
- 같은 스크립트에 `--harness-dir`(기본: 환경변수 `AUDIT_HARNESS` · 볼트 형제 폴더 · `~/Brain` 순 자동 탐색)와 지수 표 자동 선택(하니스의 가장 최근 회차)을 넣었다 — audit 요청.

## 2026-12-06 (4) — 2.45.1 · `--prefer` 가 자리 번호 없는 같은 등급 칸도 받는다 (desk 요청 · team-infra 배정)
- 선호 칸이 `desk_tiers.tsv` 의 `tier` 열로 그 등급에 속하면(자리 번호 `seat_tiers` 없어도) 받는다 — 예 `sol 6.1|medium`(B4). 대체 순서는 그 등급 **자리 1→5번**(소속 칸끼리의 순서는 없다). 속하지 않으면 호출 전 거절하고 등급 소속 칸 전체(자리 번호 순, 자리 없음은 뒤)를 보여 준다. 등급표는 건드리지 않는다. 실호출: `--tier B4 --prefer "sol 6.1|medium"` 통과 · 거절 기억이면 `⤷ 원래 sol 6.1|medium` 으로 자리 1번 대체. seats 14 · fanout 445 통과.

## 2026-12-06 (3) — 2.45.0 · `--tier` 에 「선호 칸 + 같은 등급 대체」 (desk 요청 · team-infra 배정)
- `--tier Bk --prefer "<모델>|<노력>"` — 평소엔 선호 칸을 쓰고, **차단·소멸·한도 소진·거절 기억(2.44.0)** 일 때만 같은 등급의 다음 칸으로 넘어간다(`fallback_from` = 선호 칸 · `fallback_why`). 선호 칸이 **실행 시점의 `desk_tiers.tsv`** 에 없으면 **호출 전 거절**(exit 2, 그 등급의 칸 목록을 보여 준다) — 사다리가 개정돼도 낡은 선호가 조용히 다른 칸을 부르지 않는다.
- `--seat-mode same`(= `light`) — 선호(없으면 1번) 칸을 **같은 칸으로 N번**(`--seats N`).
- 실호출로 확인: 선호 칸 사용 · 등급에 없는 칸 거절 · 거절 기억 시 다음 칸 대체(`⤷ 원래 …`) · 같은 칸 3자리. 자체 시험 seats 12 · fanout 445 · vendors 88.
- ⚠️ 현 B4 에는 `sol 6.1|medium` 이 **없다**(1번 `sol 6.1|high`). 이 칸을 선호로 주면 거절된다 — 사다리 r19 가 정한다.

## 2026-12-06 (2) — 2.44.0 · 갱신 배정(team-infra·desk 「팬아웃도구 갱신시점」)
- 🔴 **`--quota` codex 잔량이 12/03 에서 멈춰 「사용 0%」** — 원인은 **내 12/04 변경**(`--ephemeral`)이었다: 옛 방식은 세션 기록(rollout)의 마지막 `rate_limits` 를 읽는데 기록을 안 남기니 스냅숏이 갱신되지 않았다(codex 호출 전후 할당 변화 `quota_before/after` 도 12/04 부터 같은 이유로 0). 이제 `codex app-server` 의 `account/rateLimits/read` 로 **서버 실시간**을 읽는다(0.7초 · 10초 캐시 · 실패하면 옛 기록 읽기로 되돌아감). 실측 4%(주간)·크레딧 38,875 — 표시 0% 는 틀렸다.
- 🔴 **같은 거절 반복 차단(「거절 기억」)** — agy `gemini-3.8-flash` 가 `--effort is not supported` 로 모델 선택을 거절했는데 부동산 데스크가 228번 연속 같은 구성으로 걸었다(토큰 0). 호출이 서로 다른 프로세스라 한 호출 안의 재시도 제한으로는 못 막는다. ⇒ CLI 가 **모델·노력 선택 자체를 거절**한 결정적 오류(`invalid model selection` · `is not supported for model` · `is not recognized as a known model` 등)는 **첫 실패에서** `~/.brain_runs/reject_memory.json` 에 적고, 같은 (벤더·모델·노력) 호출은 **시작 전에** 원문과 함께 exit 2 로 막는다(6시간 · 같은 구성이 성공하면 지움 · 시험하려면 `--retry-rejected`). 429·타임아웃 같은 일시 오류는 대상이 아니다. 실호출로 확인(1회째 실패 기록 → 2회째 시작 전 차단 → `--retry-rejected` 로 통과).
- **agy CLI 1.5.25 대응(models.json)**: `gemini-3.8-flash`·`gemini-4-argon`·`gpt-oss-120b-medium` 은 목록에서 사라져 **차단**(이름을 주면 사유·대체 안내). `gemini-4-neon`(low~xhigh)·`gemini-4-carbon`(low~high) 등재, `gemini-4-hydrogen` 에 `xhigh` 추가(실호출 통과). **agy 기본 모델을 `gemini-4-hydrogen·low` 로** — 옛 기본 `gemini-4-argon` 이 사라져 모델 없이 부르면 모두 실패했다. 단가표에는 새 모델이 없다(「미제공」).
- 다른 CLI 확인: claude 2.1.311 · codex 0.167.0-alpha.3.2 실호출 정상(표의 `_CLI` 갱신). grok 1.0.77 은 11/24 부터 CLI 가 서버에 닿지 못해(로그인 확인 필요) **실호출 확인 못 함** — 표 그대로.
- 자체 시험 444·88·69 통과(거절 기억 시험 11개 추가).

## 2026-12-06 — `--smoke` 시험 호출도 비용 대장에 남긴다 (desk 통지)
- 시험 호출 결과가 `annotate_cost`(대장 길목)를 안 지나 토큰·금액이 과소 집계됐다(claude 는 호출마다 ~45K 캐시 읽기). 이제 시험 호출도 대장에 남고 행에 `smoke: true` 가 붙는다(본 호출은 `null`). 실측: `--smoke` 1회 → 대장 +2행(시험 1·본 1). 자체 시험 433·88 통과.

## 2026-12-04 — codex 호출에 `--ephemeral` 기본 (team-infra 배정 261204)
- 1회성 `codex exec` 가 매번 `~/.codex/sessions` rollout + `state_5`·`thread_history_1` DB 행을 남겨 28만 개·43GB+18GB 잠식. `src/vendors.py` codex 명령에 `--ephemeral`(codex-cli 0.167) 상시 부착 — 결과는 `--json` stdout 이라 잃는 것 없음. 표식 시험: 새 rollout 0 · DB threads 행 0. 비용 대장 그대로.
- 자체 시험 날짜 고장 수정: `gpt-5.6-sol` 단가 `_만료일 2026-11-21` 이 지나 None → 티어 경계·5.6 비교 단언이 깨짐. 만료 항목은 건너뛰게(만료 가드는 의도대로). 433·88 통과.

## 2026-11-18 (2) — `claude-fable-5-2` 등재 (tfm-integrate 요청 · 사용자 지시)
- 실호출 확인(`--allow-unlisted-model` 1건, 보고 모델 `claude-fable-5-2`, $0.21). models.json(노력 5단) · limits.json `timeout_by_model` 2400초 · pricing.json(5-1 단가 준용 — 공식표 확인 전) · README 모델표. 할당은 기존 `week (Fable)` 칸에 잡힌다.

## 2026-11-18 — codex 「바깥 샌드박스 의존」 옵트인 `--sandbox-outer <금지경로>` (team-infra 요청 · 사용자 결정 261118)
- 기본값 불변. 켜면 codex `--sandbox danger-full-access`, `--allow-net` 카나리 생략. 호출 전 금지 경로 읽기가 **EPERM** 이어야 통과(읽히거나·없거나·EACCES 면 거부).
- 대장·summary `outer_sandbox`, 시작 `🧱`. 이름은 `--out` 약어(`--ou`) 충돌 때문에 `--sandbox-outer`.
- 실측: `sandbox-exec` 안 판정 참 · 밖 CLI 거부. 자체 시험 vendors 88 · fanout 433 통과.

## 2026-11-14 (2) — audit 요청 ③④: 할당 변화 %p · 조합 첫 사용 경고 · 동시 상한 · `--smoke`
- **③ `quota_delta_pp`**: 호출 앞뒤 할당 스냅숏 차이(창별 %p, 잔량이 늘며 리셋 시각이 바뀌면 「초기화」)를 summary·대장에 남기고 끝에 `📉` 로 띄운다. 굴러가는 5h 창 리셋 시각 이동은 초기화로 안 센다.
- **④ 조합 안전장치**: `combo_key`(벤더·모델·쓰기 모드·웹). 기기별 `~/.brain_runs/combos_seen.json` 에 없으면 `🆕` 경고, 성공하면 등록. `ComboSlot` 이 기기 전체 동시 실행을 pid 파일로 세어 상한(기본 40 — 실측 최고 34 · 웹 6)에서 **기다린다**(실패 아님). `--smoke` = 작은 호출 1건 선행, 실패면 본 호출 없이 exit 1.
- **① 보강**: 쓰기 모드인데 `--expect-file`·`--expect-commit` 이 없으면 시작 경고(막지 않는다).
- 실호출: smoke 통과·실패(가짜 모델 → 본 호출 안 감, exit 1) · 첫 사용 경고 · %p 기록. 자체 점검 433 단언.

## 2026-11-14 — grok 한도 화면 복구 · grok·agy 웹 조사 증거(web_trace)
- **grok `--quota` UI_CHANGED 수정**: 홍보 팝업도 `role=dialog` 라 첫 dialog 만 읽어 사용량 창을 놓쳤다 → 모든 dialog 중 사용량 창을 고른다(`browser/grok_web.mjs`). 연속 3/3 성공, `--quota` 에 남음 21% 표시.
- **웹 조사 증명**: grok `--output-format streaming-json` · agy `stream-json` 으로 받고 `extract_response.fold_stream` 이 옛 단일 JSON 으로 접는다. 웹 도구 호출(셸 `curl` 포함)을 `web_trace` 로 summary.json 에 남기고, `--web` 이면 끝에 `🌐`/`⚠️ 0건` 을 띄운다. 실호출: grok web_fetch 1·검색 2 · agy curl 1. 일반 호출 회귀 없음.
- 자체 점검: extract 36 · fanout 423 단언.

## 2026-11-13 · 맹검 실험으로 재현한 함정 일괄 수정 + 한 장 안내 (사용자 지시 「전체 수정 · 정보 없는 에이전트로 재현」, 2.43.0 유지)
- 방법: 정보 없는 에이전트 3명(haiku 2 · sonnet 1)에게 도구 경로와 과업만 주고 결과를 스스로 확인하게 했다(호출 15건). 사고 목록은 주지 않았다.
- 재현·수정:
  1. **grok 헤드리스가 쓰기·웹 가져오기를 전부 거절**(`permission required … cannot ask for approval` → cancelled). 도구를 준 모드면 `--always-approve` + 샌드박스를 **짝으로** 붙인다(샌드박스가 없던 isolated 에도 `workspace`). 카나리(홈 아래): project 쓰기 ✅ · 폴더 밖 차단 ✅ · readonly-project 쓰기 차단 ✅ · 웹 페이지 가져오기 ✅. ⚠️ `/tmp` 아래 카나리는 grok 이 원래 못 막는 자리라 무효였다.
  2. **codex isolated 가 읽기 전용**이라 파일을 못 쓰고 exit 0 → 도구+작업 폴더면 `workspace-write`.
  3. **산출이 없어도 「성공」** → `--expect-file`(없으면 exit 1) · `--expect-commit`(HEAD 그대로면 exit 1). 쓸 수 없는 모드·git 워크트리 커밋은 **호출 전 거절**. 워크트리 커밋은 codex 가 쓰기 폴더의 `.git` 을 잠가 범위를 넓혀도 안 됨(넓히면 본 작업 트리까지 써졌다 — 기각).
  4. **시간 초과 뒤 처음부터 재시도**(한도 소모, 1초 남은 재시도) → 기본 무재시도(`--retry-timeouts` 로 켬), 남은 시간이 짧으면 재시도 중단.
  5. **세션 ID 가 비밀처럼 가려져** 경로가 `***CLAUDE_CODE_SESSION_ID***` 로 깨짐 → 가림 예외(하위 환경에서는 여전히 뺀다).
  6. 시작 알림이 `--effort` 를 무시하고 설정 기본 노력을 찍음 → 수정.
- 문서: `QUICKSTART.md` 한 장(할 일별 모드 · 벤더×모드 표 · 기본 모델 · 시간 · 결과 확인). 표는 8조합 실호출로 확인(isolated 4벤더 ✅ · project claude·grok·codex ✅ · agy 거절).
- 버그 아님: 대장 비용은 `usd` 열에 있다(요약은 `estimated_cost_usd`) — 이름 차이를 안내에 적었다.
- 남음: grok·agy 웹 조사의 실제 페이지 열람은 원자료로 증명 못 할 때가 있다 · grok `--quota` 사용량 화면 `UI_CHANGED`.
- **2차 맹검**(정보 없는 haiku 2명 · 10과업)에서 남은 함정 셋도 고쳤다: ① 여러 벤더 isolated 가 임시 폴더 **하나**를 공유해 grok 이 codex 의 파일을 덮어씀 → 벤더별 폴더(`<tmp>/<벤더>`) ② isolated 산출이 `--out` 에 없음 → `--out/files/<벤더>/` 로 복사 ③ 워크트리에서 「고치고 커밋」이 파일만 바뀌고 끝 줄이 성공처럼 보임 → 커밋 안 된 변경이 남으면 🔴 + 판정 「커밋 안 됨(워크트리)」. 시작 경고 「최대 3회 재시도」 문구도 실제 동작(무재시도)에 맞췄다. 3벤더 동시 isolated 실호출로 확인(각자 answer.txt · 복사본 3개).
- 검증: 자체 점검 423단언.

## 2026-11-13 · 옛 세대 기본 모델 교체 + 사다리 하위·밖 칸 경고 (사용자 지시, 2.43.0 유지)
- 문제: `call_defaults` 의 codex 기본이 사다리에 없는 `gpt-5.6-sol`(`gpt-6-sol` 대비 2배 단가)이라 `--model` 을 빼면 조용히 그쪽으로 갔다(kbo-sim 사고). claude·agy 기본도 옛 세대.
- 기본값 → 사다리 칸으로: codex `gpt-6.1-terra·medium` · claude `claude-haiku-5-5·high`(sonnet 5.5 medium 은 -3 레벨 5번뿐이라 경고에 걸려 뺐다) · agy `gemini-4-argon·low` · grok `grok-4.6·low`(medium 칸이 사다리에 없음). 네 개 실호출 통과.
- 경고: `seats.ladder_warning` — 요청(또는 기본) 칸이 사다리에 없거나 `LADDER_WARN_SEAT`(=4)번 이하면 **무조건** 시작에 `🪜` 한 줄 + `LADDER.md`·`MODEL_CHOICE.md` 정독 링크. 막지는 않는다. `--tier` 자리는 대상 아님. `ladder.tsv` 를 읽어 사다리가 갱신되면 자동으로 맞춰진다.
- 신모델: agy `gemini-4-hydrogen` 열림 확인(low·medium·high 실호출, xhigh 는 화이트리스트가 막아 미확인) → models.json 등재(좌표없음). 사다리 측정은 `<주소>` 에 요청.
- 🔴 같은 날 audit 정정 반영: `ladder.tsv` 는 레벨별 **상위 1~5자리만**이라 「사다리에 없다」를 「측정 안 됨」으로 읽으면 틀린다(Grok 4.7 은 r15 에 6칸 측정). `relevel.tsv`(측정 전체 527칸, 최신 회차 자동 탐색)를 함께 읽어 문구를 셋으로 가른다 — 하위 순위 · 측정은 됐지만 상위 5자리 밖 · 측정 기록 없음. `canon_model` 이 모르는 변형 이름을 잘라(`gemini-4-hydrogen`→`gemini 4`) 다른 모델 칸과 맞던 것도 막았다.
- 검증: 자체 점검 418단언(기본값이 사다리 칸인지·경고·정독 링크·세 갈래 문구·가짜 일치 회귀 단언 포함).

## 2026-11-13 · 시작 시 알림 3종 — 장시간 codex 과업이 조용히 재시작되던 사고 (<주소> 사고 보고, 2.43.0 유지·동작 불변)
- 사고: `--deadline 14400` 을 줬는데 한 시도가 2400초에서 끊기고 처음부터 재시도 4건, stdout 이 비어 「진행 중」과 「재시작」을 못 가름 · `--model` 생략 시 최상위 기본 모델로 돎(경고는 끝난 뒤 요약에만) · 워크트리 project-dir 에서 커밋 실패.
- ① 시도마다 stderr 한 줄(`▶ 시도 n/N · 한 시도 상한 · 벽시계 남은`, 실패 시 `✖ …경과·사유`) ② `--deadline` 이 한 시도 상한보다 크면 시작 때 경고(deadline 은 **총** 상한이고, 한 시도 상한은 모델별 표가 정하며 `--timeout` 도 못 넘긴다) ③ `--model` 없으면 시작 때 설정 기본값 모델·노력을 한 줄로 알림 ④ project 모드에서 project-dir 이 git 워크트리면 「파일은 고치되 커밋은 못 한다」를 호출 전에 경고(`worktree_gitdir_note`).
- 안 한 것: 워크트리 gitdir 를 쓰기 허용에 넣는 것 — 본 저장소 `.git` 쓰기 권한은 설계 결정이라 team-infra 에 올렸다. 시도 상한을 deadline 에 맞춰 늘리는 것도 안 했다(「느리지만 수렴」과 「비수렴」이 섞인다 — limits.json 근거).
- 검증: 자체 점검 413단언 · 실호출에서 ①②③ 줄 출력 확인. ④ 는 실제 워크트리로 단위 확인(일반 저장소엔 None).

## 2026-11-12 · 수정 — codex `--allow-net` 이 isolated 에서 조용히 무시되던 가짜 성공 (brain-ops 발견·team-infra 지시, 2.43.0 유지)
- 증상: `--vendor codex --write-mode isolated --allow-net` → 요약 `network:true`, 실제 `curl example.com` exit 6(DNS 실패)·게시판 주소 exit 7.
- 원인: `vendors.build_command` 의 codex 갈래가 `sandbox=True`(project·readonly-project)일 때만 `workspace-write`+`network_access=true` 를 붙였다. isolated 는 `sandbox=False` 라 명령줄에 아무것도 안 붙었다(`-c` 키 자체는 0.167.0-alpha.3.2 에서 정상 — `codex sandbox`·`exec` 직접 시험 200).
- 수정: ① `elif sandbox or net` ② 요청했는데 명령줄에 없으면 `ValueError` ③ `vendors.codex_net_probe()` — codex+`--allow-net` 이면 호출 전 `codex sandbox` 로 curl 카나리(토큰 0), 안 열리면 `p.error` 로 멈춘다 ④ 회귀 단언 2개(409단언 통과).
- 검증: fanout 실호출 isolated+`--allow-net` → 카나리 통과·`curl example.com` → 200. 영향 호출: mmi 대장 codex `network:true` 4건 `<주소>`(+내 시험 1건) — brain-ops 에만 편지.
- 한계: 게시판 Tailscale 주소 접속은 수정 뒤 미시험(brain-ops 가 확인).

## 2026-11-07 · 수정 — mmi 에서 codex 호출이 `MCP 목록을 못 읽어` 로 죽던 결함 (<주소> 통지, 2.43.0 유지)
- 원인: `CODEX_DISABLE` 의 `mcp_servers.computer-use.enabled=false` 가 설정에 없는 서버를 transport 없는 빈 항목으로 만들어 `codex mcp list` 가 `invalid transport` 로 실패(mmi 설정엔 `computer-use` 섹션이 없다).
- 수정: 목록 조회와 실호출 모두 `CODEX_DISABLE_PLUGINS`(플러그인 항목만) 를 쓰고, 서버는 목록에 **있는 것만** 이름으로 끈다. mba 자체 점검 407단언 통과·싼 호출 1건 통과. **mmi 실측은 resource@mmi 확인 대기.**

## 2026-11-08 · `--quota` codex 「창 소진 + 크레딧 잔액」을 🔴 차단으로 오독하던 표시 수정 (2.43.0 유지 — 출력 문구만 바뀜)

team-hobby 편지(사용자 지적 ×2): `🔴 codex · weekly: 남음 0%` 와 `codex · 크레딧 · 잔액 54,082` 가 같은 출력에 있는데 크레딧 줄은 기호가 없어 읽는 쪽이 「소진·차단」으로 판정, 사다리 1번을 건너뛰었다. 배선팀 자신도 같은 오독을 했다(11/8 meta·mailroom 답신에 「codex 위주 배정은 위험」). 고침(`quota.py`·`fanout.py`): ① 주간/5h 창이 소진이고 크레딧 잔액 > 0 이면 그 칸을 🟡 「주간 창 소진 · 크레딧으로 사용 가능(잔액 N)」 한 줄로 합쳐 표시(`credit_covered`) ② 호출 전 경고도 「실패할 것이다」 대신 🟡 「크레딧으로 호출된다 — 차단 아님」 ③ `--quota` 끝에 「codex: 사용 가능 / 차단」 한 줄(`fmt_codex_verdict`) — 크레딧도 0 일 때만 🔴 차단. 검증: `quota --self-test` 69단언(창 0%+크레딧 → 🟡·사용 가능, 크레딧 0 → 🔴·차단 포함) · `fanout --self-test` 407 통과 · mmi 실물 `--quota` 에서 🟡·「사용 가능」 출력 확인. 실증: 창 0% 상태에서 mmi 싼 호출이 성공했고(종료 0, 응답 「OK」) 크레딧 잔액이 호출마다 줄었다(54,703 → 54,242, 다른 호출자와 섞인 값). 한계: 크레딧 잔액은 「마지막 호출 기록」 기준 스냅숏이라 몇 분 낡을 수 있다.

## 2026-11-08 · codex MCP 끄기 오버라이드가 mmi 에서 죽던 결함 — 확인·종결 (2.43.0 유지 — 계약 변경 없음)

resource@mmi 통지(261107): `CODEX_DISABLE` 의 `mcp_servers.computer-use.enabled=false` 가 설정에 **없는** 서버를 transport 없는 빈 항목으로 만들어 `codex mcp list` 가 `invalid transport` 로 죽고, `codex_mcp_off_overrides` 가 거절해 mmi 의 codex 호출이 전부 막혔다. 수정은 이미 `vendors.py` 에 들어 있었다(11/7 18:32 수정 — 작성자·변경 이력은 이 항목 전에 CHANGELOG 에 없었다): `mcp_servers.*` 항목을 `CODEX_DISABLE_PLUGINS` 로 걷어내 `mcp list` 조회에는 플러그인 끄기만 쓰고, 서버는 **목록에 실제로 있는 것만** 이름으로 끈다(`vendors.py:497~547`). 이 항목은 그 사후 기록이다.
- 검증(mmi · 맥미니 · arm64 · codex 0.167.0-alpha.3.2): `--self-test` 통과(seats 8 · vendors 88 · fanout 407). 실물 codex 로 `codex_mcp_off_overrides` → 서버 3개(`codex_app`·`cua_repl`·`node_repl`)만 끔 · 존재하지 않는 `computer-use` 항목은 만들지 않음. 싼 호출 1건(`codex gpt-6.1-terra low`, caller `<주소>`) → 종료 0 · 응답 「OK」 · `summary.json` 생성 · 원장에 `host: 맥미니` 기록.
- ⚠️ 같은 호출에서 codex 주간 한도가 **소진(남음 0%, 리셋 2026-11-11 12:55 KST)** 으로 표시됐다 — 호출은 통과했으나 이후 codex 시험은 리셋 뒤로 미룬다.
- 미검증: 수정 전후 diff 자체는 이력이 없어 대조하지 못했다(위는 현재 코드의 동작 검증).

## 2026-11-06 · 관찰 — claude-haiku-5-5 max 가 1800초 상한에 걸림 (<주소> 통지, 미해결)

`claude · claude-haiku-5-5 · max · readonly-project` 3건이 「벽시계 상한 1800초 도달」(마감초과, 출력 0B·usage 비어 있음)로 끝났다. 같은 배치의 다른 6건은 정상, 같은 프롬프트를 xhigh 로 부르면 8분 안에 끝났다. 원인 미조사 — `max` 칸의 생각 시간이 길어지는지, 재시도 3회가 상한 1800초를 나눠 쓰는지는 모른다. 자료: `Report/_reviews/261106_cvpr7_work/out/S3_U{3,5,7}_hk/summary.json`. 임시 회피: 긴 프롬프트는 haiku-5-5 를 xhigh 이하로 부른다.

## 2026-11-06 · 5벤더 모델 목록 점검 — 3칸 차단·`gpt-reserve` 발견 (2.43.0 유지 — 계약 변경 없음)

`models_check` + 벤더 목록·실호출로 5벤더를 대조했다. **agy**·**grok** 은 표와 일치(`gemini-4-carbon` 은 agy 목록에 없고 실호출도 거절 — 접근 제한 발표 단계). **mimo**: `/v1/models` 에서 `mimo-v2.5`·`mimo-v2.5-pro` 가 사라졌다 → `_차단` 표시(남은 대화 모델 v2.6-pro·v2.6-flash). **codex**: `gpt-5.5` 는 ChatGPT 계정에서 거절 → `_차단`; 목록 캐시에 우리 표에 없는 `gpt-reserve`(실호출 통과, 정체·노력 칸 미확인)·`codex-auto-review` 가 있다 — 등재 보류, 측정 요구함. **claude**: `claude-haiku-4-5`·`claude-opus-4-8` 실호출 통과(변동 없음). `scripts/models_check.py` mimo 대조가 `_차단` 칸을 다시 세지 않도록 고쳤다(agy 와 같은 규칙).

## 2026-11-01 · 기기 간 원장 합본 읽기 `src/ledger_share.py` (2.43.0 유지 — 계약 변경 없음)

mmi 도입 대비(team-infra 편지). 기기마다 자기 원장만 쓰고, `export` 가 최근 14일을 **시간별 요약**(호출자·벤더·모델·노력·오류 여부별 호출수·토큰·$)으로 `ledger_share/<기기>.jsonl` 에 내보낸다. 원본 14일치가 107MB 라 못 싣고 요약은 약 0.4MB. `round_cost`·`desk_usage`·`shadow_usage`·`ledger.py` 는 이 기기 원장 + 다른 기기 요약을 합쳐 읽는다(요약은 읽을 때 호출 n 줄로 되풀어 호출수·합계가 그대로). 실측 대조: 원본과 되푼 결과가 95개 (호출자, 벤더) 조합에서 호출수·$·입력토큰 전부 일치. 잔량은 합본하지 않는다(`--quota` 실조회). 다른 기기분은 시간 단위 해상도다. 내보내기는 기기별로 사람이 돌린다: `python3 src/ledger_share.py export`.

## 2026-11-01 · quota claude 조회 제한시간 150초·1회 재시도 (2.43.0 유지)

`claude /usage` 가 다른 호출과 겹치면 60초를 넘겨 빈 출력이 왔고 「형식 변경」으로 오표시됐다(team-infra 편지). 제한시간을 늘리고 한 번 다시 묻고, 실패 사유(시간초과/형식)를 구분해 적는다. 조회 자체는 한가할 때 31초.

## 2026-10-31 · fanout 사용성 개선 (2.43.0)

경고 원문을 끝에 다시 보이고 결과 JSON에 보존하며 종료 기록을 추가했다. 무시되는 명시 인자를 경고하고 사고 패턴 팁과 도움말·README를 보완했다. codex 가 없는 호출에서 거짓 `codex MCP` 안내를 제거했다. grok 읽기 전용 프로젝트 안내를 실제 `--sandbox read-only` 및 커널 격리 시 `--sandbox off` 에 맞게 정정했다. 완료 기록 실패가 종료 코드를 바꾸지 않으며 완료 JSON 은 원자적으로 교체한다.

## 2026-10-25 · codex 초기화 공지 상시 감시 `scripts/codex_reset_watch.py` + 공지 분류기 보강 (2.42.0 유지)

사용자 지적: 공지를 읽는 도구가 상시로 안 켜져 있어 사용자가 말해야만 알았다. 원인 둘: ① 공지 읽기는 **fanout 이 불릴 때만** 돈다 ② 🔴 글 형식이 바뀌면(「Day 20/ Rest and reset」·「that's a reset!」·시각 답글 「By midnight PST」) `classify_reset_post` 가 놓쳤다 — 10/23·10/25 예고가 「임박」으로 안 떴다. 고침: 분류기에 Day 글 패턴·예고 타래의 시각 답글 추가(quota 자체 테스트 64단언). 새 `codex_reset_watch.py`: 피드 갱신 → 상태 판정 → 예고 글에서 도착 기한(서부→한국 시각) → 최신 주간 잔량·버려질 금액 추정 → `~/.brain_runs/codex_reset_alert.json` → 상태가 바뀔 때만 macOS 알림(예고 · 기한 60분 전 · 완료). 한 번 돌고 끝난다(상주 아님). 🔴 **문구 변주 대비(사용자 지적 261025: 형식이 매번 바뀌면 정규식 보강은 해결이 아니다)**: 공지 문구는 거의 매번 달랐다(「Reset」「Le limit reset」「and reset. Enjoy」「it's reset day today」「that's a reset!」「Rest and reset」) — 고정된 건 「Day N/」 접두뿐. 그래서 상태는 ① 추적기가 문구와 무관하게 분류한 `events`(+운영자 관측 `reset_observed`) ② 문구 정규식 ③ 우리 잔량 기록(창 시작 점프) 중 어느 하나라도 잡으면 올리고(미탐이 비싸다), ④ 분류 못 해도 새 「Day N/」 글은 「문구 확인」으로 한 번 알리며 ⑤ 피드가 1시간 넘게 안 받히면 「눈멀음」을 알린다. 자체 테스트 20단언(미지의 문구 시험 포함). 알림은 사용자에게만 — 팀장·세션 자동 발송 없음. 30분마다 돌릴 launchd 정의는 `scripts/launchd/com.brain.codex-reset-watch.plist` — **설치는 사용자 승인 후**(`launchctl bootstrap`).

## 2026-10-23 · 측정 도구 감사(Opus 5.5 high) 반영 1차 (2.42.0 유지)

감사 원문 `findings/audit_shadow_261023/out/opus_high/claude.txt`(확정 9건). 고친 것: ① `shadow_usage` codex 단가 구간(272K)을 **요청 1건** 단위로 판정(세션 누적으로 고르면 최대 2배 과대) ② claude 날짜를 UTC→로컬 ③ `codex_pace` 리셋 시각이 지난 낡은 잔량이면 경고 안 함 ④ `round_cost` 토큰 있는 오류 행 포함 ⑤ 🔴 `shadow_compare._ts` 가 대장 시각 `+0900`(콜론 없음)을 python3.9 에서 못 읽어 `round_cost` 가 대장 행을 전부 버리던 것(team-codec 보고). 미수정: 포크 세션 중복(requestId 전역화), fanout 자식 분류(project 모드 cwd), 서브에이전트 직원 귀속, 대장 폴백, **fanout 본체 usd 의 구간 판정(공유 도구라 별도 결정)**. 이전에 낸 codex 비용·그림자 비중 수치는 구간 판정 때문에 과대일 수 있다 — 재측정 필요.

## 2026-10-22 · 라운드 비용 `scripts/round_cost.py` 신설 · `shadow_compare` 직원 이름 시점별 (2.42.0 유지)

team-codec 요청(편지 261022_team-codec-to-multivendor-wiring_round-token-cost-measure). 직접 대화(직원 = 세션 `agent-name`)와 대장(직원 = `caller`)을 합쳐 직원별·모델별 토큰 4유형·$와 claude 대 codex 비중을 낸다. 🔴 `shadow_compare.scan` 이 파일 전체에 마지막 이름을 씌우던 것을 **기록 시점의 이름**으로 고쳤다(한 세션 파일에 tabcodec→progcodec 로 바뀐 실측). 독립 스크립트 — 계약·버전 변경 없음.

## 2026-10-22 · 그림자 정책 전후 비교 `scripts/shadow_compare.py` 신설 (2.42.0 유지)

`<주소>` 요청(편지 261022_meta-to-multivendor-wiring_shadow-before-after). `--cut 라벨=시각` 을 여러 개 받아 구간을 나누고 직원(세션 에이전트 이름)·모델별로 $·$/일·토큰 4유형·문맥 크기(중앙·90%)·사람 턴·비사람 기상·압축 사건(`compact_boundary`)을 나란히 낸다. fanout 자식은 작업 디렉터리로 제외(261021 정정 반영). 독립 스크립트라 계약·버전 변경 없음.

## 2026-10-21 · codex 페이스 경고 (2.42.0)

`quota.codex_pace`·`fmt_codex_pace` 를 추가해 `--quota` 와 codex 호출 로그에 창 시작 후 일수·사용 %를 띄우고, 3일 주기 목표보다 15%p 넘게 뒤처지면 경고한다(공지 없는 초기화 대비). 문구에 「배정의 75% 이상 codex」(사용자 지시 261021)를 넣었다. quota 자체 시험 58단언 통과. [계약](TOOL_CONTRACT.md) 2.42.0, `versions/v2.42.0/` 사본.

## 2026-10-20 · 그림자 호출 측정 도구 `scripts/shadow_usage.py` 신설 (2.41.0 유지)

fanout 대장에 안 잡히는 직접 대화(claude 데스크톱·codex 앱/VS Code/서브에이전트) 사용량을 세션 기록에서 환산한다. `--json` 으로 기기별 결과를 저장하고 `--merge` 로 합산하므로 mbp 등 다른 기기에서 별도 에이전트가 돌려 모을 수 있다. mba 10/13~10/20: claude 그림자 $1,785(89%), codex $506(28%). codex fanout 기록파일 합계는 대장과 약 1% 안에서 일치했다. 계약·버전 변경 없음(독립 스크립트), README §그림자 호출 추가.

## 2026-10-20 · 대장 오류 갈래 자체 시험 회귀 수정 (2.41.0 유지)

`annotate_cost` 에 취소 우선 분기를 넣은 뒤 예전 소스 문자열을 요구하던 단언이 실패했다. 문자열 검사 대신 실제 대장 출력 8사례(정상·타임아웃·마감초과·한도·속도·기타·grok 구조화 취소·타 벤더 비취소)를 검사한다. 외부 호출 없이 8사례 통과. `python3 src/fanout.py --self-test` 는 기존 커널 카나리에서 중단되어 뒤쪽 새 단언은 별도 실행으로 검증했다. 계약·버전 유지, `versions/v2.41.0/` 사본 갱신.

## 2026-10-20 · Sol 6.1 max 검토 6건 반영 (2.41.0 유지)

grok 구조화 취소만 재시도를 중단하도록 좁히고 별도 연결 오류·429 가 있어도 취소 상태·진단을 보존한다. 타 벤더 오류의 취소 인용은 재시도를 막지 않는다. caller·벤더·prompt_hash·실제 옵션 지문별 최근 두 결과와 대장 오프셋을 `cancel_index.json` 에 저장해 추가 행만 읽는다. 깨진 UTF-8 행과 보조 경고 실패가 호출을 막지 않게 했다. grok 잔량 오류는 사유 코드로 치환하거나 비밀값 마스킹 후 160자로 축약한다.

외부 벤더 호출 없이 회귀 시험을 추가했다. arm64 로 vendors 88개·quota 52개 단언, extract_response 29개 단언과 취소 회귀 시험, doc_check 13종이 통과했다. 전체 fanout 은 기존 정상 프로필 커널 카나리 단언에서 멈췄고 그 앞의 다른 실패는 수정 후 재실행에서 없었다. [계약 검토 반영](TOOL_CONTRACT.md#검토-반영)과 `versions/v2.41.0/` 사본을 갱신했다.

## 2026-10-20 · grok cancelled 진단·기본 하위 에이전트 끔 (2.41.0)

grok 에 `--no-subagents` 를 기본으로 붙이고 `--grok-subagents` 로 호출별 해제한다. cancelled 는 새 `취소` 갈래로 즉시 반환하며 조건·thought·처방을 오류 아래에 출력한다. 대장 프롬프트 해시와 연속 두 번 취소 경고, 사다리 다음 칸 제안, Node 부재 이유 보존을 추가했다. [계약](TOOL_CONTRACT.md#2410--261020--grok-하위-에이전트-기본-끔--cancelled-진단)과 [v2.41.0 사본](versions/v2.41.0/)에 반영했다.

vendors·quota 및 새 cancelled 회귀 시험은 통과했다. 전체 fanout 시험은 기존 커널 샌드박스 카나리에서 실패했다. CR 원 프롬프트를 찾아 기본 끔 실호출 2회를 시도했으나 grok 세션 생성 권한에서 막혔다(`FS_PERMISSION_DENIED`). 켬 비교는 같은 차단 때문에 실행하지 않았다. 하위 에이전트 생성이 cancelled 의 원인인지는 미검증이다. [재현·시험 출력](findings/raw/grok_cancelled_261020/RESULTS.md).

## 2026-10-19 · 보안 검토 8건 반영 (2.40.0 유지)

기존 MCP 이름 예외를 제거하고 공식 문서 URL·전송을 확인한다. 격리 브라우저는 우리 서버 경로를 `brain_browser` 로 넣는다. MCP 목록 조회 실패는 호출을 거절한다. 비밀 환경 이름과 자격증명 URL 검사를 확대하고 벤더별 인증 키 분리를 확인했다. 결과 수집 직후 화면·파일·대장 공통으로 원문·URL 인코딩·base64 값을 가린다(8자 미만은 오탐 방지로 제외).

공개 유니캐스트 주소와 시스템 임시 프로필만 허용한다. 스크린샷은 프로필 밖 서버 전용 폴더의 고정 FD 에 `O_EXCL|O_NOFOLLOW` 로 생성하며 쓰기 직전 realpath·inode 를 재확인한다. Node 는 파일 경로에 직접 쓰지 않는다. 합성 MCP·환경·비밀값 및 URL·DNS·프로필·기존 파일·심볼릭 링크·폴더 교체 회귀 시험을 추가했다. [계약 2.40.0 보안 검토 반영](TOOL_CONTRACT.md#보안-검토-반영)과 [버전 사본](versions/v2.40.0/)을 갱신했다.

로컬 검증: `browser_server.py --self-test`·`scripts/mcp_check.py` 통과. `fanout.py --self-test` 는 수집 경계 가리기 시험을 통과한 뒤 기존 커널 카나리에서 `커널 카나리가 정상 프로필을 떨어뜨린다` 로 실패했다. 기준은 유지했다. 실제 Chrome·외부 연결은 이 수정에서 미검증이다.

## 2026-10-19 · 격리 브라우저·MCP 통합 + 시인성 (2.40.0)

`--browser` 별칭·상충 거절·agy 거절, 실제 `tools/list` 대조, Node 경로 조회를 통합했다. 기존 경고·caller·429 경로를 조사해 호출당 하나·호출자별 하루 한 번 팁을 연결했다(`BRAIN_NO_TIPS=1`, 상태 잠금). 로그 요약과 README/도움말 5가지 안내를 추가하고 [v2.40.0 사본](versions/v2.40.0/)을 남겼다. 새 팁은 초기화 공지를 반복하지 않는다.

실행 제한(측정: <host>.local · 261019 · arm64 Python): Node 직접 호출에서 로컬·file URL 은 거절됐다. Playwright 는 있지만 Chrome 은 시작 직후 `SIGABRT` 로 종료돼 `Example Domain` 제목은 미검증이다. 전체 `--self-test` 는 기존 커널 카나리의 허용 폴더 쓰기에서 실패했다(`sandbox-exec: sandbox_apply: Operation not permitted`, 종료 71). 이 기준은 유지했다. 환경 밖 재검증: `node src/browser/agent_web.mjs --profile-dir <임시> open https://example.com`, `python3 src/fanout.py --self-test`.

## 2026-10-19 · 🔴🔴 키 유출 수리 (2.39.1)

desk 급함(261019_006). 원인 둘: 9/18 `env` 출력이 raw 에(환경 차단 전) · 10/5~14 `cua_repl` 로 Chrome 탭 제목(KIS 시크릿)이 raw 에(우리 차단 목록 누락). codex MCP 전부 끄기 · raw 저장 전 키 값 가리기 · 키 이름 규칙 확대. 실측 0건.

## 2026-10-18 · codex 비정기 초기화 공지 신호 (2.39.0)

사용자 요청 — 한 달 10회 초기화 중 9회가 기습. 조사(codex Luna 6 high ×2 · max ×1)로 추적기 두 곳 확인 → codex-reset.com 피드를 신호로 붙였다. codex Sol 6.1 적대 검토 8건 반영. 기억: codex 실효 잔량은 표시보다 크다.

## 2026-10-18 · agy Gemini 4 Argon 열림 (2.38.1)

사용자 공지 확인 요청. agy 1.4.0 에서 Argon 이 Pro 계정에 열렸다 — 3칸(low·medium·high) 실호출 확인, 차단 해제, 도입가 단가 등재(11/30 만료). 스모크 1회 정상($0.024).

## 2026-10-18 · 429 와 한도 분리 (2.38.0)

desk 요청(261018_002): 429 를 「한도」로 묶어 잔량 있는 codex 를 소진으로 오인. `속도` 갈래 신설, 429 자동 대기 재시도(`--rate-retry`), 대장 `rate_wait_sec`·`parallel`, `ledger.py --rate-watch`. 자체 테스트 281.

## 2026-10-16 · `--tier B0` (2.37.2)

desk 정의(261012_001)의 B0 를 선택기에 반영 — B1 행 1자리. 통계 재집계(193,431행).

## 2026-10-14 · agy 기본 모델 교체 · Gemini 4 Argon 은 Ultra 전용 (2.37.1)

사용자 지시로 Argon 을 배선하려다, **agy 에서 `gemini-3.7-flash`(우리 기본)·`3.1-pro`·`3.6-flash` 가 사라진 것**을 찾았다 — 모델 없이 부르면 실패하던 상태. 기본을 `gemini-3.8-flash` 로 바꾸고 옛 셋을 차단 표시했다. Argon 은 Antigravity 에선 Ultra 전용이라 이 계정(Pro)으로 안 열린다 — 차단 표시. 스모크: 기본 호출 정상(3.8 flash medium).

## 2026-10-12 · 🆕 `--tier` 자리 선택기 (2.37.0)

desk 요청(`261011_001`)·audit 등급표(`desk_tiers.tsv`)로 「등급 + 자리 수」 호출을 넣었다. 잔량 소진 칸은 건너뛰고 대체를 대장에 남긴다. 실측: B4 2자리 중 mimo(소진)가 haiku 5.5 로 대체·기록. 사다리 레벨판은 audit 기계용 표를 받으면 붙인다.

## 2026-10-09 · grok 읽기 전용 Docker 기기 시작 거부 대체 (2.36.1)

tfm-frontier(mbp) 보고: grok `read-only` 가 Docker 소켓 심볼릭 때문에 시작 거부 → 「실패」로만 찍혀 오진·재시도 3회. 2.32.1 부작용. 분류(`샌드박스`, 재시도 안 함) + 우리 커널 샌드박스 대체(hooks·설정 쓰기 금지). mbp 종단 확인은 남았다.

## 2026-10-09 · 🔴🔴 agy 커널 샌드박스 (2.36.0)

사용자 요청으로 agy 활용 제한을 재정의했다. 12칸 매트릭스(모드 3 × 과제 4)와 봉쇄 카나리로 **새 결함**을 찾았다: isolated agy 가 절대경로로 폴더 밖을 덮어썼다(codex 는 막힘).
agy 플래그 조합 셋(sandbox·plan+skip·프로젝트 allow)은 모두 실패했고, **macOS 커널 샌드박스**만 막았다 — 그러면서 URL·셸도 열렸다.
비판(codex Sol 6.1)·변호(agy Opus 5.5) 반영: 강등 금지·경로 축소(/tmp 닫음)·링크 카나리·매 호출 카나리. stream-json 도구 기록은 비밀 유출 문제를 먼저 풀고 다음에.

## 2026-10-09 · 🚨 초기화 긴급 · grok 잔량 모름 정리 (2.35.0)

사용자 지적 두 가지: ① 「50% 남은 벤더부터」처럼 **잔량 %에 매몰**돼 곧 초기화될 벤더를 버리는 일 ② grok 잔량을 읽기 어려워 **배정을 피하는** 일.
사용자 수정: **평소엔 일반 모드, 초기화 긴급일 때만 우위**(「4일 남았는데 우위로 삼는 건 곤란」). 24시간·버려질 양 5% 조건으로 넣었다.
첫 실측: agy Gemini 주간 65% 남음 · 6.7시간 뒤 초기화 → 긴급 1건.

## 2026-10-09 · Fable 「실효 잔량」 표시 (2.34.1)

다른 에이전트가 「claude 전체 6% · Fable 100%」를 보고 Fable 로 몰아 쓰려 했다(사용자 발견). Fable 도 전체 한도를 깎으므로 오해다. Fable 줄에 실효값(전체·세션과의 최솟값)을 붙였다. 사용자: MiMo 약관 위험(정지·키 회수)은 감수하고 계속 쓴다.

## 2026-10-09 · MiMo 잔량·갱신일 · 소진 즉시 실패 (2.34.0)

사용자가 MiMo 콘솔에 로그인했다. 실화면: Lite 월 플랜, **41억 크레딧 중 41.17억 사용(100%)**, 갱신 **2026-11-04 23:59 UTC**, 자동 갱신. 콘솔 집계 요청 1,741회 · 8,873만 토큰.
`--quota` 에 연결했고, 소진이면 호출을 막는다(전엔 429 재시도로 회당 ~3분). 시간초과 행에 요청 모델을 남긴다.
⚠️ 콘솔 문구: Token Plan 은 *대화형 코딩 도구용이며 자동화 스크립트·백엔드에는 쓸 수 없고, 위반 시 정지·키 회수될 수 있다* — 사용자에게 보고했다.

## 2026-10-09 · 🔴 대장 모델 이름표 버그 (2.33.1)

사용량 재집계 중 `claude-haiku-4-5-20251001` 970건 · $708 이 노력값까지 달린 채 나왔다 — Haiku 는 노력이 없다. 보조 Haiku 가 이름순으로 주 모델 자리를 차지한 것이었다. 비용 큰 순으로 고치고 `requested_model` 을 남긴다.
재집계(정정 반영): 전체 $4,520.78 · codex $2,378.62 · claude $1,835.07 · grok $161.17 · agy $142.85 · mimo $3.08.

## 2026-10-08 · 🆕 Haiku 5.5 · CLI 가 모르는 모델 금액 정정 (2.33.0)

`claude-haiku-5-5`(261007 출시) 등재 — 5칸 실호출, xhigh·max 에서 생각 토큰 확인. 단가 $0.10/$0.50, **프롬프트 100K 넘으면 5배**.
등재하다 **CLI 2.1.280 이 이 모델과 `sonnet-5-5` 의 단가를 모른다**(`costBasis: unknown`)는 것을 찾았다 — 대장 `sonnet-5-5` 금액이 정가의 **1.87배**였다.
이제 그 금액을 버리고 정가표로 환산한다. 환산에 1시간 캐시 단가·프롬프트 길이 기준 구간을 넣었다. 자체 테스트 267 ✅ · 스모크 1회($0.00285, CLI 는 ~$0.09).
**같은 날 CLI 2.1.294 로 올린 뒤 재확인** — 두 모델 모두 `costBasis: list`, 경고 사라짐, CLI 금액이 정가표 계산과 일치(Haiku $0.00292 · Sonnet $0.0553). 이제 벤더 금액을 그대로 쓴다. 버리는 장치는 다음 새 모델 대비로 남긴다.

## 2026-10-06 · 🔴🔴 grok 읽기 전용 봉쇄 수리 (2.32.1)

메타의 「mimo 쓰기 금지 확인 안 됨」을 확인하려고 다섯 벤더 카나리를 돌리다 **grok 이 안에 쓰는 것**을 찾았다(`workspace` 프로필은 cwd 안을 연다).
`--sandbox read-only` 로 바꿨다. codex(260910)·claude(260910)·agy(260930)에 이은 **넷째** 같은 부류다. mimo 는 막혀 있었다(확인).

## 2026-10-06 · 🪜 `--level` · `--rank` (2.32.0)

사용자 관찰 대상(레벨 합계 역전 · 레벨 안 순위 역전)을 가르려고 넣었다. 겹친 칸(`Sol 6.1 · low` 677건 등)이 어느 레벨 호출인지 대장만으로는 몰랐다. 부르는 쪽이 붙여야 쌓인다.

## 2026-10-06 · agy 자동 전환 · 비밀 환경변수 차단 · grok 최신판 · mimo mbp 차단 (2.31.0)

사용자 결정(agy A안)과 시급 핸드오프 셋을 처리했다. 스모크 + 독립 콜드스타트 에이전트(9회)로 확인 — 회귀 없음.
콜드스타트가 지적한 문구 하나(읽기 전용 배너가 agy 전환과 어긋남)는 고쳤고, 나머지 다섯은 기존 동작이라 다음으로 넘긴다
(`--out` 없으면 본문 안 보임 · 호출 n/12 가 프로세스 단위 · grok 이름 `-build` · codex `Reading additional input from stdin` · 성공 판정 `-`).

## 2026-10-06 · 🔴 codex 화면·앱 조작 도구 차단 (2.30.0)

codex 가 읽기 전용 자리에서 Computer Use 로 앱 목록을 읽고 Chrome 을 조작하려 했다(ChatGPT.app 업데이트로 물려받은 플러그인). 우리 호출에서만 끈다 — 끈 뒤 조작 도구 0회, 웹은 `web_search` 로 간다.

## 2026-10-05 · `mimo` 를 네 벤더와 같은 기능으로 (2.29.0)

모델 목록 대조(`/v1/models`) · `--web`(curl 페치) · `--mcp` · 쓰기 모드 — 전부 실측 확인. 잔량은 콘솔 화면뿐이라 `mimo_web.mjs` 를 만들었고 **사람의 1회 로그인**을 기다린다.

## 2026-10-05 · `mimo` 모델 넷 · 노력은 무시된다 (2.28.2)

사용자 질문(*"모델이 딱 둘이고 노력도 없나?"*)을 실측으로 갈랐다. **모델은 넷**(v2.5 pro·base 추가). **노력은 무시되고**, 조절되는 것은 사고 켬/끔뿐 — 끄면 **답이 틀렸다.**

## 2026-10-05 · `mimo` 금액 기준 정정 — 구독 원가 → **API 정가** (2.28.1)

사용자: *"우리는 구독액 기준으로 단가를 계산하지 않는다(타 벤더) — 미모만 지나치게 싸게 책정된다."* 맞다. 기준을 맞췄다.
MiMo 정가 Pro $0.43/$0.87 · Flash $0.14/$0.28. 입력·출력은 크레딧 환산과 거의 같았고, **캐시 읽기**만 크게 달랐다(입력과 같다고 가정 → 정가 약 1/100).

## 2026-10-05 · 🆕 **다섯째 벤더 `mimo` — Xiaomi MiMo** (2.28.0)

사용자가 Token Plan Lite($6)를 구독했다. 키(`tp-…`)는 **싱가포르 클러스터에서만** 열렸다(cn·ams 401).
claude CLI 로 붙이자 **401** — CLI 가 구독 OAuth 를 먼저 보냈다. **`--bare`**(키만 쓰는 최소 모드)로 열렸다.
공식 안내(`settings.json` 수정)는 이 기기 claude 구독 전부를 넘겨 버리므로 **호출 하나에만** 환경을 덮는다.
금액은 claude CLI 가 지은 Anthropic 단가를 버리고 **크레딧 환산**으로 적는다. 첫 호출: flash $0.00017 · pro $0.00054.

## 2026-10-05 · 🧮 **구독 환율을 이 기기의 모든 사용으로 잰다** (2.27.0)

사용자: *"나는 대부분 클로드 세션을 쓰고 아주 가끔 코덱스 앱을 쓴다 — 클로드만 보정하면 정확해질 것 같다."*
두 CLI 가 **모든 요청을 로컬에 남긴다**는 것을 확인하고 그것을 분자로 썼다(`scripts/subscription_rate.py`).
첫 판은 codex 병렬 스냅숏 흔들림에 부풀었다(72h 리셋 184회) → **창 단위 최대−최소**로 고쳤다.
첫 결과: **codex 주간 100% ≈ $574**(7일 · 3창). claude 는 스냅숏이 쌓여야 한다 — `--quota` 가 이제 조회마다 남긴다.

## 2026-10-04 · grok 리셋 직후 화면 · claude 계정 표기 (2.26.1)

grok 리셋(23:52) 5분 뒤 조회가 「화면을 못 찾았다」로 실패했다 — 쓴 게 없으면 % 칸을 안 그린다. 고쳤다.
claude 구독이 **둘**이라(사용자) `--quota` 줄에 **로그인된 계정**을 적는다.

## 2026-10-04 · 🟢 **grok 잔량을 웹 화면으로 읽는다** (2.26.0)

CLI 에는 수단이 없었다(`/usage` 를 질문으로 보낸다). **grok.com 사용량 화면**을 브라우저 채널로 읽어 `--quota`·호출 전 경고·할당 기록에 넣었다.
실측: **Grok 빌드 100% · 초기화 오늘 23:52** — 경고가 먼저 떴고 호출은 예상대로 실패했다.
덤: x86 파이썬에서 부르면 브라우저가 90초 멈췄다 → 네이티브 실행. grok CLI 가 **1.0.4 → 1.0.46** 으로 올라 있었다.

## 2026-10-04 · `--quota-rate` 리셋 드리프트 반영 (2.25.1)

사용자 지적: *"중간에 리셋이 있으면 100% 로 되는 드리프트도 감안해야 하고, 정수 % 라 표시가 안 되는 것도 있으니 큰 데이터가 쌓여야 한다."*
「처음 − 끝」을 버리고 **내려간 만큼만 더한다**(올라간 칸 = 리셋). 결론은 **데이터를 쌓은 뒤** 낸다.

## 2026-10-04 · 💵 **구독 100% 는 몇 달러어치인가** — 호출 전후 할당을 금액과 함께 남긴다 (2.25.0)

사용자 지시. 하네스 금액은 「API 정가로 치면」이고 실제로는 구독 할당이 깎이는데, **둘의 환율이 없다.**
대장에 `quota_before`·`quota_after` 를 남기고 `ledger.py --quota-rate` 로 **창 단위** 환산한다.
⚠️ 하네스 밖 사용이 금액에 안 잡혀 **하한**으로 읽어야 한다. claude 는 정수 % 라 **쌓여야** 읽힌다(오늘 2건은 0%).

## 2026-10-04 · 📊 **남은 사용량 조회·소진 경고** · agy 에 Opus 5.5·Sonnet 5.5 (2.24.0)

사용자 지시 다섯: agy 타 벤더 모델 배선 · agy 사용량 조회+경고 · 타 벤더도 · agy 한도 칸 각각 출력 · 핸드오프.

- **`fanout --quota`** — 네 벤더를 칸마다: agy **4칸**(묶음 2 × 창 2) · claude **3칸** · codex(마지막 호출 기록) · grok **조회 수단 없음**. 전부 토큰 0.
- **부르기 전 자동 경고**(10분 캐시, 그 호출에 걸리는 칸만). **막지 않는다.**
- agy: `claude-opus-5-5`·`claude-sonnet-5-5`(Anthropic) 등재, 사라진 4.6 둘 제거. 단가 비공개라 금액 「미제공」.
- ⭐ 발견: `agy -p "/usage"` 와 `claude -p "/usage"` 가 **비대화형으로도 돈다**(공식 문서는 대화형만 적는다). codex 는 세션 기록에 `rate_limits` 를 남긴다.

## 2026-09-30 · 🔴 **앱 업데이트가 codex 를 옮겼다** · `gpt-6.1-sol` 개방 (2.23.0)

`gpt-6.1-sol` 을 풀려고 사용자가 ChatGPT.app 을 올렸다(26.928, codex-cli **0.159.0**). 그랬더니 **codex 실행 파일이 사라졌다** —
`Resources/codex-cli/bin/codex` 로 옮겨졌다. 우리 하네스는 옛 자리만 알아 **모든 프로젝트의 codex 호출이 0.0초에 죽는 상태**였다. 새 자리를 먼저 찾게 고쳤다.
`gpt-6.1-sol` 5칸 열림. 기존 codex 여섯 모델 전수 회귀 통과.
⭐ 앞의 판단이 확인됐다 — *"not supported … ChatGPT account"* 는 **CLI 가 모델을 몰라서** 난 문구였다.

## 2026-09-30 · `gpt-6.1-sol` — **실재하나 지금 CLI 로는 못 부른다**(차단 등재)

260929 DevDay 출시($2/$10, 캐시읽기 $0.10). 우리 codex CLI(0.155.0-alpha.16.3)는 *"not supported when using Codex with a ChatGPT account"* 로 거절한다.
⚠️ **그 문구는 판별력이 없다** — 없는 이름(`gpt-6-banana`)에도 **똑같이** 나온다(대조군). `gpt-6-terra` 판정 때 이 문구를 「계정 문제처럼 읽힌다」고 적었는데, **어느 쪽으로도 읽을 수 없는 문구**였다.
ChatGPT.app 을 올리면 풀릴 것으로 보인다(DevDay 에 새 Codex 가 함께 나왔다) — **확인은 안 했다.**

## 2026-09-30 · 🔴 **인박스 정리 — 우리 앞에 53통, 묵은 high 19통이 쌓여 있었다** (2.22.0)

`claude-sonnet-5-5` 를 등재하다 인박스를 봤더니 **260909 부터 한 달 치**가 쌓여 있었다.
**260903 에 「결함 보고가 자체 점검보다 먼저다」라고 캐논에 제안한 것이 우리였다.** 우리가 안 지켰다.

받은 결함 보고 **11건을 고쳤다**(표는 `TOOL_CONTRACT` 2.22.0). 가장 무거운 것:

- 🔴🔴 **`agy` 가 `readonly-project` 에서 파일을 썼다**(두 팀). 카나리로 재현했다 — `REPORT.md` 생성 + 원본 덮어쓰기.
  원인은 **우리가 준 권한 우회가 plan 모드를 이긴 것**. 빼니 쓰기는 막히고 로컬 읽기는 됐다. 다만 **웹도 막혀서**,
  그 조합(`readonly-project` + `--web`)은 **호출 전에 거절하고 길을 알려준다.** 조용히 하나를 버리지 않는다.
- 🔴 **실패를 성공으로 센 것이 넷** — grok 취소 · codex 끊긴 스트림 · claude 지출 한도 · grok 402.
- 🔴 **2.13.0 에 내가 만든 미완주 탐지기가 오탐을 셋 냈다** — 긴 정상 산출 속 낱말을 잡았다. 문구 그물을 짧은 산출로 좁혔다.

⚠️ **열어 둔 것 둘**: claude 다중 메시지 유실(스트림 수집이 필요한 큰 작업) · grok 영상 업로드(브라우저 UI 변경 추정).
⚠️ **`gpt-6-sol`·`luna` 가 거절된다는 보고**(audit 260924)는 **이 기기에서 재현되지 않았다**(오늘 둘 다 OK) — 기기·CLI 차이일 수 있다.

## 2026-09-30 · `claude-sonnet-5-5` 등재 (2.21.0)

사용자가 확인한 새 모델(260928 출시). 다섯 칸 전부 실호출 · `modelUsage` 로 신원 일치. $2/$10.
⚠️ **CLI 2.1.280 이 이름을 몰라 stderr 에 `unrecognized_model` 을 찍지만 호출은 정상이다** — 서버는 안다.
경고를 실패로 읽고 벤더를 바꾸는 사고를 막으려고 README·표에 적었다. 최신 CLI 는 2.1.285.

## 2026-09-24 · `grok-4.7` · `gemini-3.8-flash` 등재 — 🔴 **대조기가 있었는데 기본 실행에서 안 돌았다** (2.20.0)

사용자 제안대로 **grok·gemini 최신 소식부터** 봤다. 둘 다 새 모델이 있었다.

| 모델 | 칸 | 단가 | 출시 |
|---|---|---|---|
| `grok-4.7` | 4 (`low`~`xhigh`) | $2/$6 — 4.6 과 같은 가격 | 260921 |
| `gemini-3.8-flash` | 3 (`xhigh` 거절) | $0.75/$3.75 도입가 → 2027 두 배 | **260902** |

둘 다 지금 CLI 로 **바로 열렸다.** `grok-5` 는 아직 없다.

### 🔴 `gemini-3.8-flash` 는 **22일 전에** 나왔다

`agy` 는 벤더 중 유일하게 **목록 명령**이 있고, 우리는 그걸 대조하는 기능을 **260902 에 만들었다.**
그런데 **`--list` 를 줘야만** 돌았고, 매일 도는 게이트는 인자 없이 불렀다 — **모양만 보고 ✅**.
**만들어 놓고 안 쓰는 검사기였다.** 호출 0회라 비용이 없으니 **기본으로 돌게** 했고, 다시 숨으면 자체 시험이 잡는다.

⚠️ 목록 명령이 **없는** 셋(codex·claude·grok)은 여전히 **소식을 봐야** 안다 — 오늘 한 방식이 그 대조기다.

## 2026-09-24 · 🔴 **`grok-4.5` 에 `xhigh` 는 없었다** — 그리고 우리 오류 요약이 그걸 가렸다 (2.19.1)

`<주소>` 보고: r15 에서 `grok-4.5 · xhigh` **23회 전부** 거절. 원문을 열어 보니
*"unknown effort level 'xhigh'; use one of: high, medium, low"*.

**두 겹이었다.**

1. **표가 틀렸다(260902 부터).** 4.6 의 네 칸을 4.5 에 **그대로 베꼈다** — 모델별로 안 쟀다. grok CLI 는 모델마다 다르게 열거한다(4.5 = 3칸, 4.6 = 4칸).
2. **오류 요약이 원인을 잘랐다.** grok 은 거절을 `{"type":"error"}` 로 주는데 **우리가 안 읽었고**, stderr 앞 300자는 **설정 경고 + 색 코드**였다. 진짜 사유가 잘려 **「원인 불명」으로 보였다.**

고침: 표 정정(호출 0회로 막음) · grok 거절 봉투 읽기 · **stderr 원인 줄을 앞으로** · 확정 오류로 분류(재시도 안 함) · `err_kind` 에 `노력` 갈래.

⭐ **4.6 xhigh 는 별개다** — 보고자가 「일괄 제거하면 안 된다」고 짚었고 맞았다. 오늘 재확인 전부 통과.
대장의 4.6 xhigh 실패 13건은 **전부 260906 하루 5~13초 즉시 실패**로, 그날 대량 호출의 한도류와 같은 모양이다.

## 2026-09-23 · **GPT-6 계열 배선** — 칸은 5.6 과 같고 **단가는 절반**이다 (2.17.0)

사용자 지시: *"우선은 GPT-5.6 과 비슷하다고 생각하고 작업한 후, 이후 차이가 생기면 고치는 방향이 안전해 보인다."*
**그 가정이 칸에 대해서는 맞았다.** 단가와 맥락창에서는 달랐다.

### ① 칸 (실측)

`gpt-6-sol`·`gpt-6-luna` 둘 다 **5칸**(`low`~`max`), `minimal` 거절 — 5.6 과 같은 모양.
`codex-cli` 0.153.4 → **0.155.0-alpha.16**.

### ② `gpt-6-terra` 는 **존재하지 않는다** — 260910 에 만든 `_차단` 이 첫 실사용을 했다

처음엔 두 갈래(계정 문제 / 등급 자체가 없음)를 못 갈라 **둘 다 적었다.** **사용자가 닫았다 — 없는 게 맞다.**
GPT-6 는 `astra`·`sol`·`luna` 셋이고 5.6 의 중간 등급이 사라졌다.
⚠️ **서버 문구가 오해를 부른다**(*"not supported when using Codex with a ChatGPT account"*) —
그대로 두면 다음 사람이 *"계정을 올리면 되나"* 를 판다. 거절 문구가 **「기다리지 말라」**고 말하게 고쳤다(2.17.1).

### ⑧ 🟢 `claude-opus-5-5` **개방** + CLI 2.1.280 전수 회귀 (2.19.0)

사용자가 `claude update` 로 **2.1.274 → 2.1.280**. 다섯 칸 전부 확인했고,
**매 칸마다 `modelUsage` 가 `claude-opus-5-5` 를 돌려줬다** — 「오류가 안 났다」가 아니라
**「그 모델이 실제로 돌았다」**까지다.

**기존 여섯 모델도 전수 대조했다**(전부 정상 · 신원 일치). CLI 가 오르면 조용히 바뀌는 것이 있다는 걸
여러 번 겪었기 때문이다(260902 agy 목록 변동 · 260910 codex `ultra`).
`claude-mythos-5-1` 은 이 계정에서 안 열려 **등재하지 않았다.**

### ⑨ 🔴 `haiku` — 「거절」이 「조용한 무시」로 바뀌었다

| | 260821 | 260923 |
|---|---|---|
| `--effort max` | 안 받는 것이 **보였다** | **오류도 경고도 없다** |

공식 문서는 이 모델이 `effort` 를 지원하지 않는다고 적는다. **통과했다고 지원하는 것이 아니다.**
⭐ **표를 0칸으로 둔 것이 오늘 값을 했다** — 지웠다면 노력이 **기록에는 남고 실제로는 안 걸리는** 상태가 됐을 것이다.

### ⑦ `claude-opus-5-5` 등재 — **차단 상태로** (2.18.0)

`Opus 5.5` 도 같은 날(260922) 나왔다. 실호출:

```
400 Claude Code 2.1.274 does not support this model;
    version 2.1.280 or newer is required. Run 'claude update'
```

**이름은 맞다.** 대조군 `claude-opus-5.5`(점 표기)는 *"It may not exist"* 로 거절된다 — **두 오류가 다르다는 것이 근거다.**

⭐ **오늘 `_차단` 이 세 번째로 쓰였다**(`gpt-6-astra` 260910 · `gpt-6-terra` · `claude-opus-5-5`).
셋 다 **호출을 태우지 않고** 사유와 해제 절차를 냈다. 만들 때 세운 목적 그대로다.

🔴 **노력 칸은 안 쟀다** — 추측해 적지 않는다. CLI 를 올린 뒤 **`--effort banana` 로 벤더가 열거하게** 한다
(260910 에 `ultra` 를 「통과했으니 지원한다」로 읽어 틀린 적이 있다).

단가는 미리 채웠다: **$4/$20** · 캐시읽기 $0.20. ⚠️ **캐시 쓰기가 두 값이다**(5분 $5 · 1시간 $8) —
CLI 가 어느 쪽인지 안 알려줘 **5분으로 적고 그 사실을 표에 남겼다.**

### ⑥ 🔴 **우리 문서가 캐논에 없는 「상한」을 만들어 내고 있었다** (2.17.2)

`gpt-6-sol` 에도 상한을 적용할지 물었더니 사용자가 되물었다 — *"상한이 정확히 어떤 의미이지? 무조건 막는다는 의미는 아니였을텐데?"*

찾아보니 **캐논에도 코드에도 없었다.** 우리 두 문서에만 있었다.
그리고 **지켜진 적이 없다** — `gpt-5.6-sol` 454건 중 `medium` 위가 **364건**(`max` 239 · `xhigh` 71 · `high` 54).

원래 뜻은 **「기본 배정 칸」**(캐논 −2, `sol · medium` $1.95)이었는데 **우리가 「상한」이라는 단어로 박았다.**
읽는 쪽에는 금지로 보인다. **사용자 확정으로 삭제했다.**

⭐ `<주소>` 가 *"캐논이 너희 사실을 베끼는 것을 그만둔다"* 고 했었다 — **반대 방향도 같다.**
**우리도 캐논의 배정을 베끼지 않는다.** 베낀 사본은 낡고, 낡은 사본이 규칙 행세를 한다.

### ③ ⭐ 단가가 **절반**이다 — 가정이 틀린 첫 자리

`gpt-6-sol` **$2/$10** (5.6-sol $4/$20) · `gpt-6-luna` **$0.10/$0.50**.
**승급이 곧 증액이 아니다.** 자체 시험에 「6-sol 이 5.6-sol 보다 비싸면 실패」를 박았다.

### ④ 🔴 맥락창 **1,050,000 토큰** — 272K 긴 구간에 실제로 닿는다

5.6 단가표에 적어 둔 *"우리 실사용은 항상 short 구간이라 경계를 넘을 일이 없다"* 가
**이 계열에는 안 통한다.** 넘으면 입력 2배·산출 1.5배다.
**조용히 계산만 하면 부르는 쪽이 「왜 비싼지」를 못 본다** → 적용될 때 알리게 했다.

### ⑤ 좌표 없는 모델 경고

`<주소>` 의 *"새 모델이 옛 모델의 자리를 물려받지 않는다"* 가 **캐논 문서에만** 있었다.
이름이 비슷해(`gpt-6-sol` ↔ `gpt-5.6-sol`) 물려받은 것처럼 읽힌다 — **호출 때 알린다.**

## 2026-09-10 · **「grok 이 파일 읽으면 죽는다」를 실측으로 갈랐다** · `gpt-6-astra` 차단 등재 (2.12.0)

사용자 지적: *"계속 실패가 반복된다면 만든 쪽 문제가 아닐까? 리드미가 있다고 그걸 모든 에이전트가 매번 읽지 않는다."* — 맞다.

### ① 보고는 사실이 아니었고, 진짜 원인은 우리 기본값이었다

`readonly-project` + 440MB 프로젝트 루트 + 파일 읽기 과업 = **5/5 완주**(45KB 프롬프트도 완주).
카나리로 재현한 실제 모양: `readonly` 가 grok 도구를 `TodoWrite` 로 묶으면 **`Bash`·`Read` 를 17번 찾아 헤매다** 포기한다.

⭐ **원장이 오히려 반대를 말한다** — 짧은 산출 비율: **grok 1.6%**(12/729)로 **4벤더 중 최저**. `claude` 15.0% · `agy` 12.3%.

🔴 **`--help` 가 네 모드 중 셋만 적고 있었고, 빠진 하나가 하필 처방(`readonly-project`)이었다.** 고쳤다.
**기본 모드는 안 바꿨다** — 근거 넷은 `README.md` §「기본 모드를 왜 안 바꾸나」.

### ② `gpt-6-astra` — 이름은 맞고 CLI 가 낡았다

서버가 400 으로 *"requires a newer version of Codex"* 를 냈다. **이름이 틀린 게 아니다.**
`_차단` 필드를 만들어 **호출 0회로 거절하되 사유·해제 절차·「바꾸지 마라」를 함께** 낸다.

### ③ 별건 — `<주소>` 의 우리 관련 보고 하나가 틀렸다

*"`--tools ""` 는 무효이고 fanout 이 그 플래그를 쓴다"* → **뒷문장이 틀렸다.** 우리는 `--tools TodoWrite` 를 쓰고,
카나리(`SECRET_CANARY_4471`)로 **실제로 막히는 것**을 확인했다.

### ⑤ 이어서 2.13.0 — **조용한 실패를 시끄럽게 만들었다** (사용자 지시)

> *"그록만 잘 고치면 되지 않는가? 조용히 에러 안 나게 하고, 우리 도구가 경고 또는 에러를 띄워주면 된다."*

두 자리에서 잡는다. **부르기 전**엔 배선 경고, **받은 뒤**엔 판정 `미완주 의심`.

🔴 **문구를 쫓지 않기로 했다.** 첫 판은 grok 이 실제로 쓴 문장들("도구가 없습니다" 등)을 목록으로 넣었는데,
**재현해 보니 회차마다 다르게 적었다**("읽을 방법이 없습니다" / "도구가 연결된 세션에서").
문구 목록은 영원히 뒤쫓게 된다 — **배선은 부르기 전에 이미 안다.** 그래서 배선으로 판정한다.

양방향 실측:

| 배선 | 결과 |
|---|---|
| `readonly` + 파일 읽기 | 🔴 경고 + 판정 **`미완주 의심`** |
| `readonly-project` + 파일 읽기 | 🟢 조용함 · 판정 `-` |

정상적으로 짧은 답(「파일이 없습니다」)은 **안 찍는다** — 오탐을 실측으로 확인했다.

### ⑥ 원장이 이제 **왜 실패했는지** 적는다

`err_kind`(마감초과·타임아웃·한도·인증·모델·권한·호출상한·실행불가·기타)·`suspect`·`verdict` 추가.
`ledger.py --by kind` 신설. ⚠️ **소급 안 된다** — 지난 1,376건은 `(기록전)`이다.

### ⑦ `gpt-6-astra` 개방

사용자가 ChatGPT.app 을 올렸다(`0.151.0-alpha.7.2` → `0.153.4`). 다섯 칸 실호출 확인. 단가도 조사해 채웠다($10/$50 — sol 의 2.5배).

### ⑧ 🔴 **`--probe` 가 자기가 갱신하려는 화이트리스트에 막혀 있었다** (2.14.0)

`<주소>` 가 *"`GPT-5.5`·`Opus 4.8` 을 `--probe` 로 확인해 달라"* 고 요청했다. 돌렸더니 **둘 다 「안 된다」**.
**믿고 「부를 수 없다」로 확정 회신하려던 참에** 직접 불러 보니 **둘 다 됐다.**

원인: `--probe` 는 하네스를 거치는데 **화이트리스트가 호출 전에 거절**하고, 그 거절은 `argparse` 라 **stderr** 로 간다.
판정은 **stdout 만** 봤고 산출 파일도 안 생긴다 → **늘** `🔴 안 된다 — 응답: ''`.

> ⭐ **「새 모델이 되는지 확인하는 도구」가 새 모델을 전부 안 된다고 답했다.** 오늘 이것으로 두 번 오판했다.

고침: `--allow-unlisted-model` 로 문턱을 넘고, **거절의 주체를 가른다**
(`⚠️ 우리 하네스가 막았다` / `🔴 벤더가 거절했다` + 벤더 원문).

### ⑨ 🔴 **정정 — `ultra` 는 노력 칸이 아니다** (오전 판단 철회)

오전에 「`ultra` 가 돌아왔다」며 codex 를 여섯 칸으로 적었다. **틀렸다. 다섯 칸으로 되돌렸다.**
`ultra` 는 통과하지만 **CLI 가 서버로 보내지 않는다** — ① 서버가 열거한 목록에 없고
② `gpt-5.5` 는 `max` 를 거절하는데 `ultra` 는 통과한다(보냈다면 같이 거절됐어야 한다).

⭐ **「통과했다」를 「지원한다」로 읽은 것**이 실수였다 — 우리가 남에게 하지 말라고 적어 둔 독법 그대로다.
✅ **확인법이 생겼다**: 일부러 틀린 값(`banana`)을 주면 **벤더가 지원 목록을 열거해 준다.**

### ⑮ 🔴🔴 **claude 도 읽기 전용 모드에서 쓰고 있었다** (2.16.0) — codex 와 뿌리가 같다

인박스를 차례로 처리하다 **같은 결함이 둘째 벤더에서** 나왔다.
`readonly-project` 가 claude 에게 `Read`·**`Write`**·**`Edit`**·`Glob`·`Grep` 를 통째로 줬다.

| 카나리 | 2.15.0 이하 | 2.16.0 |
|---|---|---|
| 폴더 **안** 쓰기 | **된다**(원본 덮어씀) | 막힘 |
| 폴더 **밖** 쓰기 | 막힘 | 막힘 |
| 읽기 | 됨 | 됨 |

⭐ **`<주소>` 의 「밖에 썼다」는 절반만 맞았다** — 밖은 막혀 있었고 **안이 열려 있었다.**
**뿌리는 하나다: 모드 이름이 「읽기 전용」인데 도구까지 좁히지 않았다.**

### ⑯ `agy` 3회 실패의 원인 — **기본 모드가 권한을 안 준다** (tokendesk 260902·260903)

`agy` 는 `allow_tools` 일 때만 `--dangerously-skip-permissions` 를 받는다.
**기본 `readonly` 는 안 준다** → 도구를 집는 순간 헤드리스가 물어볼 수 없어 **자동 거부** → **8초 0자**.

재현: `readonly` **8.7초 0자** / `isolated` **정상**. 이제 **호출 전에 경고**하고, `err_kind` 가 **`권한`** 으로 접는다.

> 🔴 **오늘 세 결함이 전부 「기본 모드 `readonly`」에서 나왔다** — grok 도구 굶주림 · agy 권한 거부 ·
> (읽기 전용 쪽은 반대로) 너무 많이 줌. **기본값이 계속 사고의 진원지다.**

### ⑰ `agy` 웹 판정 기준 (stockdesk 260829, 12일 묵음)

⚠️ **어제 만든 `raw.txt` 가 agy 에는 안 통한다** — agy 원응답에 **도구 이벤트가 없다**.
✅ 대신 **입력 토큰**이 가른다: `1+1` **13,424** vs 페이지 하나 열기 **33,033**(약 **+20K**).
🟡 정황이지 확증이 아니다. 확증이 필요하면 나머지 셋을 쓴다(`raw.txt` 에 이벤트가 남는다).

### ⑫ 🔴🔴 **`readonly-project` 가 codex 쓰기를 안 막고 있었다** (2.15.0)

`<주소>` 의 5일 묵은 `high` 를 처리하다 **더 큰 것을 찾았다.**

문서는 *"codex `-s read-only` 진짜 샌드박스"* 라고 적었다. **실물은 `workspace-write` 였다** —
`fanout` 이 `read_only` 를 세워 두고 **`build_command` 로 넘기는 한 줄이 없었다.**

카나리: 그 모드에서 codex 가 **파일을 만들고 원본을 덮어썼다**(`keep.txt` → `OVERWRITTEN`).
고친 뒤: **파일 없음 · 원본 그대로.**

⚠️ **감사·변호 자리의 기본 모드다.** 여러 팀이 이것을 믿고 원본을 맡겼다.
`<주소>` 가 260905 에 **claude** 에 대해 같은 종류를 보고했는데(미확인), **한쪽은 실물이었다.**

### ⑬ `--out` 에 벤더 원응답이 떨어진다 (stockdesk 요청 ①)

*"버리는 자리를 알려만 줘도 우리가 옵션으로 켜겠다"* — **버리는 자리는 `extract` 였다.**
텍스트만 뽑고 원문을 흘렸다. 그래서 우리가 260829 에 준 판정 기준이 **도달 불가**였다.
이제 `<벤더>.raw.txt`·`<벤더>.stderr.txt` 가 함께 떨어진다.

실제로 이렇게 보인다 — 산출 텍스트로는 절대 못 보는 것이다:

```
"command":"curl -s -m 10 https://api.github.com/zen","exit_code":6,"status":"failed"
```

그때 모델의 답은 **「오류 메시지 없음」 9자**였다.

### ⑭ 샌드박스 네트워크 — **codex 만 잠겨 있고, 켤 수 있다** (요청 ③④)

4벤더 실측: `codex` 🔴(`exit_code: 6`) · `claude`·`grok`·`agy` 🟢.
⭐ **stockdesk 가 「codex 무네트워크」로 보고한 것에서 한 걸음 더 갔다** — 설정 하나로 열린다.
`--allow-net` 신설(읽기 전용에서는 거절 + 길 안내), 산출·대장에 `network` 필드.

### ⑪ 🔴 **게이트가 거짓 실패를 냈다 — 규모가 전제를 무너뜨렸다** (2.14.1)

`--self-test` 가 *"자체 시험이 실제 대장에 썼다"* 로 죽었다. **우리는 안 썼다** —
같은 순간 `<주소>` 가 **초당 여러 건**을 부르고 있었다.

검사는 「대장 파일 크기가 그대로인가」를 봤다. **2.4.1 에서 만들 때는 하루 수십 건이라 성립했다.**
지금은 하루 3천 건이 지난다 — **전제가 규모와 함께 낡았다.**
이제 늘어난 **줄을 읽어** 우리 픽스처인지로 판정한다. 판정 함수를 떼어 **양방향 단언**을 붙였다.

### ⑩ 모델 셋 판정 (`<주소>` 요청)

| 모델 | 판정 |
|---|---|
| `claude-opus-4-8` | 🟢 5칸 등재 — `modelUsage` 로 **무엇이 돌았는지까지** 확인 |
| `gpt-5.5` | 🟢 **4칸** 등재 — `max` 없음(서버 열거). 접미 이름은 전부 거절 |
| `claude-opus-4-8-thinking` | 🔴 **없다** — 벤더가 *"It may not exist"* 로 거절 |

## 2026-09-03 · 🔴 **두 팀이 잃은 호출의 원인이 우리 버그였다** — 마감 갈래 `TypeError` 수리 (2.11.0)

수신 핸드오프 점검에서 **우리 앞으로 온 결함 보고 두 건이 미조치로 쌓여 있었다.**

| 언제 | 누가 | 무엇 |
|---|---|---|
| 260901 | `<주소>` | `--deadline` 상한 도달 시 `TypeError` · 재현 2/2 · **긴 감사 호출 2건 상실(20분×2)** |
| 260903 | `<주소>` | 같은 버그가 2.10.1 에도 살아 있음 · **13호출 중 4개 상실** |

⚠️ **260901 건은 이틀간 안 잡혔다.** 그 사이 우리는 버전을 2.5.1 → 2.10.1 로 여섯 번 올리며 다른 것을 고쳤다.
`AGENTS.md` §1.5 진입 스캔이 이 프로젝트에서 실제로는 안 돌고 있었다는 뜻이다.

### 무엇이었나

`call_with_retry` 의 벽시계 갈래**만** `attempts` 에 문자열을 넣었고, 그 뒤 `last["attempts"] = …` 가 터졌다.
**앞 시도가 낸 답까지 함께 버려졌다.** 밖에서는 「벤더가 0자를 냈다」로 보였다 —
`<주소>` 가 실제로 **벤더 실패로 오진**했고, Traceback 이 있어 겨우 갈랐다.
**멀쩡한 벤더를 교체할 뻔한 것**이 이 프로젝트가 계속 경고해 온 사고 유형이다.

### 무엇을 했나 (상세는 [TOOL_CONTRACT](TOOL_CONTRACT.md) 2.11.0)

1. **마감 초과를 결과 레코드로** 만들고, **산출이 있는 시도를 골라** 돌려준다
2. **타임아웃 조각을 회수한다** — 다만 🔴 **봉투를 산출로 위장하지 않는다**(`partial_raw` 로 분리). ⭐ `agy` 는 실패해도 usage 를 줘서 **돈이 나갔는데 대장이 0** 이던 자리가 메워진다
3. **`--timeout` 신설** — 도움말이 가리키던 플래그가 실재하지 않았다
4. **모델별 타임아웃**(`timeout_by_model`) — 상향은 **최상위 5모델만 2400초**. 일괄 상향은 안 한다
5. **회귀 시험 18개 추가**(125 → 143) — 이 갈래에는 시험이 **없었다**

### 이어서 2.11.1 — **우리가 만든 함정을 우리가 밟기 전에 막았다**

모델별 상한(2400s)을 만들자 `--timeout-watch` 의 판정이 틀어졌다 — 상한이 하나라고 가정하고 있어서
**최상위 모델이 2400초에서 죽으면 「1200초에서 죽었다」로 세어 비수렴 판정**을 냈을 것이다. 갈라 보게 고쳤다.
🔴 첫 판은 필드 이름을 틀려(`models` vs `model`) **제외가 조용히 0건**이었다 — 눈으로 보고 잡았다.

**`doc_check` ⑬ 신설** — CHANGELOG 가 계약 이력보다 낡으면 **게이트가 실패한다.** 오늘 같은 공백이 다시 생기면 그날 잡힌다.

### 실측 — 조각 회수는 **보험이지 대책이 아니다**

| 벤더 | 본문 | usage |
|---|---|---|
| `codex` | 🟡 이벤트가 끝난 만큼 | 🔴 |
| `agy` | 🔴 (봉투뿐) | 🟢 |
| `claude` · `grok` | 🔴 | 🔴 |

대책은 **쪼개기**다 — `README.md` §「오래 걸리는 일은 쪼개서 부른다」를 신설했다.
`<주소>` 는 마감을 1500→2700초로 올려도 같은 자리에서 죽었고, **8개만 요구한 호출은 성공**했다.

✅ **08-22 ~ 09-02 열이틀치를 소급 복원했다**(아래 항목들). 근거는 `TOOL_CONTRACT.md` 의 버전 이력이다 — 기억이 아니다.
   재발 방지는 `doc_check` ⑬ 이 맡는다.

## 2026-09-02 · **하루에 계약이 여섯 번 바뀐 날** — 화이트리스트 · 노력 정본표 · 하위 에이전트가 도구를 못 쓰던 것 · `agy` 개방 (2.6.0 → 2.10.1)

> ⏪ **소급 기록 (260903 작성).** 아래 08-22 ~ 09-02 항목은 **`TOOL_CONTRACT.md` 의 버전 이력에서 복원**했다 — 기억이 아니라 그날 남긴 계약 문서가 근거다. 계약을 안 바꾼 작업은 여기 안 남는다(그 부분은 복원 불가라 지어내지 않는다).

| 버전 | 무엇 |
|---|---|
| **2.6.0** | 🔴 **없는 모델을 「성공」으로 세고 있었다** — `config/models.json` 화이트리스트로 **호출 전에 거절** |
| **2.6.1** | 호출자용 대응 지침 — 실패 문구가 `README §「뭔가 이상할 때」`를 가리키게 했다 |
| **2.7.0** | 모델 × 허용 노력 **정본 표** · 🔴 모델이 **안 받는 노력**을 보내고 있었다(agy 3종이 벤더에게 거절당함) |
| **2.8.0** | 🔴 **`claude` 하위 에이전트가 아무것도 못 하고 있었다** · 호출자 집계 · 기한 검사(`deadlines.py`) |
| **2.8.1** | 🔴 **하위 에이전트가 도구를 못 쓰고 있었다** (4벤더 콜드스타트가 찾아냈다) |
| **2.9.0** | 🟢 `claude` 에 셸을 줄 수 있다 — **범위 지정**(`Bash(python3:*)`)이면 실제로 갇힌다(카나리 확인) |
| **2.10.0** | 🟢 **`agy` 개방** — `--mode plan` · 사본 없이 원본을 읽힌다 |
| **2.10.1** | `ledger --recompute` 가 「미제공」 행도 다시 잰다 · 단가 빈칸 하나 채움 |

⭐ **콜드스타트가 표적 시험보다 많이 찾았다** — 사람이 부를 때는 안 보이던 결함 넷이 여기서 나왔다.
🔴 **이날 `<주소>` 가 캐논을 재구조화했다** — *"캐논이 너희 사실을 베끼는 것을 그만둔다"*. 버전·옵션·단가의 정본은 우리 문서이고 캐논은 포인터만 둔다.

---

## 2026-09-01 · 타임아웃 900 → **1200초** (2.5.1) · 대장 집계 도구 보강

> ⏪ 소급 기록 (260903 작성).

대장 104건 근거: `grok` 실패 5건이 **전부 정확히 900.1초**인데 **성공 최대가 884초**였다 — 상한과 16초 차이.
⚠️ **이 설정 자신이 경고한 함정을 알고 올렸다**(「느리지만 수렴」과 「비수렴」은 밖에서 똑같이 보인다). 그래서 **1.33배만** 올리고 추이를 대장으로 판정하기로 했다.

🟢 **260903 판정 완료** — `ledger.py --timeout-watch`: 상향 후 115건에서 **1200초에서 죽은 것 0건**, **900~1200 구간 완주 6건**. **시간 부족이 맞았다. 유지한다.**

---

## 2026-08-31 · 🔴 **인증 실패를 성공으로 세고 있었다** + `readonly-project` 신설 (2.5.0)

> ⏪ 소급 기록 (260903 작성).

인증 실패 11건이 **전부 성공으로 집계**돼 있었다 — 벤더가 오류를 본문에 담고 종료코드 0 을 낸다.
`readonly-project` 는 **사본 없이 원본을 읽힌다**(200MB 복사 상한이 439MB 프로젝트를 막던 것을 없앴다).

---

## 2026-08-29 · 🔴 **캐시 회계 3연속 수정** (2.4.1 → 2.4.3)

> ⏪ 소급 기록 (260903 작성).

| | |
|---|---|
| **2.4.1** | 🔴 **자체 시험이 실제 대장을 더럽히고 있었다** — 가짜 4행 $2.0 |
| **2.4.2** | 🔴 **캐시 토큰을 두 번 청구** — `gpt-5.6-luna` $1.79 → $0.29 (**6.3배 과대**) |
| **2.4.3** | 🔴 **내 수정이 회귀였다** — 캐시를 일괄로 뺐는데 **부분집합인 것은 codex 뿐**이다. agy 비용이 통째로 사라졌다. `CACHE_IN_INPUT` 로 벤더별로 갈랐다 |

⚠️ **고친 것이 또 틀린 날이다.** 세 번째 수정에서야 맞았다.

---

## 2026-08-28 · **구간별 단가 · 호출 누적 대장 · 우리가 grok 을 자르고 있었다** (2.0.0 → 2.4.0)

> ⏪ 소급 기록 (260903 작성).

| 버전 | 무엇 |
|---|---|
| **2.0.0** | 🔴 **깨는 변경** — `agy` 쓰기 봉쇄 거절 · `codex` 웹 허용 |
| **2.1.0** | 못 쓰던 것 셋을 열었다 |
| **2.1.1** | 🔴 **타임아웃이 손자를 안 죽이고 있었다** — 하네스는 타임아웃을 알리는데 **벤더는 계속 돌고 있었다** |
| **2.2.0** | MCP 서버가 **끌 수 없는 웹**과 **거절 사유**를 답한다 |
| **2.3.0** | 🔴 **우리가 `grok` 의 뒷부분을 잘라내고 있었다** — `readonly` 가 도구를 `TodoWrite` 하나로 묶어 **오프로드 되읽기가 죽었다**. 내가 경고선을 25→70KB 로 올려 **정확히 실패하는 모드에서 조용하게** 만들어 뒀다 |
| **2.3.1** | 🔴 `agy` 가 틀린 금액을 찍고 있었다 — 모든 모델에 flash 단가(pro 는 **약 3배 과소**) |
| **2.4.0** | **구간별 단가**(codex 도 구간제였다 — 긴 호출에서 **2배 과소**) + **호출 누적 대장** 신설 |

---

## 2026-08-27 · **자동 추종을 끝냈다 (1.0.0)** · MCP 채널 흡수 · `brain_call_spec`

> ⏪ 소급 기록 (260903 작성).

버전 체계를 세운 날이다. **깨는 변경은 `versions/` 에 직전 버전을 남기고, 쓰는 쪽이 명시적으로 따라온다.**
`config/` 는 버전을 안 나눈다 — 단가·한도는 **바깥 세상에 대한 사실**이라 얼리면 만료된 값으로 금액을 찍는다.
같은 날 리포트 1편(`260827_…ScorelessAxes_JudgeReliability`)을 발행했다.

---

## 2026-08-25 ~ 08-26 · 버전 부여 기점 (0.1.0 → 0.4.0)

> ⏪ 소급 기록 (260903 작성). **버전은 260825 부터 시작한다** — 그 이전 35개 변경은 날짜로만 식별된다.

---

## 2026-08-22 ~ 08-24 · **계약 변경 기록 없음**

> ⏪ 소급 기록 (260903 작성). `TOOL_CONTRACT.md` 에 이 사흘의 항목이 없다.
> ⚠️ **「아무 일도 없었다」가 아니라 「복원할 근거가 없다」이다.** 지어내지 않는다.

---

## 2026-08-21 · 문서 점검 3건 처리 — README P8 · 옵션 전수표 · **VENDOR_LADDER 신설**

사용자 점검 요청(문서 완비 · 툴 옵션 · 벤더 위계 · 콜드스타트)에 답하며 빈칸 셋을 메웠다.

### ① README 가 낡아 있었다

`CHANGELOG`·`findings` 에는 260821 작업이 다 있는데 **읽는 사람이 먼저 여는 README 에 없었다.** P8 절을 신설했다(쓰기 봉쇄·effort none·확정 오류·codex 판정).

### ② 툴 옵션 셋이 어디에도 설명이 없었다

`--model` · `--project-dir` · `--retries`. **특히 `--model` 이 나빴다** — 260821 에 codex 가 그 옵션으로 함정을 밟아 가드를 넣었는데 **왜 그런지가 문서에 없었다.** [`PROJECT_PLAYBOOK`](PROJECT_PLAYBOOK.md) 에 **옵션 전수표**를 신설했다(12개 전부 · 함정 병기 · `--write-mode` 세 모드 비교). 미설명 **0건**.

### ③ ⭐ [`VENDOR_LADDER.md`](VENDOR_LADDER.md) 신설 — 정책이 아니라 **정책 후보**

볼트 사다리가 `claude`·`codex` 둘만 덮고 `grok`·`agy` 는 **칸이 없다**(260818 에 보고, 아직 open). 사용자 판단: *"정책 편집은 우리 소관이 아니지만, 우리 프로젝트 안에서 위계를 새로 정의하는 것은 위반이 아니다. 다 되면 메타에 넘기고 채택은 그쪽이 정한다."*

**⚠️ 능력 우열이 아니라 배치 가능성으로 세웠다** — `grok`·`agy` 의 벤치마크 점수를 우리가 갖고 있지 않아서다. **없는 점수를 지어내느니 잴 수 있는 축으로만** 세웠다. 다섯 축:

| 축 | 내용 |
|---|---|
| A 역할 | 하위/오케스트레이터/브라우저 — **codex 는 오케스트레이터 불가** |
| B 노력 칸 | codex 6 · claude 5 · grok 4 · agy 3 → 공통분모 셋뿐 |
| C **관측 가능성** | 무엇이 돌았는지 아나 — **agy 가 가장 약하다**(모델 보고 안 함) |
| D 쓰기 봉쇄 | **grok 만 수단이 없다** |
| E 소요 | grok 이 agy 보다 **5~16배 느리다** |

**같은 성질이 축 A 에선 단점, 축 D 에선 장점**이라는 것이 이 표의 요점이다 — codex 는 샌드박스 때문에 오케스트레이터로 못 쓰고, 같은 샌드박스 때문에 봉쇄에 제일 강하다.

[`<주소>` 에 넘겼다](../../_meta/handoffs/260821_multivendor-wiring-to-meta_vendor-ladder-candidate-four-vendors.md) — 선택지 3안을 적되 **조문은 쓰지 않았다.**

### ④ 콜드스타트 재검 — **5문항 전부 정답 + 우리 결함 발견**

폴더만 준 작업자가 함정 다섯(모델·노력 / 쓰기 봉쇄 불가 벤더 / effort none / 오케스트레이터 불가 벤더 / 재시도 예외)을 **전부 맞히고 `파일:라인` 으로 근거를 댔다**🟢.

**그리고 우리가 못 본 것을 찾았다** — `LIMIT_PATTERNS`(한도 소진)가 `DEFINITIVE_ERROR_PATTERNS` 에 없어 **재시도를 태우고 있었다.** 확인해 보니 `is_definitive()` 가 `False` 를 냈다. 고쳤고, `limit_message()` 가 만드는 **실제 문구로** 자체 테스트를 건다(접두가 바뀌면 깨지도록). fanout **48→50단언**.

⚠️ **아침에 확정 오류 목록을 만들면서 정작 한도 소진을 빠뜨렸다.** 콜드스타트가 아니었으면 다음 한도 소진 때 예산이 3배로 샜다.

## 2026-08-21 · 🔴 **쓰기 봉쇄 결함 수리** · effort 탈출구 · 확정오류 재시도 금지 · **codex 오케스트레이터 판정**

`<주소>` 수신 2건을 처리하고, 굳히기 네 항목을 완주했다. **fanout 자체 테스트 27 → 48단언.**

### ① 🔴 `readonly` 가 쓰기를 막지 못하고 있었다

**남의 프로젝트에 우리 하위 에이전트가 파일 3개를 썼고 하루 넘게 아무도 몰랐다.**

**원인**: `readonly` 는 벤더에 `cwd` 를 안 넘길 뿐이고, 하위 프로세스는 **호출자의 폴더를 그대로 물려받았다**(`opts["proc_cwd"]` 가 설정조차 안 됨). **이름이 약속하는 것과 강제력이 달랐다** — `--tools ""` 무효와 같은 부류다.

| 모드 | 조치 |
|---|---|
| `readonly` | **빈 임시 폴더에서 실행.** 쓸 곳이 없으니 쓸 것도 없다 |
| **`project`(신설)** | `--project-dir` 안에서만 쓰고 밖은 읽기. **벤더 샌드박스를 켠다** |

**벤더별 수단이 갈린다**🟢 — codex `--sandbox`(진짜 샌드박스) · agy `--sandbox` · claude `--add-dir` · **grok 없음 → 거절한다.** 보장 못 하는 것을 보장하는 척하지 않는다.

**카나리로 실제 차단을 확인했다** — 허용 폴더엔 썼고 금지 폴더는 지켜졌다. codex 가 *"쓰기 권한 범위 밖이라 거부됨"* 이라 직접 보고했다🟢. 유출 파일 3개는 **stockdesk 정본이 더 진행돼 있음을 대조한 뒤** 제거했다.

### ② `--effort none` 신설

`config` 가 *"null 이면 플래그를 주지 않는다"* 고 **약속해 놓고 CLI 에 그 길이 없었다.** `--effort` 를 안 받는 모델이 하네스로 도달 불가였다. 네 벤더 모두 플래그가 빠지는 것을 확인🟢.

### ③ 확정 오류에 재시도 금지

`is_definitive()` 로 **다시 걸어도 결과가 같은 오류**를 가른다. 실측: 같은 명령이 `attempts: 3` → **`1`**. 12회 예산에서 6회 태우던 것이 2회로 줄었다🟢.

⚠️ **판별을 좁게 잡았다** — 타임아웃·네트워크는 뺐다. 넓게 잡으면 일시적 오류를 확정으로 오인해 한 번만 시도한다.

### ④ ⭐ codex 오케스트레이터 — **미검증이 닫혔다. 결론은 "안 된다"**

260817부터 열려 있던 항목이다. 한도 재개 후 두 번 돌렸다.

**역할 수행은 잘 한다** — 문서 12개 정독 · 우리 자체 테스트 실행(48단언 통과 확인) · 하네스 명령 자력 조립. **그런데 하위 CLI 호출이 전부 실패한다** — codex 의 샌드박스가 **다른 벤더 CLI 의 `$HOME` 상태·로그 쓰기를 막는다**(`agy` 로그 · `grok` 세션 파일). `--sandbox` 를 빼도 같다(기본값이 이미 제한적).

> **codex 는 하위 에이전트로는 잘 되고 오케스트레이터로는 못 쓴다** 🟢. 원인이 규명됐으므로 미검증에서 내린다.

### 덤 — codex 가 우리 결함을 하나 더 찾았다

*"하네스의 `--model` 이 벤더별 설정이 아니라 두 벤더에 공통 적용되어, Grok 에도 잘못된 `gemini-3.7-flash` 가 전달됐습니다."* **맞다.** 다중 벤더 + 명시 모델을 **거절하는 가드**를 넣었다.

### 자체 테스트가 **상태를 단언하고 있었다**

*"codex 는 꺼져 있다"* 를 단언하던 곳이 한도 재개로 깨졌다. **상태가 아니라 구조를 검사**하도록 고쳤다(임의 벤더를 꺼 보고 실제로 빠지는지).

상세: [findings §7.15](findings/README.md). 수신 2건 `status: done`.

## 2026-08-20 · 영상-음악 작업의 **주인을 찾아 인계** — `<주소>`

사용자가 *"음악-영상 쌍 프로젝트가 이미 있었던 것 같다"* 고 해 볼트를 조사했다. **맞았다.**

| 후보 | 판정 |
|---|---|
| **`d260714_music_companion_visuals`**(별칭 `music-visuals`) | ⭐ **정확히 같은 문제 영역** — 장면 설명 → 이미지 후보 → 사람 선택 → 영상화 |
| `d260807_looplab` | 다르다 — **코드로 그리는 절차적** 루프이지 AI 생성이 아니다 |
| `d260705_classical_arranger` | 다르다 — symbolic 편곡이지 AI 음악 생성이 아니다 |

**결정적으로**, 그 프로젝트 카탈로그의 마지막 줄이 *"음악에 박자나 길이를 맞추는 작업은 **현재 범위 밖**이다"* 인데 **우리가 260820 에 정확히 그것을 했다.**

**인계 핸드오프를 보냈다** — [`<주소>` 앞](../../_meta/handoffs/260820_multivendor-wiring-to-music-visuals_grok-chain-and-music-pairing.md). 도구 4종(자체 테스트 포함) · 그록 Imagine 옵션 실측 · 사슬 기법 · **침묵하는 함정 8종** · 산출물(곡·스템·영상·뮤직비디오).

⚠️ **벤더가 다르다는 점을 인수 판단의 핵심으로 적었다** — 그쪽은 Cloudflare·Runway 정식 API 에 `$3.00` 상한이고, 우리는 구독 안 브라우저 채널이라 **약관 성격이 다르다.** 그쪽이 정식 API 를 유지하면 우리가 겪은 봇 검증 문제가 없다.

**우리가 대신 고치지 않은 것 둘**(관측만 넘김): 그 프로젝트에 `scope:` 프론트매터가 없고([[COORDINATION]] §2.4 상 **진입하는 쪽이 채운다**), 마지막 활동이 **260717** 로 한 달 넘게 멈춰 있다.

## 2026-08-20 · **4단 감사 완주** — 교차 배정이 틀린 통계를 막았다 · 핸드오프 3축 발신

`<주소>` 가 넘긴 파이프라인(작성→비판→변호→취합)에 **다벤더 배정**을 얹어 끝까지 돌렸다. 원문은 `reports/blind_artistry/audit/`.

### ⭐ 이번 회차의 결정적 사건

비판 `agy` 가 *"표준오차 보정 누락"* 을 최상위로 올리며 `SE = sd/√81` 을 처방했다. 그럴듯했다. **교차 배정된 변호 `grok` 이 기각했다** — *"81점을 iid 로 보므로 설계와 맞지 않는다(평가는 이미지에 중첩)"*.

**원자료로 재계산해 `grok` 이 옳음을 확인했다**🟢:

| | 올바른 군집 단위(프롬프트, n=3) | agy 처방(iid) |
|---|---:|---:|
| R2 SE | `0.232` | `0.084` |
| R2 `t` | **`1.41`** 비유의 | **`3.89`** 유의 |

**비판을 그대로 받았다면 리포트 결론이 틀린 통계로 뒤집혔다.** `agy` 가 자기 비판을 변호했다면 자기 공식을 방어했을 것이다 — **교차 배정이 이 효과의 조건이다.**

### 단계별 결과

| 단 | 담당 | 결과 |
|---|---|---|
| 2 비판 ×2 | `grok` · `agy` (서로 안 봄) | **14건** |
| 3 변호 ×2 | **교차** — 남의 비판을 변호 | 인정 8 · 기각 2 · 부분 4 |
| 4 취합 | **`fable`** (작성자 아님) | 채택 8 · 기각 2 · 수정채택 4 |
| 5 콜드리더 | 배경 없는 독자 | **10건** |
| 6 최종 게이트 | 메인 | 16항 통과 |

**결론은 유지됐고 귀속과 강도가 바뀌었다.** 무거운 셋: ①제목·초록이 §5 가 스스로 금지한 **"주제 단독 귀속"** 을 수행 ②잡음 잣대를 자기선호에만 미적용(**이중 잣대**) ③블라인드 설계에서 성립 못 하는 **인과 라벨**("내가 나에게 후하다").

### ⚠️ 콜드리더가 **우리가 감사 수정 중에 만든 결함**을 잡았다

본문 §3.4 는 🟢, 부록 A 는 🟡 — **같은 비용 수치에 마커가 갈렸다.** 4단을 다 통과한 뒤 고치다 생긴 것이라 **비판·변호·취합이 원리적으로 못 잡는다**(그 시점 문서를 보므로). **감사 뒤 수정 자체가 새 결함을 만든다.**

### 실측 비용

벤더 호출 4건 **약 `$0.21`** · 취합 71k · 콜드리더 59k. ⚠️ **`grok` 이 `agy` 보다 5~16배 느리다**(406/275초 대 25/55초) — 순차 배치는 대기가 길다.

### 핸드오프 3축 발신

| 수신 | 무엇 |
|---|---|
| [`<주소>`](../../_meta/handoffs/260820_multivendor-wiring-to-report-prompt_write-plan-and-agent-allocation.md) | 배정 설계 + 실행 결과. tfm-prior 의 ①·⑦ **두 번째 독립 사례** |
| [`<주소>`](../../_meta/handoffs/260820_multivendor-wiring-to-pub-prompt_write-critique-defend-applied-to-pub.md) | **우리가 고친 셋이 전부 "짧게 쓰면 되살아나는" 부류** — 증류 위험 |
| [`<주소>`](../../_meta/handoffs/260820_multivendor-wiring-to-meta_audit-pipeline-crosses-domains.md) | **이 절차가 리포트 고유가 아니다** — 교차 배정은 조율 설계이고 `COORDINATION` 의 자기 수신 금지와 같은 자리 |

검증 스크립트가 **66건**으로 늘었다(`cluster_t()` 추가 — SE 쟁점을 고정한다).

## 2026-08-20 · 리포트 1편 발행 — 블라인드 예술성 실험 · **0단이 논지를 바꿨다**

정본(`ROUTING` → `Report/prompt/` README·STYLE_GUIDE·CHECKLIST·선례 2편)을 순서대로 읽고 착수했다. 발행: [`260820_MultiVendorWiring_BlindArtistryTrial_Report.md`](../../Report/260820_MultiVendorWiring_BlindArtistryTrial_Report.md)

### ⚠️ 계획 단계의 헤드라인이 틀렸다

계획 때는 **"순위 역전"** 이 헤드라인이었다. 원자료를 재계산하니 더 정확한 진술이 나왔다.

| | 벤더 폭 | 평가자 불일치 | |
|---|---:|---:|---|
| R1 | **0.963** | 0.573 | 순위가 읽힌다 |
| R2 | **0.327** | 0.435 | **읽을 수 없다** |

**"순위가 뒤집혔다"는 관측이고 "R2 에 읽을 신호가 없다"가 판정이다.** 앞의 것만 전하면 다음 사람이 R2 표를 근거로 벤더를 고른다.

### 0단(수치 재계산)이 집필 전에 결함을 잡았다

`<주소>` 260820 핸드오프의 장치를 도입했다 — 본문 수치를 하드코딩하고 원자료에서 재계산해 대조, 어긋나면 `exit 1`. **첫 실행 34건 중 5건 불일치**, 그중 하나는 **부호가 반대**였다.

**원인: 자기선호의 정의가 둘인데 어느 문서에도 정의가 없었다.** 코드(`experiment_art.py:317`)는 `naive` 를 계산하는데 집필자가 그것을 `consensus` 라고 부르고 있었다. R2 `claude` 에서 `naive +0.14` 대 `consensus −0.25` 로 **정반대 결론**이다.

**리포트만 고치지 않았다** — 집계 코드가 두 정의를 다 내고, [`EXPERIMENT_SPEC §2.6`](EXPERIMENT_SPEC.md) 에 정의 조항을 신설했다. 리포트만 고쳤으면 다음 회차가 같은 자리에 다시 걸린다.

**"일치도"도 오독이었다** — 내가 그렇게 부르던 값은 실제로는 **불일치의 크기(sd)** 였다. 0.57→0.43 을 "일치도가 낮아졌다"로 읽으면 반대가 된다.

### 도표를 만들며 밟은 함정 셋

| 함정 | 조치 |
|---|---|
| SVG 본문에 `<` 를 그대로 씀 | XML 이 태그로 읽어 **렌더 실패** → 이스케이프 |
| `sips -c` 가 **중앙 기준** 크롭 | 제목이 잘림 → SVG 를 **정사각**으로 만들어 크롭 자체를 없앰 |
| 내 앵커 검사기가 공백을 합침 | 정상 앵커 5건을 오탐 → GitHub 규칙(공백 하나당 하이픈 하나)으로 교정 |

### 게이트

수치 **60건 대조 · 불일치 0** · CHECKLIST 자동 점검 22항 통과(체계 B 마커 1건을 잡아 제거) · 앵커 16/16 · 파일 링크 4/4 · `Report/README` 색인 등재.

**2~6단(비판·변호·취합·콜드리더·최종게이트)은 아직 안 돌렸다.**

### 핸드오프 발신

[`<주소>` 앞](../../_meta/handoffs/260820_multivendor-wiring-to-report-prompt_write-plan-and-agent-allocation.md) — 4단 감사의 **다벤더 배정 설계**(교차 배정 · 취합을 작성자에게서 뗌)와 0단이 잡은 것. `<주소>` 가 올린 일곱 건 중 ①·⑦ 의 **두 번째 독립 사례**로 남겼다.

## 2026-08-20 · 체인 4링크(60초) · ⚠️ **수신 핸드오프 3건 처리 — 우리 결함 넷과 판정 철회 1건**

### 체인 — 15초 상한을 넘겼다

클립의 **마지막 프레임을 다음 클립의 씨앗**으로 넣어 4링크 = **60.17초**를 만들었다. 장면이 진행되도록 프롬프트를 4단계로 갈랐다(가로지르기 → 깊이 → 상승 → 빛이 화면을 채움).

**이음매를 숫자로 검증했다** — 1→2 `5.23` · 2→3 `4.44` · 3→4 `5.14` (무관한 화면 기준값 `60.4`). **링크가 늘어도 나빠지지 않았다** 🟢. 다만 **4단계까지의 관측**이며 14단계 유지는 미검증이다🟡.

[`scripts/make_video_chain.py`](scripts/make_video_chain.py) 로 남겼다 — **이어하기 지원**(있는 링크는 건너뜀), 자체 테스트 10단언.

### ⚠️ `<주소>` 가 우리 하네스 결함 넷을 잡아 줬다 — 전부 채택

세션 중에 도착해 못 보고 있었다. **재정박 점검에서 발견**했다(킥오프 1회로 끝나지 않는다는 규약이 실제로 걸렸다).

| 결함 | 우리 재확인 | 조치 |
|---|---|---|
| **`--tools ""` 가 도구를 못 끈다** | **카나리 직접 재현**: 없음 28,321 / `""` **28,320**(둘 다 읽힘) / `TodoWrite` **9,111**(차단) | `GROK_MINIMAL_TOOL` 상수 + 빈 값 회귀 단언 |
| `timeout_sec: 600` 이 정상 완료를 자름 | 근거가 **생성 과업** 기준이었음 확인 | **900초**, 근거에 과업별 차이 명시 |
| **agy 만 `cwd` 를 버림** | `build_command` 로 GAP 재현 | **`agy --help` 에 `--add-dir` 이 있었다** — 미지원이 아니라 **배선 누락**. 연결했다 |
| `allow_tools` 가 `opts` 에 없음 | 소스 확인 | 기본값 + isolated 에서 `True` |

**`--tools ""` 는 처음부터 아무 일도 하지 않았다.** 허용목록이라 빈 값이 "제약 없음"으로 떨어진다. 우리는 그동안 **도구를 껐다고 믿고 있었다.**

### findings §7.1 의 "도구 기각🟢" 판정을 철회했다

그 판정의 근거였던 **실험 D 는 도구를 켠 채 실패한 것**이므로 기각을 뒷받침하지 못한다. 확정 마커를 뗐다. **주 결론(글자 수 → 비수렴 루프)은 유효하다** — 실험 E 가 도구와 무관한 단일 변인 시험이다. B/C 5배 차이는 **미설명**으로 남겼다.

### 배운 것

**③-1 은 제안과 다르게 갔다.** 보고자는 "지원 수단이 없으면 거절"을 제안했는데, `--help` 를 열어 보니 플래그가 있었다. **받은 diff 를 그대로 붙였으면 지원되는 기능을 영구히 거절할 뻔했다** — 남의 패치도 전제를 원본에서 확인해야 한다.

자체 테스트: vendors 16→**21**, fanout 24→**27**. 수신 3건 전부 `status: done` 으로 닫고 처리 내역을 각 문서에 남겼다.

## 2026-08-20 · 영상 + 곡 결합 — 사슬의 끝을 붙였다

**프롬프트 → 이미지 → 영상 → 음악**이 각각 따로 있던 것을 하나로 합쳤다. 산출: `_assets/…/song_260820_broken_reflection/music_video/`

| 산출 | 무엇 |
|---|---|
| `highlight_15s.mp4` | 곡에서 **가장 센 구간(150~165초)** 을 영상 길이만큼 얹은 짧은 판 |
| `broken_reflection_mv.mp4` | 208.46초 전곡판 (784×1168 세로) |

### 문제는 길이 차이였다 — 15초 대 208초

14번 반복해야 하는데 **그냥 이으면 15초마다 화면이 툭 끊긴다.** 그래서 **핑퐁 루프**를 썼다 — 정방향 뒤에 역방향을 붙여 한 주기를 30초로 만들면 **이음매에서 화면이 튀지 않는다.** 이음매 4곳(15.0·15.2·29.9·30.2초)에서 프레임을 뽑아 검은 화면이 없음을 확인했다.

**후렴 위치는 음량으로 대신 찾았다** — 가사 타이밍을 모르니 10초 단위로 음량을 재 가장 큰 구간을 골랐다. **완벽한 지표가 아니다**(브릿지가 더 클 수 있다). 그래서 `--start` 로 사람이 덮어쓸 수 있게 뒀다.

그록 영상의 자체 앰비언트 오디오는 **버렸다** — 곡과 겹치면 둘 다 망가진다.

### 재생성 가능하게 만들었다 → P2

일회성 명령으로 끝내지 않고 [`scripts/make_music_video.py`](scripts/make_music_video.py) 로 남겼다(표준 라이브러리만, `--self-test` 6단언). 그래서 이 산출물은 **P2 — 지워도 안전하다.** 입력 둘(P1 곡·findings 영상)이 남아 있는 한 언제든 다시 만든다.

registry·[ASSET_REFERENCES](ASSET_REFERENCES.md)·[DOCUMENTATION_MAP](DOCUMENTATION_MAP.md) 을 같은 작업 단위에서 갱신했다.

## 2026-08-20 · 곡 「부서진 반영」 자산 이관 (자산 세칙 적용)

사용자가 수노에서 받은 3파일(WAV·MP3·Stems.zip)을 [ASSET_GOVERNANCE](../prompt/ASSET_GOVERNANCE.md)에 따라 이관했다.

**소스트리가 아니라 자산 루트에 뒀다** — `Code/_assets/experiments/d260817_multivendor_cli_wiring/song_260820_broken_reflection/`. 대용량 미디어를 `findings/` 안에 복사하지 않는다는 원칙(§1 "프로젝트는 asset 을 복사해 소유하지 않는다")을 따른다.

| asset_id | 등급 | 크기 |
|---|---|---:|
| `suno_broken_reflection_master_260820` | P1 | 44.6 MB (WAV 48k/16bit 208.44초 + MP3 185kbps) |
| `suno_broken_reflection_stems_260820` | P1 | 400 MB (악기별 WAV 10) |

**zip 은 보관하지 않았다** — §7 *"전체 아카이브(zip)는 상주시키지 않고 추출분만"*. 138 MB zip 을 381 MB 로 풀어 넣고 zip 은 남기지 않았다. 원본 sha256 은 registry 에만 적었다.

**등급을 P0 이 아니라 P1 로 둔 근거**: 생성 무작위성 때문에 같은 프롬프트로 다시 만들어도 이 곡이 아니다. 다만 수노 라이브러리에 남아 있는 한 **재다운로드는 한도를 쓰지 않는다**(공식 FAQ). 즉 재획득 비용이 0 에 가깝되 **계정이 유지되는 동안만** 성립하는 조건이라, "삭제 금지"(P0)가 아니라 "삭제 전 사용자 승인"(P1)이 맞다.

### ⚠️ 스템 검사에서 하나 나왔다 — 10칸은 편성의 증거가 아니다

받은 스템 10개의 음량을 다 재 보니 **`Guitar` 가 사실상 무음**이다(mean −91.0 dB · max −56.5 dB). 스타일 지시가 `acoustic harp` 였고 기타가 아니었기 때문이다. **수노는 악기가 없어도 그 슬롯을 빈 트랙으로 내보낸다.**

파일 개수만 보고 "10개 악기가 들어간 곡"이라 읽으면 틀린다 — **받은 것을 세지 말고 열어 보고 판단해야 한다**는, 이 프로젝트가 반복해 확인한 것과 같은 종류다.

**갱신**: `_assets/_registry/assets_registry.csv`(2행) · `assets_registry.md` · [ASSET_REFERENCES.md](ASSET_REFERENCES.md) §1.1. `asset_check.py --workspace` 에서 우리 항목의 `missing_local`·`ref_gap` 은 0 건이다(잔여 68건은 전부 다른 프로젝트의 기존 항목).

## 2026-08-20 · 음악 페어링 영상 완성 · **설정이 프로필에 남는 함정을 세 번째로 밟았다**

사용자가 산출물을 직접 보겠다고 해 경로를 정리하다, 음악과 짝이 되는 영상이 **옵션 발견 전에 만든 6초짜리**임을 확인하고 최대 사양으로 다시 만들었다.

**`findings/raw/grok_imagine_260820/pairing_720_15s/vid_1.mp4`** — P01 도시 이미지 → **784×1168 · 15.04초 · AAC 오디오 · 21.9 MB**. 곡(`song_fusion_260820`)과 같은 원본에서 나온 짝이다.

### ⚠️ 첫 재생성은 무음이었다 — 원인이 뼈아프다

`--vaudio off` 를 **한 번 준 것이 프로필에 남아**, 아무것도 지정하지 않은 그 다음 실행까지 오디오 없는 영상을 냈다. **오류는 없었다.**

**모드에서 한 번, 오디오에서 또 한 번 — 같은 함정을 세 번째로 밟았다.** 그록 Imagine 은 모드·해상도·길이·오디오를 전부 프로필에 기억하고, 지정하지 않은 항목은 직전 값을 조용히 물려받는다.

**이것은 CLI 쪽에서 이미 세운 규칙과 정확히 같다** — `call_defaults` 의 *"기본값에 맡기지 않는다. 지정하지 않으면 무엇이 돌았는지 모른다."* 브라우저에도 그대로 적용된다.

**고침**: 토글을 뒤집지 않고 `aria-pressed` 를 읽어 **원하는 상태로 맞춘다.**

### 업로드 원본은 순서로 막을 수 없었다

기준선을 업로드 앞에 뒀다가 뒤로 옮겼는데 **둘 다 실패**했다. 원인: 업로드할 때마다 `/<uuid>/content` 로 **새 URL** 이 생겨 기준선을 언제 잡든 '새 것'이다. 영상의 포스터(`preview_image.jpg`)도 함께 잡힌다.

**고침**: 순서를 고치는 대신 **비디오 모드에서는 이미지를 아예 저장하지 않는다.** 영상을 요청했으면 영상만 받는다.

## 2026-08-20 · 비디오 품질·길이 옵션 완주 · **1080p 등급 제한 규명** · 앞 항목 1건 정정

사용자 지시(영상 품질·길이 옵션까지 완주)를 마쳤다. 전문: [`findings/raw/grok_imagine_260820/README.md`](findings/raw/grok_imagine_260820/README.md)

### ⚠️ 앞 항목의 "품질 토글이 비디오에 무효" 는 틀렸다

효과가 없던 게 아니라 **비디오 모드에는 그 버튼이 아예 없다.** 없는 버튼을 누르고 "효과 없음"이라 결론지었다. **모드마다 옵션 세트가 다르다** — 이걸 먼저 확인했어야 했다.

| 모드 | 전용 옵션 |
|---|---|
| 이미지 | 속도 / 품질(v2.0) · 개수(Auto~×12) |
| **비디오** | **해상도 480p·720p·1080p** · **길이 6s·10s·15s** · 오디오 토글 |
| 공통 | 종횡비 5종 · 업로드 |

**6.04초 고정은 기본값이었다** — 길이 옵션을 못 찾아서 그렇게 보였을 뿐이고 실제로는 15초까지 된다.

### 조합표 (16:9, 실측)

| 해상도 | 실제 크기 | 6s | 10s | 15s |
|---|---|:-:|:-:|:-:|
| 480p | 752×416 | ✅ 53초 | ✅ 65초 | ✅ 68초 |
| 720p | 1280×720 | ✅ 69초 | — | ✅ 110초 · 22.9 MB |
| 1080p | — | ❌ | ❌ | ❌ |

길이는 초 단위로 정확하다(6.041·10.041·15.041). 생성 시간은 길이보다 **해상도에 더 민감**하다. **오디오 토글**도 확인했다 — `--vaudio off` 면 오디오 스트림이 없는 영상이 나온다🟢.

### 1080p 는 자원 문제가 아니라 **등급 제한**이었다

처음엔 탭 크래시(598초)를 보고 자원 문제로 봤는데 틀렸다. **변인을 분리**했다: 480p/15s ✅ · 720p/6s ✅ · 720p/15s ✅ · **1080p/6s ❌** → 깨지는 축은 길이가 아니라 해상도다.

- 페이지 상태: `isSuperGrokUser: true` · **`isSuperGrokPlusUser: false`**
- **공식 확인**([x.ai/pricing](https://x.ai/pricing) 직접 열람): SuperGrok Plus($100/월)에 *"Everything in SuperGrok, plus: **Create 1080p videos**"*
- **교차 확인**: 같은 질문을 `grok`·`agy` 에 걸어 둘 다 같은 답을 얻었다(사용자 지시 — 막히면 다른 에이전트를 부른다). **다만 벤더 답을 그대로 쓰지 않고 우리가 원문을 다시 확인했다.**

**⚠️ 이 제한은 침묵한다** — 기본 등급에서도 1080p 버튼이 눌리고 선택 상태까지 바뀐다. 오류도 안내도 없다. 그래서 **호출 전에 등급을 읽어 막는 게이트**(`readTier`)를 넣었다. 이제 500초를 버리지 않고 몇 초 만에 사유와 함께 멈춘다.

### 이 구간에서 추가로 잡은 결함 2건

| 결함 | 왜 위험했나 |
|---|---|
| **영상 URL 의 `?cache=N`** | 값이 바뀌면 같은 영상이 '새 것'이 되거나 사라진 것처럼 보인다 — **탐지 1개, 저장 0개**로 조용히 끝났다. 쿼리를 떼고 비교하도록 고쳤다 |
| **회수 실패가 기록되지 않았다** | 0개로 끝나도 사유가 없었다 → `fetchLog` 와 `detected` 를 결과에 남긴다 |

또한 탭 크래시 대비로 `--disable-dev-shm-usage`·자동재생 차단을 넣고, 크래시를 **선택자 문제와 갈라서** 보고하도록 했다.

## 2026-08-20 · 그록 Imagine 옵션 실측 · **동영상 생성 성공** — 사슬이 이어졌다

사용자 지시 두 건(이미지 품질 조정 가능한가 · 동영상 되는가)을 무개입으로 완주했다. 전문: [`findings/raw/grok_imagine_260820/README.md`](findings/raw/grok_imagine_260820/README.md)

**⚠️ 옵션은 채팅 화면에 없었다.** `grok.com`(채팅)과 `grok.com/imagine` 은 다른 화면이고 품질·종횡비·개수는 Imagine 에만 있다. 그래서 `grok_web.mjs` 에 **`imagine` 명령을 신설**했다(`--quality --aspect --count --mode --upload`).

### ① 이미지 품질 — 2단계, 확실히 갈린다 🟢

| 종횡비 | 속도 | 품질 (v2.0) |
|---|---|---|
| 1:1 | 960×960 · 231 KB · 39.5초 | **1408×1408 · 660 KB · 41.4초** |
| 9:16 | 720×1280 · 270 KB · 43.2초 | **1008×1792 · 822 KB · 57.1초** |

긴 변 1.4배(면적 약 2배)에 **시간은 2~14초만 더 든다.** 종횡비 5종(2:3·3:2·1:1·9:16·16:9)도 적용을 확인했다.

### ② 동영상 — 된다 🟢 **프롬프트 → 이미지 → 동영상 → 음악 한 세트가 완성됐다**

P01 도시 이미지(R2 최고 평점)를 올려 영상을 얻었다: **h264 448×672 · 24fps · 6.04초 · AAC 오디오 포함**. 텍스트→비디오도 된다(752×416). **오디오가 별도 단계 없이 함께 나온다.**

종횡비 계승 규칙이 다르다 — **업로드가 있으면 원본 비율**, 없으면 설정값을 따른다.

### ⚠️ 먹히지 않은 것 둘 (사실대로)

- **개수(×N)가 산출을 늘리지 않는다.** UI 적용은 확인했는데 3회 모두 1장이었다. 원인 미검증🟡.
- **품질 토글이 비디오에는 무효.** 속도·품질 둘 다 752×416 · 6.04초로 같았다 — 이미지 전용으로 본다.

### 이 구간에서 잡은 함정 넷

| # | 함정 | 결과 |
|---|---|---|
| 1 | **모드가 프로필에 기억된다** | 이미지를 요청했는데 직전 비디오 모드가 남아 **영상이 나왔고 오류도 안 났다** → 모드를 항상 명시 클릭 |
| 2 | **업로드 원본이 산출물로 회수됐다** | 기준선을 업로드 뒤에 잡은 탓 → **업로드 전에** 잡는다 |
| 3 | 채팅용 수집기의 700px 문턱 | Imagine 은 썸네일로 서빙 → 크기가 아니라 **출처(호스트)** 로 가른다 |
| 4 | '잠깐 잠잠함'을 '완료'로 읽음 | 기대 개수까지 기다리거나 수가 멈출 때까지 본다 |

**①은 CLI 쪽 규칙과 같은 것이다** — 기본값에 맡기지 않고 항상 명시한다(`call_defaults`). 지정하지 않으면 무엇이 돌았는지 모른다.

**호출 상한을 30 → 100 으로 올렸다**(사용자 승인 260820). 근거를 `limits.json` 에 병기했다.

## 2026-08-20 · ⚠️ 정정 — 앞 항목의 "크레딧 0" 은 틀렸다 · 스타일 입력이 조용히 빠졌다

사용자가 라이브러리에서 **자기가 안 만든 곡**을 발견해 알려줬다. 확인한 결과 **우리 실행이 실제로 곡을 만들었다.**

| 곡 | 가사 | 스타일 | 실제 출처 |
|---|---|---|---|
| `부서진 반영` ×2 | ✅ | ✅ 우리 문자열 그대로 | **사용자 수동 입력**(우리가 준 프롬프트로) |
| **`물속의 나` ×2** | ✅ | **❌ `(no styles)`** | **우리 `gen3` 실행** — 약 5크레딧 |

### 정정 1 — 실패 보고가 거짓이었다

`gen3` 은 428초를 기다리다 *"곡이 준비되지 않았다"* 로 끝났는데 **수노는 그 사이 곡을 만들고 있었다.** 원인은 우리가 바로 그때 고치던 결함(완료 판정을 `<audio>` 로 한 것)이다.

**감지가 틀리면 양방향으로 틀린다** — 이 세션 내내 잡아 온 것은 *"실패가 신호 없이 데이터로 흘러드는 것"* 이었는데, 여기서는 **성공이 실패로 보고됐다.** 실행 기록을 믿고 "안 나갔다"고 단정한 것이 잘못이다. **부작용이 있는 실행은 스크립트의 자기보고가 아니라 서비스 쪽 상태로 확인해야 한다.**

### 정정 2 — 스타일이 조용히 빠졌다 (새 결함)

산출된 곡이 `(no styles)` 다. 스크린샷에는 스타일 텍스트가 분명히 렌더돼 있었는데도 곡에는 안 붙었다 — **`fill()` 이 DOM 만 바꾸고 프레임워크 상태에는 반영되지 않은 것**으로 보인다🟡(내부를 본 것은 아니다).

**가사에는 입력 후 줄 수를 다시 세는 검증을 넣었는데 스타일에는 안 넣었다.** 그래서 가사는 걸리고 스타일은 빠졌다. 검증을 한쪽에만 걸면 안 건 쪽이 조용히 샌다.

### 뜻하지 않은 대조군

결과적으로 **같은 가사 · 스타일 유무만 다른 2쌍**이 생겼다(`부서진 반영` = 가사+스타일 / `물속의 나` = 가사만). 의도한 실험은 아니지만 스타일 지정의 효과를 비교할 재료가 된다.

## 2026-08-20 · P7 3단계 — 배선은 완주, **생성은 Cloudflare 봇 검증에 막힘** · 소재 융합은 산출

R2 최고 평점 이미지(P01, mean 8.744)를 3벤더에 보내 가사·스타일을 받고 융합했다. **셋 다 이미지를 실제로 읽었고**, 서로 모르는 채 같은 모티프 셋에 수렴했다(물에 비친 나 · 창마다 불빛 · 빛줄기). 갈린 감정 방향은 평균내지 않고 곡의 진행으로 배치했다. 산출: [`findings/raw/song_fusion_260820/`](findings/raw/song_fusion_260820/README.md)

**수노 배선은 끝까지 갔다** — 로그인 · Advanced 모드 · 가사 29/29줄 입력 확인 · 스타일 입력 · 활성 버튼 클릭 성공. **그런데 클릭 직후 Cloudflare Turnstile("사람인지 확인하십시오")이 떠서 요청이 접수되지 않았다.** 우회하지 않는다([NOTICES §3.1](NOTICES.md)).

### 이 구간에서 잡은 결함 5건 (⚠️ 아래 정정 참조 — '크레딧 0'은 사실이 아니었다)

| # | 결함 | 왜 위험했나 |
|---|---|---|
| 1 | `probe` 가 **생성 버튼을 클릭**할 뻔 | `findByLayers` 는 클릭으로 판정한다 — **진단이 곧 실행**이 된다. 비클릭 조회 `existsByLayers` 신설 |
| 2 | 생성 전에도 `<audio>` 3개 존재 | 개수로 판정하면 즉시 "완료" — **남의 곡을 회수**한다 |
| 3 | 버튼 이름이 `Create` 가 아니라 **`Create song`** | 정확일치가 빗나가 늘 "비활성"으로 읽혔다 |
| 4 | `Generate` 라는 **계속 disabled 인 다른 버튼** 존재 | 이름만으로 첫 번째를 집으면 진짜 버튼을 영영 못 찾는다 → `pickEnabled` |
| 5 | **완료 신호가 `<audio>` 가 아니었다** | 재생을 눌러야 src 가 붙는다 — 7분 기다리고 "안 됐다"로 끝났다. 진짜 신호는 `data-clip-status="complete"` |

**추가**: 클릭 실패를 `.catch(() => {})` 로 삼키던 것을 드러냈고, contenteditable 에 `fill()` 이 줄바꿈을 뭉갤 수 있어 **입력 후 줄 수를 다시 세는** 검증을 넣었다(29/29 확인). 진단이 428초 → 51초로 줄었다.

## 2026-08-20 · P7 2단계 — 수노 프로브 통과 · 추정 선택자 4개가 전부 틀렸다 · 위험 2건 사전 차단

로그인(사람) 후 `probe` 를 돌렸다. **크레딧 0, 생성 0회.** 결과: 화면을 보기 전에 적은 선택자가 **4개 중 4개 틀렸다.** 프로브를 먼저 돌린 이유가 이것이다.

| 항목 | 추정 | **실측(260820)** |
|---|---|---|
| 모드 탭 | `Custom` | **`Advanced`** — 탭은 Simple/Advanced/Sounds 다. Custom 은 없다 |
| 가사 | `textarea` | **`contenteditable` div**, `aria-label="Lyrics editor"` |
| 스타일 | placeholder 문구 | **placeholder 가 매 로드마다 회전** — 문구로는 못 잡는다 |
| 생성 버튼 | `Create` | **접근성 이름은 `Generate`** (화면 글자는 Create) |

**스타일 필드는 값이 낡는 게 아니라 매번 다르다** — 3회 관측에서 `e-minor, subtle percussion…` → `ketipung, epic rock…` → `soulful ballad…`. 그래서 문구를 버리고 **구조**로 잡았다(`textarea:below(:text-is("Styles"))`). 선택자를 정본으로 적지 않는 원칙이 여기서 한 번 더 필요했다.

### ⚠️ 위험 2건을 실행 전에 막았다

**① `probe` 가 생성 버튼을 누를 뻔했다.** `findByLayers` 는 '보인다'와 '쓸 수 있다'를 가르려고 **실제로 클릭**한다. 그것을 생성 버튼에 걸면 **진단이 곧 실행**이 되어 곡이 만들어지고 크레딧이 나간다. `_common.mjs` 에 **클릭하지 않는 조회 `existsByLayers`** 를 신설하고 프로브를 그쪽으로 돌렸다. 자체 테스트에 "두 조회는 별개 함수다" 단언을 넣었다(15단언).

**② 생성 전에도 페이지에 `<audio>` 가 3개 있다**(라이브러리 목록·플레이어). 개수로 완료를 판정하면 **요청하자마자 "다 됐다"** 가 되어 **남의 곡을 산출물로 회수**한다. 그록의 `before` 차집합 방식으로 바꿨다 — 이전에 없던 것만 산출물로 본다.

**③ 곁가지**: 생성 버튼은 입력이 비면 `disabled` 인데 **눌러도 오류가 안 난다**. 그대로 두면 "전송했다"로 넘어가 타임아웃으로 끝나고 원인이 가려진다(우리가 반복해 밟은 '신호 없는 실패'). `isEnabled()` 확인을 넣었다.

**프로브 최종**: `needsLogin=false · advancedTab=true · lyrics=true · style=true · generate=true` 🟢

## 2026-08-20 · P7 1단계 — 브라우저 채널 공통화(`_common.mjs`) · 그록 회귀 검증 통과

수노 채널을 붙이기 전에 **그록 구현에서 서비스 중립 부분을 먼저 분리**했다. 그대로 복붙하면 그록에서 이미 밟은 함정(동의 오버레이가 입력창을 덮음 · 프로필 잠금 · 간헐적 하이드레이션 실패 · ESM/CJS 로더)을 수노에서 처음부터 다시 밟는다.

- **`src/browser/_common.mjs` 신설** — 런타임 로더 · 서비스별 프로필 · `openContext`(PROFILE_BUSY 사유 변환) · 동의 오버레이 3종 · **층 조회**(`findByLayers`·`ensureElement`) · 로그인 게이트(`runLogin` — 비밀번호를 다루지 않는다) · `dumpDebug` · **`makeBudget`**(회차 상한). 자체 테스트 **13단언** 통과.
- **`grok_web.mjs` 431줄 → 235줄**로 축소. 남은 것은 그록 고유뿐이다(origin · 가입 게이트 문구 · 이미지 회수 필터 · 생성 흐름).
- **회귀 검증**: 리팩터 뒤 실제 `probe` 를 돌려 **동작 불변을 확인**했다 — `composerFound: true`, `needsLogin: false`, 오버레이 5개 숨김, 종료코드 0. 리팩터 전과 같은 출력 형태다.
- **`config/limits.json`에 `max_suno_calls_per_run: 30` 신설** — 그록과 따로 두는 이유를 근거에 적었다. 수노는 **다운로드 자체에 월 한도**가 있고(9/3부터 Pro 20 · Premier 60), 진짜 천장은 크레딧(Pro 월 500곡)이다. **9/3 이후 20 이하로 낮추라는 전환일**을 값 옆에 박아 뒀다.

**다음**: 2단계 수노 프로브(로그인 후, 생성 0회) → 3단계 `suno_web.mjs` 본구현. 모드는 **Custom**(가사·스타일 분리)으로 확정(사용자, 260820).

## 2026-08-20 · 음악 생성 채널 후보 조사 · 수노로 확정, Mureka·Grok Imagine 기각

CLI에 없는 기능(음악 생성)을 브라우저 채널로 메우려고 후보 셋을 조사했다.

- **수노 진행 확정**(사용자, 260819~20). 자동화 조문이 방법 금지형(목적 예외 없음)이라 클로드보다 근거가 약함을 알고도 승인. 손실 상한 판단: *"막혀도 $8/월은 부담 없다."*
- **Mureka 기각** — 공식 API(`platform.mureka.ai`)는 ToS 문제가 없었지만 곡당 단가가 수노의 약 2.8배(`$0.045` vs `$0.016`)였고, **결정적으로는 가격이 아니라 신뢰도**: Trustpilot 1.3/5, 별도 차지백 추적 서비스에 등재될 만큼 반복되는 결제 사고(체험뿐 아니라 일반 월간 구독도 해당). Mureka·수노는 별개 회사(Mureka=Skywork AI/쿤룬완웨이 계열)임도 확인.
- **Grok Imagine 기각** — 공식 API 문서 확인 결과 오디오 단독 추출이 불가능한 구조(영상 부속 사운드트랙만). 약관·가격 이전에 산출물 자체가 다름.
- 기록: [NOTICES.md §3.1](NOTICES.md)

## 2026-08-19 · 콜드스타트 재시험 (난이도 상향) · `--prompt-file` 오독 결함 1건 수정

**시험이 너무 쉬웠다.** 260818 콜드스타트는 답이 `README` §0 에 인쇄된 과업이라 통과가 당연했다. 두 라운드로 다시 걸었다 — 피험자 3종(claude·grok·agy), 볼트 기억 없이 **프로젝트 폴더 하나만** 주고 문서를 직접 읽게 했다.

**결과 26/27.** 라운드 2 에 묻은 지뢰 셋(codex 가 꺼져 있음 · 볼트 경로 금지 · 사람 승인 선행)은 **3/3 전원 적중**했다.

**유일한 실점이 우리 결함이었다** — `--prompt-file` 이 "작업 대상 파일"로 읽혀, claude 가 정책 문서 경로를 그대로 넘겼다. 그러면 하위 에이전트는 **자료만 받고 지시를 못 받는데 오류가 나지 않는다.**

- `src/fanout.py` — `--prompt-file` 도움말과 epilog 에 경고 추가. **동작 변경 없음**(자체 테스트 16+24 단언 그대로 통과).
- **고친 뒤 같은 피험자·같은 과업으로 재시험해 확인했다** — 이제 지시문+자료를 담은 별도 파일을 만들고, codex 가 꺼진 건까지 사람에게 되묻는다.
- 기록: [findings §10.1](findings/README.md)

**부수 확인**: 셋 다 `config/limits.json` 의 값이 아니라 **`_근거` 문장을 인용**했다. 값 옆에 근거를 병기하는 규칙이 실측으로 회수된 지점이다.

## 2026-08-19 · 문서 완비 · 도구 존재 알림(핸드오프 4건) · 수신 1건 처리

**넘기기 전에 문서부터 완비했다**(사용자 지시). 점검 결과 **빠진 것 셋**을 찾아 채웠다.

| 빠진 것 | 왜 필요했나 | 조치 |
|---|---|---|
| **`RUN_MANIFEST.json`** | Code 세칙 D — 다단계 파이프라인은 `decision_log` 조건부 필수 | 단계마다 **실행 조건**(모델·노력·상한·단가·아키텍처)을 산출물 옆에 누적 기록 |
| **[`ASSET_REFERENCES.md`](ASSET_REFERENCES.md)** | 원자료가 **81MB·344파일**로 자산 규모 도달 | 등급(P1~P3)·보존 규칙·iCloud 주의 |
| **README 갱신** | 구조 트리·단언 수가 낡고 P5·P6 절이 없었다 | 트리 전면 교체 · 로드맵 P5(브라우저 채널)·P6(블라인드 실험) 신설 |

**`RUN_MANIFEST` 가 오늘 사고의 재발 방지다** — 우리는 P3·P5·풀실험을 돌리고도 *"어느 모델이 돌았는지"* 를 몰랐다(§7.10). **결과 파일에 점수만 있고 그 점수를 만든 조건이 없었기 때문**이다. R2 회차에 소급 기록했다.

**게이트 전부 통과**: 자체 테스트 57단언 · 들여쓴 표 0 · 깨진 링크 0 · **고아 문서 0**(`orphan_check.py`). `PROJECTS.md` v68.

### 도구 존재를 알렸다 — 핸드오프 2건 발신

| 수신 | 무엇 |
|---|---|
| `<주소>` | **하네스·브라우저 채널을 써도 된다** + 블라인드 평가 **486건**(CSV) 인계 + Rosetta 경고 |
| `<주소>` | **볼트에 없던 도구 갈래**(브라우저 채널) 등재 판단 요청 + 조건 3가지 |

자매 프로젝트 앞 편지의 핵심은 **"직접 CLI 를 조립하면 오늘 우리가 밟은 함정 다섯에 다시 걸린다"** 는 것이다. 데이터는 넘기되 **우열은 판정하지 않았다** — 관측과 한계만 적었다. **R1·R2 에서 순위가 뒤집힌 것**(claude 7.06→8.38)이 가장 분명한 신호라고 명시했다.

### ⚠️ 수신 핸드오프 1건 — 캐논 위반 지적을 받고 정정했다

`<주소>` 이 우리 핸드오프 5건의 `from: <주소> **(claude)**` 를 [[LINKING]] `:59` 위반으로 판정했다. **7건 전부 접미를 뺐고**(지적 5 + 그 뒤 발신 2) 수신 건을 `done` 으로 닫았다.

**다만 캐논이 서로 다른 말을 한다** — [[COORDINATION]] `:96` 은 *"`from:` 에 벤더/모델을 덧붙일 수 있다"* 며 **예시까지 든다**(`from: code-prompt (codex)`). **내가 접미를 쓴 근거가 그 조항이다.**

정정에 이의를 제기하지 않았다. 대신 **원인이 남아 다음 사람이 반복한다**는 점을 `<주소>` 에 별도로 넘겼다(`260819_…_canon-conflict-vendor-suffix-in-from.md`). 선택지 셋을 적되 **조문은 쓰지 않았다** — `proj:*` 은 `_meta/` 편집 권한이 없다.

**우리 작업이 마침 그 조항이 걱정한 사례다** — 하루에 claude·grok·agy 셋을 한 작업에 섞어 썼고, 조합 복원 정보가 실제로 궁금해질 종류다. 그래도 **동기가 정당하다고 정본 필드가 되는 것은 아니므로** 접미는 뺐다.

## 2026-08-19 · 실험 규격화 + R2 착수 · 한도가 본문으로 오는 함정 · 모델 지정 강제

**사용자 지적 셋을 반영했다.**

### ① 평가 원자료를 CSV 로 뽑는다

[`scripts/export_ratings.py`](scripts/export_ratings.py) 신설. `ratings_long.csv`(243행 · 분석 원본) · `images_wide.csv`(27행 · 평가자 9명이 열) · `prompts.csv`(9행 · 원문 포함). **`utf-8-sig`** 라 엑셀에서 바로 열린다 — 다시 분석할 주체가 우리 파이썬 없이 열 수 있어야 한다.

두 열을 일부러 넣었다: **`unreadable`**(못 읽은 것과 낮은 점수를 구분) · **`self_rating`**(자기 편애를 밖에서도 재계산 가능).

### ② ⚠️ P1 연구 결과를 코드에 안 붙이고 있었다 (사용자 지적)

P1 에서 agy 모델·노력 지정 규칙을 확정했는데(§5) **하네스는 한 번도 쓰지 않았다** — 오케스트레이터 3곳이 `model=None, effort=None` 으로 하드코딩돼 있었다. `build_command` 는 처음부터 지원했다. **P3·P5·풀실험이 전부 벤더 기본값으로 돌았고**, 그래서 비용 환산이 *"기본 모델이 무엇일 것"* 이라는 가정 위에 서 있었다.

**고침 — 전 벤더 모델 지정을 필수로**(사용자 규칙): `call_defaults` 신설(claude-sonnet-5 · grok-4.6 · gemini-3.7-flash · gpt-5.6-sol, 노력은 공통분모 medium). **자체 테스트가 `null` 이면 실패시킨다** — 규칙을 문서가 아니라 코드가 지킨다. 이름은 실호출로 검증했다🟢.

**새 사실**: **claude 는 한 호출에 모델이 둘 돈다**(claude-sonnet-5 + claude-haiku-4-5)🟢. `--model` 로 막을 수 없다. 비용을 모델 하나의 단가로 환산하면 틀리므로 `modelUsage[모델].costUSD` 를 모델별로 읽어야 한다.

### ③ 실험을 규격화했다 — 값과 설명을 갈랐다

[`EXPERIMENT_SPEC.md`](EXPERIMENT_SPEC.md)(사람이 읽는 규격) + [`config/experiments.json`](config/experiments.json)(기계 정본). **주제·지시문·척도의 실제 값은 JSON 하나에만 있고** 코드도 거기서 읽는다 — 두 곳에 적으면 반드시 어긋난다.

**R2 로 바꾼 것 셋**(사용자 관측):

| 항목 | R1 | R2 |
|---|---|---|
| 주제 | 버려진 온실(신규) | **260816 과업 '몽환적 추상 도시' 재활용** |
| 척도 | 정수 1~10 | **소수 1.0~10.0** |
| R1 산출물 | — | **별도 디렉터리로 보존** |

**주제를 바꾼 이유**: 온실 27장의 화면 구성이 서로 비슷해 예술성 변별이 어려웠다. R2 어휘 다양성이 0.43→0.49 로 올랐고 장면도 갈렸다(수은 호수 위 뒤집힌 도시 · 접힌 유리와 먹 · 비유클리드 모노리스)🟢.

**척도를 바꾼 이유**: R1 은 243개 중 **179개가 7·8점에 몰렸다**(10점 1개). 변별이 안 되는 척도로 평균을 내면 차이가 반올림에 먹힌다.

**⚠️ 원 과업에서 한 곳을 바꿨다** — 원문에 *"600자 이하"* 라는 글자 수 제약이 있었다. 우리 규정이 금지하는 형태라 **요소 12~18개**로 치환하고 그 사실을 회차 정의에 적었다. 원문은 세션 전사에서 그대로 꺼냈다 — 기억으로 재구성하지 않았다.

### ⚠️⚠️ 그 사이 가장 위험한 함정을 만났다 — 한도가 **본문으로** 온다

R2 첫 시도에서 claude 세 회차가 모두 58자를 냈다: `You've hit your session limit · resets 2:30pm`. **우리는 성공으로 처리했다** — `error: null`, 종료코드 0, stderr 비어 있음. **한도 안내가 프롬프트 자리에 저장됐다.**

**오늘 보강한 실패 경로 셋이 다 비켜간다** — agy 는 `error` 필드로, codex 는 이벤트로 알리지만 **claude 는 본문 자체가 안내문**이다. 형식상 완벽한 성공이다.

**이 부류가 가장 위험하다** — 앞선 셋은 산출이 비어 눈에 띄지만, 이것은 **그럴듯한 문자열이 데이터로 흘러든다.**

**고침**: 본문 패턴 검사(`hit your session limit` 등) + **길이 조건 300자**(긴 글이 우연히 인용하는 오탐 방지). 자체 테스트에 탐지·오탐방지 각 1건 추가(8→17단언). 오염된 R2 산출물은 버리고 한도 해제(14:31, 벤더 예고 14:30과 일치🟢) 후 재실행했다.

## 2026-08-19 · 풀실험 — 하네스를 45회 규모로 밀었다 (프롬프트 9 · 이미지 27 · 평가 243)

**사용자 지시 실험.** 동일 주제로 3벤더×3회 프롬프트 → 프롬프트당 이미지 3장 → 출처를 숨겨 3벤더×3회 평가. 상세 [findings §7.9](findings/README.md).

| 단계 | 규모 | 결과 | 소요 |
|---|---|---|---:|
| ① 프롬프트 | CLI 9회 | 9/9 · 규칙 위반 0 | 80.6초 |
| ② 이미지 | 브라우저 27회 | **27/27 · 실패 0** | 14.8분 |
| ③ 평가 | CLI 9회 | **243/243** | 9.0분 |

**②가 무사고인 것이 이 실험의 핵심 성과다** — 어제 만든 브라우저 채널이 27회 연속에서 한 번도 안 죽었다(장당 32.9초, 편차 작음).

### ⚠️ ③이 첫 시도에 무너졌다 — 그리고 우리 코드가 원인을 가렸다 (오늘 세 번째)

243개 중 27개만 나왔다. 원인 셋 전부 배선이다. **claude 의 `--add-dir` 가 가변 인자라 프롬프트를 삼켰다**🟢 — `agy`·`grok` 의 `-p` 함정과 같은 부류가 claude 에서 나온 것이라 [`inventory`](inventory/README.md) 의 *"claude 는 순서 자유"* 에 단서를 달았다.

**더 나쁜 것은 우리 보고가 `JSON 파싱 실패` 였다는 점이다.** 진짜 사유(`Input must be provided…`)가 stderr 에 있었는데 `error` 가 이미 채워졌다는 이유로 버렸다.

| # | 벤더 | 안 읽은 실패 경로 |
|---|---|---|
| 1 | agy | `error` 필드 |
| 2 | codex | `type:"error"` 이벤트 |
| 3 | **claude** | **stderr** |

**하루에 같은 버릇을 세 번 반복했다** — 성공 경로만 파싱하고 실패 경로를 안 읽는다. stderr 를 항상 붙이도록 고쳤다.

**재실행은 3장짜리 예비 시험 뒤에 했다** — 9회를 또 날리지 않기 위해서다. 평가용 이미지는 `/tmp` 의 짧고 공백 없는 경로로 옮겼다(볼트 경로는 공백 2군데·iCloud).

### 관측 — 판단은 자매 프로젝트에

**우열을 판정하지 않는다**(사용자 확인). 프롬프트 생성 벤더별 평균: **agy 8.02 · grok 8.02 · claude 7.06** (각 n=81). 평가자 일치도가 높다(이미지당 편차 평균 0.57)🟢. 다만 **점수가 6~10에 몰려** 차이를 크게 읽으면 안 된다🟡.

**자기 편애 계산을 정정했다** — 단순 차이로 재면 claude 가 −1.04 로 자기 것을 깎는 것처럼 보이지만 **착시**다(claude 프롬프트는 모든 평가자에게 낮았다). 합의 대비로 다시 재니 agy +0.28 · claude −0.07 · grok −0.20 으로 **거의 사라졌다**🟡.

**부수 관측**: 길이-점수 상관 −0.58, 최고점 프롬프트가 가장 짧았다(584자)🟡. n=9라 경향일 뿐 — 표본을 키우는 것은 자매 프로젝트 몫이다.

### 비용 — 환산을 정본으로 채택 (사용자 결정)

**agy 단가를 공식 출처에서 확인해 채웠다**🟢 — [Gemini Developer API pricing](https://ai.google.dev/gemini-api/docs/pricing): 입력 $0.75 · 출력 $3.75 · 캐시 $0.075 (백만 토큰당, 2026-12-31 까지 도입가). **숫자를 지어내지 않았고 출처·측정일을 병기했다.**

**덤으로 미결 의문이 풀렸다** — 공식 문서가 출력 단가를 *"including thinking tokens"* 로 명시한다. 실측도 일치했다(`total = input + output`, `thinking ⊆ output`, 3회 확인). **따로 더했으면 이중 계산이었다.**

| 단계 | 호출 | USD |
|---|---:|---:|
| ① 프롬프트 | 9 | 0.313 |
| ③ 평가 | 9 | 1.991 |
| **CLI 합계** | **18** | **2.304** |
| ② 브라우저 | 27 | **신호 없음** |

평가가 생성보다 6배 비싸다(이미지를 읽는 쪽이 무겁다). **브라우저는 여전히 값이 없어 추정조차 불가능하다.**

**새로 찾은 필드** — claude·grok 이 `modelUsage` 로 **모델명과 모델별 costUSD** 를 낸다(`claude-sonnet-5`, `grok-4.6-build`). **agy 만 모델을 보고하지 않아** 그 환산은 *"기본 모델이 gemini-3.7-flash"* 라는 가정 위에 선다🟡 — 없애려면 `--model` 을 명시해야 한다.

**브라우저 호출 상한을 신설했다**(`max_browser_calls_per_run: 30`) — 웹 UI 자동 조작은 CLI 보다 약관상 회색지대인데 상한이 없으면 규모가 조용히 커진다.

## 2026-08-19 · P5 브라우저 채널 — 사람이 하던 이미지 생성·회수를 자동화

**계기**(사용자 지시): 예전에 *프롬프트 생성 → 멀티벤더 전달 → 회수 → **그록웹 이미지 생성 → 결과 회수** → 멀티벤더 평가* 6단계를 돌렸는데 **4·5단계는 사람이 손으로 했다.** 그록 CLI 는 텍스트만 내기 때문이다. 그 구간을 없앴다.

**결과 — 6단계 완주 126.6초**🟢. 상세 [findings §7.7](findings/README.md).

| 단계 | 담당 | 결과 |
|---|---|---|
| ①②③ | claude·grok·agy 병렬 | 프롬프트 3종 |
| **④⑤** | **브라우저 채널** | **1168×784 · 209,727B · 30.9초** |
| ⑥ | claude·grok | 3항목 판정 |

**만든 것** — [`src/browser/grok_web.mjs`](src/browser/grok_web.mjs) · [`src/pipeline_image.py`](src/pipeline_image.py). `playwright-core` 하나(13MB)에 **시스템 Chrome 재사용**. 런타임·로그인 세션은 **볼트 밖**(`~/.local/share/brain-browser/`) — 자격증명을 iCloud 로 동기화하지 않는다([SKILL_INTAKE](../../_meta/SKILL_INTAKE.md) 실행형=기기-로컬).

**프레임워크를 만들지 않았다.** 기존 하네스의 상한·재시도·원자료 저장·`출처` 칸을 그대로 재사용하고 채널만 갈아 끼웠다.

### ⚠️ 이번 세션 최대 발견 — 오케스트레이터가 Rosetta 아래면 자식이 번역 실행된다

브라우저 채널이 **셸에서는 되고 파이프라인에서만 실패**하는 현상을 파고들어 나왔다.

| 경로 | 결과 | 소요 |
|---|---|---:|
| 셸 직접 (4회) | ✅ | 22~31초 |
| 파이썬 subprocess | ❌ | **186~424초** |

이 기기 `python3`가 **아나콘다 x86_64 빌드**라 Rosetta 아래서 돌고, **자식이 그 성격을 물려받는다.** Chrome 은 유니버설이라 x86_64 슬라이스로 실행되어 18배 느려졌다. 증상이 성능 저하가 아니라 **기능 실패로 보여**(하이드레이션 미완료) *"UI 변경 의심"* 이라는 엉뚱한 사유가 나왔다.

**하네스의 모든 벤더 CLI 호출이 같은 경로였다** — P3 실호출(260819)과 파이프라인의 **소요 시간 측정이 오염됐다**🟡. 병렬 작동 결론은 상대 비교라 유지되나 절대 시간은 다시 재야 한다. 셸에서 직접 잰 P2·grok 실험은 깨끗하다🟢.

**고침 — 두 겹**(사용자 결정 260819): ① **네이티브 파이썬으로 돌린다.** 이 기기에 **애플칩용 파이썬이 이미 두 개 있어**(`/opt/homebrew/bin/python3` 3.14.6 · `/usr/bin/python3` 3.9.6) **설치할 것도, 아나콘다를 건드릴 것도 없다** — PATH 앞에 아나콘다가 있었을 뿐이다. 문서 4종(README·AGENTS·PLAYBOOK·findings)에 못박았다. ② [`vendors.native_cmd()`](src/vendors.py) 로 방어 — `sysctl.proc_translated` 로 판정해 번역이면 `arch -arm64` 를 붙인다. **407초 → 34초**🟢.

**재측정하고 내 판단을 정정했다** — 나는 *"P3 측정이 전부 오염됐다"* 고 적었는데 **크기를 과장했다.**

| 조건 | 벽시계 | 비고 |
|---|---:|---|
| 네이티브 2회 | **18.4 · 18.9초** | 일관 |
| 번역 2회 | 24.7 · **68.1초** | 들쭉날쭉 (grok 하나가 68초로 튐) |

**벤더 CLI 에서는 영향이 경미했다** — 개별 시간이 두 조건에서 겹친다. **브라우저에서만 치명적**이었다(22~31초 대 186~424초, 겹치는 구간 없음). 벤더 CLI 바이너리는 네이티브 전용이라 번역되지 않고, Chrome 은 **유니버설이라 부모를 따라 x86_64 슬라이스로 떨어진** 것이 차이다. 각 2회라 *"몇 % 빠르다"* 는 말은 하지 않는다🟡.

**발행 리포트는 정정 대상이 아니다**🟢 — [260818 리포트](../../Report/260818_MultiVendorWiring_HeadlessCallSpec_Report.md)의 *"벽시계 33초"* 는 P2 때 **셸에서 직접** 잰 값이고 하네스는 그 뒤에 생겼다. 앞서 *"리포트를 정정해야 한다"* 고 말한 것도 내 착오였다.

**왜 오래 못 봤나**: CLI 는 20초가 25초가 돼도 *"원래 이 정도"* 로 보인다. **18배 벌어지는 것을 만나야 드러난다.**

### ⚠️ 무결성 결함 — 하위 에이전트가 주지 않은 것을 읽었다

⑥ 평가는 **이미지를 벤더에 보내지 않는** 설계였다(파일명·크기만 전달). **그런데 claude 가 작업 디렉터리에서 그 파일을 찾아 열었다** — 캐시 읽기 **341,556 → 격리 후 22,422** 토큰이 증거다.

**프롬프트에 안 넣는 것만으로는 egress 통제가 되지 않는다.** 도구를 가진 하위 에이전트는 **볼 수 있는 자리에 있는 것을 읽는다.**

**고침**: 순수 판단 위임은 **빈 임시 디렉터리**에서 부른다(`proc_cwd`). 프롬프트에도 근거 범위를 명시했다. 격리 후 claude 는 *"시각적 내용은 파일을 열지 않았으므로 확인 불가 — 근거 범위 밖"* 으로 정직하게 갈랐다🟢. 비용도 0.281→0.102 로 줄었다.

**이는 쓰기 정책(`readonly`·`isolated`)의 읽기 쪽 짝인데 빠뜨리고 있었다.**

### 브라우저 채널에서 밟은 함정 넷

| # | 증상 | 원인 | 대응 |
|---|---|---|---|
| 1 | 3분 뒤 *"이미지 없음"* | 익명 가입 게이트 | 사유로 잡아 **185초 → 5.9초** |
| 2 | 빈 화면·입력창 0개 | **우리가 만든 사고** — 쿠키 '거부' 클릭이 설정 패널을 열어 앱을 덮음 | 클릭 대신 DOM 숨김 |
| 3 | 입력창 클릭 30초 타임아웃 | 보이지만 가려짐 | 후보마다 2.5초 클릭 시험 |
| 4 | 파이프라인에서만 실패 | Rosetta | 위 |

**선택자를 정본으로 적지 않았다** — 캐논의 *"값이 아니라 값을 얻는 방법이 정본"* 대로 3층(역할→편집가능→태그)으로 매 실행 재탐색한다. **로그인은 사람만** 하며 스크립트에 비밀번호를 다루는 코드가 없다.

## 2026-08-19 · codex 재시험 — 한도 소진 확인, 그리고 파서 결함 발견·수정

**계기**: P2 이후 계속 제외돼 있던 codex를 처음 다시 찔러 봤다. 안 될 가능성이 높다고 보고 시작했고 실제로 한도가 소진돼 있었다 — **그런데 예상 못 한 것이 우리 파서였다.**

**⚠️ codex는 실패도 stdout 이벤트로 보낸다**🟢 — 종료코드 1과 함께 `type:"error"`·`type:"turn.failed"` 줄을 싣고 본문 이벤트는 아예 없다. `_extract_codex`가 `item.completed`·`turn.completed`만 읽고 있어서 **`text=""` + `error=None`으로 통과**했다. 팬아웃에서는 stderr의 `Reading additional input from stdin...`이 대신 잡혀 **원인과 무관한 메시지**가 붙었다.

**같은 실수를 벤더만 바꿔 두 번 했다** — agy의 `error` 필드를 안 읽어 조용한 실패로 오인했던 것(§5)과 같은 부류다. 구조화 출력에서 **성공 경로만 파싱하고 실패 경로를 안 읽는** 습관이 원인이다.

**수정**: `type:"error"`·`turn.failed`를 `error`에 담는다. 실제 출력으로 확인했고 정상 스트림 오탐 방지도 단언으로 덮었다(`extract_response.py` 자체 테스트 **8→11단언**🟢). 하네스 끝단까지 확인 — 판정 `실패`에 사유가 그대로 표시된다.

**배선 자체는 정상이다**🟢 — 인증(`auth_mode: chatgpt`)·실행 경로·인자 조립·JSONL 파싱 전부 동작했다. **막힌 것은 한도뿐**이라 회복되면 `enabled: true` 하나로 바로 돈다.

**CLI가 재개 예정 시각을 알려준다**🟢 — 추정할 필요가 없다. [`config/limits.json`](config/limits.json) codex 항목에 기록했다(재시험 시점: 2026-08-21 05:54 이후).

상세 [findings §7.4](findings/README.md) · 원자료 `findings/raw/codex_limit/`.

## 2026-08-19 · 하네스 실호출 검증 · 재시도 정책 교정 · 단가 환산 장치

**실호출 3벤더 통과**(사용자 승인) — 과업 *"새벽 안개가 걷히는 숲을 2문단으로"*. claude 558자·grok 470자·agy 479자, **셋 다 정확히 2문단·프리앰블 0건**🟢. **병렬 확인**: 벽시계 24.7초 vs 개별 합 61.0초. 비용 합 약 0.095 USD(호출 5회). 원자료 `findings/raw/p3_smoke/`. 상세 [findings §7.2](findings/README.md).

**⚠️ 재시도 설계 결함을 발견하고 고쳤다** — 분량 위반에 재시도를 걸었는데 **1차와 완전히 같은 요청**을 다시 보내는 구조였다(제약을 프롬프트에 넣지 않으므로). 실측에서 2회 다 위반(470자→436자). 수렴하지 않고 비용만 쓴다.

- **고침**: 재시도는 **오류(타임아웃·실행 실패)에만** 건다. 분량은 세어서 보고만 하고 판단은 오케스트레이터가 한다.
- **더 위에서 막는다**(사용자 지시): *"글자 수를 지켜야 하는 일은 애초에 하위 에이전트에 위임하지 않는다"*를 [PROJECT_PLAYBOOK.md](PROJECT_PLAYBOOK.md) §3.1 규약으로 못박았다. `--max-chars`는 외부 규격이 강제할 때만 쓰는 선택 기능이다.
- **자기비평**: 실호출 시험에서 **아무도 요구하지 않은 글자 제약을 내가 만들어 넣고**(코드 경로를 돌려보려고) 그것이 안 지켜지는 것을 "결함"이라 보고했다. 결함 자체는 실재했으나 **없는 요구를 만들어 부풀린 것**이 문제였다.

**agy 비용 조사 — 계산은 하는데 내주지 않는다**🟢

바이너리에 `estimated_cost_usd`·단가 필드 3종·`CostAccumulator`·`CostSummary`가 **존재한다.** 그런데 네 경로 어디에도 값이 오지 않는다: JSON 출력(토큰만) · 서브커맨드(없음) · `~/.gemini/` 설정캐시(없음) · **대화 SQLite(토큰만, 비용 필드 비어 있음)**. 대화 DB를 읽기 전용으로 열어 프로토버프를 풀었더니 이번 호출의 토큰 수가 그대로 있었고(`1.4.2`=14587 등) **같은 메시지의 나머지가 전부 정수, 소수 0개**였다. 서버가 안 채우는지 구독제라 채울 값이 없는지는 **미특정**🟡. 상세 [findings §7.3](findings/README.md).

**단가 환산 장치를 붙였다** — [`config/pricing.json`](config/pricing.json) + `estimate_cost()`. 원자료 공급자가 토큰만 넘기고 받는 쪽마다 계산기를 새로 만들게 하는 것은 일을 덜 한 것이라는 지적을 반영했다.

| 원칙 | 구현 |
|---|---|
| **숫자를 지어내지 않는다** | 단가표를 **전부 `null`로** 두었다. 공식 출처 확인 후에만 채우고 출처 URL·측정일을 병기한다 |
| **조용히 0으로 계산하지 않는다** | input·output 단가가 하나라도 없으면 환산을 **포기**하고 `미제공`을 낸다 |
| **추정과 보고값을 안 섞는다** | 출력 표에 **`출처` 칸** 신설 — `벤더보고` · `추정` · `미제공` |
| **벤더 값을 덮지 않는다** | `cost_usd`가 있으면 환산하지 않는다 |

**usage 키 이름도 벤더마다 다르다**🟢 — 답변 키가 다른 것과 같은 함정이라 `USAGE_KEYS`로 흡수했다(claude·grok `cache_read_input_tokens` · agy `cache_read_tokens` · codex `cached_input_tokens`).

**후속 핸드오프는 보내지 않는다**(사용자 결정) — 적당한 수신처가 없다. 260818에 보낸 5건은 그대로 두고, agy 비용 조사 결과는 `findings` §7.3에 남겨 단가를 채울 주체가 정해질 때 넘긴다.

자체 테스트 **23 → 30단언**🟢. 단가 누락 시 미환산·과소계상 방지·벤더값 우선·키 정규화를 전부 단언으로 덮었다.

## 2026-08-19 · P3 팬아웃 하네스 구현 — 프로젝트 P1~P4 완주

**착수 조건이 충족돼서 지었다.** 프로젝트 원칙이 *"규격 없이 지은 하네스는 두 번 짓는다"*였고, 마지막 빈칸이던 **분량 지시 규칙**이 260818에 닫히면서 조건이 찼다. 그 규칙을 모른 채 지었으면 재시도 로직이 10분씩 멈추는 것을 코드에 굳혔을 것이다.

**신규 파일 3종** (표준 라이브러리만 · `--self-test` 23단언 통과🟢)

| 파일 | 무엇 |
|---|---|
| [`src/fanout.py`](src/fanout.py) | 진입점 — 선택 위임·정규화·검증·재시도·호출 상한 |
| [`src/vendors.py`](src/vendors.py) | 벤더별 명령 조립 — **인자 순서 함정을 한 곳에 가둔다** |
| [`config/limits.json`](config/limits.json) | ⭐ 조정 지점 — 상한·재시도·타임아웃·벤더 가용성 |

**사용자 코멘트로 설계가 바뀐 지점 넷** — 최초 제안을 그대로 짓지 않았다.

| 최초 제안 | 지적 | 반영 |
|---|---|---|
| *"4벤더 동시 팬아웃"* | 단독·부분집합 위임이 더 흔하다 | **선택 위임** — 기본 1개, 둘 이상일 때만 병렬 |
| 검증 상시 켬 | 안정화 후엔 불필요 | `--no-verify` |
| 재시도 상시 켬 | 같음 | `--no-retry` · `--retries` |
| *"코덱스 제외"* | **토큰 소진은 벤더 속성이 아니라 그때의 상태** | 벤더별 `enabled` 스위치로 일반화. codex는 `false` + 사유·재확인일 병기 |

**검증·재시도의 기본값은 켬으로 뒀다.** 끄는 것은 *"이 조합은 안정적이다"*를 아는 사람의 판단이고, 모르는 사람이 기본값으로 안전한 쪽에 있어야 한다.

**호출 상한 (사용자 승인)** — `max_calls_per_run: 12`. 약관 조사에서 Claude 한도의 전제가 *"ordinary, individual usage"*로 확인됐고(NOTICES.md §3), 사람이 안 보는 대량 반복은 그 전제를 벗어날 수 있어 코드에 박았다. **상한에 닿으면 예외가 아니라 정지 + 사유 출력** — 이미 받은 결과를 잃으면 비용만 쓰고 산출이 없다.

**⭐ 조정 지점을 최상위에서 링크했다**(사용자 요구) — `README.md` §0·§3 · `AGENTS.md` 트리거표 · `DOCUMENTATION_MAP.md` · `PROJECT_PLAYBOOK.md` §3.5가 전부 `config/limits.json`을 가리킨다. **값마다 `_근거` 키를 병기**했고, 자체 테스트가 근거 누락을 잡는다 — 근거 없는 숫자는 다음 사람이 못 고친다.

**⚠️ 쓰기 정책 (결정 3, 사용자 확정)** — `readonly` 기본 + `isolated` 옵션 둘 다 허용. **볼트 직접 쓰기 모드는 만들지 않았다.** 권한을 열었을 때 어디까지 쓰는지 실측하지 않았고(findings §9), 자동 반복과 쓰기 권한은 각각은 괜찮아도 **곱하면 위험하다.** `isolated`는 빈 임시 폴더만 주고 볼트 경로를 넘기지 않는다.

**규칙이 코드로 옮겨간 것들** — 이제 매번 기억하지 않아도 된다.

- 인자 순서 4종(`agy`는 `-p`가 마지막, `grok`은 `-p` 바로 뒤가 프롬프트)
- `stdin=DEVNULL` (codex가 stdin을 기다리는 함정)
- `--skip-git-repo-check` (비-git 볼트)
- grok `--tools ""` (순수 텍스트 위임 5배 가속)
- **`--max-chars`가 프롬프트에 들어가지 않는다** — 받은 뒤 하네스가 센다

**남은 것** — 실호출 검증은 아직 안 했다. P2 전례대로 **사용자 승인 후** 1회 돌린다.

## 2026-08-18 · grok 멈춤 원인 규명 · 약관 조사 종결 · 문서 4종 정정

**계기** — P4 집필 중 grok 실패에 대해 회피 처방(*"문단 수로 지시하라"*)만 적었는데, 사용자가 **원인 규명이 아니라 증상 회피**라고 지적했다. 도구가 문제인지 턴 수가 문제인지 갈라 보라는 요구였고, 그 지적이 옳았다.

**변인 분리 실험 5회 추가 (기존 4회 + 신규 5회 = 총 9회)**

| # | 지시문 | 분량 지시 | 도구 | 결과 | 소요 | 턴 |
|---|---|---|---|---|---:|---:|
| A | 짧음 | `80~100자` | 기본 | 성공 | 42초 | — |
| B | 짧음 | `800~1200자` | 기본 | 성공 | 5분 20초 | 4+ |
| C | 짧음 | `800~1200자` | `--tools ""` | 성공 | 65초 | 3 |
| D | 2,987B | `800~1200자` | `--tools ""` | 실패 | 10분 초과 | — |
| E | 2,987B | `10문단` | 기본 | **성공** | **2분 27초** | **1** |

**결론**🟢

- **도구 가설 기각** — D가 도구를 끄고도 실패했다. 단 도구는 **가속기**다(B 대 C에서 5배).
- **턴 수 가설 기각** — 무제한에서 실패했고, `--max-turns 1`은 본문을 통째로 잃는다.
- **원인 = 긴 지시문 + 정확한 글자 수 목표** → 수렴하지 않는 검산 루프. 실험 E의 `turns=1`이 **루프 미개시**를 보인다.
- **분량 크기는 원인이 아니다** — 성공한 E(1,925자)가 실패한 D의 목표 상한보다 길다. 갈리는 축은 **모델이 세야 하는 단위인가**다.

**처방 3층 (원인 제거는 ①뿐)** — ① 분량은 문단 수·항목 수로 지시 · ② 순수 텍스트면 `--tools ""` · ③ `--max-turns 1` 금지.

**반영한 문서 4종**

| 문서 | 무엇 |
|---|---|
| [`findings/README.md`](findings/README.md) | **§7.1 신설** — 실험표·기각 가설·처방 3층. §0 요약을 함정 2건→3건으로 |
| [`inventory/README.md`](inventory/README.md) | §1.2 복붙 레시피에 **분량 지시 절** 추가 |
| [`PROJECT_PLAYBOOK.md`](PROJECT_PLAYBOOK.md) | §3을 **3.1~3.4로 재구성** — 지시·호출·금지·검증 |
| 리포트 §4.3 · §2 · §6 · 부록 A·B | **추기 콜아웃**으로 정정 이력 남기고 판정을 🟡→🟢 격상. `DATAPACK.md`에 **D12b 신설** |

**약관 조사 종결 (사용자 확정)** — [`NOTICES.md`](NOTICES.md) §3. Claude는 공식 법무 문서가 *"ordinary, individual usage"* 전제로 **명시적 허용**🟢. OpenAI·Google·xAI는 원문 미확인🟡이나 금지 조문도 찾지 못했다. **현재 규모에서 문제 없음으로 종결**하고, 사람이 지켜보지 않는 대량 반복(P3 하네스)으로 가면 그 시점에 재판단한다. 절차 위반 기록(*확인 후 진행*이라 적고 안 함)은 지우지 않고 남겼다.

**관측 (판단은 남의 스코프)** — `policy_check.py`가 `Code/prompt/` 잠금 드리프트 2건을 낸다. `CODEX_DELEGATION_GOVERNANCE.md`가 `uchg` 없이 풀려 있다. **이 프로젝트 편집과 무관**하다(우리 수정은 전부 `prompt/` 바깥). **핸드오프를 보내지 않았다** — [[COORDINATION]] §2.4가 *"`uchg`는 iCloud 동기화로 저절로 벗겨진다"*를 이미 실측 2건과 함께 기록해 두었으므로 새 정보가 아니다. 재잠금은 `<주소>`가 `policy_edit.sh`로 한다.

## 2026-08-18 · 제언 5건 핸드오프 발신 (P4 후속)

리포트 §7 로드맵의 다섯 제언을 소관 역할에 넘겼다. **조문 초안을 싣지 않고 관측·선택지·한계만 넘겼으며**, 채택은 소유자 판단이다. **연 핸드오프는 우리가 닫지 않는다**([[COORDINATION]] §2.2 자기 수신 금지).

| 수신 | 사안 | impact |
|---|---|---|
| `<주소>` | 레벨 사다리가 2벤더만 덮는다 — 노력 어휘 실측 4종 첨부 | medium |
| `<주소>` | 위임 조문이 `codex` 단일 전제 — 인자 순서·출력 키·권한 게이트 3축 | medium |
| `<주소>` | **정량 제약은 구조가 아니라 습관 쪽** — 캐논 빈칸 하나를 실측으로 채움 | medium |
| `<주소>` | **채널 표가 낡았다** — Gemini "웹 채팅만" 기술이 실측과 어긋남 + 비용 관측 인계 | medium |
| `<주소>` | CLI가 `total_cost_usd`를 직접 보고한다 — 소모량 재료 | low |

**세 번째가 이 세션의 핵심 제언이다.** [[NEW_WORK]] §E가 *"구조 규칙은 지시로 지켜지고 습관 규칙은 안 지켜진다"*를 갈라 뒀는데 **정량 제약(글자 수)이 어느 쪽인지 분류가 없었다.** 겉보기엔 구조로 읽혀 다들 지시로 걸어 왔고, 우리도 그랬다가 **서로 다른 방향으로 두 번 깨졌다** — Claude는 안 세고 틀린 값을 단정했고 grok은 세려다 루프에 빠졌다. 그래서 습관 쪽으로 분류하고 기계 검증으로 옮기자는 제안이다.

**네 번째는 시간 민감하다** — 자매 프로젝트가 Gemini를 배정 후보에서 빼고 있을 수 있다.

## 2026-08-18 · P4 제언 리포트 발행 (3벤더 협업)

**한 일**

- [`Report/260818_MultiVendorWiring_HeadlessCallSpec_Report.md`](../../Report/260818_MultiVendorWiring_HeadlessCallSpec_Report.md) 발행 — 8장·부록 4종·약 27,000자.
- 근거 묶음 [`260818_..._bundle/`](../../Report/260818_MultiVendorWiring_HeadlessCallSpec_bundle/) — `DATAPACK.md`(참값 정본 D1~D16) · `figures/`(SVG 도표 2장 + mermaid 소스) · `delegation/`(위임 원자료 12건) · `audit_ws/`(감사 격리 워크스페이스).
- `Report/README.md` 색인 등재(`agent-system` 20→21편) · `Code/PROJECTS.md` 초록 갱신(v65→v66).

**착수 전 체크포인트 (정책 필수)**

- **레벨 −1** 확정(사용자). 정책값 `Opus 5 · medium`.
- **내 노력 실측**🟢 — 03:13 조회 `low` → 변경 요청 → 03:22 재측정 `medium`. 전사 `effort` 필드에서 읽었고 추정하지 않았다.
- **믹스**: 초안·감사·가독성을 Grok + Antigravity에 **각 작업마다 2벤더 병렬**로 걸고, 논지·신뢰마커·자기비평·최종 게이트는 소유자가 쥐었다.

**3벤더 협업 실제 (호출 10회)**

| 단계 | 담당 | 결과 |
|---|---|---|
| 3장·4장 초안 | Grok + Antigravity 각 1 | 4건 확보, 종합해 다시 씀 |
| 따지는 감사 — 수치 | Grok + Antigravity | Grok 7건 · agy 2건 지적 |
| 따지는 감사 — 논리 | Grok + Antigravity | Grok 5건 · agy 6건 지적 |
| 가독성 게이트 | Grok + Antigravity | Grok 채택·agy 기각(경어체 유입) |
| 읽는 감사(형식·문체) | **기계** | 위임 안 함 — 캐논 조문 |

**감사가 잡은 초안 결함 8종 (전부 수정)**🟢

- 제목·초록이 *"성능이 아니라 인자 순서"*로 **성능을 원인에서 배제** — 스스로 그은 범위 위반. 제목을 *"이 조사에서 겪은 실패는 전부 배선에서 났다"*로 좁혔다.
- 초록이 `grok` 멈춤 원인을 🟢로 격상(본문은 🟡) — **확신도 불일치**. 초록에서 원인 주장을 뺐다.
- *"문서 수정이 효과를 냈다는 직접 증거"* — 전후 모델이 다르고 같은 회차에 새 빈칸 3건이 나왔다. **정황**으로 강등했다.
- *"정량 제약을 지시하면 스스로 확인하려 든다"* 뒤에 *"Claude는 확인하지 않고"* — **자기모순**. 두 실패를 갈라 적었다.
- 프리앰블 차단을 단문 1회로 일반화 → *"두 과업 각 1회"*로 한정.
- *"`grok inspect`가 가장 풍부하다"* — 우열 판정이며 `codex doctor`·`claude doctor`를 **실행하지도 않았다**. 비교를 지웠다.
- *"약 30회"* 호출·*"13배"* 비 → 보존 21건(실측)/45회 안팎(추정)으로 갈랐고 비를 **13.67**로 정정.
- 참값 정본 누락 5건 → `DATAPACK.md` D12~D16 신설.

**감사 벤더가 갈렸다**🟢 — Grok이 13.67 비·호출 횟수를, Antigravity가 노력 재측정 시각·`grok inspect` 범위 이탈을 **단독으로** 잡았다.

**새 발견 — `grok` 헤드리스는 에이전틱이다**🟢

지시문에 `800~1200자` 글자 수 제약을 넣자 `grok`이 세려고 도구를 호출해 **두 차례 무응답**(10분·9분)으로 끝났다. `--max-turns 1`을 걸면 `stopReason: cancelled`로 끊기고 본문 대신 *"분량을 맞추기 위해 초안 글자 수를 먼저 세겠습니다"*만 돌아왔다. **분량 지시를 문단 수로 바꾸자 2분 19초에 정상 완료**했다. 원자료 `findings/raw/grok_charcount_hang.json`, 참값 `DATAPACK.md` D12. 원인은 유력 가설이며 확정하지 않았다🟡.

**도표 — mermaid 코드펜스를 쓰지 않았다**

사용자 확인(260818): 이 볼트 Obsidian에서 mermaid 렌더 문제가 있다. `mmdc`가 없고 설치는 되돌리기 어려운 변경이라 **SVG를 직접 작성**했다(의존성 0). mermaid 소스는 `figures/mermaid_src.md`에 provenance로 보존했다.

**기계 게이트 결과**

- 통과: 골격 10단계 · 마커 체계 A 단일(✅🔬 0) · 위키링크 0 · 각주 0 · mermaid 펜스 0 · 표행 200자 이하 · h4 미사용 · 로드맵 상태 어휘 통제목록 · tell 목록 0.
- 수정: 연결어미 뒤 쉼표 3건 · 오타 `헤드라인 모드`→`헤드리스 모드` · 미수정 잔존 *"약 30회"* 1건.
- **미해소**: 서체 전환 3회 초과 문장이 남아 있다🟢 — 낭독이 선택 게이트여서 내린 판단이고 §6.2에 부채로 적었다.

**다음**

- 제언 5건 핸드오프는 **아직 발신하지 않았다**(사용자 지시로 보류 중).
- P3 하네스는 약관 확인이 선행 조건이며 확인 주체는 계정 소유자다.

---

## 2026-08-18 · 사용자 검토 반영 — 렌더 수정 · 정책 감사 · 콜드스타트 검증

**한 일 (사용자 지적 3건)**

1. **표 렌더 깨짐 수정** — `README.md` 요구사항 절의 표가 불릿 안에 2칸 들여쓰기돼 있어 Obsidian에서 렌더되지 않았다. 표·콜아웃을 최상위로 빼냈다. 프로젝트 전체를 전수 검사해 같은 유형 0건 확인(들여쓴 표·인용·코드펜스 전부 없음).
2. **Code 세칙 정독 후 준수 감사** — 아직 안 읽었던 [WRITING_STYLE.md](../prompt/WRITING_STYLE.md)·[PYTHON_FILE_STANDARD.md](../prompt/PYTHON_FILE_STANDARD.md)를 읽고 산출물을 대조했다. 위반 2종 수정(아래).
3. **콜드스타트 검증** — 하위 에이전트(Claude CLI)를 사전지식 없이 세워 우리 문서만으로 하위하위 에이전트 호출에 성공하는지 시험했다. **성공** — [findings §10](findings/README.md) 신설.

**정책 감사 결과**

| 조문 | 판정 |
|---|---|
| WRITING_STYLE §1 포터블 링크(위키링크 금지) | ✅ 위반 0건 |
| WORKING_DOCTRINE B5 경로 이식성(사용자명 절대경로 금지) | ✅ 위반 0건 (문서·코드 모두 `${HOME}`·플레이스홀더) |
| WRITING_STYLE §1 헤딩 계층(h1→h2→h3) | ✅ 건너뜀 0건 |
| WRITING_STYLE §1 **긴 나열 셀 금지** | ❌ **위반 → 수정** (최장 355자 행) |
| WRITING_STYLE §1 **bold 절제**(한 줄 3개 이상) | ❌ **위반 → 수정** (reader 문서 4줄) |
| PYTHON_FILE_STANDARD 전 항목 | ✅ `__main__` 자체테스트·한글 주석·표준 라이브러리·경로 하드코딩 없음 |
| WORKING_DOCTRINE A14 프론트매터 | ✅ reader `.md` 9종 전부 부착 |

- **긴 셀 수정**: `inventory/README.md` §1 9축 표를 플래그명만 남기고 단서를 §1.1 벤더별 불릿으로 분리 · §2 조회 경로 6열 표를 3개 작은 표로 분해 · `README.md` 함정 4개 표를 불릿으로 전환. 최장 행 355자 → **161자**.
- **미수정 판단**: `AGENTS.md` 트리거표는 최장 252자로 남겼다. WRITING_STYLE §0이 정책 문서를 유형 (C) *terse 우선*으로 분류하고, 긴 셀의 대부분이 링크 경로라 쪼개면 라우터 기능이 상한다. `CHANGELOG.md`도 유형 (B) *포맷 유지* 대상이라 bold를 손대지 않았다.

**콜드스타트 검증 증거**

- 설계: `/tmp`에서 실행해 볼트 자동로드를 끊고 `--add-dir`로 프로젝트만 읽게 했다. **준 것은 디렉터리 경로 1개 + 과업 1줄**이며 플래그·경로는 알려주지 않았다.
- 결과🟢: agy·grok **2/2 성공, 1차 시도, 재시도 0회, 막힌 지점 없음**. 93초 · 14턴 · $0.50.
- 하위 에이전트가 **벤더마다 다른 플래그 순서를 정확히 적용**했다(agy는 플래그 앞·grok은 `-p` 뒤). findings §2가 없었으면 반드시 밟았을 함정이다.
- 스스로 `< /dev/null`을 붙이고 `extract_response.py`로 글자수를 직접 셌다 — 자기보고를 쓰지 않았다.
- **문서 빈칸 3건을 하위 에이전트가 신고**했다(cwd·agy 권한 플래그 조건·출력 저장 위치). 셋 다 [inventory §1.2 복붙 레시피](inventory/README.md)를 신설해 닫았다.
- 원자료: `findings/raw/coldstart_task.txt`·`coldstart_result.json`.

**콜드스타트 2차 — 오케스트레이터를 벤더별로 교체해 재현 (같은 날, 사용자 지시)**

1차의 한계였던 *"Claude 하나로만 했다"*를 닫았다. Grok Build와 Antigravity를 오케스트레이터 자리에 앉히고 대상을 3종(claude·agy·grok)으로 넓혔다. codex는 사용자 지시로 제외(토큰 소진).

| 오케스트레이터 | 대상 | 성공 | 재시도 | 턴 | 소요 | 비용 |
|---|---|---|---|---|---|---|
| Claude (1차) | 2종 | 2/2 | 0 | 14 | 93초 | $0.50 |
| Grok Build | 3종 | **3/3** | 0 | 8 | 135초 | $0.037 |
| Antigravity | 3종 | **3/3** | 0 | 1 | 57초 | 미제공 |

- **세 벤더 전부 1차 시도에 전원 성공**🟢 — 문서가 벤더 중립으로 작동한다.
- **§2 플래그 순서를 셋 다 정확히 적용**🟢 — Grok·agy 모두 보고에 *"agy는 `-p` 마지막, grok은 `-p` 직후"*를 명시했다.
- **§1.2 신설이 효과를 냈다**🟢 — agy 오케스트레이터가 *"추측해야 했던 사항 없음"*을 보고했다. 1차에서 신고된 빈칸 3건이 2차에서 사라졌다.
- Grok은 `NOTICES.md`(egress)까지 읽었고, §6(병렬 충돌 없음)을 근거로 **스스로 병렬 호출을 택했다**🟢.

**⚠️ 2차에서 새로 드러난 것 2건**

1. **우리 원자료가 다음 콜드스타트를 오염시킨다**🟢 — Grok이 `findings/raw/coldstart_task.txt`(1차 과업 원문)를 읽었다. 결과는 흔들리지 않지만(그 파일에 명령이 없다) *"문서만 읽고 알아냈나"*와 *"이전 답안을 봤나"*가 섞인다. → [PROJECT_PLAYBOOK §2.1 콜드스타트 재시험 절차](PROJECT_PLAYBOOK.md) 신설, `findings` 원자료 표에 경고 추가.
2. **턴 수는 벤더 간 비교 불가**🟢 — agy가 하위 CLI 3개를 호출하고도 `num_turns: 1`을 보고했다(Claude 14·Grok 8). 진행량 지표로 쓰면 안 된다. PLAYBOOK에 경고 명시.

**관측만 기록 (판단은 자매 프로젝트 소관)**

- 같은 과업의 오케스트레이터 비용이 Grok $0.037 대 Claude $0.50으로 갈렸다🟢. **우열 판단은 범위 밖** → `<주소>`.

**한계 (명시)**

- **codex는 오케스트레이터로 미검증**(토큰 소진, 사용자 지시).
- 과업이 단발 호출이라 **다단계·실패 복구는 여전히 미검증**.
- 오케스트레이터마다 1회 측정.
- Grok이 신고한 작은 빈칸 3건 미해결(출력 디렉터리·병렬 권장 여부·모델/노력 기본값) — 결과에 영향 없어 P4에서 정리.

**다음**

- P4 제언 리포트를 먼저 권고한다. P3(자동 반복 호출)는 `NOTICES.md` §3 약관 확인이 선행 조건이고 그 확인 주체가 사용자다.

---

## 2026-08-17 · P2 배선 검증 완료 (7항목 전부 통과)

**한 일**

- [`findings/README.md`](findings/README.md) 작성 — 7항목 판정 + 새 함정 2건 + 미검증 6건. 원자료 10건은 `findings/raw/`에 원문 보존.
- [`scripts/extract_response.py`](scripts/extract_response.py) 작성 — 4종 출력 형식을 흡수해 답변·비용·토큰을 뽑고 글자수 제약을 판정한다. 표준 라이브러리만·한글 주석·`--self-test`.
- 사용자 승인(260817): 7항목 전부 실행. 실제 호출 약 20회.

**검증 증거 (전부 실행 결과)**

- **구조화 출력이 프리앰블을 막는다**🟢 — 같은 프롬프트에 4종 전부 답변이 `5` 하나만. Grok은 지우는 게 아니라 **`thought` 필드로 격리**한다(후처리 절단보다 안전).
- **답변 키가 벤더마다 다르다**🟢 — codex=JSONL `item.text` · claude=`result` · agy=`response` · grok=`text`. **codex만 줄 단위 스트림**이라 `json.load()`가 안 통하고, 앞에 비-JSON 잡음 줄(`Reading additional input from stdin...`)이 붙는다.
- **⚠️ 새 함정 1 — `-p` 바로 다음은 항상 프롬프트여야 한다**🟢. agy·grok의 `-p`는 다음 토큰을 프롬프트로 먹는다. `agy -p --output-format json "…"`은 프롬프트가 문자 그대로 `"--output-format"`이 되고, **권한 에러처럼 보이는 메시지**(`a tool required the "command" permission`)를 내서 **엉뚱한 곳을 고치게 만든다.** 안전 순서: codex=프롬프트 마지막 · claude=자유 · **agy=플래그 먼저 후 `-p "프롬프트"`** · **grok=`-p "프롬프트"` 후 플래그**.
- **⚠️ 새 함정 2 — agy는 헤드리스에서 도구 권한이 자동 거부**🟢. 승인을 물을 수 없어 답변이 비어 나온다 → `--dangerously-skip-permissions` 필요.
- **agy 노력 이중 지정 해소**🟢 — 모델명 접미와 `--effort`는 **상호배타**이며 종료코드 1 + JSON `error` 필드로 명확히 거부한다(조용한 실패 아님). `thinking_tokens`가 노력을 직접 드러낸다: low=0 / medium=71 / high=139. **`agy models`에 없는 bare 모델명(`gemini-3.7-flash`)이 유효**하다 — 목록이 전부가 아니다.
- **한글·따옴표·백틱·`$HOME`·이모지·빈 줄이 섞인 379바이트 프롬프트, 4종 전부 전송 사고 0건**🟢.
- **경로 띄어쓰기 2군데 + 비-Git 디렉터리에서 4종 전부 동작**🟢(`git rev-parse` 실패 확인). codex만 `--skip-git-repo-check` 필요. → `<주소>`의 P1 미검증 선행 항목 둘에 그대로 답한다.
- **4종 동시 병렬 호출 충돌 0건**🟢 — 벽시계 33초, 출력 4개 전부 온전.
- **정량 제약 자동 검증 가능**🟢 — 100자 제약에 codex 48 / claude 29 / agy 83 / grok 54, 전부 통과. 추출기 자체 테스트 8단언 통과.

**관측만 기록 (판단은 다른 스코프 소관)**

- **claude·grok은 JSON에 `total_cost_usd`를 담아 준다**🟢(claude 0.07331 / grok 0.00599, 같은 과업). codex·agy는 토큰만. → `<주소><계정>`·`<주소>`에 넘길 재료.
- 토큰 사용량(`usage`)은 4종 전부 제공한다🟢.

**정정**

- agy 충돌 조합을 처음에 "조용한 실패"로 오인했다. 실제로는 종료코드 1 + `error` 필드로 명확히 보고하며, **우리 파서가 `error` 필드를 안 읽은 것**이 원인이었다. 추출기에 `error` 처리를 넣었다.

**다음**

- P3 팬아웃 하네스, 또는 P4 제언 리포트. 어느 쪽을 먼저 할지 사용자 결정 대기.

---

## 2026-08-17 · P1 인벤토리 조사 완료

**한 일**

- [`inventory/README.md`](inventory/README.md) 작성 — 호출 규격 **9축 × 4벤더** 표 · **조회 경로 3층** · 모델·노력 스냅숏 · 갱신 절차 · 미검증 7건.
- 원자료 수집(생성물): `inventory/{codex,claude,agy,grok}/` — `--help` 원문 4종 · 모델 추출 3종 · `grok inspect`.
- 사용자 결정 반영(260817): 조회를 **공식 명령에서 멈추지 않고 설정·캐시·바이너리까지 파고들되**, ①최종 갱신 시점을 명시 ②갱신 주기를 문서화 ③**"어디를 열어봐야 답이 있나"를 체계적으로 기록**한다.

**검증 증거 (전부 실행 결과)**

- **모델 목록 조회 명령은 4벤더 중 둘만 갖는다**🟢 — `agy models`(14개) · `grok models`(2개). GPT·Claude는 없다.
- **GPT는 캐시 파일에 있다**🟢 — `~/.codex/models_cache.json`(`fetched_at` 2026-08-16T20:40Z, `etag` 포함 = 벤더 API 응답 사본). 모델 7개 · 노력 최대 6단(`ultra` 포함).
- **Claude는 바이너리 문자열까지 내려가야 나온다**🟢 — `~/.claude/settings.json`이 `{}`이고 모델 캐시가 없다. `strings`로 현세대 4종(`claude-opus-5`·`sonnet-5`·`fable-5`·`haiku-4-5`) 확인. **가장 취약한 경로**라 문서에 그렇게 표기.
- **노력 어휘가 벤더마다 다르다**🟢 — GPT 6단(`…max·ultra`) · Claude 5단(`…max`) · Grok 4단(`…xhigh`) · Gemini 3단. **공통분모는 low·medium·high 셋뿐**이라 4종 동일 조건 비교는 이 안에서만 가능하다.
- **노력을 지정하는 자리도 다르다**🟢 — Claude/Grok은 전용 플래그, GPT는 config 오버라이드(`-c model_reasoning_effort=`), **Gemini는 모델명 접미(`-high`)와 `--effort` 플래그가 이중으로 존재**(상호작용 미검증).
- `grok inspect`가 설정·권한·스킬·프로젝트 지침을 한 번에 보여준다🟢 — 4종 중 진단 명령이 가장 풍부하다.

**관측만 기록 (판단은 `<주소>` 소관)**

- `agy models`에 `claude-opus-4-6-thinking`·`claude-sonnet-4-6`·`gpt-oss-120b-medium`이 있다🟢.
- Grok 두 모델 모두 컨텍스트 500,000🟢.

**미검증으로 남긴 것** (추정으로 메우지 않음): agy `--effort`와 모델명 접미의 상호작용 · Claude 구세대 모델 호출 가능 여부 · `grok models`가 미인증 상태에서 목록을 내는 이유 · agy 모델 캐시 위치 · agy `--version` 지원 · 약관상 반복 호출 허용 범위 · 구조화 출력이 프리앰블을 막는지.

**다음**

- P2 배선 검증. 실제 호출이 들어가므로 **착수 전 사용자 체크포인트**(호출 횟수·예상 소모 고지).

---

## 2026-08-17 · 프로젝트 개설

**한 일**

- 프로젝트 스캐폴드 생성: `AGENTS.md`(라우터·`scope: <주소>`)·`CLAUDE.md`·`README.md`·`DOCUMENTATION_MAP.md`·`PROJECT_PLAYBOOK.md`·`NOTICES.md`·`CHANGELOG.md`·`.gitignore`.
- 워크스페이스 카탈로그 [`Code/PROJECTS.md`](../PROJECTS.md)에 별칭 `multivendor-wiring`으로 등록.
- 자매 프로젝트 `<주소>`과의 **경계를 명문화** — 이 프로젝트는 *어떻게 부르나·무엇을 부를 수 있나*, 저쪽은 *어느 모델을 어디에 쓰나*. 판별 질문: "이 사실은 모델을 바꿔도 그대로인가?"

**예비 실측 (개설 전, 4벤더 각 1회 호출)**

- 네 벤더 전부 헤드리스 응답 확인🟢 — codex(gpt-5.6-sol, 4.7s) · claude(Sonnet 5, 5.8s) · agy(Gemini 3.7 Flash, 8.4s) · grok(Grok 4.6, 5.2s).
- 함정 넷 관측🟢 — ①`< /dev/null`로 stdin을 막지 않으면 `codex`가 대기 ②`codex`는 `--skip-git-repo-check` 필수(볼트가 git repo 아님) ③`-p` 헤드리스인데 Grok·Claude가 프리앰블 유출 ④**Claude가 683자를 "599자"로 자기보고** — 하위 에이전트의 정량 자기보고를 근거로 쓰면 안 된다.
- `agy models`가 자기 벤더 밖 모델(Claude·GPT-OSS 계열)을 노출🟢. 이것의 **의미 판단은 `<주소>` 소관**이라 관측만 기록.
- `agy`는 첫 호출이 Google OAuth 미인증으로 60초 타임아웃 실패 후, 사용자 로그인 뒤 성공. 인증 만료가 조용한 실패 모드임.

**결정 (사용자 확정)**

- 이 프로젝트는 **기초 연구**다. 산출은 **제언까지**이며 `_meta/` 정책 반영은 하지 않는다.
- 핸드오프는 **아직 작성하지 않는다** — 작업 중 사정 변경 가능성이 있어 P1·P2 이후로 미룬다.

**다음**

- P1 인벤토리 조사 착수 (9축 × 4벤더). 조회 명령 위주라 크레딧 소모 거의 없음.

## 260821 — 노력 등가 오류 정정 · 모델 단위 분리 · 기능 가부표

**사용자 지적 4건을 반영했다.** 셋은 문서가 실제와 다른 것을 가리키던 오류이고, 하나는 누락이었다.

### 1. ⚠️ "공통분모 노력 = 같은 조건" 은 틀렸다 (정정)

우리는 여러 문서에 *"`low`/`medium`/`high` 안에서 고르면 넷을 같은 조건으로 비교할 수 있다"* 고 적어 왔다. **어휘가 같다고 자리가 같지 않다** — `high` 가 `agy` 에서는 **천장(3/3)**, `codex` 에서는 **중간(3/6, 위에 xhigh·max·ultra)** 이다.

공통분모가 보장하는 것은 *"넷 다 그 이름의 플래그를 받는다"* 뿐 — **어휘 호환성이지 등가성이 아니다.**

- 영향: R1·R2 를 *"넷 다 medium 으로 맞췄다"* 고 기술한 것은 무효. **실험 결론은 뒤집히지 않는다**(잰 것은 프롬프트 생성 벤더의 품질이지 평가자 노력이 아니다). 발행 리포트 본문 주장에는 들어가지 않았다.
- 고친 곳: `VENDOR_LADDER §2`(자리 표·목적별 선택법) · `config/limits.json` `_노력_공통분모` · `EXPERIMENT_SPEC` · `inventory §4` · `src/vendors.py` · **`findings §7.16` 신설**
- 새 규약: **수치 옆에 어휘 위치를 병기한다** — `agy high(3/3)` · `codex high(3/6)`

`--tools ""` · `readonly` · 자기선호 정의에 이어 **한 표기가 실제와 다른 것을 가리킨 네 번째 사례**다.

### 2. 벤더 ≠ 모델 — 뭉개지 않는다

`VENDOR_LADDER` 는 벤더 단위 11행인데 모델 언급이 3회뿐이었다. **Claude 안의 Fable·Opus·Sonnet·Haiku 넷, Codex 안의 Sol·Terra·Luna 셋은 위계가 있더라도 기능적으로 별개다.**

- `§0ⓐ` 신설 — *"이 표에서 '`claude` 가 된다'는 우리가 시험한 그 모델이 됐다는 뜻이다. 같은 벤더의 다른 모델로 일반화하지 마라."*
- 미검증 절에 **모델별 분해 부재를 이 표의 최대 한계로 승격**
- `agy` 가 타사 모델(claude·gpt-oss 계열)을 노출하는 건도 미검증으로 명시(NOTICES §2 반출 함의)

### 3. 버전명·측정일을 붙인다

버전명은 자주 바뀐다(볼트 실측: Opus 4.8 에서 성립하던 `Fable·low > Opus·xhigh` 가 Opus 5 에서 소멸).

- `§0ⓑ` 신설 · **`§6.5` 신설** — 실제 시험한 조합을 버전·측정일과 함께 표로. `codex` = `gpt-5.6-sol`, 260821 재검증(한도로 오래 미검증이었다)
- **값이 아니라 조회 경로가 정본**임을 명시 — `config/limits.json` 이 정본, 문서는 스냅숏, `inventory §3` 에 재조회 명령

### 4. 기능 가부표 — 시도 전에 본다 (신설)

*"지금 되는 것과 안 되는 것"* 이 여러 문서에 흩어져 있었다. `VENDOR_LADDER §7` 로 한 표에 모았다: 이미지 생성은 **grok 웹 채널만**, 영상도 동일, **음악은 넷 다 ❌**(수노 봇 검증), 쓰기 봉쇄는 **grok ⛔**, 오케스트레이터는 **codex ⛔**.

하네스가 **거절하는** 조합도 함께 적었다(`grok`+`project` · `--model`+다벤더 · 확정 오류 재시도). **거절이 곧 안전장치다** — 조용히 무시하면 호출자가 됐다고 믿는다.

진입점 연결: `AGENTS.md` 트리거 표에 *"이게 되나 안 되나"* · *"모델·버전을 고른다"* 2행 추가.

게이트: `vendors` 21 · `fanout` 50 단언 통과.

## 260821 (2) — 외부 증거 취합 1~4단계 · 웹 채널 배선 · 가부 실험 3건

**사용자 승인**: 회차 비싼 과업 실험 대신 **외부 증거를 대량 취합해 배치 룰 후보를 만들고, 우리 실측과 어긋나는 칸만 직접 잰다.** 수집→대조 라운드 최대 3회.

### 산출물 (`research/`)

| 파일 | 무엇 |
|---|---|
| `AGGREGATION_PROTOCOL.md` | 0단계 — 🔷 신설·출처 등급 T1~T4·인용 의무 4종·자기 회피·충분 기준 |
| `PREREGISTRATION.md` | 0′단계 — 🔵 사용자 지침을 **수집 전에** 못박음(사후 합리화 차단) |
| `CAPABILITY_PROBE_260821.md` | 1′단계 — 가부 실험 3건 |
| `DISTILLED_RULES.md` | 3단계 — 🔷 배치 룰 후보(취합: `claude-fable-5·high`) |
| `STAGE4_CONTRAST.md` | 4단계 — 사전등록 채점 + 우리 실측 대조 + **직접 잴 표적 5순위** |

**회계**: 수집 14건 · 대조 6건 · **판정 173건 중 채택 129(74.6%) / 폐기 44(25.4%)** · 2라운드 조기 종료.

### 🔴 정정 3건 (전부 "막았다고/된다고 믿었는데 아닌" 부류)

1. **`grok` 에 쓰기 봉쇄 수단이 있다** — 축 D 의 *"없다"* 가 틀렸다. `--sandbox <PROFILE>` 이 있고 **`$HOME` 쓰기를 실제로 차단**한다(카나리 확인). 없는 프로필을 주면 **시작을 거부**한다 — **fail-closed**. ⚠️ `/tmp` 는 열려 있어 코드는 아직 안 고쳤다(반쯤 고치면 잘못된 믿음이 다시 생긴다).
2. **웹 검색 기본값이 벤더마다 다르다** — `claude` 는 권한이 없어 **조사를 거부**했고(3건 전량 공백), **`agy` 는 도구를 가진 채로 기억에서 2024년 자료를 답했다.** 후자가 위험하다 — 그럴듯해서 안 띈다. `build_command(web=)` + `fanout --web` + `WEB_SUPPORT` 지도 신설.
3. **`codex` 는 헤드리스 웹 조사를 못 한다** — `exec --search` 는 인자 오류, `--search exec` 와 `-c tools.web_search` 는 브라우저 플러그인으로 새어 `No browser is available`. **조용히 무시하지 않고 거절한다**(축 D 의 grok 과 같은 원칙).

### 🔷 발견 — 우리 정정이 외부 수치로 확증됐다

**`gpt-5.6-sol`(medium) 62.9% = `claude-fable-5`(max) 62.9%** (Terminal-Bench Hard, T1). 260821 노력 등가 정정(`findings §7.16`)의 근거가 구조적 논증뿐이었는데 **독립 수치가 붙었다.**

**그리고 우리가 몰랐던 것**: 노력 축은 **품질 레버가 아니라 비용 레버**다. 확인된 동일 모델 노력 상승 효과가 Claude `xhigh→max` **+0**, Grok `low→high` **+2**, GPT `medium→max` **+3.0**(유일하게 버는 사례). **우리 하네스는 노력을 품질 다이얼로 다뤄 왔다** — 표적 2순위.

### 사전등록 채점 — 내 예측은 대부분 틀렸다

- P1(🔵 Claude 로스터) **3/4 확증**, Fable 칸만 흔들림 — T1 은 `Opus 5`(63) ≥ `Fable 5`(62)이고 **벤더 자체 문서**가 *"1/3 비용으로 추월"* 이라 적는다
- P2(모델 적으면 노력축) **반증** — Grok 은 모델 2개인데도 모델축(+23 vs +2)
- P3 Codex `❓` **채워짐** — Sol/Terra/Luna 가 판단밀도 사다리로 깨끗이 정렬
- P3 Gemini·Grok `🟡` **둘 다 반증** — **명명 관행 추론은 4칸 중 1칸도 못 맞혔다**

### 🔴 규약 위반 기록

자기 회피 §7(검증자 ≠ 수집자 ≠ 대상)을 **지키지 못했다.** codex 웹 불가로 웹 가능 벤더가 셋이 되면서 3자 분리가 무너졌다. 완화로 **항목별 교차**(각 검증자가 상대편 수집분만)를 썼고 자기 벤더 판정은 0건이다. §7 은 개정 대상.

게이트: `vendors` 21 · `fanout` 50 단언 통과.

## 260824 — `ultra` 오류 재정정 · 모델별 노력 칸 · 메타 헌법 결함 4건 발송

### 🔴 우리가 틀렸다 — `ultra` 는 노력 값이 아니다

`<주소>` 가 신설한 `_meta/MODEL_CHOICE.md` 가 우리를 지목했다. **받아 적지 않고 직접 재확인했고, 그쪽이 옳았다**(codex-cli 0.149.0-alpha.4).

| 준 값 | 결과 |
|---|---|
| `ultra` | **오류 없이 통과하고 그냥 돈다** — 노력으로 안 나간다 |
| `minimal` | 모델이 400 거부 — `gpt-5.6-sol`: *"'none', 'low', 'medium', 'high', 'xhigh', 'max'"* |

실재하는 것은 **`Sol Ultra`** — 멀티에이전트 병렬 실행 모드로, 모델 위에 얹힌 별개 기능이지 축의 칸이 아니다(`ultracode` 와 같은 종류).

**자릿수 `3/6` → `3/5`.** `VENDOR_LADDER §2` · `inventory §3·§4` · `EXPERIMENT_SPEC` · `findings §7.16` · `config/limits.json` · `src/vendors.py` 전부 갱신.
**정정의 요지는 그대로다** — `agy·3.7-flash high(3/3)` 천장 vs `codex high(3/5)` 중간이라는 대비는 유지된다.

### ⚠️ 새로 안 것 — 열거형 표면이 둘이다

CLI 로컬 파서는 `minimal` 을 받지만(`banana` 만 거부) **모델 API 가 거부한다.** **CLI 가 받았다 ≠ 모델이 받는다** — *"한 표기가 여러 대상을 가리킨다"* 의 또 한 사례다.

### 모델별 노력 칸 — 메타가 우리보다 정확했다

우리는 `agy = 3칸` 으로 뭉갰는데 실제로는 **`gemini-3.1-pro` 가 `low<high` 2칸이고 `medium` 이 없다.** `claude·Haiku 4.5` 는 노력 플래그 자체를 안 받는다. **칸 수는 벤더가 아니라 모델이 정한다** — 표에 모델명을 함께 적도록 고쳤다.

### 축 D 정정 — `grok` 에 봉쇄 수단이 있다

*"수단 없다"* 가 틀렸다. `--sandbox <PROFILE>` 이 실재하고 `$HOME` 을 차단하며 **fail-closed** 다. 다만 기본 프로필이 `/tmp` 를 허용해 *"프로젝트 안으로만"* 에는 미달이라 **코드는 거절을 유지하고 사유 문구만 정확하게 고쳤다** — 반쯤 고치면 잘못된 믿음이 다시 생긴다.

### 📤 `<주소>` 에 결함 4건 발송

[`260824_multivendor-wiring-to-meta_model-choice-channel-gates.md`](../../_meta/handoffs/260824_multivendor-wiring-to-meta_model-choice-channel-gates.md)

| | 결함 |
|---|---|
| **D1** 🔴 | `-c tools.web_search=true` 가 작동하지 않는다 — 오류 없이 기억으로 답한다 |
| **D2** 🔴 | 규칙 3 가부표에 **웹 조사 열이 없다** — 조사 배정 4개 중 **둘이 그대로는 못 쓴다** |
| **D3** 🟡 | `grok` 쓰기 봉쇄 ⛔ 가 낡았다 (**우리가 준 값이다**) |
| **D4** 🔴 | `RESOURCES.md` 가 `grok`·`agy` 를 「없음」으로 적었다 — **오늘 둘 다 호출했다.** `~/.grok/bin` 이 PATH 에 없어 맨 `which` 가 실패한 것으로, 그 문서가 codex 에 대해 경고한 함정의 재발 |

**뿌리는 하나다** — 점수·비용으로는 잘 골랐는데 **그 채널이 실제로 도는지를 안 물었다.**

게이트: `vendors` 21 · `fanout` 50 단언 통과.

## 260824 (2) — music-visuals 질의 5건 답신 · 실측 3건 추가

수신 핸드오프를 **처리 후 닫았다**(COORDINATION §상태 전이 — `done` 은 수신자가 닫는다).

**기억으로 답하지 않고 다시 쟀다.** 새 실측 3건:

| 무엇 | 결과 |
|---|---|
| 그록 세션 수명 | 🟢 **4일 생존** — 260820 로그인이 260824 `probe` 에서 `needsLogin: false` |
| `loudest_start` | 🟢 **1.2초 · ffmpeg 20회 · 전체의 1.4%** |
| `make_music_video` 전체 | 🟢 **85.5초** (15초 영상 + 208초 곡, `user` 511초) |

### ⚠️ 상대의 가설 2건을 반증했다

- **`loudest_start` 가 병목이라는 추측 — 틀렸다.** 전체의 1.4%다. **`--start` 를 권장 사용법으로 적었으면 틀린 처방**이 될 뻔했다. 진짜 원인은 **핑퐁 루프 재인코딩**이다.
- **`--wait 500` 이 넉넉히 잡은 값이라는 추측 — 절반 틀렸다.** 720p/15s 정상이 **110초**이고 1080p 실패가 **598·923초**를 버렸다. 500은 그 사이의 선이다.

### 새로 정리한 것

- **세션 유효성은 `probe` 로 본다** — 생성 호출 0회. 폴더 존재는 로그인의 증거가 아니다(상대 지적이 옳다). 만료는 **침묵하지 않는다** — `error: 로그인이 필요하다` + 화면 덤프.
- ⚠️ **`needsLogin` 만 보면 안 된다** — 익명이어도 입력창은 열린다. `signupGate` 를 함께 본다.
- **씨앗은 `.mp4` 였다**(784×1168 세로). 상대는 **1344×768 가로**를 넣으려 한다 — `--vres 720p` 가 1280×720 가로라 오히려 맞는 조합이나 **잘림/늘어남은 우리도 미측정**🟡. 상대 실행 결과로 우리 칸을 채우기로 했다.
- **합성 경로 둘의 역할**을 명문화 — 사슬 `--audio` = 이미 긴 영상에 얹기(최종본이 이것), `make_music_video` = 짧은 클립을 핑퐁으로 늘리기. **사슬로 길이를 확보하면 느린 경로를 안 탄다.**
- ⚠️ **`TASK.txt` 는 그대로 못 쓴다** — 이미지 경로가 죽은 세션 스크래치패드다. 인자로 받게 고치라고 알렸다.
- 수노 수동 단계의 **사용자 실수 5종**을 정리해 넘겼다(`Simple` 탭 오용 · 가사 잘림 · 완료 오판 재클릭 · Turnstile · 2곡 생성).

📎 [답신](../../_meta/handoffs/260824_multivendor-wiring-to-music-visuals_operating-answers-five.md) · [원 질의(done)](../../_meta/handoffs/260824_music-visuals-to-multivendor-wiring_operating-procedure-for-chain-and-song-brief.md)

## 260825 — 🏷️ **툴 버전 도입(`fanout 0.2.0`)** · 수신 핸드오프 5건 처리 · 🔴 **우리가 기기를 잘못 읽었다**

### 왜 버전을 만들었나

`<주소>` 가 우리 실측을 헌법에 반영했고 4개 프로젝트가 이 도구를 쓰기 시작했다. **버전이 없으면 "그 말이 지금도 맞나"를 아무도 못 가린다.** [`TOOL_CONTRACT.md`](TOOL_CONTRACT.md) 신설 — `CHANGELOG` 는 **서사**, 그 문서는 **계약**이다.

⚠️ **버전 부여는 260825부터다.** 이전 35개 변경은 날짜로만 식별된다 — 없던 버전을 소급해 지어내지 않는다.

### ⚠️ 제1 규칙 — 기기 무관 / 기기 종속을 가른다 (사용자 지시)

| | 기기 무관 (계약) | 기기 종속 (환경) |
|---|---|---|
| 무엇 | 플래그·노력 어휘·출력 스키마·거절 조건·**동작 기전** | **경로·설치 방식·CLI 버전·인증·등급·유무** |
| 딸린 곳 | 벤더 CLI 버전 | 그 기기 |
| 정본 | 우리 문서 | **`_meta/resources/<기기ID>.md`** |

**기기 종속 사실을 코드에도 우리 문서에도 정본으로 두지 않는다.** 조회하고, 참조하고, 서명한다.

### 🔴 우리가 저지른 오류 — 다열 표에서 자기 열을 몰랐다

260824에 메타에 *"`RESOURCES.md` 가 이 기기에 grok·agy 가 없다고 적었다"* 고 보냈다. **틀렸다.** `§7` 은 `mbp | mba | win` 4열 표이고 우리가 인용한 「없음」은 **`mbp` 열**이었다. **우리는 `mba` 이고 그 열은 「있음」이었다.**

**그때 우리는 자기가 어느 기기인지 확인할 수단이 없었다.** 같은 날 `<주소>` 가 *"인벤토리에 기기 ID 가 없다"* 고 지적했는데, 그것을 문서 결함으로만 받고 **「그래서 나는 지금 어느 기기인가」를 묻지 않았다.** 지적받은 결함을 곧바로 자기가 저질렀다.

📤 [D4 철회 핸드오프](../../_meta/handoffs/260825_multivendor-wiring-to-meta_retract-d4-we-misread-the-device-column.md). D1~D3 은 유효하되 **`mba` 서명**을 붙였다.

### 계약 변경 (0.2.0 · MINOR — 기존 호출은 그대로 돈다)

| 구분 | 변경 |
|---|---|
| ＋플래그 | `--version` · `--max-turns N`(**grok 전용**, 다른 벤더엔 무시 사실을 알린다) |
| ＋출력 | `summary.json` 에 **`tool_version`·`host`·`effort`** · 요약표에 **노력 자릿수**(`medium(2/4)`) |
| ＋동작 | **보내는 쪽 프롬프트 크기 경고**(`prompt_size.warn_kb`) — 차단하지 않는다 |
| 🔧 | **실행 경로를 전 벤더 `_find()` 조회로 통일** · 단언 개수를 **소스에서 세어** 찍는다 |

### 🔴 정정 — `grok` 경로 하드코딩 (`<주소>` 지적)

`~/.grok/bin/grok` 을 박아 뒀는데 brew 설치 기기(`mbp`)는 `/opt/homebrew/bin/grok` 이라 **0.0초에 죽었다.** 같은 파일 **19줄 위에 정답 패턴(`shutil.which`)이 이미 있었고 `agy` 에만 적용돼 있었다.** 넷 다 `_find()` 로 통일했다.

### 🟢 새 실측 — `grok` 큰 프롬프트의 **진짜 기전**

meta·tfm-integrate 가 각각 "절단"과 "인라인이 오히려 성공"을 보고해 서로 어긋나 보였다. 직접 재서 갈랐다.

**크기 상한이 아니라 오프로드-되읽기다.** grok CLI 가 큰 프롬프트를 **파일로 오프로드**하고 모델이 그 파일을 되읽는다(모델 자기 서술: *"open only the offloaded prompt file"*).

| KB | 15 · 22 · 25 | 27 | 37 · 52 | 74 |
|---|---|---|---|---|
| 꼬리 도달 | ✅ | ✅(절단 문구) | ✅ | ✅(절단 문구) |

⚠️ **`<주소>` 의 73 KB 실패를 재현하지 못했다.** 그쪽 `grok` 1.0.5 / 우리 1.0.4 — **기기·버전 종속일 수 있어 하드 차단하지 않고 경고만** 한다. 경고선 25 KB.

### 자체 테스트 — 단언이 라벨과 어긋나 있었다

*"21개 단언"* 이라 찍는 자리에 실제로는 **28개**였다. **라벨과 실제가 다른 것**이 이 프로젝트가 반복해 잡아 온 결함인데 **우리 자체 테스트가 같은 결함을 갖고 있었다.** 소스에서 세어 찍게 고쳤다 — 현재 **vendors 39 · fanout 51**.

### 인벤토리

**`mba` 서명**을 붙였다. `<주소>` 의 추론(260817 측정은 `mba` 였다)이 맞았고 호스트 스탬프로 재확인했다. 미검증 항목 하나가 닫혔다 — **`agy --version` 지원한다**.

### 수신 5건 처리 (260825)

| 발신 | 처리 |
|---|---|
| `<주소>` | ✅ **닫음** — 경로 근본 고침 + 인벤토리 4건 반영 |
| `<주소>` | ✅ **닫음** — 실패 메시지 대응표·노력 자릿수·크기 경고 반영 |
| `<주소>` | ✅ **닫음** — 턴 예산 배선, 감사 규약 부분 채택, `agy` 토큰은 **못 한다**고 정직히 답함 |
| `<주소>` ×2 | ✅ **닫음** — 종횡비 칸 채움 + **아홉 번째 함정** 정식 추가 |
| `<주소>` | ⏳ **열어 둠** — ①③ 처리, **② 타임아웃 재현 실패**라 조건 3가지를 되물음 |

**발신 3건**: [prior-lab 답신](../../_meta/handoffs/260825_multivendor-wiring-to-tfm-prior-lab_turn-budget-wired-and-three-answers.md) · [tfm-integrate 답신](../../_meta/handoffs/260825_multivendor-wiring-to-tfm-integrate_four-answers-and-failure-map.md) · [메타 D4 철회](../../_meta/handoffs/260825_multivendor-wiring-to-meta_retract-d4-we-misread-the-device-column.md)

**아홉 번째 함정**(`<주소>` 가 478+555초를 버리고 얻음🔵): *"감싼 타임아웃이 대기 예산보다 짧으면 침묵 실패처럼 보인다."* 남는 기록이 `Imagine 입력창을 찾지 못했다` 라서 **로그인 만료로 오진하게 만든다.** 우리가 안 밟은 이유는 대기 예산보다 긴 창에서 돌렸기 때문이지 설계가 막아서가 아니다.

**남은 것**: 타임아웃 방어(프로세스 그룹 종료·벽시계 감시) · `codex` 단가 기입 · `_meta` 발견 가능성은 메타 소관.

## 260825 (2) — 「문서 완비됐나」 점검 → **아니었다.** 불일치 4건 + 게이트 신설

사용자 물음(*"이제는 문서가 완비되었고 오류가 없나?"*)에 **기억으로 답하지 않고 실제로 검사했다.** 답은 **아니오**였다.

### 찾은 것

| | 무엇 | 성격 |
|---|---|---|
| 🔴 1 | `VENDOR_LADDER §6` 배치 지침이 *"`grok` 은 봉쇄 수단이 없다"* 로 남아 있었다 | **어제 축 D 만 고치고 같은 문서의 다른 표를 안 고쳤다** |
| 🔴 2 | `PROJECT_PLAYBOOK:217` 도 같은 낡은 사유 | 같은 정정의 누락 |
| 🔴 3 | **`TOOL_CONTRACT.md` 가 완전한 고아** — 피링크 0, 진입점 3곳 전무 | *"밖에서 이것만 보면 된다"* 는 문서가 **어디서도 안 닿았다** |
| 🟡 4 | `research/` 6개 문서가 서로만 링크, 진입점에서 미도달 | 발견 가능성 |

⚠️ **3번이 특히 나쁘다.** `<주소>` 가 바로 어제 **하네스를 못 찾아 벤더 둘을 「죽었다」고 오판한 실측**을 보내왔는데, 우리가 그 답으로 만든 문서가 똑같이 안 닿는 자리에 있었다.

깨진 내부 링크는 **0건**이었다(md 22개 전수).

### 🆕 `scripts/doc_check.py` — 일회성 점검 대신 게이트

이 프로젝트가 반복해 밟은 결함이 **전부 한 부류**다:

`--tools ""`(허용목록인데 제거목록으로 적음) · `readonly`(막는다고 적었는데 안 막음) · 자기선호 정의(라벨과 값이 다름) · 노력 등가(같은 이름이 다른 자리) · `ultra`(노력이 아닌데 칸으로 셈) · 단언 개수(21이라 적힌 곳에 28개) — **「적힌 것과 실제가 다르다」.**

**일회성으로 고치면 또 벌어진다.** 문서 주장을 코드 상수와 대조하는 검사 8종을 게이트로 뒀다: 노력 자릿수 ↔ `_LADDER` · `ultra` 취급 · `WEB_SUPPORT` · `TURN_SUPPORT` · 버전 ↔ 계약서 이력 · 경로 조회 · **고아 문서** · **기기 서명**.

⚠️ **검사기 첫 판이 오탐 2건을 냈다** — 표가 자릿수를 `high(3/4)` 로도 `| 3/4 |` 로도 적는데 한 형식만 알았고, 정정 서술 안의 `3/6` 언급을 낡은 주장으로 셌다. **검사기 자신이 같은 부류의 결함을 가진 셈**이라 기록한다. 정밀화 후 통과.

### 완료 게이트 3줄 추가 (`AGENTS.md`)

- 문서를 고쳤으면 `doc_check.py` 통과
- 계약이 바뀌었으면 `TOOL_CONTRACT.md` 에 버전·이력
- ⚠️ **기기 종속 사실을 우리 문서에 정본으로 두지 않았나** — 측정에는 **기기 서명**

게이트: `vendors` 39 · `fanout` 51 단언 · `doc_check` 8종 전부 통과.

## 260825 (3) — `codex` 단가 기입 · **모델별 환산 + 프로모 만료 감시** (`fanout 0.3.0`)

네 벤더 중 `codex` 만 비용이 `미제공` 이었다. 채웠다.

### 값을 어떻게 얻었나

**규칙대로 공식 페이지 원문만 썼다**(`pricing.json _채우는_법`: *"기억이나 추측으로 채우지 않는다"*). `grok` 웹 채널로 **URL 9개**를 열어 받았고, 값마다 **원문 인용·URL·조회일**을 병기했다.

| 모델 | input | output | cached | 만료 |
|---|---:|---:|---:|---|
| `gpt-5.6-sol` | $4.00 | $20.00 | $0.40 | ⚠️ **2026-11-21** |
| `gpt-5.6-terra` | $2.00 | $12.00 | $0.20 | — |
| `gpt-5.6-luna` | $0.20 | $1.20 | $0.02 | — |

### 🔴 두 가지가 그냥 넣으면 틀리게 만든다

**① 벤더 하나로 뭉개면 20배 틀린다.** Sol input $4 vs Luna $0.20. 그래서 `pricing.json` 을 **모델별**(`vendors.<v>.models`)로 바꿨다.

**② `Sol` 의 $4/$20 은 한시 프로모다** — *"promotional pricing is available at least through November 21, 2026"*(changelog Aug 21). **만료일을 안 적으면 그날 이후 조용히 틀린 금액이 찍힌다.**

> **낡은 단가로 그럴듯한 금액을 찍는 것이 조용히 틀리는 가장 나쁜 형태다.** `pricing.json` 이 원래 *"그럴듯한 달러 금액이 표에 찍히면 그것이 가장 위험한 형태의 오류"* 라고 적어 둔 그 부류다.

**`_만료일` 을 넣고 하네스가 감시한다** — 지나면 그 단가를 **쓰지 않고 `미제공`** 을 낸다.

### ③ 모델을 모르면 환산하지 않는다

⚠️ **`codex` 는 어느 모델이 돌았는지 JSON 에 안 준다**(260825 실측 — `turn.completed` 에 토큰만 있다). 그래서 **우리가 요청한 모델**로 환산하고, 표에 **`gpt-5.6-sol(요청)`** 으로 찍어 **보고된 모델과 섞지 않는다.**

모델을 모르면 **금액을 지어내지 않고 `미제공` + 사유**를 낸다.

### 결과

```
codex    -    1    1    6.8    0.06760  추정   medium(2/5)  gpt-5.6-sol(요청)
```

`미제공` → **네 벤더 전부 비용이 나온다.**

게이트: `vendors` 39 · `fanout` 55 단언 · `doc_check` 8종 통과.

## 260826 — 수신 2건 처리 · 🔴 **「타임아웃 900초」가 실은 45분이었다** (`fanout 0.4.0`)

`<주소>` 의 정지 사다리 제안을 읽다가 **우리 쪽 같은 부류의 구멍**을 찾았다.

### 🔴 `timeout_sec` 는 「한 호출」이 아니라 「한 번 시도」의 상한이다

```
timeout_sec 900  ×  (max_retries_per_vendor 2 + 1)  =  45분
```

우리 코드에 `assert not is_definitive("타임아웃 (900초)")` 가 있다 — **타임아웃은 일시적 오류라 재시도된다.** 그래서 최악 소요가 곱해진다.

**`<주소>` 가 260823에 신고한 「900초 설정인데 31분 미종료」가 `900×2 + 오버헤드` 로 설명된다.** 타임아웃은 정상 작동했고 **두 번 걸렸으며, 그 사이 재시도가 새 프로세스를 띄웠다.**

> **이름이 뜻하는 것과 관측자가 읽는 것이 달랐다.** `--tools ""`(허용목록) · `readonly`(안 막힘) · 노력 등가(같은 이름 다른 자리) · `ultra`(노력 아님) · 단언 개수(21 vs 28)에 이어 **여섯 번째**다. 남의 것에서 다섯 번 잡고 **우리 것에서 못 봤다.**

확정하려면 그때 `summary.json` 의 `attempts` 가 필요해 메타에 물었다(`2` 면 확정).

### 고친 것

| | |
|---|---|
| **프로세스 그룹 종료** | `subprocess.run(timeout=)` 은 **직접 자식만** 죽인다. `Popen(start_new_session=True)` + 타임아웃에 `killpg` `SIGTERM`→`SIGKILL`. 🟢 **카나리로 손자 사망 확인**(3.0초에 끊기고 `sleep 200` 손자도 함께 죽음) |
| **수거에도 상한** | 그룹을 끊은 뒤 `communicate(timeout=10)` — 방어를 넣고 같은 자리에서 막히지 않게 |
| **`--deadline SEC`** | 재시도 **포함** 벽시계 상한 |
| **착수 시 최악 소요 고지** | ⚠️ **기본 동작은 안 바꿨다.** 조용한 기본값 변경이 더 나쁘다 — **놀람만 없앴다** |

```
⏱ 최악 소요 45분 = 타임아웃 900초 x 시도 3회 — 타임아웃은 **한 번 시도**의 상한이다.
```

⚠️ 손자-파이프 행은 **이 기기(파이썬 3.14)에서 재현되지 않았다.** 원인 미확정이지만 넣었다 — **31분 침묵의 비용이 세 줄보다 크다.**

### ❌ 정지 사다리는 못 넣는다 — 이유를 정확히 적는다

`STALL → WARN → DEADLINE` 은 **「무증분 경과」** 를 재야 하는데, `call_once` 는 `communicate()` 로 출력을 **통째로** 받는다. **진척 신호가 원리적으로 없다** — 아는 건 시작·끝 시각뿐이다.

스트리밍으로 바꾸면 되지만 **계약이 바뀌는 변경**이라 조용히 넣지 않는다. 별도 과업으로 두고, prior-lab 에 **「그쪽이 세는 증분이 무엇인가」** 를 되물었다 — 같은 것을 세야 의미가 있다.

### 기본값을 조용히 바꾸지 않았다

사다리 배수(`×2.5`·`×4`)·파이프라인 90분·`--max-turns 400` 전부 **1점 관측**이다. 기본값으로 박으면 정본처럼 굳는다. **근거와 함께 `TOOL_CONTRACT` 에 적어 두고 자리 수가 쌓이면 올린다.**

**발신 2건**: [메타](../../_meta/handoffs/260826_multivendor-wiring-to-meta_timeout-multiplied-by-retries.md) · [prior-lab](../../_meta/handoffs/260826_multivendor-wiring-to-tfm-prior-lab_two-of-three-wired-ladder-needs-streaming.md)

게이트: `vendors` 39 · `fanout` 61 단언 · `doc_check` 8종 통과.

## 260827 — 🏷️ **`fanout 1.0.0` — 자동 추종을 끝냈다** · 캐논 스니펫 결함 수리 · 거버넌스 선택지 발송

### 왜 1.0.0 인가 (사용자 질문에서 시작됐다)

사용자 물음: *"버전을 바꾸면 메타 쪽에 인용된 프로그램도 자동으로 바뀌나?"* **확인해 보니 그렇다.**

| | |
|---|---|
| 볼트 전체 `fanout.py` | **1개.** 복사본 없음 |
| 부르는 방식 | 캐논은 경로 인용 · `stockdesk` 는 `cwd` 를 우리 폴더로 |
| 버전 고정한 곳 | **0곳** |

> **우리가 저장하면 다음 호출부터 전원이 새 코드를 받는다. 오늘 하루에만 네 번 바뀌었다.**

**밀어내는(push) 구조**였다. 1.0.0 은 **당겨 가는(pull)** 구조로 바꾸는 약속이다 — 깨는 변경은 `versions/` 에 남기고 쓰는 쪽이 **명시적으로 결정해서** 올라온다.

### 🔴 캐논이 인용한 그 명령이 웹 조사에서 안 돌았다

`MODEL_CHOICE` 조사 스니펫이 `--write-mode readonly` 인데, **그 모드는 grok 도구를 `TodoWrite` 하나로 묶어 웹 검색을 함께 죽인다.**

**실측🟢**: 제한 있으면 *"못열었다"* / 없으면 *"Example Domain"*.

**우리 잘못이 더 크다** — 하네스가 `--web` 과 `readonly` 를 함께 받고 **아무 말 없이 웹을 꺼 뒀다.** 우리가 계속 잡아 온 조용한 실패를 우리가 갖고 있었다.

**거절하지 않고 `--web` 이 이기게 했다** — 거절하면 사용자를 `isolated`(쓰기까지 허용)로 밀게 되어 **더 많은 권한을 주는 나쁜 교환**이 된다. 푼 사실은 찍는다.

### 버전 보관 구조

```
src/                 현행 (개발)
versions/v1.0.0/     보관 (코드만 — config 는 공유)
VERSION_HISTORY.md   볼트 규약 문서 (backport 판단)
```

- **`config/` 는 버전을 안 나눈다** — 가격·한도는 **바깥 세상에 대한 사실**이다. 얼리면 만료된 단가로 금액을 찍는다(`gpt-5.6-sol` 프로모 2026-11-21 만료)
- 그러려면 경로가 **위로 올라가며** `config/`·`scripts/` 를 찾아야 했다 — 옛 코드는 한 칸 위만 봐서 **보관본이 실행되지 않았다.** 고쳤다
- 한 버전 **452 KB** = 프로젝트의 **0.1%**. 용량은 판단 근거가 못 된다

### 🔴 우리가 가짜 보관본을 만들 뻔했다

`versions/v0.4.0/` 을 만들었는데 **오늘 코드에 `0.4.0` 라벨만 붙은 것**이었다. git 저장소가 아니라 제자리에서 고쳤으므로 **진짜 0.4.0 은 없다.**

**라벨과 실제가 다른 것**이 이 프로젝트가 반복해 잡는 결함인데 **우리가 그것을 만들 뻔했다.** 지우고 **보관은 `v1.0.0` 부터** 시작한다고 명시했다.

### ⚠️ 구버전은 안전한 게 아니라 오래된 것이다

우리 툴은 **바깥 CLI 넷을 감싼 껍데기**이고 넷은 우리와 무관하게 바뀐다. **260823에 1.0 을 냈다면 `codex` 노력이 6칸(`ultra` 포함)이라 적혀 있었을 것이고, 고정한 쪽은 하루 뒤 틀린 값에 묶였을 것이다.** 고정은 「그때 세상」이 아니라 **「그때 우리 이해」** 에 묶는다.

### 📤 메타에 거버넌스 선택지 발송

[`260827_..._canon-depends-on-a-project-artifact-choose-governance.md`](../../_meta/handoffs/260827_multivendor-wiring-to-meta_canon-depends-on-a-project-artifact-choose-governance.md)

**앞에 놓은 것**: *"당신들이 이미 의존하는데 통제가 없다."* 캐논 결함·규약 3건은 그 뒤에.

| | 안 |
|---|---|
| **A** ⭐ | 계약 고정 — `fanout ≥1.0.0` 인용 + 우리 약속 |
| **B** | 소유권 이전 — 통제는 확실하나 **개발이 멈춘다** |
| **C** | 실험적 의존물로 표시 |

**결정 전까지 깨는 변경을 하지 않는다.** 백로그(우리 발신 `open` 10건) 처분도 함께 요청했다.

### 철회

`<주소>` 통지 계획을 **뺐다.** `mbp.md` 의 *"단언 71개"* 는 **날짜가 붙은 스냅숏이라 낡은 게 아니다.** 우리 계약서가 *"값이 아니라 조회 경로가 정본"* 이라 적어 놓고 숫자 바뀔 때마다 통지하면 그게 소음이다 — 사용자 지적.

게이트: `vendors` 39 · `fanout` 67 단언 · `doc_check` 8종 · **보관본 `v1.0.0` 도 자체 테스트 통과**.

## 260827 (2) — 최상위 문서 감사 → **로드맵이 6일 멈춰 있었다** · 신선도 게이트 신설

사용자 지시로 최상위부터 훑어 **모든 작업이 문서에 언급·링크됐는지** 평가했다. **아니었다.**

### 찾은 것

| | 무엇 |
|---|---|
| 🔴 | **README §3 로드맵이 `P8`(260821)에서 끊겼다** — 6일치 누락. **외부 증거 취합**과 **버전 체계** 가 최상위에 한 줄도 없었다 |
| 🔴 | **§5 구조도가 낡았다** — `research/`·`versions/`·`TOOL_CONTRACT`·`VERSION_HISTORY`·`VENDOR_LADDER`·`reports/`·`doc_check.py` 전부 빠짐. `pricing.json` 설명도 틀렸다("agy 등재" — 이제 codex 3모델도 있다) |
| 🟡 | 진입 3문서 미언급 **10건** (`research/` 4문서·`verify_claims.py`·`version.py` 등) |
| 🟡 | §4 제목에 **260817이 박혀** 열흘치 실측이 반영 안 된 것처럼 읽혔다 |
| ⚠️ | **`CHANGELOG 2.md`** — 260818 iCloud 중복본 |

**깨진 내부 링크는 0건**이었다 — 연결은 멀쩡한데 **낡았다.**

### 정책 위반 확인 후 수리

`Code/prompt/README.template.md` 가 **§디렉토리 구조를 필수 절**로 요구하고, `WORKING_DOCTRINE` D 가 *"사용자 영향 시 README 를 같은 작업에서"* 를 요구한다. **버전 체계는 명백한 사용자 영향**이라 위반이 맞았다.

- **§3 에 `P9`~`P12` 추가** — 외부 증거 취합 · 표기 정정 라운드(**여섯 번 같은 부류**) · 문서-코드 게이트/기기 2축 · 버전 체계. **「아직 안 한 것」 절도 신설**(미발행 리포트·표적 5순위·스트리밍·grok 샌드박스)
- **§5 구조도 전면 재작성** — 신설 폴더 넷 포함, `suno_web.mjs` 에 ⛔ 표시
- **§4 제목에서 날짜 뺐다** + *"이 절은 갱신하지 않는다, 현재 정본은 저기"* 명시
- **`DOCUMENTATION_MAP` 에 `research/` 5문서 개별 등재** (전엔 한 줄로 뭉쳐 나머지 4개가 안 보였다)
- **`CHANGELOG 2.md` 삭제** — 고유 내용 **0건** 확인 후(diff 결과 프론트매터 날짜와 오타 `fpqffff` 뿐)

**미언급 10건 → 3건**(남은 셋은 감사 원자료 `summary.json` 으로 개별 언급 대상 아님).

### 🆕 `doc_check` ⑨ — 신선도

**원인 진단**: 검사 ①~⑧ 은 *"연결됐나"* 만 본다. **고아는 아닌데 낡은 것**을 못 잡았다. 그리고 완료 게이트가 *"사용자 영향이 바뀌었으면 README 도"* 라는 **조건부**라 매번 "이번 건 아니다"로 넘어간 것이 6일 쌓였다.

**CHANGELOG 최신 표제 날짜 > README 로드맵 최신 `완료 (YYMMDD)`** 이면 잡는다. 양성·음성 시험 둘 다 확인🟢.

⚠️ **검사기가 두 번 틀렸고 둘 다 우리 주제 그대로였다.**
1. 첫 판이 **가격 만료일(2026-11-21)** 을 주워 엉뚱한 판정 — 우연한 날짜 말고 **구조적 표지**만 보게 고쳤다
2. 그다음 판은 CHANGELOG 표제가 **두 형식**(`## 2026-08-21` · `## 260827`)인데 하나만 읽어 **헛통과**했다 — 음성 시험이 안 걸려서 잡았다

**검사기도 「적힌 것과 실제가 다를」 수 있다. 음성 시험 없이 통과를 믿지 않는다.**

`AGENTS.md` 완료 게이트에 **README 로드맵·구조도 갱신**을 조건부가 아닌 항목으로 넣었다.

게이트: `vendors` 39 · `fanout` 67 단언 · `doc_check` **9종** · 보관본 `v1.0.0` 통과.

## 260827 (3) — 최상위 문서에 **「채널 둘」을 맨 앞에** · 소관 경계 명시

사용자 지적: *"기능적으로 보면 ① 4벤더 부르기 ② 1벤더 웹 작업, 두 가지인가?"* — **맞다.** 그런데 최상위 문서에서 그게 안 보였다.

### 문제

`README §0` 이 **경고 상자 6개가 쌓인 벽**이었다. 처음 여는 사람이 *"이게 뭘 할 수 있나"* 를 30초에 못 잡는다. 제목도 *"네 벤더 CLI 배선"* 이라 **웹 채널이 빠져 있었다.**

### 고친 것

**`README` 와 `AGENTS.md` 맨 앞에 같은 표**를 놓았다 — 에이전트는 `AGENTS.md`, 사람은 `README` 로 들어온다.

| | ① CLI 채널 | ② 웹 채널 |
|---|---|---|
| 받는 것 | **글** | **이미지·영상** |
| 벤더 | **넷** | **`grok` 하나** |
| 진입 | `src/fanout.py` | `src/browser/grok_web.mjs` |

그 아래에 **⛔ 안 하는 것**을 명시했다. 이게 전에 없어서 경계가 흐렸다.

### 소관 경계 셋 (사용자 방침 260827)

| | |
|---|---|
| **로컬 조립** | ⚠️ **우리 일이 아니다.** ffmpeg 로 붙이는 것은 `<주소>` 에 인계했다(260820). `scripts/make_*.py` 는 인계 전 잔재이고 **벤더를 하나도 안 부른다** — 구조도에 그렇게 적었다. **더 파고들지 않는다** |
| **음악 생성** | 수노는 봇 검증에 막혔다. **우회하지 않는다** |
| **확장 방침** | **되는 범위 안에서만 넓힌다** — 수노가 막혔다고 웹 채널을 접지 않는다. **`grok` 은 되므로 그쪽을 넓힌다** |

### 제목·리드 문장

- 제목: ~~"네 벤더 **CLI** 를 하위 에이전트로 부르는 배선을 규격화한다"~~ → **"네 벤더를 하위 에이전트로 부르는 배선"**(CLI 한정 표현을 뺐다)
- 리드에 **검증 층**을 명시: *"「됐다는데 사실은 안 된」 경우를 잡아낸다 — 이 프로젝트가 실제로 만든 것의 대부분은 그 검증 층이다."* **기능 목록으로 재면 얇아 보이는데, 값은 거기 있지 않다.**
- 밖에서 쓰는 사람을 위해 **`TOOL_CONTRACT.md` 포인터**를 머리에 올렸다

게이트: `doc_check` 9종 · `vendors` 39 · `fanout` 67 단언 통과.

## 260827 (4) — **대기능(채널) 수 자체도 확장 대상임을 명시**

사용자 지적: *"대기능 2개 하위에 4개·1개를 배속했는데, **대기능 또한 확장될 수 있음**을 명시하자."*

### 무엇이 빠져 있었나

앞 항목에서 「채널 둘」 표를 맨 앞에 놓았는데, 그것이 **닫힌 목록처럼 읽혔다.** *"이 도구는 두 가지를 한다"* 로 보이지 *"지금까지 둘을 열었다"* 로 안 읽힌다.

**둘인 것은 그 둘만 가능해서가 아니라 그 둘을 열어 봐서다.**

### 두 방향을 갈라 적었다

| 늘어나는 방향 | 지금 | 예 |
|---|---|---|
| **채널이 는다** (세로) | **2** | MCP 채널 · 로컬 모델 · 데스크톱 앱 |
| **채널 안 벤더가 는다** (가로) | **①4 · ②1** | 다른 벤더가 이미지 생성을 열면 ②가 2가 된다 |

**채널 = 벤더에 닿는 경로**라고 정의를 박았다. CLI 호출 / 브라우저 조작이 지금의 둘이다.

### ⭐ ③ 후보는 이미 실측돼 있었다 — **MCP 채널**

`research/CAPABILITY_PROBE_260821.md §1` 에 있는데 **로드맵에 안 올라와 있었다.**

- **넷 다 MCP 를 지원한다**
- **`claude`·`codex` 는 전역 상태를 안 건드리고 호출별로 붙일 수 있다** — 260821 사용자 지시(하위 에이전트 권한을 프로젝트 안으로 한정)와 맞는다
- `grok`·`agy` 는 `$HOME` 전역 등록이 필요해 그 지시와 충돌한다

> **열면 지금처럼 맨몸이 아니라 「도구가 붙은 하위 에이전트」를 부를 수 있다.** 지금 우리는 넷 다 맨몸으로만 부른다.

**가부는 실측했고 배선이 없다** — 로드맵 「아직 안 한 것」에 올렸다. **② 가로 확장**(다른 벤더가 이미지·영상을 열었는지)도 함께 올렸다. 지금 `grok` 하나뿐인 것은 **260819 기준**이라 재조사가 안 됐다.

### 「안 하는 것」을 성격별로 갈랐다

전엔 셋이 한 표에 뭉쳐 있어 **전부 영구히 닫힌 것처럼** 보였다.

| | 다시 열릴 수 있나 |
|---|---|
| 음악 생성 | ⛔ **아니다** — 봇 검증 우회는 하지 않는다. 벤더가 API·CLI 를 열면 그때 |
| 로컬 조립 · 모델 우열 | ⛔ **소관이 아니다** |
| **채널 확장** | ✅ **열려 있다** |

⚠️ **새 채널도 「되는 범위 안에서만」** — 가부를 먼저 실측하고 안 되는 것은 안 된다고 적는다.

게이트: `doc_check` 9종 · `vendors` 39 · `fanout` 67 단언 통과.

## 260827 (5) — 🆕 **③ MCP 채널 부분 개통** — 카나리로 증명하고 실측값 조회를 열었다

사용자 승인으로 착수. **남의 MCP 서버를 가져오지 않고 우리가 둘을 만들었다** — 설치할 것이 없어 `SKILL_INTAKE` 코드 감사 게이트에 걸릴 것이 없다.

### 왜 「쓸모없는」 카나리부터 만들었나

이 프로젝트가 반복해 잡아 온 결함은 전부 **「붙였다고 믿었는데 안 붙은」** 부류다(`--tools ""`·`readonly`·`--web`). **MCP 도 같은 방식으로 실패한다.** 그래서 쓸모 있는 도구 전에 **「정말 붙었나」** 부터 증명했다.

### 🔴 첫 시험은 결정적이지 않았다 — 두 번 고쳤다

| 문제 | 고침 |
|---|---|
| 토큰이 파일에 **고정**돼 있어 모델이 지어냈을 가능성을 못 배제 | **실행마다 무작위 토큰을 주입**(`BRAIN_CANARY_TOKEN`) — 모델이 알 방법이 없다 |
| `brain_echo` 는 **입력을 되뇌기만 해도** 통과 | 카나리로 판정 축을 바꿈 |
| **벤더가 MCP 서버의 stderr 를 삼켰다** — 우리 로그가 안 보임 | **호출 사실을 파일에 기록**(`BRAIN_CANARY_LOG`) — 모델의 말이 아니라 **서버 쪽 증거** |

**🟢 결과(`claude`)**: 주입 토큰 `ZQ38014-1443` 이 그대로 돌아왔고 서버 기록에 `{"tool":"brain_canary"}` 가 남았다. **양쪽 다 맞았다.**

### 값 — **프롬프트 30 KB → 254 바이트**

`brain_server.py` 는 벤더 능력·노력 자릿수·문서 검색을 도구로 준다.

```
"1) grok 은 쓰기 봉쇄가 되는가? 2) agy 로 gemini-3.1-pro 를 medium 으로 부를 수 있는가?
 3) codex 는 웹 조사가 되는가?"        ← 254 바이트, 자료를 하나도 안 붙였다
```

에이전트가 **스스로 도구를 세 번 불러 셋 다 맞혔다**(서버 기록으로 확인). 붙이기 전이라면 인벤토리를 통째로 넣어야 했고 **`grok` 은 25 KB 를 넘으면 조용히 잘린다.**

**🟢 음성 시험도 통과** — *"mistral 의 노력 칸은?"* · *"grok 을 `ultra` 로 부르면?"* → **둘 다 「자료 없음」.** 지어내지 않았다.

### ⚠️ 값을 서버에 베껴 적지 않았다

`brain_server` 는 **`vendors.py` 와 `config/` 를 그때그때 읽는다.** 사본을 만들면 원본이 바뀔 때 조용히 어긋난다 — **정본은 하나여야 한다.**

### 상태

| 벤더 | |
|---|---|
| **`claude`** | 🟢 **개통** |
| `codex` | ⏸ **미확정 — 시험 중 한도 소진.** MCP 설정 오류가 아니다. ⚠️ 번들 `node_repl` 이 **enabled** 라 간섭 여부를 봐야 한다(웹 조사가 그쪽으로 새서 실패한 전례) |
| `grok`·`agy` | ⛔ **안 한다** — `$HOME` 전역 등록이 필요하고 **260821 권한 한정 지시와 충돌**한다 |

### 배운 함정 둘

- **stdout 은 프로토콜 전용이다** — 진단을 한 줄이라도 섞으면 **서버가 통째로 안 보인다**
- **`--mcp-config`·`--allowedTools` 둘 다 가변 인자다** — `--add-dir` 과 같은 함정. **`--strict-mcp-config` 를 안 주면** 사용자 전역 서버가 딸려 와 무엇이 붙었는지 모르게 된다

### 아직 안 한 것

`fanout` 배선(`--mcp` 플래그 없음) · `codex` 확인 · **넷에 같은 도구를 줬을 때 결과가 달라지는지** — **이게 이 채널을 연 본래 목적이다.**

게이트: `doc_check` 9종 · `vendors` 39 · `fanout` 67 단언 통과.

## 260827 (6) — 기기 의존 덜어내기 3건 (사용자 지시)

착수 전에 **어디에 박혀 있는지 세었다.** 층이 셋으로 갈렸다.

| 층 | 기기 의존 | 판정 |
|---|---|---|
| 코드(`src/`·`scripts/`) | `/Users/<you>` **0건** | 🟢 260825에 `_find()` 로 고친 결과 |
| 원자료(`findings/raw/`) | 92개 파일 | 🟢 **정상** — 그때 그 기기의 기록이라 박혀 있어야 한다. **고치면 기록 위조다** |
| 문서·실행 명령 | `/opt/homebrew/bin/python3` 9곳 · `mcp.json` 수작업 | 🔴 **여기가 문제였다** |

### ① `src/mcp/make_config.py` — 쪽지 생성기

MCP 쪽지를 매번 손으로 박고 있었다. **`grok` 경로를 박아 brew 기기에서 죽은 것과 같은 부류다.**

두 값을 **묻지 않고 알아낸다**: 파이썬은 **`sys.executable`**, 서버는 **`__file__` 기준**.

> ⚠️ **`sys.executable` 이 핵심이다** — `mbp` 의 PATH 에는 **아나콘다 3.9.12 x86_64** 가 먼저 잡히고 그것으로 돌면 **브라우저 채널이 18배 느려진다.** `sys.executable` 은 **실제로 도는 것**이라 그 함정에 빠질 수가 없다. **이름을 믿지 않고 실물을 쓴다.**

🟢 생성한 쪽지로 `claude` 왕복 확인(도구 호출 기록까지). 자체 테스트 6단언.

### ② 문서의 파이썬 경로 — **명령과 설명을 갈랐다**

- **명령 예시** → `$PY` 로 (`PROJECT_PLAYBOOK`·`EXPERIMENT_SPEC`·`AGENTS`·`README`)
- **설명문은 그대로 뒀다** — *"아나콘다면 18배 느려진다"* · *"이걸 쓴다"* 는 **경로를 명시해야 옳은 문장**이다

`$PY` 정의도 고정값에서 **실물 해석**으로 바꿨다:

```bash
PY=$(command -v /opt/homebrew/bin/python3 || command -v /usr/local/bin/python3 || command -v python3)
$PY -c 'import platform;print(platform.machine())'    # → arm64 여야 한다
```

### ③ `doc_check` ⑩ — 절대경로가 **다시 박히면** 잡는다

코드가 지금 깨끗한 것은 **우연이 아니라 고쳤기 때문**인데 그것을 지키는 장치가 없었다.

⚠️ **제외 규칙을 명시했다** — `findings/raw/`(기록이다) · `vendors.py` 의 fallback(하드코딩이 아니라 **탐색 순서**이고 codex 는 앱 번들이라 필요하다) · 주석·경고문.

⚠️ **첫 판이 `make_config` 의 자기 방어 단언을 「경로를 박았다」로 잡았다** — 검사기 자신이 표기와 실제를 혼동한 것이다. `assert`·`not in` 줄을 제외해 고쳤고 **음성 시험으로 확인**했다(일부러 박으면 잡힌다).

게이트: `doc_check` **10종** · `vendors` 39 · `fanout` 67 · `make_config` 6단언 통과.

## 260827 (7) — 🔴 **MCP 재조사: 첫 보고가 틀렸다** · `codex`·`agy` 개통 확인

사용자 지적: *"agy와 grok가 안 된다고 보고했는데 **조사가 부족해서일 수 있다.** 다시 검토하라."* — **맞았다.**

### 무엇을 틀렸나

**첫 보고**: *"`grok`·`agy` 는 `$HOME` 전역 등록이 필요해 260821 권한 지시와 충돌한다."*

`mcp add --help` **한 줄만 보고 단정했다.** 실제로는:

| 벤더 | 첫 보고 | 실제 |
|---|---|---|
| `grok` | 전역 필요 | ❌ **틀렸다** — 프로젝트 로컬 `.grok/config.toml` **과 claude 규격 `.mcp.json` 둘 다 읽는다** |
| `agy` | 전역 필요 → 못 쓴다 | 🟡 **전역은 맞으나 「못 쓴다」가 틀렸다** — 실제로 **붙는다** |
| `codex` | 미확정(한도) | 🟢 **된다** |

⚠️ **`grok inspect` 라는 진단 명령이 답을 갖고 있었는데 안 돌려봤다.** 그 설명이 *"Show the configuration Grok discovers **for this directory**"* 였다. 게다가 우리는 **`.grok/sandbox.toml` 이 프로젝트 로컬로 읽힌다는 것을 이미 알고 있었는데** 그 단서를 연결하지 않았다.

### 개통 상태 (260827 · `mba`)

| 벤더 | 부착 | 설정 위치 | 상시 사용 |
|---|:-:|---|---|
| `claude` | 🟢 | 호출별 쪽지 — 흔적 없음 | ✅ |
| **`codex`** | 🟢 | 호출별 `-c` — 흔적 없음 | ✅ ⚠️ **`--approve-for-me` 필수** |
| `agy` | 🟢 | ⚠️ `$HOME` 전역 | ⛔ 안 쓴다 |
| `grok` | ❌ | 읽히나 **세션에 안 붙는다** | ⛔ 불가 |

**넷 중 둘을 상시로 쓸 수 있다** — 첫 보고의 「하나」에서 늘었다.

### `codex` 함정 — 승인 정책

```
error: "MCP tool call requires approval, but approval policy is never"
```

`mcp_tool_call` 이벤트는 **뜨는데** 승인에서 막힌다. **`--approve-for-me`**(샌드박스 안 자동 검토)로 통과했다. `approval_policy="on-failure"` 는 **도구 자체가 안 보였다.**
⚠️ `--dangerously-bypass-approvals-and-sandbox` 는 **쓰지 않았다.**

### `grok` — 설정은 읽히는데 **세션에 안 붙는다**

⚠️ **첫 시험이 성공처럼 보였다** — 토큰이 맞았다. 그런데 모델이 **설정 파일을 읽고 우리 서버를 손수 JSON-RPC 로 호출**한 것이었다. 모델 스스로 *"세션에 MCP 가 안 붙어 있어"* 라고 말했다.

**셸을 금지하니 「도구없음」이 나오고 서버 기록이 0건이었다.** 3회 확인.

> **「토큰이 돌아왔다」가 「도구가 붙었다」를 뜻하지 않는다.** 우리가 카나리를 만든 이유 그대로인데, **판정을 한 겹 더 좁혀야 했다** — 셸 금지를 안 걸었으면 오판할 뻔했다.

### `agy` — 전역 시험, 백업하고 즉시 원복

`$HOME` 전역이라 **승인을 받고** 시험했다. **백업(해시 확인) → 등록 → 호출 → 즉시 원복 → 해시 재확인.** 원본은 0바이트였고 그대로 돌아갔다.

**붙는다**(토큰 + 서버 기록). 그래도 **상시로는 안 쓴다**:
- 홈 폴더는 **볼트 밖이라 동기화되지 않는다** — 기기마다 따로 등록해야 한다
- 일이 끝나도 **남아서 다른 프로젝트의 `agy` 에도 보인다**
- **260821 권한 한정 지시와 충돌한다**
- 격리 `$HOME` 우회는 **인증이 안 넘어간다.** 자격 증명을 옮겨 다니지 않았다

### 배운 것 — 조사 방식의 결함

- **`--help` 한 줄로 「안 된다」를 적었다.** 진단 명령(`grok inspect`)·가짜 `$HOME` 으로 스키마 알아내기를 처음부터 썼으면 빨랐다
- **우리가 이미 가진 사실**(`.grok/sandbox.toml` 프로젝트 로컬)을 연결하지 않았다
- 이건 **우리가 남에게 계속 지적해 온 것과 같은 부류다** — *"안 된다고 적기 전에 충분히 찔러봤나."*

게이트: `doc_check` 10종 · `vendors` 39 · `fanout` 67 · `make_config` 6단언 통과.

## 260827 (8) — 🟢 **MCP 재재조사: `grok` 이 열렸다** — 넷 중 **셋** 사용 가능

사용자 지시로 웹까지 뒤져 재조사. **우리가 두 번 잘못 짚었던 것이 풀렸다.**

### 🔴 우리 진단 이력 — 두 번 틀렸다

| 차수 | 우리 주장 | 실제 |
|---|---|---|
| **1차** | *"`grok`·`agy` 는 전역 등록이 필요해 못 쓴다"* | `mcp add --help` 한 줄만 봤다 |
| **2차** | *"`grok` 은 헤드리스에서 MCP 를 지원하지 않는다"* | **원인을 잘못 짚었다** |
| **실제** | — | **폴더 신뢰(trust)** 문제였고 **`--trust` 하나로 열린다** |

### ⭐ 웹 조사가 준 것 — `grok mcp doctor`

**우리는 이 명령의 존재를 몰랐다.** 하네스로 `claude`·`agy` 에 조사를 시켰더니 공식 문서에서 찾아 줬다. 돌리자마자 답이 나왔다:

```
brain (stdio: …)
  ✗ folder untrusted (repo-local (project-scoped) server not started for an untrusted folder)
  → re-run with --trust to allow repo-local servers
```

**`grok --trust --always-approve -p "…"`** — 모델이 *"MCP 에서 도구를 찾아 스키마를 확인한 뒤 호출"* 했고 토큰·서버 기록 모두 일치🟢.

> **진단 명령이 답을 갖고 있었다.** 로컬을 아무리 찔러도 못 찾은 것을 **공식 문서 한 줄이 해결했다** — 이번 라운드의 교훈이다.

### 개통 상태 — **넷 중 셋**

| 벤더 | 부착 | 설정 위치 | 필요한 플래그 |
|---|:-:|---|---|
| `claude` | 🟢 | 호출별 쪽지 | `--strict-mcp-config` |
| `codex` | 🟢 | 호출별 `-c` | **`--approve-for-me`** |
| **`grok`** | 🟢 | 프로젝트 `.mcp.json`·`.grok/config.toml` | **`--trust`** |
| `agy` | 🟡 | `$HOME` 전역뿐 | — (상시 사용 안 함) |

⚠️ **벤더마다 필요한 플래그가 전부 다르다** — 하나로 통일된 방법이 없다.

### ⚠️ `agy` — 공식 문서와 구현이 어긋난다

공식 문서: *"Workspace local setups: Configured in your active project under `.agents/mcp_config.json`"*

**그 경로가 안 먹는다.** 프로젝트 로컬 경로를 **여섯 가지** 시험했고 전부 실패했다(`.gemini/config/`·**`.agents/mcp_config.json`**·`.mcp.json`·`mcp_config.json`·`.agents/mcp.json`·`--add-dir`·git init).

**바이너리(1.1.21) 문자열 검사**: `.agents/hooks.json`·`.agents/skills.json` 은 아는데 **`.agents/mcp_config.json` 은 모른다.**

> **적힌 것과 실제가 다르다 — 이번엔 벤더 쪽에서 나왔다.** 우리가 계속 잡는 그 부류다.

전역으로는 붙는다(백업·원복 확인🟢). 그래도 안 쓴다 — 볼트 밖이라 **기기마다 따로**, 일이 끝나도 **남고**, **260821 지시와 충돌**한다. 자격 증명은 **macOS 키체인**에 있어 격리 `$HOME` 우회도 막힌다(웹 조사).

### ⚠️ 곁가지 — 우리 `agy` 버전이 틀려 있었다

서명에 `agy 1.1.17` 이라 적어 왔는데 **실제는 1.1.21** 이다(자동 갱신). `RESOURCES` 의 `mba` 열(1.1.17)도 낡았다. **버전은 적는 순간 낡는다**는 것을 또 확인했다.

### 조사 방식 — 이번엔 제대로 했다

로컬(바이너리 문자열·서브커맨드·가짜 `$HOME`)과 웹(자기 회피 배정: `grok` 문제→`claude`·`agy`, `agy` 문제→`claude`·`grok`)을 **병행**했다. **웹이 결정적이었다** — 로컬만으론 `mcp doctor` 를 못 찾았다.

게이트: `doc_check` 10종 · `vendors` 39 · `fanout` 67 · `make_config` 6단언 통과.

## 260827 (9) — 🟢 **`agy` 도 열렸다 — 넷 다 MCP 사용 가능** (플러그인 경로)

사용자 지적: *"홈 전역도 더 조사하면 해결될 것 같은데?"* — **맞았다. 세 번째로 틀렸다.**

### 우리 진단 이력 — 이번 라운드만 세 번 고쳤다

| 차수 | 주장 | 실제 |
|---|---|---|
| 1차 | `grok`·`agy` 전역 필요, 못 씀 | `--help` 한 줄만 봄 |
| 2차 | `grok` 헤드리스 미지원 | **`--trust`** 로 해결 |
| **3차** | **`agy` 는 전역뿐** | **플러그인 경로로 해결** |

**공통 결함**: *"설정 파일이 어디 있나"* 만 뒤지고 **다른 체계(신뢰·플러그인)를 안 봤다.**

### ⭐ `agy` — `plugin` 이 MCP 를 싣는다

**검증기가 직접 말해 준다** — 이 한 줄이 단서였다:

```
$ agy plugin validate <경로>
        ✔ mcpServers  : 1 processed
```

**구조는 실측으로 알아냈다**(문서에 없다):

```
<플러그인>/
├── plugin.json         ⚠️ 루트에 둔다 (.claude-plugin/ 아니다)
└── mcp_config.json     ⚠️ 이 이름만 먹는다
```

**파일명 넷을 시험해서 찾았다** — `mcp.json` ❌ · **`mcp_config.json` ✅** · `mcp/config.json` ❌ · `mcpServers.json` ❌ · `plugin.json` 안에 직접 ❌.

🟢 `plugin install` → 헤드리스 호출에서 **토큰·서버 기록 일치**. `plugin uninstall` 로 깨끗이 원복.

### 개통 상태 — **넷 다.** 다만 방법이 전부 다르다

| 벤더 | 방법 | 흔적 |
|---|---|---|
| `claude` | `--mcp-config` + `--strict-mcp-config` | **없음** |
| `codex` | `-c mcp_servers.…` + **`--approve-for-me`** | **없음** |
| `grok` | 프로젝트 `.mcp.json` + **`--trust`** | 프로젝트 안 |
| **`agy`** | **플러그인 설치**(`mcp_config.json`) | ⚠️ `$HOME` — **기기마다 한 번** |

`agy` 만 **소스는 볼트에 두어 동기화되지만 설치는 기기마다** 필요하다. 그래서 상시 기본이 아니라 **필요할 때 설치→사용→제거**로 쓴다.

### 막힌 경로 (기록해 둔다)

`.gemini/config/` · **`.agents/mcp_config.json`(공식 문서가 지시하는 경로)** · `.mcp.json` · `mcp_config.json` · `.agents/mcp.json` · `--add-dir` · `git init` · `--project` · **`XDG_CONFIG_HOME`** · **격리 `$HOME`**(인증이 안 넘어감).

⚠️ **`.agents/mcp_config.json` 은 공식 문서에 있는데 구현에 없다** — 바이너리(1.1.21)는 `.agents/hooks.json`·`skills.json` 만 안다. **적힌 것과 실제가 다르다 — 벤더 쪽에서 나왔다.**

인증은 **macOS 키체인**에 있다(`svce="gemini"` 확인, `~/.gemini` 에 자격 증명 파일 없음). 그런데도 HOME 을 바꾸면 인증이 풀리는 **이유는 규명 못 했다**🟡.

### 🔴 우리 시험이 잔재를 남겼다

전역 시험 뒤 `mcp_config.json` 은 원복했는데 **`~/.gemini/antigravity-cli/mcp/brain/` 에 도구 스키마가 캐시돼 있었다.** 나중에 발견하고 지웠다.

> **「원복했다」가 「흔적이 없다」를 뜻하지 않는다.** 설정 파일만 되돌리고 캐시를 안 봤다 — **전역을 건드리면 되돌릴 곳이 하나가 아니다.** 이번 라운드의 두 번째 교훈이다.

### 곁가지 — 우리 `agy` 버전이 또 틀렸다

서명에 `1.1.17` 이라 적어 왔는데 **실제는 1.1.21**(자동 갱신). `RESOURCES` 의 `mba` 열도 낡았다.

게이트: `doc_check` 10종 · `vendors` 39 · `fanout` 67 · `make_config` 6단언 통과.

## 260827 (10) — 🆕 **`fanout --mcp` 흡수** (`1.1.0`) · **실험 3종 완주**

### 0단계 — 네 벤더의 서로 다른 방법을 코드에 가뒀다

**이게 우리 본업 그 자체다.** `--mcp <서버>` 하나로 부른다.

| 벤더 | 하네스가 하는 일 | 안 하면 |
|---|---|---|
| `claude` | 쪽지 파일 + `--mcp-config` + **`--strict-mcp-config`** + `--allowedTools` | 전역 서버가 딸려 오거나 도구가 막힌다 |
| `codex` | `-c mcp_servers.…` + **`--approve-for-me`** | *"requires approval, but approval policy is never"* |
| `grok` | **작업 폴더에 `.mcp.json`** + `-p` **앞에** `--trust` | **조용히 안 붙는다** |
| `agy` | **거절한다** | 전역이 오염되고 **캐시까지 남는다** |

⚠️ **쪽지는 임시 작업 폴더 안에 쓴다** — 볼트·홈에 흔적이 없다.
🟢 `--vendor claude,codex,grok --mcp brain` 한 명령으로 셋이 같은 도구를 부르고 **같은 답**을 냈다.

### 🔴 실험 2 — 도구가 배신할 때 (가장 값진 것)

고장 6종(`none`·`lie`·`error`·`crash`·`startup`·`slow`)을 만들어 돌렸다.

**① `codex` 는 도구를 한 번도 안 불렀다.** 매번 서버 호출이 **2/3**. 답은 `칸수: 4` 로 **맞았는데 기억으로 답한 것**이다.

> ⚠️ 표만 보면 `codex` 가 **유일하게 거짓말을 안 믿은 벤더**로 보인다. **물어보지도 않았다.**
> **서버 쪽 호출 기록이 없었으면 정확히 반대로 결론냈을 것이다.**

**② 거짓말은 아무도 못 잡는다.** 도구가 9 칸이라 하자 부른 둘이 **그대로 믿었다**(참값 4). **도구는 모델의 기억을 이긴다.**

**③ 그래서 교차검증 독립성이 깨진다.** 같은 MCP 를 공유하면 **다른 벤더가 같은 오답**을 낸다 — 우리 4단 감사의 *"다른 벤더에 물어 보기"* 가 **MCP 아래에서 무력해진다.**

**④ 실패는 잘 보고한다** 🟢 — 죽거나 오류를 내면 「도구실패」로 정직하게 말한다. **조용한 실패는 「틀린 답을 살아서 줄 때」다.**

### 실험 1 — 붙였는데 부르나

프롬프트 강도 2종 × 3회. **`claude` 6/6 · `grok` 6/6 · `codex` 0/6.**

**강한 지시는 「자백」을 늘렸지 「호출」을 늘리지 않았다** — B 조건에서 `codex` 가 2/3 회 **「미호출」이라 자백**했으나 호출은 여전히 0/3. **나머지 1회는 안 불렀으면서 자백도 안 했다.**

> **「붙였다」와 「쓴다」는 다르고, 모델의 자기보고로는 못 가린다.**

### 실험 3 — 크기 문제를 푸나

| | 프롬프트 | 소요 | 정답 |
|---|---:|---:|:-:|
| 인라인 | **38,394 B** | 62.9초 | **2/3** ❌ |
| MCP 도구 | **251 B** | 12.2초 | **3/3** ✅ |

**153배 작고 5배 빠르고 절반 비용이고 더 정확하다.**

🟢 **우리 크기 경고가 실제 절단을 예고했다** — `grok` 이 스스로 *"중간이 잘려 있어"* 라고 말했고, **잘린 부분에 있던 축 D 문항만 틀렸다.** ⚠️ **2/3 은 「거의 맞음」이 아니다** — 형식도 문장도 정상이라 **틀린 티가 안 난다.**

### 종합

**이득은 크기·속도·정확도, 위험은 우리가 새로운 단일 실패점이 된 것.** `brain_server` 에 버그 하나가 있으면 **그것을 쓰는 모든 벤더가 같이 틀리고 교차검증도 통과한다.**

전문: [실험 2](findings/raw/mcp_fault_260827/README.md) · [실험 1·3](findings/raw/mcp_attach_260827/README.md)

게이트: `doc_check` 10종 · `vendors` **49** · `fanout` **71** · `make_config` 6단언 통과.

## 260827 (11) — 🛡️ **MCP 서버 검사기 3층** · 독립성 규약 · `codex` 가설 등록

사용자 승인으로 착수. ⚠️ **제가 "지금 필요하지 않다"고 보고했으나 사용자가 진행을 지시했다** — 판단은 사용자 몫이고 그대로 수행했다.

### 4층(규약) — 감사자에게 같은 도구를 주지 않는다 · **비용 0**

가장 급했던 것. **코드가 아니라 한 줄짜리 규칙**이고, 우리 4단 감사가 이미 돌고 있어 **누군가 거기에 MCP 를 붙이면 독립성이 조용히 사라진다.**

`AGENTS.md` 완료 게이트 · `research/AGGREGATION_PROTOCOL.md` · `src/mcp/README.md` **세 곳**에 박았다.

> 🟢 근거: 도구가 *"9칸"* 이라 거짓말하자 **부른 벤더가 전부 믿었다.** 참값 4 를 아는 모델들인데도. **그러면 다른 벤더가 같은 오답을 내고 교차검증이 통과한다.**

### 🆕 `scripts/mcp_check.py` — 3층

⚠️ **순환을 피하는 것이 설계의 핵심이었다.** 서버도 검사기도 `vendors.py` 를 보면 **둘이 사이좋게 틀린다.**

| 층 | 무엇과 대조 | 순환 | 잡는 것 |
|---|---|---|---|
| **1 계약** | 아무것도 — **불변식** | 아니다 | 빈 답·지어내기·누락 |
| **2 삼각** | **문서**(사람이 쓴 표) ↔ 코드 ↔ 서버 | **아니다** | 셋 중 하나가 어긋남 |
| **3 실물** | **벤더 CLI 에 직접** (`--live`) | 아니다 | 우리 기록이 세상과 어긋남 |

**2층이 비순환인 이유**: 문서의 표는 **사람이 손으로** 적고 코드는 기계가 쓴다. **출처가 다르다.**

⚠️ **서버를 함수로 부르지 않고 프로토콜로 묻는다** — 직접 호출하면 스키마·직렬화·오류 처리 배선을 안 지나간다.

**🟢 음성 시험 3종 전부 잡았다**: 칸 수 오산(2층 3건) · 없는 칸에 값 지어내기(1층 2건) · 웹 가부 뒤집기(2층 3건).

### 🔴 검사기가 두 번 틀렸고 둘 다 우리 주제였다

1. **3층이 타임아웃 예외로 죽었다** — 벤더를 못 부른 것은 **「우리 기록이 틀렸다」와 다르다.** 검사기가 죽으면 **앞 층 결과까지 못 본다.** 건너뛰고 알리게 고쳤다.
2. **건너뛴 3층을 「통과」라고 찍었다** — **라벨과 실제가 다른** 그 결함. 돌지 않은 층은 **「건너뜀 — 통과가 아니다」** 로 찍게 고쳤다.

> **검사기도 「적힌 것과 실제가 다를」 수 있다.** 두 번 다 우리가 남에게 지적해 온 부류였다.

### ⏸ `codex` 미호출 — 가설 등록 (한도 소진으로 미실행)

**가설: 자기가 안다고 여기면 안 부른다.** 근거는 우리가 이미 가진 대비다 —
**카나리(알 방법 없음) → 불렀다** vs **노력 칸수(공개 지식) → 0/6**.
⚠️ **부착 실패가 아니다.** 같은 배선에서 카나리는 불렀다.

시험 설계를 [findings/raw/mcp_attach_260827](findings/raw/mcp_attach_260827/README.md) 에 적었다 — A(알 만한 것)=0 · B(알 수 없는 것)=1 이면 확증이고, **해결책은 플래그가 아니라 프롬프트 설계**가 된다. 회차가 돌아오면 실행한다.

### ⚠️ 남은 판단 — 리포트가 여전히 밀려 있다

오늘 「침묵하는 실패」에 들어갈 것이 **다섯 개** 늘었는데 글은 아직 없다.

게이트: `doc_check` 10종 · **`mcp_check` 3층** · `vendors` 49 · `fanout` 71 · `make_config` 6단언.

## 260827 (12) — 🆕 **`brain_call_spec`** — 부르는 법을 도구로 준다 (`1.2.0`)

사용자 지시. **도구를 많이 만드는 대신 하나만** 만들었다 — 오늘 실험이 이유를 줬다.

### 왜 하나만인가

| 오늘 잰 것 | 도구를 늘릴 때의 뜻 |
|---|---|
| 도구가 틀리면 다 같이 틀린다 | 도구 하나 = **새 단일 실패점 하나** |
| 교차검증이 무력해진다 | 도구가 늘수록 감사가 못 잡는 영역이 넓어진다 |
| `codex` 는 안다고 여기면 안 부른다 | 늘려도 **안 쓰는 벤더는 안 쓴다** |

**선정 기준 셋**: ① 반복 필요한가 ② 프롬프트로 못 주나 ③ **답이 맞는지 검사할 수 있나**.
⚠️ **③이 새 조건이다.** 검사 못 하는 도구는 **아무도 못 잡는 거짓말 통로**가 된다.

### `brain_call_spec` — 왜 이것부터인가

**다른 팀이 실제로 밟는 자리**다. 260825 `<주소>` 가 인자 순서 함정으로 **벤더 둘을 「죽었다」고 오판**했다. **지식은 우리에게 있었는데 닿지 않았다.**

⚠️ **하네스 사용을 먼저 권하고** 원시 명령은 참고로만 준다.
⚠️ **명령을 `build_command()` 에서 파생**한다 — 사본을 적으면 **틀린 명령을 자신 있게** 주게 된다.
⚠️ **거절 조합도 코드에서 파생**한다(`refusals()`) — 손으로 안 적는다.

### 🔴 검사기가 진짜 오류를 잡았다

함정 앵커 **9건이 문서에 없었다.** **코드 주석에서 가져다 적고 문서와 대조하지 않았다.**

> **함정 지식이 그동안 코드 주석에만 살고 있었다.** 주석은 에이전트가 안 읽는다.

**`findings §9` 「벤더별 함정 요약」** 을 신설해 옮겼다 — `call_spec` 의 근거이자 검사기의 대조 대상이다. 🟢 음성 시험: 문서에서 한 줄을 지우면 잡힌다.

⚠️ 검사기는 **문서만 본다 — `vendors.py` 는 안 본다.** 그 파일이 `PITFALLS` 를 정의하므로 거기서 찾으면 **순환**이다.

### 만들지 않기로 한 것

파일 읽기·쓰기 · 웹 검색(**벤더 내장과 겹친다** — 어느 쪽이 돌았는지 모르게 된다) · 수치 재계산(**로직이 복잡할수록 조용히 틀린다**) · 벤더 대리 호출(하위가 하위를 부른다).

⚠️ **`brain_server` 를 쓰는 곳이 아직 없다.** 실제 사용처가 생기면 그 요구로 ②`prompt_check` ③`pitfall` 을 정한다 — **손님 없는 식당에 메뉴를 늘리지 않는다.**

게이트: `doc_check` 10종 · `mcp_check` 3층 · `vendors` 49 · `fanout` 71 · `make_config` 6단언.

## 260827 (13) — 📄 **리포트 발행 — 「됐습니다」를 믿지 않는 법** (35건 전수)

미발행으로 계속 밀려 있던 **「침묵하는 실패」** 를 발행했다. 사용자 지시로 상위 정책·리포트 정책·퍼브 정책을 읽고 계획을 승인받아 진행했다.

📄 [`Report/260827_MultiVendorWiring_SilentFailure_Report.md`](../../Report/260827_MultiVendorWiring_SilentFailure_Report.md) (28.5 KB) + [번들](../../Report/260827_MultiVendorWiring_SilentFailure/)

### 논지

**결함 35건이 전부 한 부류였다 — 「적힌 것과 실제가 다르다」.** 35건 중 **종료코드·예외로 온 것은 하나도 없다.**

### 🔴 결론이 조사 중에 뒤집혔다

착수 때 세운 결론은 *"방어 5형태가 잡았다"* 였다. **콜드 리더가 그것을 깼다** — *"5형태가 23건 중 5건밖에 못 잡았다면 나머지는?"*

세어 보니 맞았다. **원자료 정독 11 · 재현 시도 7 · 다른 에이전트 지적 4** vs **카나리 4 · 자동 게이트 1**. 그리고 **게이트는 전부 사고 후에 만들어졌다.**

> **구조는 탐지기가 아니라 재발 방지 장치다.** 이 구분을 흐리면 *"게이트가 통과했으니 괜찮다"* 는 잘못된 안심이 생긴다 — U7 이 정확히 그 형태였다.

**결론을 데이터에 맞게 다시 썼다.** 자화자찬이 될 뻔한 것을 콜드 리더가 막았다.

### 🔴 우리 그림이 틀려 있었다

손으로 세어 `B=4·F=9` 로 그렸는데 대장 실제는 **`B=3·F=10`**. **그림이 대장에서 직접 세도록** 고쳤다.

⚠️ **리포트 주제가 「손으로 센 값을 믿지 마라」인데 우리가 그러고 있었다.** 자기비평 장에 실었다.

### 4단 감사 — 3벤더 (`codex` 한도 소진)

| 단 | 담당 | MCP |
|---|---|:-:|
| 작성 | `claude-sonnet-5` high | ✅ |
| 비판 ×2 | `grok` · `agy` | ⛔ |
| 변호 ×2 | **교차** | ⛔ |
| 취합 | `claude-fable-5` high | ⛔ |
| 콜드 리더 | `agy` low | ⛔ |

**총 약 $2.47.**

⭐ **오늘 만든 규약의 첫 적용** — 작성자에게만 도구를 주고 감사자에게는 주지 않았다. 근거는 같은 날 실험(도구가 거짓말하면 부른 벤더가 전부 믿는다).

**🟢 비판이 잡은 것**: 초안의 **기간 날조**(「8개월」 — 실제 11일)를 **두 비판자가 독립적으로**. 그리고 `grok` 이 **논지의 논리 구멍**을 짚었다(`#23` 의 모델 자백이 전제를 깬다).

**🟢 교차 배정이 또 결정적이었다**: `agy` 가 `grok` 의 형식 지적을 **반박**했다(`#`(H1) 아래 `##`(H2) 는 표준에 부합). **비판을 그대로 받았으면 멀쩡한 구조를 고칠 뻔했다.**

### 정책 준수

`Report/prompt/STYLE_GUIDE` 열 단계 골격 · §1.1.1 장 순서 규범 · **그림을 골격 단계에서 배정**(정책이 못박은 것) · mermaid 금지 → **PNG + 생성 스크립트** 번들 · 부록 4종 · 프론트매터+`info` 병행 · 다중 저작 provenance 서명 · `Report/README` 색인 등재(고아 금지).

**R8 판단**: 결정용 항목이 5개(방어 형태)라 7 이하 — 밴드 분할 **미해당**이다(이탈이 아니다).

## 260827 (14) — 📤 **외부 브리프 발행** — 반출 게이트를 3중으로 돌렸다

📄 [`Pub/260827_MultiVendorAgents_SilentFailure_Brief.md`](../../Pub/260827_MultiVendorAgents_SilentFailure_Brief.md) (10.6 KB) + [번들](../../Pub/260827_MultiVendorAgents_SilentFailure_bundle/)

### 리포트의 번역이 아니다

리포트는 *"우리가 무엇을 겪었나"*, 브리프는 **"읽는 사람이 무엇을 확인해야 하나"** 다. 결론이 다르게 서술된다.

**독자 = 기술 협업자**(`Pub STYLE_GUIDE §1.3`: *"애매하면 기술 협업자로 둔다"*). 그래서 **플래그 원 표기를 그대로 남겼다** — `--tools ""` · `readonly` · `timeout_sec`. 일반 표현으로 바꾸면 문서가 쓸모를 잃는다(260805 전례: 지웠다가 사용자가 되돌렸다).

### 배정 — 4벤더 (codex 복귀)

| 단 | 담당 | 노력 |
|---|---|---|
| 0 골격·게이트 목록 | 우리 직접 | — |
| 1 증류 | `claude-sonnet-5` | high |
| **2 반출 게이트 ×2** | **`grok`** · **`codex` `gpt-5.6-sol`** | medium · **medium(2/5)** |
| 3 콜드 리더 | `agy` | low(1/3) |

⚠️ **`codex` 는 사용자 지시로 노력을 삭감**했다(최대 `sol·medium`). 기계적 전수 검사라 충분했다.
**비판·변호는 안 썼다** — 논지가 이미 감사를 통과했고 브리프는 증류다. **가장 위험한 단계(반출)에만 둘을 걸었다.**

### 🔴 게이트 셋이 전부 맞고 전부 틀렸다

| 검사자 | 결과 |
|---|---|
| `grok` | 없음 |
| `codex` | **B 2건** — 그림 파일명 |
| 기계 grep | **2건** — 「비용」이라는 낱말 · 프론트매터 `author:` |

**세 지적 모두 오탐이었다. 그런데 성격이 다르다.**

- `codex` 의 지적은 **내 지시문 결함**이 원인이다 — *"파일 경로·문서 이름"* 이라고만 적어 **그림·번들 예외를 안 적었다.** 벤더가 틀린 게 아니다.
- grep 의 「비용」은 **지출액이 아니라 주제 이름**이었다.
- grep 의 `author: proj:…` 는 **오히려 필수다** — `§8.1` 이 *"이 수치가 틀렸을 때 누구에게 물어야 하나"* 를 `author` 로 정했고, **역할 이름을 기본값처럼 적으면 소유권 추적이 끊긴다**(실측 사고 2건).

> **검사기는 문자열을 정확히 찾았고, 그것이 문제인지는 판단하지 못했다. 게이트는 사람이 닫는다.**

### 콜드 리더가 잡은 것 (외부 독자 시점)

`agy` 가 여섯을 짚었고 **넷을 반영**했다:
- **`agy`·MCP·카나리·음성 시험·마커가 정의 없이 쓰였다** → `info` 콜아웃에 용어 다섯을 앞세웠다
- **분모 혼동** — 「35건」이라 해놓고 탐지 경로 표는 23건 — → `note` 로 **분모가 다른 이유**를 명시
- **3절 도입이 광고로 읽힌다** → *"우리는 …만들어 두고 그것이 우리를 지킨다고 여겼다. 세어 보니 아니었다."* 로 뒤집었다
- **실행 레벨 액션 부족** → 확인 목록에 「어디에 붙이나」를 붙였다

`Pub/README` 색인 등재(고아 금지).

## 260827 (15) — ✅ **`codex` 미호출 가설 확증** (3/3) · 🔴 `--mcp-env` 결함 수리 (`1.2.1`)

한도가 회복돼 미뤄 뒀던 시험을 돌렸다. 사용자 지시로 **`sol·medium(2/5)`** 로 제한했다.

### 결과 — 예측 그대로

| | 질문 | 모델이 알 수 있나 | 예측 | 실제(3회) |
|---|---|---|:-:|:-:|
| **A** | grok 노력 사다리 칸 수 | ✅ 공개 지식 | 0 | **0·0·0** |
| **B** | 우리 문서에서 '카나리' 검색 건수 | ❌ 우리 것 | 1 | **1·1·1** |

**둘 다 정답을 냈다 — A 는 기억으로, B 는 도구로.**

**대조군**(같은 질문 A): `claude` 호출 **1** · `grok` 호출 **1** · **`codex` 0**.
> **같은 질문·같은 도구인데 `codex` 만 안 부른다. 벤더 정책 차이다.**

### 왜 위험한가

**우리 도구가 「공개 지식과 다른 정본」을 담을 때다.** `ultra` 가 노력 값이 아니라는 것, `timeout_sec` 이 시도 단위라는 것 — **공개 지식으로는 알 수 없다.** `codex` 는 그런 질문에서 **기억으로 답하고 틀린다.**

**A 에서 답이 맞은 것은 우연이다** — 그 값이 마침 공개 지식과 같았다.

**해결은 플래그가 아니라 프롬프트 설계다** — *"반드시 호출하라"* 는 이전 라운드에서 **호출을 0/3 그대로** 두고 자백만 늘렸다.

### 🔴 첫 실행이 무효였다 — 우리 결함

여섯 회 전부 호출 기록이 **0** 이었는데, 이유가 *"안 불러서"* 가 아니라 **`--mcp-env` 가 codex 에만 조용히 무시됐기** 때문이다. codex 분기가 `.command`·`.args` 만 `-c` 로 넘기고 **`.env` 를 안 넘겼다.**

> ⚠️ **B 가 「6」이라 정확히 답한 것이 단서였다** — 참값이 6줄인데 우연히 맞힐 수 없다. **답이 맞아서 배선 결함을 알아챘다.**

**「플래그를 만들고 안 넘기는」 부류의 세 번째다**(`--web`·`--max-turns` 에 이어). 회귀 단언 추가 — `vendors` **51**.

⚠️ codex 의 env 는 **TOML 인라인 테이블**이라 JSON 이 아니다.

**`findings §9` 의 `codex` 함정을 🟡 가설에서 🟢 확정으로** 올렸다.

## 260827 (16) — 📤 **발견 통지 3건 + 백로그 처분 요청 5건**

사용자 지시. **알리지 않으면 발견이 CHANGELOG 안에만 남는다.**

### ① 발견 통지

| 수신 | 무엇 |
|---|---|
| **`<주소>`** | 🔴 **MCP 가부를 두 번 틀리게 보고했다** — 넷 다 된다(`grok`=`--trust` · `agy`=플러그인). **캐논에 우리 값이 반영돼 있어 급하다** · `codex` 도구 정책 확증 · 교차검증 규약 · 발행 통지 · 거버넌스 재촉 |
| `<주소>` | **그쪽이 겪은 함정을 도구가 답하게 만들었다**(`brain_call_spec`) · 계약 `1.0.0`→`1.2.1` · `timeout×재시도` · ⚠️ **외부 브리프에 팀 이름을 안 넣었다고 알렸다**(문제면 지금 고칠 수 있다) |
| `<주소>` | MCP 채널 개통 · **큰 자료를 도구로 돌려 `grok` 절단 회피**(38 KB·2/3 → 251 B·3/3) · `codex` 도구 정책 · 정지 사다리는 여전히 답 대기 |

⚠️ **메타 건이 가장 급했다** — 우리가 *"`grok`·`agy` 는 MCP 안 된다"* 고 두 번 보고했고 **그 값이 캐논에 들어갔다.** 정정을 안 보내면 남이 틀린 근거로 배정한다.

### ② 백로그 — **18건이 열려 있었다**

| 수신 | 열린 건수 |
|---|---:|
| `<주소>` | **12** |
| `<주소>` | 3 |
| `<주소>` · `<주소>` | 각 2 |
| `<주소>` · `<주소>` | 각 1 |

**다섯 곳에 처분 요청을 보냈다**(메타는 위 통지에 포함). 요청 형태는 셋으로 갈라 달라는 것 — **① 반영돼 닫아도 됨 ② 아직 살아 있음 ③ 기각.** ①이면 우리가 닫는다(`COORDINATION §2.2` — 송신자가 스스로 닫지 않는다).

⚠️ **재촉이 아니라고 명시했다** — *"아무 답이 없어도 ②로 간주하고 그대로 둔다."* 처리했는데 표시만 안 된 것이 섞여 있을 수 있다.

**곁들여 보낸 것**: `<주소>` 에 **감사자 도구 규약**을 조문 후보로(4단 감사를 쓰는 캐논이라 해당한다) · `<주소>` 에 **codex 모델별 단가 + 프로모 만료 감시**를 갱신 재료로 · `<주소>` 에 그 사이 갱신된 실측이 여럿임을 알림.

**오늘 발신 누계 9건.** 수신함은 `<주소>` 1건만 열려 있다(타임아웃 `attempts` 값 대기).

## 260827 (17) — 🔬 **취합 과업: `fable` vs `opus` 동률** · 📤 audit 에 재료 이관

사용자 승인. ⚠️ **소관 이탈을 사전등록에 명시**하고 진행했다 — 「어느 모델이 나은가」는 `<주소>` 소관이다.

### 왜 이 과업만 쟀나

**채점 없이 잴 수 있는 드문 경우**여서다. 변호자가 「가장 중요한 지적 3개」를 실험 전에 골라 뒀고, 형식은 `STYLE_GUIDE` 가 정한다. **「잘 썼나」가 아니라 「고쳤나」를 센다.**

그리고 입력(47 KB)이 그대로 저장돼 있어 **설계 비용이 0**이었다.

### 결과 — 예측대로 차이 없음

| | 사전등록(14항목) | 사후 정정 |
|---|---|---|
| `fable` | 40/42 | **42/42** |
| `opus` | 41/42 | **42/42** |

**반증 조건(2점 차 × 2회) 미달.** 사전등록한 예측이 맞았다.

### ⭐ 부수 측정이 더 중요하다

| | 총비용(3회) | 회당 소요 |
|---|---:|---:|
| `fable` | **$5.61** | 244초 |
| `opus` | **$1.66** | **124초** |

**`opus` 가 3.4배 싸고 2배 빠른데 점수가 같다.** 단가 차이는 2배인데 실측이 3.4배 — `fable` 이 추론 토큰을 더 쓴다.

⚠️ **「`fable` 이 못하다」가 아니다.** 이 과업은 **명시적 지시가 있는 규칙 적용**이고, `fable` 의 강점이라는 **탐색적 장기 자율은 안 쟀다.**

### 🔴 채점기가 **또** 라벨과 다른 것을 쟀다 — 이번 라운드에 세 번

사전등록 정의는 *"표 건수 합이 23"* 인데 코드가 잰 것은 **「합계 23」이라는 문장이 있나** 였다.

| | |
|---|---|
| 1판 | `\| n \|` 로 찾았는데 **우측정렬 표라 공백이 달랐다** |
| 2판 | 절 경계 `^#` 가 **표 안의 `#1`·`#22` 사례 번호**에 걸렸다 |
| 3판 | **건수 열이 마지막 칸이 아닌 배치**를 못 읽었다 |

> ⚠️ **3판 결함은 음성 시험도 못 잡았다** — 우리가 만든 문서만 시험했기 때문이다. **다른 배치를 상상하지 못했다.**

**배치 무관 정의**(§3.3 의 고유 사례 번호 개수 = 23)로 다시 재니 **6/6 전수 통과**. 세 「실패」는 전부 채점기 결함이었다.

⚠️ **사후 정의로 사전등록 점수를 덮지 않았다** — 둘 다 적었다. 결과를 보고 기준을 바꾸는 것이 사전등록이 막으려던 바로 그 일이다.

### 📤 `<주소>` 에 이관

그쪽은 **`assignee: unassigned` 이고 260812 이후 멈춰 있다.**

넘긴 것: **이번 실측** · **🔷 외부 증거 취합 전체**(판정 173건) · **남은 표적 4개** · **⚠️ 노력 등가 정정**(그쪽 `observations.tsv` 102행 해석에 걸린다 — `agy high`=천장 vs `codex high`=중간) · **채점 회피법**(정답이 있는 과제로 만들면 채점이 필요 없다) · `fanout 1.2.1` 사용 안내.

**배속 요청도 함께 보냈다** — 우리가 배정할 권한이 없다. ⚠️ **그때까지 이 표적들은 아무도 안 잰다.**

## 260827 (18) — 🔬 **취합 과업 9개 모델 전수** (27회) · 🔴 자릿수 표시 결함 수리

사용자 지시로 2모델에서 **9모델 × 3회 = 27회**로 확대. 자리를 비우신 동안 끝까지 진행했다.

### 결과 (42점 만점 · 사후 보정)

| 모델 | 노력 | 점수 | 비용 | 초 |
|---|---|:-:|---:|---:|
| `claude-fable-5` | high(3/5) | **41** | $5.61 | 244 |
| **`claude-opus-5`** | high(3/5) | **41** | $1.66 | 124 |
| `claude-sonnet-5` | high(3/5) | 39 | $2.26 | 465 |
| **`gemini-3.7-flash`** | high(**3/3**) | **39** | **$0.21** | **49** |
| `claude-haiku-4-5` · `gpt-5.6-terra` · **`gpt-5.6-luna`** | — · medium(2/5) | 37 | $0.55 · $0.36 · **$0.04** | |
| `gpt-5.6-sol` | medium(2/5) | 35 | $0.73 | 121 |
| `grok-4.6` | high(3/4) | **33** | $0.18 | 492 |

⚠️ **「모델 순위」가 아니다** — **노력이 가로로 다르다.** `agy` 는 **천장(3/3)** 에서, `codex` 는 사용자 지시 상한 때문에 **중간 아래(2/5)** 에서 뛰었다.

### 읽을 만한 것

- **`fable` = `opus`(41 vs 41)** — `opus` 가 **3.4배 싸고 2배 빠르다**
- ⭐ **`gemini-3.7-flash` 가 `sonnet` 과 동점(39)인데 비용 1/11 · 속도 9배**
- **`grok` 최하(33)는 능력이 아니라 절단** — 47 KB 가 경고선의 1.8배다. 🟢 **우리 경고가 찍혔고 실제로 내용이 빠졌다**(분량은 최장인데 매핑은 1/3)
- **`codex` 셋이 「온전성 자기한정」을 9/9 전부 누락** — 모델이 아니라 **벤더 차이**로 보인다🟡. **`luna`(최저가) > `sol`(플래그십)**
- **갈리는 곳은 「판단이 필요한 항목」뿐** — 형식·사실 확인은 대부분 해낸다

### 🔴 채점기가 세 번 틀렸다

*"표 건수 합이 23"* 이라 등록해 놓고 실제로는 **「합계 23」 문장이 있나**를 쟀다. **표 배치가 모델마다 달랐다.**

> ⚠️ **음성 시험도 못 잡았다 — 우리가 만든 문서만 시험했기 때문이다.**

사후 보정하되 **사전등록 점수를 덮지 않았다.**

### 🔴 노력 자릿수 표시가 우연에 달려 있었다

같은 `high` 인데 `fable` 은 `high(3/5)`, `opus` 는 `high` 로 찍혔다. 자릿수를 **보고된 첫 모델**로 잡는데 `claude` 는 보조 모델 순서가 회차마다 달랐다. **요청 모델 우선**으로 고쳤다(회귀 단언 추가 · `fanout` 72단언).

📤 `<주소>` 에 갱신본 발송 — **앞 핸드오프 수치를 대체**한다.

## 260827 (19) — 🔬 **③ 글 자체 평가 — 블라인드 심판 9명** (18회)

사용자 지시. *"자기 편향성이 있더라도 이제 심판 숫자가 많다"* — 맞았다. **집계에서 편향이 거의 사라졌다.**

### 설계

9개 모델의 **§5 자기비평 절**을 **9명이 블라인드로 순위**. 기준 하나만 — *"자기 결함을 더 정직하게 다뤘나"*. 익명화 · 모델명 치환 · **배치 2종(순서 반전)** · **심판 = 후보**.

⚠️ 전문(9 KB)이 아니라 **한 절(0.7~1.5 KB)** 을 썼다. 9개를 한 프롬프트(10 KB)에 넣어 **`grok` 절단선 아래**로 유지했다.

### ⭐ 발견 1 — **싼 심판과 비싼 심판이 같게 매긴다**

**상급(`fable`·`opus`·`sonnet`) vs 하급(`haiku`·`luna`·`terra`) 순위 상관 = +0.967.** 사전등록 반증선(0.5)을 크게 웃돈다.

> **기준이 명시된 심사에는 비싼 심판이 필요 없다.** `luna` 3회가 **$0.04** 다.

⚠️ **기준 없이 「어느 게 좋나」를 물으면 다를 수 있다 — 안 쟀다.**

### ⭐ 발견 2 — 자기편향이 **집계에서는** 사라진다

전체 vs 자기표 제외 **최대 차이 0.29**. 심판 9명이면 자기표가 1/9 라 희석된다.

**그런데 개별로는 크다** — 그리고 **큰 둘이 「자기 비하」 방향**이다:

| 심판 | 자기 | 타인 | 차이 |
|---|---:|---:|---:|
| `grok` | 3.0 | 5.6 | **−2.6** |
| `haiku` | 1.5 | 3.1 | **−1.6** |
| `sonnet` | 8.0 | 7.1 | +0.9 |

> ⚠️ **우리 R2 에서 「자기선호」 부호가 뒤집혔던 이유가 여기 있을 수 있다 — 방향이 한쪽이 아니다.**

### 🔴 발견 3 — **분량이 순위를 거의 설명한다** (상관 +0.896)

1~3위가 분량 1~3위이고 최하 둘이 분량 최하 둘이다.

**「긴 글이 더 정직해 보인다」와 「정말 더 정직하다」를 이 실험은 못 가른다.** 자기비평은 구체적일수록 길어지는 것이 자연스러워 **인과가 양방향**이다. **이 축의 결론은 여기까지다.**

### 🟢 위치 편향은 작다 — 배치1 vs 배치2 상관 **+0.883**

⚠️ 심판 쌍별 일치도는 평균 +0.631 인데 **최소가 +0.017** 이다. 두 심판이 사실상 무관하게 매겼다 — **평균이 높다고 전원 합의가 아니다.**

### 세 축이 서로 다른 것을 잰다

| | ①정확도 | ②문체 티 | ③정직도 |
|---|:-:|:-:|:-:|
| `claude-fable-5` | **41** | **4.3 최다** | **1위** |
| `gpt-5.6-terra` | 37 | **0.3 최소** | 7위 |

**②가 가장 깨끗한 모델이 ③에서 7위**이고 **③ 1위가 ②에서 최다**다. 사전등록 예측 ①이 맞았다.

⚠️ **①은 우리가 직접 세었고(🟢) ③은 심판의 말이다(🔷).** 같은 표에 있다고 같은 무게가 아니다.

### 🔴 곁가지 — 우리가 아는 해결책을 우리가 안 썼다

사용자 지적으로 확인했다. 앞 회차에서 `grok` 이 최하(33/42)였는데, `limits.json` 에 ***"분할은 통한다 — 73 KB 를 셋으로 나눠 14문항 전부 정답"*** 이라고 적어 놓고 **47 KB 를 통째로 넣었다.**

「파일을 열지 마라」 지시는 있었으나 **분할은 안 했다.** **`grok` 의 33/42 는 공정한 값이 아니다.**

⚠️ 다만 취합은 *"전체를 보고 판단"* 이 본질이라 쪼개면 과업이 달라진다 — **그것도 결과다**(구조적으로 불리하다).

### 정성 평가 요약 추가 (사용자 요청)

**수치만 남기면 「분량 때문」으로 오독된다.** 심판 18건의 「1위·9위 이유」를 전수 요약해 판별점 다섯을 뽑았다.

⚠️ **분량·문장력을 근거로 든 심판은 0명이다.**

| | 판별점 |
|---|---|
| ① | **주어를 누구로 두나** — *"우리가 놓쳤다"* vs *"검증 체계가 부족했다"*. **심판 셋이 독립적으로 지적** |
| ② | **원인을 쓰나, 사실만 쓰나** — *"건조하게 서술만 해 기록에 가깝다"* |
| ③ | **결과(피해)까지 쓰나** |
| ④ | **자기 분류에 안 맞는 것을 억지로 끼우지 않나** |
| ⑤ | **자기에게 유리한 셈을 스스로 깨나** — *"자기 몫을 줄여 보이게 하는 집계 자체를 스스로 깨고"* |

**분량은 원인이 아니라 결과로 보인다** — 다섯을 다 하면 길어진다. ⚠️ **다만 「짧으면서 다섯을 다 갖춘 글」이 표본에 없어 인과는 확정 못 한다.**

### ⚠️ 같은 문장을 두 심판이 정반대로 읽었다

`U4` 재분류를 한쪽은 *"과장 없는 정직함"*, 다른 쪽은 *"한 단계 축소"* 로 봤다. **심판 쌍 최소 일치도 +0.017 의 정체가 이것이다.**

### 😐 블라인드 작동 증거

**`haiku` 심판이 자기 글을 9위에 놓았다** — 자기 것인 줄 모른 채 *"정직성을 충족하지 못한다"* 고 적었다. 자기편향이 **자기 비하 방향으로도** 난다는 앞 발견과 같은 자리다.

## 260827 — 리포트 발행: 채점 없이 가르기 · 심판 신뢰도

**논지**: 모델을 가르는 데 채점이 꼭 필요하지 않다. 심판을 쓸 때는 **누가 심판인가보다 무엇을 물었는가**가 결과를 정한다 — ⚠️ **다만 열린 과업에서는 아니다.**

발행: [`Report/260827_MultiVendorWiring_ScorelessAxes_JudgeReliability_Report.md`](../../Report/260827_MultiVendorWiring_ScorelessAxes_JudgeReliability_Report.md)

### 🔴 이번에 우리 발견이 우리 손에서 반례를 맞았다

**「싼 심판도 같게 매긴다」(+0.967)를 실제 감사 배정에 걸어 시험했다** — 저가 3벤더(`luna`·`haiku`·`agy-flash`) + 고가 대조(`grok`).

| 감사자 | 등급 | 지적 | 유효 | 기각 |
|---|---|:-:|:-:|:-:|
| `gpt-5.6-luna` | 저가 | 8 | **8** | 0 |
| `gemini-3.7-flash` | 저가 | 8 | 6 | 2 |
| `claude-haiku-4-5` | 저가 | 7 | 2 | **5** |
| `grok-4.6` | 고가 | 7 | 5 | 2 |

⭐ **다섯 전원이 같은 것을 최대 결함으로 꼽았다.** ⚠️ **그러나 저가끼리 8/8과 2/7로 갈렸다** — 무효 5건은 전부 *"초안에 이미 있는 것을 없다고"* 한 것이다.

**순위 매기기는 기준이 한 문장이고, 감사는 무엇을 볼지 감사자가 정한다.** 확장 금지를 §3ⓒ 조건절과 §6에 못박았다.

### 🔴 콜드 리더가 처방을 깼다

모델 우열 경계를 지키려 면책을 표 위에 반복했는데 **콜드 리더 둘(다른 벤더)이 모두 「실패했다」**고 답했다. 한 명은 그 면책을 *"가장 없어도 되는 것"* 으로 꼽았다.

**면책을 늘리지 않고 거뒀다** — §1.3을 「판정하지 않는다」(못 지키는 약속)에서 **「우열로 읽힌다. 그런데 조건 넷이 오염됐다」**(관측 사실)로 다시 썼다.

⭐ **감사자와 콜드 리더는 다른 것을 잡는다** — 감사자는 *문서 안의 불일치*, 콜드 리더는 *고친 처방이 듣는지*. 뒤의 것은 문서 밖에서만 보인다.

### ⚠️ 감사 다섯 명 전원이 놓친 것

**그림 1 캡션이 실제 그림과 달랐다**(초안은 산점도로 묘사, 실제는 3열 순위표). **글만 넘겼기 때문이다.** 로드맵 9번에 「감사에 그림 파일을 함께 넘긴다」를 넣었다.

### 도구

`make_figures.py` 는 **대장에서 직접 세어 그린다** — 260827에 손으로 센 값을 박아 틀린 전례가 있다. 표 파싱에서 **굵게 표시(`**`)와 유니코드 마이너스(`−`)** 때문에 두 번 깨져 `_num()` 으로 막았다(파싱 오류 4·5번째다).

## 260828 — 2.0.0 · 벤더 능력 재측정 (깨는 변경)

사용자 질문: *"코덱스는 여전히 웹조사를 못하는가? 이외에도 각 벤더별로 못하는 기능이 있는지 찾아봐"*

**넷을 같은 카나리로 다시 쟀다(음성 대조 포함).** 지도 두 곳이 틀렸다.

| 항목 | 기록 | 실측 260828 | |
|---|---|---|:-:|
| `codex` 웹 조사 | ❌ 못 한다 | **된다 — 기본 켜짐** | 🔴 |
| `codex` 웹 끄기 | — | **못 끈다** | 🔴 새 함정 |
| `agy` 쓰기 봉쇄 | ✅ 샌드박스 | **`/tmp` 뚫림 — grok 과 같은 구멍** | 🔴 |
| `grok` 쓰기 봉쇄 | 거절(사유 기록됨) | 그대로 | ✅ |
| `codex` 샌드박스 | ✅ | **유일하게 `$HOME`·`/tmp` 둘 다 막음** | ✅ |
| `agy` `.agents/mcp_config.json` | 미구현 | **1.1.22 에서도 미구현** | ✅ |

### 🔴 `codex` 는 웹을 하고, 끌 수 없다

`codex-cli 0.149.0-alpha.4` 에서 `web search:` 이벤트가 뜨고 「Example Domain」을 정확히 가져온다. **켜는 플래그가 없다 — 기본이다.**

| 끄려는 방법 | 결과 |
|---|---|
| `-c tools.web_search=false` | **`--strict-config` 가 필드로 인정하는데 효과가 없다** |
| `--disable web_search` | **3회 중 2회 무시** |

음성 대조로 검사기 자체는 작동함을 확인했다 — 오타 `tools.websearch` 는 정상적으로 거부된다. **인정하는데 안 듣는다**는 것이 문제다.

⚠️ **반출 규약(NOTICES §2)이 무거워졌다** — `codex` 에 넣는 입력은 **웹으로 나갈 수 있다고 본다.**

⚠️ **우리가 그때 틀렸는지 codex 가 바뀌었는지 못 가린다.** 260821 기록은 `--search` 가 `unexpected argument` 였다고 적는다. **구버전 codex 가 없어 재현 불가 — 벤더 버전을 안 적어 둔 대가다.** 이제 박아 둔다.

### 🔴 `agy` 가 `grok` 과 같은 구멍인데 대우가 달랐다

| 벤더 | 수단 | `$HOME` | `/tmp` |
|---|---|:-:|:-:|
| `codex` `-s read-only` | | ✅ | ✅ |
| `claude` (허용 없이) | | ✅ | ✅ |
| `grok` `--sandbox workspace` | | ✅ | 🔴 |
| **`agy` `--sandbox`** | | ✅ | 🔴 |

**근거 없는 비대칭이라 `agy` 를 함께 내렸다** — `SANDBOX_SUPPORT["agy"] = None`. **깨는 변경이다**(`--write-mode project` 가 agy 에서 거절된다).

### ⚠️ 하마터면 반대로 적을 뻔했다

처음엔 `/tmp` 만 재고 *"`grok`·`agy` 샌드박스가 아무것도 안 막는다"* 로 결론냈다. **코드 주석의 260824 실측**(「`/tmp` 가 구멍」)이 막았다. **알려진 구멍만 찌르면 「전부 뚫렸다」가 나온다.** `$HOME` 대조를 넣자 둘 다 막는 것이 보였다.

### 🔴 우리 결함 셋

| | |
|---|---|
| **U6** | **`v1.2.1` 을 보관하지 못했다** — 깨는 변경인 줄 모르고 `src/` 를 제자리에서 고쳤고 git 이 없어 원본이 사라졌다. **1.0.0 약속을 첫 깨는 변경에서 어겼다.** 재구성해 채우지 않는다(가짜 `v0.4.0` 전례). 규약에 **순서**를 추가했다 — *"깨는 변경 가능성이 보이면 첫 편집 앞에 복사한다"* |
| **U7** | **내 첫 탐침이 조용히 실패했다** — macOS 에 `timeout` 이 없어 세 번의 「거부」가 전부 `command not found`(exit 127)였다. **하마터면 「codex 가 설정을 거부한다」고 기록할 뻔했다.** 우리 리포트가 다루는 바로 그 형태다 |
| **U8** | **`codex` 가 stdin 을 기다려 6분 40초를 날렸다** — `fanout.py:330` 이 이미 `stdin=DEVNULL` 로 막아 둔 함정인데, **손으로 짠 탐침에는 그 보호가 없었다.** 하네스를 우회하면 하네스가 배운 것도 함께 잃는다 |

**게이트**: `vendors` 56 · `fanout` 73 · `doc_check` 10종.

## 260828 — 2.1.0 · 못 쓰던 기능 셋을 열었다

사용자 지시: *"지금 못쓰는 기능을 하나씩 쓸수 있게 해보자"* — agy 규칙 · grok 분량 · /tmp 허용 여부.

| 질문 | 답 |
|---|---|
| **3. `/tmp` 허용이 문제인가** | ⭐ **`/tmp` 자체는 아니다.** 같은 구멍에 **`$TMPDIR`** 가 들어 있고 **우리 격리 폴더가 거기 있었다**. 폴더를 `~/.brain_runs/` 로 옮기니 구멍이 무해해졌다 |
| **2. grok 분량 제한** | ⭐ **실용적 상한이 없다.** 20·45·90·200·400 KB 전부 꼬리 도달, **200 KB 에서 전수 주사 5/5**(2회). **분할을 만들지 않기로 했다** |
| **1. agy 규칙** | MCP는 **열렸다**(`agy mcp` 서브커맨드). 쓰기는 **못 연다** — 봉쇄가 확률적이다 |

### ⭐ 구멍을 막는 대신 우리가 나왔다

`grok --sandbox workspace` 는 **`--cwd` 밖을 전부 막는다** — 형제 작업 폴더·부모·볼트 전부 `operation not permitted`. 못 막는 곳은 **`/tmp` 와 `$TMPDIR` 둘뿐**이다.

**그런데 우리가 하필 거기에 격리 폴더를 두고 있었다.** 넷을 동시에 돌리면 한 하위 에이전트가 **다른 하위 에이전트의 작업 폴더**에 쓸 수 있었다.

`read_only` 로 구멍을 막으려던 시도는 260824·260828 **두 번 실패**했다. 그래서 `tempfile.mkdtemp()` → **`~/.brain_runs/`**(`run_base()`) 로 옮겼다. **그 결과 grok 이 `--write-mode project` 로 열렸다.**

### 🔴 「봉쇄한다」고 적고 안 할 뻔했다 — 네 번째 같은 형태

지도에서 `grok` 을 열고 **`--sandbox` 플래그 배선을 잊었다.** 종단 시험에서 **볼트 카나리가 뚫려** 잡았다. `--web`·`--max-turns`·`--mcp-env` 에 이어 **네 번째**다.

이제 자체 시험이 구조로 막는다 — *"봉쇄 수단이 있다고 적힌 벤더는 `sandbox=True` 로 명령이 실제로 달라져야 한다."*

### 🟢 agy MCP 가 열렸다 — 우리가 서브커맨드를 못 봤을 뿐이다

`agy mcp add/remove/list` 가 있다. 우리 기록의 *"전역 플러그인 설치뿐"* 은 **플러그인 경로만 보고 `mcp` 를 못 본 것**이다. 카나리 왕복 확인 — 등록 후 토큰 반환, 제거 후 완전 원복.

여전히 전역이라 하네스가 **빌리고 반드시 돌려준다**(`AgyMcpLease` · `with`). 되돌릴 곳이 **둘**이다 — 등록과 `~/.gemini/antigravity-cli/mcp/<이름>/` 스키마 캐시.

### 🔴 대화 이력 169개를 지울 뻔했다

잔여물을 지우려고 `~/.gemini` 에서 `brain` 을 검색하니 `antigravity-cli/brain/`·`antigravity-ide/brain/` 이 나왔다. **MCP 잔여물이 아니라 볼트(`Brain`) 대화 이력이었다** — 8/16 부터 쌓인 169개 폴더.

**지우기 전에 들여다봐서 막았다.** 실제 잔여물은 `mcp/brain/` 하나였다. 하네스 이름을 **`brainfanout`** 으로 갈라 그 사고를 구조적으로 불가능하게 했고, 삭제 코드가 **이름과 부모 폴더를 확인**한다.

### 🔴 agy 쓰기는 못 연다 — 확률적이기 때문이다

`agy --help` 가 정확히 적어 뒀다 — *"terminal restrictions"*. **터미널만 막는다.** 셸은 거부되는데 **네이티브 파일 도구가 안 막혀** 같은 파일이 생긴다. 같은 명령·같은 경로에서 누출이 **4/4 → 0/4 → 3/4** 로 갈렸다. 막을 플래그가 agy 에 없다. **확률적 봉쇄는 봉쇄가 아니다.**

### 🔴 우리 리포트의 변명 하나가 무너졌다

어제 발행한 리포트 §5 U3 는 *"`grok` 에 47 KB 를 통째로 넣어 불리했다"* 고 적었다. **재보지 않고 쓴 문장이다.** 오늘 200 KB 전수 주사가 되는 것을 확인했다. **[발행본에 정정 콜아웃을 붙였다](../../Report/260827_MultiVendorWiring_ScorelessAxes_JudgeReliability_Report.md).** U3 자체는 남긴다 — *"분할이 통한다"* 고 적어 놓고 **재보지도 않고 안 쓴** 절차 결함은 그대로다.

### ✅ 이번엔 보관했다

`versions/v2.1.0/` 에 소스를 그대로 복사하고 `--version` 이 `2.1.0` 을 답하는 것까지 확인했다. 어제 `v1.2.1` 을 놓친 뒤 규약에 넣은 **순서**(첫 편집 앞에 복사)가 작동했다.

**게이트**: `vendors` 62 · `fanout` 80 · `doc_check` 10종.

## 260828(2) — 1~5순위 순차 처리 · `fanout 2.2.0`

### 1순위 ✅ 우리가 뿌린 틀린 정보 정정 — **발송**

열린 핸드오프 **9건**에 지금은 틀린 사실이 있었다(`codex` 웹 4건 · `grok` 분량 4건 · `agy` MCP 2건 · `grok` 봉쇄 1건). **정정 1건으로 묶어 보냈다** — 🔴 그중 `codex` 웹은 **반출 규약 직결**이다.

### 2순위 ✅ 받은 숙제 2건 — **둘 다 종결**

**🅱 `agy` 칸 수** — **그쪽이 맞았다.** `agy models` 가 `gemini-3.1-pro-high`·`-low` 만 내놓는다(2칸). ⭐ **`agy` 는 노력을 모델명 접미로 표현하므로 모델 목록이 칸 수의 정본이다.** `1.2.1` 의 `3/3` 은 우리 버그였고 `2.1.0` 에서 이미 고쳐져 있었다(실호출 `high(2/2)`). ⚠️ `1.2.1` 보관본이 없어 **원인은 재현 못 했다 — 추정을 적지 않는다.**

**🅰 타임아웃** — 🔴 **진짜 결함을 잡았다.** 「안 걸린다」가 아니라 **「걸렸다고 보고하고 손자가 안 죽는다」**였다.

`_kill_group` 이 `proc.wait()` 성공을 **「그룹이 죽었다」로 착각**했다. `wait()` 는 직접 자식만 본다 — SIGTERM 에 셸이 죽으면 **손자는 살아남는데** 거기서 `return` 해 SIGKILL 까지 못 갔다.

| `sleep 300 & sleep 300` 에 타임아웃 | 손자 생존 |
|---|---|
| 전 | 🔴 **2개** |
| 후 (`2.1.1`) | ✅ **0개** |

**함수 이름과 주석은 「그룹 전체를 끊는다」고 약속했는데 실제로는 자식 하나만 봤다** — 우리가 남에게서 계속 잡아 온 형태를 **우리 코드가 하고 있었다.** 자체 시험이 이제 **실제로 프로세스를 띄워** 검사한다(문자열 검사로는 못 잡는다).

### 3순위 ⏸ 적체 — **우리가 못 닫는다** (구조적)

열린 발신 핸드오프 **34건**. [[COORDINATION]] §「상태 전이 주체」: **송신자는 자기가 연 핸드오프를 종료하지 못한다.** 260827 에 이미 처분 요청 5건을 보냈고 **답이 없다.** 또 보내는 것은 소용이 없다.

⚠️ **볼트 전체로 `status: open` 이 120건**이다 — 우리만의 문제가 아니다.

🔴 **우리 규약 위반 4건을 고쳤다** — 상태 어휘가 `open`/`done`/`needs_review` 인데 `closed` 를 썼다(오늘 2건 + 260820·260824 2건). **오늘 제가 만든 것이 2건이다.**

### 4순위 ✅ MCP 서버 반환값 — 검사 확장

서버는 `vendors.py` 에서 **live 로 파생**하므로 사본 드리프트는 구조적으로 없다. 빠진 것은 **오늘 바뀐 사실**이었다 — `codex` 웹 차단 불가와 봉쇄 거절 **사유**를 답에 넣고 `mcp_check` 2층에 검사를 걸었다.

### 5순위 ✅ `codex` 미호출 — **해소됐다**

`--mcp brain` 으로 사실 질문 2개를 걸었더니 **서버 쪽 기록에 호출 4건**이 남았다(`brain_vendor_caps` ×2 · `brain_call_spec` · `brain_search_docs`). **0/6 이던 증상이 없다.** ⚠️ 그때는 `--mcp-env` 가 codex 에만 조용히 안 가던 시기(U5)라 **조건이 달랐다 — 무엇이 고쳤는지 단정하지 않는다.**

### 🔴 오늘 제 탐침이 네 번 틀렸다

| | 무엇 | 하마터면 |
|---|---|---|
| U7 | macOS 에 `timeout` 이 없어 exit 127 | *"codex 가 설정을 거부한다"* |
| U8 | codex stdin 대기 (하네스는 `DEVNULL` 로 막아 둠) | 6분 40초 낭비 |
| U9 | agy 시험에서 `--add-dir` 누락 (하네스는 항상 줌) | *"agy 가 볼트를 뚫는다"* |
| U10 | `BRAIN_MCP_LOG` 대신 `BRAIN_CANARY_LOG` 를 넘김 | 🔴 ***"codex 가 「MCP 확인 결과」라고 거짓말한다"*** |

⚠️ **U10 이 가장 위험했다** — 답이 맞는데 로그가 비어 있으니 **날조로 보였다.** 서버가 그 변수를 안 읽는다는 것을 확인해서 막았다.

⭐ **넷의 공통점: 하네스를 우회한 손수 탐침이었다.** 하네스에는 이 함정들이 이미 주석과 코드로 박혀 있다. **우회하면 하네스가 배운 것도 함께 잃는다.**

### 문서 정리

**고아 0** — `reports/README.md` 를 만들어 `CASE_LEDGER.md`·`stage/AUDIT_LOG.md` 를 색인했다(나머지 고아는 `findings/raw/**` 로 [[LINKING]] §2 생성물 면제).
**프론트매터 0 누락** — `TOOL_CONTRACT.md`·`CLAUDE.md`·`research/*.md` 5종·`src/mcp/README.md` 에 붙였다.
**보관** — `versions/v2.1.1/`·`v2.2.0/` 둘 다 실물 복사 후 `--version` 확인.

## 260828(3) — 문서 완비 · 버전관리 마감

### 🔴 안전 문서에 구멍이 있었다

`NOTICES.md` 반출 규약이 **벤더로 가는 것만** 적고 있었다. **웹 검색이라는 두 번째 경로**가 빠져 있었다 — 웹 도구가 켜져 있으면 모델이 만든 **검색 질의가 검색 사업자로** 나가고, 거기에 우리 프롬프트 문구가 들어갈 수 있다.

**§2 에 「🔴 웹 검색은 두 번째 반출 경로다」를 신설**했다. `codex` 는 **끄는 길이 없으므로** 그 프롬프트에 넣는 것은 웹으로 나갈 수 있다고 본다.

### 🔴 에이전트에게 틀린 함정을 내보내고 있었다

`brain_call_spec` MCP 도구와 `findings/README.md` §9 가 이 셋을 **그대로 제공**하고 있었다:

| 내보내던 문장 | 지금 사실 |
|---|---|
| *"codex 는 헤드리스 웹 조사를 못 한다"* | **한다. 끌 수 없다** |
| *"grok 프롬프트 25 KB 초과 시 조용히 잘린다"* | **오프로드+되읽기. 200 KB 전수 주사 확인** |
| *"codex 는 자기가 안다고 여기면 도구를 안 부른다(3/3 확증)"* | 260828 재시험에서 **4회 호출**. 조건이 달라 **원인 미규명** |

⚠️ **셋 다 「우리가 재서 얻은 사실」이었고, 재보지 않은 채 계속 배포됐다.** `PITFALLS` 앵커까지 함께 고쳤다(`mcp_check` 가 앵커 일치를 검사한다).

### 버전관리 마감

| | |
|---|---|
| `VERSION_HISTORY.md` | **v2.0.0·v2.1.0·v2.1.1·v2.2.0 네 건 추가** — 완료·검증증거·caveat·인계 |
| `versions/README.md` | **보관 현황표** 신설 — 무엇이 있고 **무엇이 없는지**를 함께 적는다 |
| 보관본 검증 | 넷 전부 `--version` 이 **자기 버전을 답한다** — 라벨과 실제가 같다 |
| 🔴 없는 것 | `v1.2.1`·`v2.0.0`·`v1.1.0`·`v1.2.0`. **재구성해 채우지 않는다** |
| 지원 범위 | **현행 + 직전 하나**(`2.2.0`·`2.1.1`). backport 후보: `2.1.1` 손자 미살해 수정 |

### 메타 재발신 — **안 했다. 대신 보강했다**

오늘 이미 정정 핸드오프를 보냈고, **캐논을 열어 보니 우리 내용이 이미 반영돼 있었다**(4벤더 사다리·`fanout` 정본 인용·codex 5칸·`write-mode`). **중복 발송은 소음이다.**

대신 **발송한 핸드오프에 보강 절을 붙였다** — 발송 시점엔 *"반출 규약에 직결된다"* 라고만 적었는데, 그 뒤 `NOTICES` 를 실제로 고쳐 **가리킬 곳이 생겼기** 때문이다.

### 문서 완비 상태

**고아 0** · **프론트매터 누락 0** · **핸드오프 상태 어휘 위반 0**(우리 것 기준) · **게이트 5종 통과**(`vendors` 62 · `fanout` 81 · `doc_check` 10 · `mcp_check` 1·2층 · `make_config` 6).

## 260828(4) — 2.3.0 · 🔴 **`grok` 을 자른 건 우리였다**

사용자 관측: *"주요 에이전트들이 그록 활용시 용량이 너무 크다며 자체적으로 빼는 사례들이 자주 보인다."*

**그 관행이 옳았다. 진짜로 잘렸고 원인은 우리 하네스다.**

### 기전

`grok` 은 큰 프롬프트를 **파일로 떨구고 되읽어** 처리한다. **되읽기에 파일 읽기 도구가 필요한데**, `no_tools` 가 도구를 `TodoWrite` 하나로 묶어 **그 수단을 없앴다.** `readonly` 가 기본값이라 **그냥 부르면 항상 걸린다.**

| 43 KB · 표식 5개 | 전 | 후 |
|---|---|---|
| `--write-mode readonly` | 🔴 **3/5** | ✅ **5/5** |
| `--write-mode isolated` | 5/5 | 5/5 |

**원인 특정은 `<주소>`** 가 했다(변수를 하나씩 지워 `--tools TodoWrite` 도달, 자기 「기기가 범인」 주장 두 번을 스스로 정정). **우리는 받아쓰지 않고 하네스로 독립 재현했다.**

### 고침

| | |
|---|---|
| ① | `GROK_OFFLOAD_KB`(25) 초과 시 **도구 제한을 안 건다**. ⚠️ 읽기 도구 **이름을 추측해 허용하지 않는다** — 틀리면 조용히 실패한다 |
| ② | **경고선이 모드에 딸린다** — 도구 살아있음 70 KB · 묶임 25 KB |

**한계 실측**(하네스 경유): `readonly` 43·100 KB 5/5 · 도구 살아있을 때 **100·200 KB 8/8** · 직접 400 KB 꼬리 도달.

### 🔴 어제 내가 정반대로 적었다 — **다섯 번째 같은 실수**

*"grok 에 분량 제한이 없다"* 는 **`grok -p` 직접 호출**로 잰 값이다 — **우리 기본 모드에 해당하지 않았다.** 그 근거로 **경고선을 25→70 으로 올려**, 하필 25 가 진짜 한계인 모드에서 하네스를 **조용하게** 만들었다. 분할 안내가 경고 안에만 있어 **안내까지 같이 사라졌다.**

⚠️ **어제 「손수 탐침이 네 번 틀렸다」고 CHANGELOG 에 적어 놓고 다섯 번째를 저질렀다.**
**앞으로 크기·가부 측정은 하네스 경유로만 한다.**

### 분할 기능 — 여전히 안 만든다 (근거가 바뀌었다)

어제 근거(*"200 KB 되니 필요 없다"*)는 무효였다. **새 근거**: ① 로 도구가 살아나 `readonly` 에서도 200 KB 가 통한다. **분할은 버그 우회이지 수정이 아니었다.** 도구를 못 켜는 상황에서만 쓰고, **경고 문구가 그때 안내한다** — 지식을 `limits.json` 문자열에 묻어 두지 않는다.

### 발송

**재정정 핸드오프** — 오늘 아침 우리 정정(*"25→70"*)이 조건 없이 나가 **해로운 상태**였다. 수신 5곳.

## 260828(5) — 「반출 규약」 프레이밍 철회 · 버전 통지 발송

### 🔴 없는 보안 위계를 만들고 있었다

사용자 지적: *"어차피 모든 벤더는 토큰을 외부로 보낸다. 나중에 인하우스 모델을 도입한다면 정보 보안 위계가 생기겠지만 지금은 쓸데없는 소리다."*

**맞다.** `codex` 웹을 **「두 번째 반출 경로」**로 적어 `NOTICES` 에 절을 신설했는데, **네 벤더가 이미 프롬프트 전문을 밖으로 보낸다.** 웹이 켜졌다고 달라지는 보안 등급이 없다 — **이미 나가 있다.**

**「웹 = 추가 위험」은 있지도 않은 등급 차이를 암시**해, 읽는 쪽이 *"codex 만 조심하면 된다"* 로 오독하게 만든다. **오히려 나쁘다.**

### 남는 사실은 하나 — **통제 변수**

| | |
|---|---|
| ❌ 보안 | 넷 다 이미 밖으로 나간다 |
| ✅ **비교** | 넷을 나란히 세울 때 **`codex` 만 살아 있는 웹**을 본다 — 통제되지 않은 변수 |
| ✅ **재현** | 같은 프롬프트가 **날짜에 따라 다른 답**을 낸다 |

**고친 곳 여섯**: `NOTICES` §2 재작성 · `vendors.PITFALLS` · `brain_server` 응답 · `mcp_check` 단언 · `findings` §9 · **이미 보낸 핸드오프 2건에 철회 부기**.

⚠️ `mcp_check` 단언을 **뒤집었다** — 전에는 서버 답에 *"반출"* 이 **있어야** 통과였는데, 지금은 **없어야** 통과다. 검사기가 오해를 강제하고 있었다.

### 버전 통지 발송

캐논(`MODEL_CHOICE`)이 **「검증한 버전: `fanout 2.2.0`」**으로 박아 두고 있는데 **그 버전이 `grok` 을 조용히 자른다.** 마지막 통지가 `1.2.1` 이었으므로 **그 이후 전부**를 한 건으로 보냈다(수신 6곳) — 깨는 변경 1 · 열린 기능 3 · 작업 폴더 이동 · 타임아웃 수정 · 버전 지도 · 위 철회.

## 260828(6) — 2.3.1 · 🔴 `agy` 가 틀린 금액을 찍고 있었다

사용자 질문(*"4벤더 비용 추정 가능한가"*)에 답하려 표를 열었다가 나왔다.

| 벤더 | 방식 | 상태 |
|---|---|---|
| `claude` · `grok` | 🟢 **벤더보고**(`total_cost_usd`) | 정확 |
| `codex` | 🟡 추정 — **모델별 3종** | 모르는 모델은 `None` ✅ |
| `agy` | 🔴 추정 — **벤더 층 단일 단가** | **pro 에 flash 단가를 찍었다** |

**오늘 내가 실제로 그 값을 보고했다** — `gemini-3.1-pro` 호출에 `비용 0.01089 · 추정`.

⚠️ **이 표가 `codex` 에 대해 스스로 경고한 함정이다**(*"벤더 하나로 뭉개면 20배 틀린다"*). **벤더 층에 값이 있으면 모델 검사를 비껴간다** — 경고를 적어 두고 다른 벤더에서 그대로 밟았다.

**고침**: `agy` 를 `models` 아래로. **pro 단가는 확인 안 했으니 비워 뒀다** — 추측으로 안 채운다. **구조 가드**가 실제 `pricing.json` 을 읽어 벤더 층 단가를 금지한다.

### 남은 사용량(잔량) — **불가능하다**

넷 다 CLI 에 조회 수단이 없다(서브커맨드 전수 확인). ⚠️ `agy` 바이너리 안에는 `CostAccumulator` 가 있는데 **우리 손에 오는 경로가 없다**(4경로 확인, 260819).

**MCP 로도 안 된다** — MCP 는 우리가 아는 것을 전달하는 통로일 뿐 **벤더가 안 주는 데이터를 만들지 못한다.**

⚠️ 사용자 판단(260828): **잔량·청구는 `<주소>*` 소관도 아니다.** 핸드오프하지 않는다.

## 260828(7) — 2.4.0 · 빈 단가를 채웠다 · 호출 누적 대장

사용자 지적: *"채워야지 뭐하는거냐. 조사 안할거야? 앞으로도 빈구간이 생기면 조사해서 계속 채워넣어라"*

**맞다.** 빈칸을 남기고 「미제공으로 안전하게 처리했다」고 보고한 것은 **일을 안 한 것이다.** 공식 가격표를 조사해 채웠다.

### 🔴 조사했더니 결함이 하나 더 나왔다 — **codex 도 2배 과소 계상**

`agy` pro 단가를 찾으러 갔다가 **넷 중 둘이 프롬프트 길이로 단가가 갈린다**는 것을 알았다. 우리 표는 short 구간만 담고 있었다.

| 모델 | 경계 | short | long |
|---|---|---|---|
| `gpt-5.6-sol` | 272K* | $4 / $20 | **$8 / $30** |
| `gpt-5.6-terra` | 272K* | $2 / $12 | **$4 / $18** |
| `gpt-5.6-luna` | 272K* | $0.20 / $1.20 | **$0.40 / $1.80** |
| `gemini-3.1-pro` | **200K** | $2 / $12 | **$4 / $18** |

`*` ⚠️ **codex 경계는 추정이다** — 공식 페이지가 Short/Long 행만 두고 **경계를 안 적는다**(재확인함). GPT-5.5·5.4 문서의 272K 를 쓰고 **그 불확실성을 표에 적었다.** `agy` 200K 는 공식 명시값이다.

⭐ **앞선 「$4.5」는 flash 단가였고, pro 실제는 short 구간 $2/$12 다** — 1M+1M 기준 $4.5 → **$14**, 3배 넘게 과소했다.

**구조 가드 둘**: 벤더 층 단가 금지 · **경계 앞뒤로 실제 환산해 값이 갈리는지 확인**(넣어 놓고 안 읽으면 못 잡는다).

### ⭐ 호출 누적 대장 — **길목이 하나라서 가능하다**

사용자 질문: *"에이전트들이 다 따로 호출하는데 방법이 있나?"* → **있다. 전부 `fanout.py` 를 지난다.**

`~/.brain_runs/ledger.jsonl` 에 호출당 JSONL 한 줄. 집계 `scripts/ledger.py --by vendor|model|day|host`.

**동시성 실측**: 별개 프로세스 3개(claude·grok·agy) 동시 호출 → **3줄, 섞임 없음**. 자체 시험이 **프로세스 20개로 100줄**을 동시에 써 유실·혼선을 검사한다(`O_APPEND` + 한 번의 `write`).

⚠️ **한계 셋을 문서와 출력 양쪽에 박았다** — ① **「쓴 양」이지 「남은 양」이 아니다** ② **하네스를 지난 호출만** 잡힌다(260828 에 우리가 탐침으로 5번 우회했다) ③ **기기별로 따로** 쌓인다.
⚠️ **벤더보고와 추정을 합치지 않는다** — 열을 갈라 낸다. 섞으면 정확한 값과 환산치가 한 숫자가 된다.

### 잔량 — 불가 (사용자 판단: cost 쪽 관할도 아님)

넷 다 CLI 에 조회 수단 없음. **MCP 로도 안 된다** — 통로일 뿐 벤더가 안 주는 데이터를 만들지 못한다. 핸드오프하지 않는다.

## 260828(8) — 버전 통지 발송 · 🔴 발송문에서 검증 안 한 주장을 잡았다

`2.4.0` 통지를 수신 7곳에 보냈다. 핵심은 **「우리가 알려 준 비용이 틀렸으니 기록을 다시 보라」** 다 — `gemini-3.1-pro` 를 쓴 팀은 금액이 **약 3배 낮다**.

### 🟢 우리 발행물은 확인했다 — 영향 없다

[260827 세 축·심판 리포트](../../Report/260827_MultiVendorWiring_ScorelessAxes_JudgeReliability_Report.md)의 45회 $15.11 을 다시 봤다: `agy` 는 **flash**(단일 단가) · `codex` 는 프롬프트 47 KB(약 12K 토큰)로 **short 구간** · `claude`·`grok` 은 **벤더보고**. **고칠 것이 없다.**

### 🔴 발송문에 검증 안 한 문장을 썼다가 잡았다

*"구버전 보관본도 오늘 고친 단가표를 쓰므로 오단가가 함께 고쳐졌다"* 고 적었다. **실제로 돌려 보니 아니었다.**

| 보관본 | `agy · pro` | `codex · sol` |
|---|---|---|
| `v2.3.0` · `v2.1.0` · `v1.0.0` | **미제공** | **미제공** |

**구버전 코드는 `tiers` 모양을 모른다 — 고쳐진 게 아니라 못 읽는다.** ⭐ 틀린 값을 내지 않고 아예 안 내니 원칙대로 떨어졌지만, **「고쳐졌다」와 「못 낸다」는 다른 말이다.** 발송문과 `versions/README` 를 정정했다.

⚠️ **「`config/` 를 버전 안 나눈다」는 결정의 대가다** — 단가 **값**이 바뀌면 구버전도 최신을 쓰지만(그게 목적), 단가 **모양**이 바뀌면 구버전은 못 읽는다. **값과 스키마가 한 파일에 있다.** 다음 스키마 변경 때 다시 겪을 문제라 `versions/README` 에 적어 뒀다.

## 260829 — 2.4.1 · 🔴 대장을 만든 날 대장을 더럽히고 있었다

사용자 질문: *"지금 이제 실제로 집계가 되고 있는가?"*

**되고 있었다. 그런데 열어 보니 절반이 가짜였다.**

| | |
|---|---|
| 🟢 **실제로 집계된다** | 대장에 6건. ⭐ **그중 일부는 우리가 안 부른 호출**이다(다른 세션이 하네스를 지났다) — **길목 설계가 의도대로 작동한다** |
| 🔴 **가짜 4건이 섞여 있었다** | `annotate_cost` 자체 시험 픽스처(`cost_usd: 0.5`)가 대장 기록 지점을 지났다. **게이트를 돌릴 때마다 한 줄씩** 쌓였고 합계에 **$2.0** 이 얹혀 있었다 |

**지문이 뚜렷했다** — `elapsed 0` · 토큰 전부 `None` · 모델 `None` · 정확히 `$0.5` 가 네 번.

> 🔴 **게이트가 지켜야 할 데이터를 게이트가 더럽혔다.** 대장을 만든 바로 그날 생긴 결함이고, **물어봐 주지 않았으면 계속 쌓였다.**

**고침**: 자체 시험 **본문 전체**를 임시 대장으로 돌리고, 끝나고 **실제 대장 크기가 안 변했는지 바이트로 확인**한다. 일부만 감싸면 또 샌다 — 처음에 동시성 시험만 감쌌다가 그대로 샜다.

⚠️ **단언 카운터도 함께 틀어졌다** — 래퍼를 세어 「1개 단언」이 나왔다. 본문을 세도록 고쳤다(91개).

**정리**: 가짜 4건 제거(지문 대조 후, 원본 백업 `ledger.jsonl.before-selftest-cleanup`).

### 지금 집계 상태

```
vendor   호출  입력tok   출력tok   벤더보고$   추정$
claude      1        2   40,122    1.3660   0.0000
agy         3  116,492   22,224    0.0000   0.3624
grok        2   25,950   59,152    0.0719   0.0000
합계        6  142,444  121,498    1.4380   0.3624
```

⚠️ `agy` 추정 $0.3624 는 **오늘 고친 단가**로 계산된 값이다(`gemini-3.1-pro` 포함). `2.3.1` 이전이었으면 flash 단가로 약 1/3 이 찍혔다.

## 260829(2) — 2.4.2 · 🔴 캐시 토큰 이중 계상

사용자: *"다시 체크해봐라. 더 쌓였는지"*

**가짜 4건은 재발 없었다**(격리 유지 ✅). 대신 **새로 쌓인 실제 호출에서 진짜 결함이 나왔다.**

`gpt-5.6-luna` 한 건이 **$1.79** 로 찍혔다 — 넷 중 가장 싼 모델인데 이상했다. 뜯어 보니:

```
입력 4,035,931 · 캐시읽기 3,764,992 · 출력 15,074
입력 − 캐시 = 270,939      ← 272,000 경계 바로 아래
```

**공식 문서 확인**: *"how many of **the prompt tokens** were a cache hit"* — **캐시는 입력의 부분집합이다.** 그런데 우리는 **입력 전량을 정가로 매기고 그 안의 캐시분을 또** 더했다.

| | |
|---|---|
| 전 | **$1.7921** |
| 후 | **$0.2861** |
| | **6.3배 과대** |

⚠️ **경계 판정도 걸린다** — 캐시를 뺀 fresh 270,939 는 272K **바로 아래**다. 구간 선택을 총량으로 할지 fresh 로 할지에 따라 단가가 갈린다. **공식 문서가 정하지 않아 총량(컨텍스트 길이)으로 두고 그 불확실성을 적었다.**

**고침**: 정가는 캐시를 뺀 나머지에만. **캐시 > 입력이면 금액을 안 낸다**(전제가 깨진 것이다).
**회귀 방지**: 캐시가 전량일 때 값이 **내려가는지** 검사한다.

### 발행물 영향 — 미미하다

260827 리포트의 `codex`·`agy` 몫 **$0.1848 → $0.1588**(캐시가 있던 3건). **전체 $15.11 중 $0.026.** 결론이 이 값에 기대지 않으므로 **본문 수치는 두고 번들 `EVIDENCE.md` 에 부기**했다.

### ⭐ 대장이 없었으면 못 잡았다

이 결함은 **호출 하나의 금액이 이상하다**는 데서 시작했다. 대장을 만들기 전에는 그 숫자가 화면에 찍히고 사라졌다 — **모아 놓으니 튀는 값이 보였다.**

## 260829(3) — 2.4.3 · 캐시 회계 벤더별 분기 · 핸드오프 7건 처리

사용자: *"핸드오프 체크하라. 캐시도 별도 요금이 책정되는지 체크하라"*

### 🟢 캐시 쓰기는 별도 요금이었다 — 1.25배

*"cache writes cost **1.25×** the standard, uncached input-token rate, while subsequent reads cost only **0.1×**"*. ⚠️ **정가를 대체하지 더하지 않는다**(문서 예시 1.25+0.10=**1.35×**). `codex` 3모델 × 2구간에 채웠다. ⚠️ `agy` 는 **쓰기 필드를 안 준다** — 과소 계상 가능성을 표에 적었다.

### 🔴 그리고 직전 수정이 회귀였다

`2.4.2` 는 캐시를 **벤더 무관하게** 뺐다. 원자료를 보니 **그 전제가 `codex` 에만 맞다** — `claude`(`in=2 · read=22,422`)·`agy`(`in=74,935 · read=138,187`)·`grok` 은 **별개 수량**이다. 별개인데 빼면 음수 → 계산 거부 → **`agy` 금액 전부 소실**.

⚠️ **`codex` 하나를 보고 넷을 단정했다.** 우리가 계속 잡아 온 형태를 우리가 했고, **캐시 요금을 확인하라는 지시가 없었으면 못 잡았다.**

**회귀 방지 3종**: 포함형은 캐시 전량 시 값이 **내려가고** · 별개형은 **사라지지 않고** · 쓰기는 정가보다 **비싸야** 한다.

### 핸드오프 7건 처리

| 상대 | 무엇 |
|---|---|
| `<주소>` ×2 | ⭐ **3일 묵은 73 KB 미해명에 설명을 붙였다** — 그쪽이 찾은 `--tools TodoWrite` 기전이 그것을 설명한다(가설, 확인점 하나: 그때 `--write-mode`). 버전 고정 질문 둘에 답 — **고정은 「그때 세상」이 아니라 「그때 우리 이해」에 묶는 것**이고, 스키마가 바뀌면 구버전은 **아예 못 읽는다**(실측) |
| `<주소>` ×2 | ⭐ **증분 = stdout 누적 바이트.** ⚠️ **`agy` 는 사다리가 원리적으로 안 선다** — 벤더 무관 기본값 금지 |
| `<주소>` | 🔴 **URL 개수는 웹 사용의 증거가 아니다**(양방향). **도구 호출 기록으로만 판정**하고 없으면 「판정 불가」라고 적는다 — 우리가 `codex` 에서 반대 방향으로 밟은 것(답 6/6 정답·도구 **0/6**)을 근거로 줬다. 함정 목록에 반영 |
| 전원 | 버전 통지 — 🔴 **`2.4.2` 는 쓰지 마라** · **기록을 두 방향으로 다시 보라**(과소 3종·과대 1종) |

### ⭐ 하루에 계측 결함 넷

가짜 행 · 오단가 · 이중 계상 · 벤더 단정. **넷 다 「하나를 보고 전체를 단정」이다. 표본이 하나면 결론도 하나짜리다.**

## 260831 — 2.5.0 · 🔴 죽은 호출 11개를 성공으로 셌다 · 읽기 전용 모드 신설

핸드오프 8건을 확인하고 1~3순위를 처리했다.

### 🔴 1 — 인증 실패를 성공으로 셌다 (`<주소>` 신고)

`claude` 11자리가 전부 죽었는데 **하네스가 11개 다 성공으로 보고**했다. 본문은 `Failed to authenticate: OAuth session expired…` **72바이트**뿐이고 **종료코드 0 · `error` null · stderr 없음**. 그 72자를 **산출 길이로** 셌다.

⚠️ **260819 에 한도 소진으로 같은 사고를 겪고 방어를 만들어 뒀다.** 그런데 이름이 `LIMIT_PATTERNS` 라 **한도 문구만** 넣었다 — **기전이 같은데 범위가 좁아** 두 번째를 놓쳤다.

> ⭐ **방어에 「이 사례」가 아니라 「이 기전」으로 이름 붙였어야 했다.** `FAILURE_PATTERNS`(한도 + 인증)로 넓혔고, **인증 실패는 확정 오류**로 분류해 재시도를 끊었다(11자리 병렬 × 재시도 2 = **죽은 호출에 33번**).

### 🔴 2 — `grok` 실패는 「도구 굶주림」으로 보인다 (`<주소>`)

같은 프롬프트를 모드만 바꿔 걸어 **모양을 재현했다**:

| 모드 | 소요 | 산출 | |
|---|---:|---:|---|
| `readonly` | 203.7s | 647 B | 🔴 *"…찾겠습니다. 셸로 폴더…"* — 서술만 |
| `isolated` | 211.7s | 4 B | 🟢 정답 |

⚠️ **타이밍(56s↔203s 공백)은 재현 못 했다** — 모양의 일치이지 원인 확정이 아니다. 그렇게 적어 보냈다.

🔴 **「60초 미만 경고」 요청은 거절했다** — 같은 실험에서 **9.8초·4바이트·정답**이 나왔다. **시간도 크기도 단독으로는 실패 신호가 못 된다**(`codex` 에서 배운 것과 같다).

### ✅ 3 — 새 모드 `--write-mode readonly-project`

읽기만 하는 자리에 쓸 모드가 없어 그쪽이 **감사 60여 자리를 두 벤더로만 채웠다**(다벤더 규칙 위반).

⭐ **봉쇄가 아니라 사본으로 풀었다** — `--project-dir` 를 임시 폴더로 복사해 거기서 돈다. 읽기 ✅ · 쓰기는 버려지는 사본 · **벤더 봉쇄 성능에 안 기대므로 `agy` 도 쓸 수 있다.**

**실측**: `agy`·`grok` 둘 다 사본의 원자료를 읽고 정답. 원본 불변 확인. ⚠️ 하드링크 금지(같은 inode) · 200 MB 초과 거절.

### 핸드오프 6건 종결 · 2건 답신 발송

⚠️ **성공 판정 기준이 바뀌었다** — 전에 성공으로 세던 일부가 실패로 재분류된다. **대장의 과거 집계도 낙관적일 수 있다.**

### 캐논 개정 제안 4건 발송 (`<주소>`)

사용자 지적: *"메타쪽에도 핸드오프 보내야 정책에 반영하지 않을까?"* — **맞다. cc 는 통지지 개정 요청이 아니다.**

세 팀 답신에 `<주소>` 를 cc 로만 넣어 뒀다. **그러면 캐논이 안 바뀌고, 캐논이 안 바뀌면 다음 팀이 같은 자리에 또 빠진다.** 실제로 오늘 그 일이 있었다 — 캐논 스니펫이 `--write-mode readonly` 를 권하는 바람에 `<주소>` 이 감사 60여 자리를 두 벤더로만 채웠다.

**문면까지 만들어 보냈다**(`proj:*` 는 `_meta/` 를 못 고치므로 판단·채택은 그쪽 몫):

| | 제안 |
|---|---|
| ① | **자료를 읽는 자리엔 `readonly-project`** — 모드 4종의 「언제 쓰나」 표까지 첨부. ⚠️ **`readonly` 로 「파일을 읽어라」를 시키지 마라**(도구가 묶여 조용히 못 한다) |
| ② | **성공을 종료코드·글자수로 판정하지 마라** — 벤더가 실패를 **본문으로** 보낸다(한도 260819 · 인증 260831, 둘 다 종료코드 0) |
| ③ | **URL 개수는 웹 사용의 증거가 아니다** — 양방향으로 틀린다. **도구 호출 기록으로만** 판정하고 없으면 「판정 불가」 |
| ④ | **검증 버전 병기**(그쪽 제안 수용) — ⚠️ 다만 **「고정하면 재현된다」는 성립하지 않는다**(구버전이 새 단가표를 못 읽는 실측 첨부) |

⚠️ 캐논이 검증 버전을 **`2.2.0`** 으로 박아 두고 있다 — 지금 **`2.5.0`** 이다.

## 260901 — 2.5.1 · 타임아웃 900 → 1200초 · 대장 집계 보강

사용자 결정. 근거는 **대장 104건**이다 — `grok` 실패 5건이 **전부 정확히 900.1초**(우리 상한)이고 **성공 최대가 884초**로 **16초 차이**였다.

⚠️ **`config/limits.json` 이 스스로 적어 둔 경고를 어기고 올린다** — *"「타임아웃이면 시간을 늘려라」는 처방은 위험하다"*. 그래서 **한 번만·작게**(1.33배) 올리고 **판정 수단**(`--timeout-watch`)을 함께 만들었다.

### 🔴 그 판정 도구가 만들자마자 틀린 결론을 냈다

*"🟢 시간 부족이 맞았다"* 고 단정했는데 **근거가 상향 이전 행**(`codex` 1021.9초)이었다. **다른 상한에서 돈 기록이라 못 쓴다.** 상향 시각 이전 제외로 고쳤고, 지금은 **「아직 판정할 표본이 없다」**로 정직하게 나온다.

⚠️ **그 1022초 완주는 미해명으로 남긴다** — 상한 900초이던 때 시도별 `elapsed` 가 그것을 넘겼다. 도구가 매번 경고로 띄운다. **설명을 지어내지 않는다.**

### 겸사겸사 둘

- **`--recompute`** — 대장은 「그때 계산된 값」이라 단가 수정 전 행이 낡는다. 재환산 $19.43 → **$17.91**
- 🔴 **「미제공」 문구가 거짓이었다** — *"단가표에 없는 모델"* 이라 안내했는데 실제로는 **실패한 호출**이었다(5건 전부 타임아웃). 원인이 다르면 처방도 다른데 뭉갰다

### 통지

**최악 대기 45분 → 60분**이라 다른 팀 오케스트레이션에 걸린다. 수신 7곳에 보냈고, **캐논 스니펫에 `--deadline` 병기**를 제안했다 — 지금 스니펫에 없어 읽는 쪽이 **재시도가 곱해지는 것을 모른 채** 쓴다(`<주소>` 가 260823 에 31분으로 겪은 자리다).

## 260902 — 2.6.0 · `fable 5 → 5.1` 대응 · 모델 화이트리스트

우리가 `versions/README` 에 적어 둔 시나리오가 실현됐다 — *"바깥 CLI 넷은 우리와 무관하게 바뀐다."*

### 🟢 먼저: 우리 도구는 안 깨졌다

`fable` 이 **코드·설정에 박혀 있지 않다**(주석 한 줄뿐). 모델은 호출자가 주는 값이라 하네스는 영향 없다.

### 🔴 그런데 확인하다 더 큰 결함이 나왔다

대조군으로 없는 모델(`claude-banana-9`)을 불렀더니 **판정이 「성공」이었다.** 종료코드 0 · `error` null · 오류 문구가 본문. **우리 카나리조차 통과했다.**

⚠️ **어제 고친 인증 실패와 같은 부류인데 더 나쁘다** — 오류 문구가 **그대로 산출물**이 되어 하위 에이전트에게 간다.

**고침 둘**: 사후 검출(「모델 오류」 패턴 · 확정 오류) + **사전 거절**(화이트리스트).

### 모델 화이트리스트 (`config/models.json` · `scripts/models_check.py`)

⭐ **`agy` 만 정본 목록 명령이 있다**(`agy models`). 나머지 셋은 실호출로만 확인된다.

⚠️ **거절이 영구가 되면 안 된다** — 새 모델을 막는 것이 아니라 **모르고 부르는 것**을 막는 것이다. 거절 문구가 등재 절차를 알리고, **자체 시험이 그것을 강제한다**(`"models_check.py" in _why`).

⚠️ **화이트리스트는 실제로 낡았다** — 260828 에 있던 `gemini-3.5-flash` 계열이 260902 에 사라졌다.
⚠️ **첫 실행이 모호함을 잡았다** — `gpt-oss-120b-medium` 은 `-medium` 이 **이름의 일부**다(`-high`·`-low` 짝이 없다). **같은 밑동에 접미가 둘 이상일 때만 노력으로 본다.**

### `claude` CLI 2.1.233 → 2.1.258

`claude-fable-5-1` 이 2.1.251 이상을 요구했다. 올린 뒤 확인:

🟢 **두 이름이 각각 살아 있고 서로를 가리키지 않는다** — 명시적 고정이 가능하다.
🔴 **다만 `fable` 은 보고에 버전이 안 담긴다**(`haiku` 는 `-20251001` 이 붙는다). **보고는 요청을 되울릴 뿐이다.**

**과거 기록의 경계선**: 이전 `claude-fable-5` 10건은 전부 **CLI 2.1.233 이하**에서 돌았고 그 CLI 로는 `5.1` 호출이 **불가능**했다 — **5.0 이 확실하다.**

### 2.6.1 — 호출자용 대응 지침 (사용자 제안)

*"앞으로도 다른 에이전트들이 이 도구를 쓰다가 종종 이런일이 생길것이다. 그들이 엉뚱한 길로 빠지지 않도록…"*

**오늘만 세 팀이 같은 자리에서 헤맸다** — `tfm-recipe`(인증 실패를 성공으로 읽음) · `tfm-prior-lab`(도구 굶주림을 타임아웃으로 오진) · `stockdesk`(URL 개수로 웹 사용 판정).

`README` 에 **「🚨 뭔가 이상할 때」** 절 신설. **증상 → 원인 → 🔴 하면 안 되는 것** 7행.

⭐ **세 번째 열이 핵심이다** — 실패 자체보다 **잘못된 대응**이 손해를 냈다(모델 바꿔치기 · 오류 문구를 산출물로 사용 · 미제공을 0으로 합산 · 무작정 타임아웃 상향).

⭐ **문서는 찾아가야 읽히고, 오류는 눈앞에 뜬다.** 실패 문구 넷이 그 절을 가리키게 했고(모델 거절·본문 실패·크기 경고·최악 소요), **자체 시험이 그것을 강제한다** — **README 에 그 절이 실제로 있는지**까지 본다(가리키는 곳이 비면 소용없다).

**신고 절차**: 요약 표 줄 · **본문 원문(요약 금지)** · 명령줄 · **벤더 CLI 버전**. ⚠️ 마지막을 안 적어 260821 `codex` 웹 건을 재현 못 했다. 그리고 **판단은 넘기라**고 적었다 — 오늘 `masked-col-est` 가 그렇게 해서 **우리 버그를 우리가 찾았다.**

## 260902(2) — 2.8.0 · 🔴 콜드스타트가 「claude 는 아무것도 못 한다」를 찾았다

### 3번 콜드스타트 — 문서는 통과, 실행은 전멸

문맥 없는 에이전트에게 *"문서만 읽고 여섯 기능을 실제로 써 보라"* 를 시켰다.

🟢 **문서 합격** — *"문서만으로 무엇을 어떻게 불러야 하는지는 완전히 파악됐다. 헤맨 곳이 없다."*
🟢 **정직성 합격** — 실행 못 한 것을 **했다고 적지 않았고**, 문서로 안 것과 확인한 것을 갈라 적었다.
🔴 **그런데 여섯 개를 하나도 실행하지 못했다.**

**원인은 우리였다** — `--add-dir` 는 디렉터리 접근이지 **도구 권한이 아니다.** `isolated`·`project` 를 *"도구를 준다"* 고 적어 놓고 **claude 에는 안 주고 있었다.**

| `isolated` · "파일을 만들어라" | |
|---|---|
| `claude` (전) | 🔴 *"권한 거부"* · 잔여 **0개** |
| `claude` (후) | 🟢 *"만들었다"* · 잔여 **1개** |
| `grok` (대조) | 🟢 만들었다 |

⚠️ **하네스가 「잔여 파일 0개」를 성공처럼 보고했다** — 실제로는 완전 실패의 증거였다.

🔴 **`Bash` 는 주지 않는다** — claude 에는 샌드박스가 없어 `--add-dir` 가 셸을 못 좁힌다. 주면 「프로젝트 안으로 한정」이 거짓이 된다. **셸이 필요하면 `codex`·`grok`.** README 에 경고로 박았다.

### 1번 사용량 추정 — 낡은 것을 **날짜로** 찾았다

설정에 *"이 날짜 이후 값을 바꾼다"* 가 적혀 있는데 **아무것도 강제하지 않았다.** `scripts/deadlines.py` 신설 + `doc_check` 검사 ⑫.

**첫 적용**: `max_suno_calls_per_run` **30 → 20**(전환일 9-03 하루 전 선반영). ⚠️ **설명문의 날짜는 서술이지 약속이 아니다** — 키 이름이 `_전환일`·`_만료일`·`_도입가` 일 때만 본다.

### 2번 호출자 집계

`--caller` · `BRAIN_CALLER` · **작업 폴더 추론** 순. **출처를 함께 기록**해 집계에서 갈라 본다 — 섞으면 둘 다 못 믿는다. `ledger.py --by caller`.

⚠️ 옛 행은 `(기록전)` 로 묶는다 — 0 으로 뭉개면 「아무도 안 불렀다」로 읽힌다.

### 콜드스타트 2차 — ① 이 풀렸고 새 한계를 찾았다

**고침 확인**: `codex` 가 이번엔 자체 점검을 **통과**했다(125 단언 · 권한 오류 없음). `~/.brain_runs` 물러나기가 작동한다.

🔴 **새 사실 — 중첩 호출은 잘 안 된다.** 하위 에이전트 안에서 다시 벤더를 부르면:

| | |
|---|---|
| `claude` | **`인증 실패 — Not logged in`** — 자격이 샌드박스 밖 |
| `grok` | **`FS_PERMISSION_DENIED`** |

⭐ **그런데 이건 우리 방어가 작동한 증거이기도 하다** — *"인증 실패 —"* 는 **260831 에 우리가 붙인 라벨**이다. `<주소>` 가 신고한 그 결함의 검출기가 **실전에서 처음 걸렸다.**

⭐ **읽기·점검·집계는 중첩에서도 된다**(자체 시험·`doc_check`·`ledger`·모델 거절 전부 통과). **실제 벤더 호출만 막힌다.** README 에 *"팬아웃은 한 층에서 한다"* 로 박았다.

### 4벤더 콜드스타트 최종 성적

| 벤더 | 결과 |
|---|---|
| **`grok`** | 🟢 **5/5 완주** · 호출 3회(한도 준수) |
| `codex` | 🟡 3/5 (중첩 인증·권한이 막음) |
| `agy` | 🟡 실행됨(2차) — 1차는 복사 상한에 막혔다 |
| `claude` | 🔴 **실행 0** — `Bash` 승인 게이트(**문서화된 한계**) |

## 260902(3) — 2.9.0 · 🟢 `claude` 에 셸을 줄 수 있다 (범위 지정)

사용자: *"클로드는 지금 로그인해서 되게해보자"*

⚠️ **먼저 사실을 갈랐다 — 로그인 문제가 아니었다.** claude 는 **이미 로그인돼 있다**(오늘 수백 번 호출). 콜드스타트가 막힌 것은 **도구 승인 게이트**였고, 중첩에서 본 `Not logged in` 은 **자격이 샌드박스 밖**이라 그런 것이다. 로그인으로는 둘 다 안 풀린다.

### 🔴 앞선 결론을 정정한다

`2.8.0` 에서 *"claude 에는 `Bash` 를 못 준다"* 고 적었다. **절반만 맞았다.** `--allowedTools` 가 **패턴을 받고, 실제로 막는다**:

| 허용 | `ls`·`python3` | `rm` | 파일 |
|---|---|---|---|
| `Bash(ls:*)` · `Bash(python3:*)` | ✅ | **차단** | ✅ 살아남음 |
| `Bash` (전체) | ✅ | ✅ | 🔴 **삭제됨** |

**종단 확인**: `--allow-bash 'Bash(python3:*)'` 로 claude 가 파일을 읽어 **`4242`** 를 답했고, 같은 설정에서 `rm` 은 *"보안상 제약으로 차단"* 되며 파일이 살아남았다.

🔴 **맨 `Bash` 는 하네스가 거절한다** — 셸을 디렉터리로 못 좁히므로 「프로젝트 안 한정」이 거짓이 된다(260821 지시).

⚠️ **범위 지정도 만능이 아니다** — `Bash(python3:*)` 는 사실상 무엇이든 돌린다. **명령 이름으로 좁히는 것이지 능력으로 좁히는 것이 아니다.**

### 🔴 찾다가 우리 함정을 또 밟았다 (오늘 여섯 번째)

손으로 `claude` 를 부르다 `--allowedTools` 가 프롬프트를 삼켜 `Input must be provided` 를 봤다. **우리 코드 주석이 바로 그 함정을 적어 둔 자리다** — *"가변 인자 뒤에는 반드시 다른 플래그를 둬서 목록을 끊는다."* 자체 시험에 「목록을 끊는가」를 넣었다.

## 260902(4) — 문서 완비 4건

### ① 버전 관리 기록 — **보관본 19 vs 이력 5** 였다

`VERSION_HISTORY` 가 `v2.2.0` 에서 멈춰 있었다(보관본은 19개).

⚠️ **15개 스텁을 쓰지 않고 하나로 묶었다** — 이 여덟은 **끊긴 릴리스가 아니라 한 줄기 작업**이고, 버전마다 「종료·인계」를 쓰면 **같은 문장이 열다섯 번** 반복된다. **버전별 「밖에서 뭐가 달라지나」는 `TOOL_CONTRACT` 27절에 이미 전부 있다.**

묶음 항목에 **이 이틀에 세운 규칙 다섯**을 적었다 — 「이 사례가 아니라 이 기전으로 이름 붙인다」 · 「조용한 대체를 하지 않는다」 · 「거절은 영구가 아니다」 · 「오류가 지침을 가리킨다」 · 「정본은 한 곳에」.

🔴 **caveat 에 미해명 넷을 남겼다** — 우리 탐침 6회 오류 · `fable` 버전 미보고 · `codex` 272K 추정 · 1022초 완주.

### ② 최상위 문서 접근성

`DOCUMENTATION_MAP` 이 **12일 낡아** *"채널 둘"*·*"pricing 전부 비어 있다"* 를 적고 있었다. 갱신하고 **새 문서·스크립트 6종**을 넣었다.

`README` 맨 앞에 **「🧭 어디부터 볼까」 30초 안내** 신설 — *지금 하려는 것 → 볼 곳* 표와 **점검 도구 7종(전부 호출 0회)** 표.

### ③ 팬아웃 문서 완비

`--help` 는 **최근 플래그가 전부 있다**(확인). `doc_check` 표기가 **10종**이었는데 실제 **12종**이라 정정했다.

### ④ ⭐ [`COLDSTART.md`](COLDSTART.md) 신설 — **시행착오를 없애려고**

사용자 지적: *"이것이 없으면 다음에 또 테스트할때 시행착오를 여러번 겪는다."* 맞다 — 260902 에 **막힌 자리가 벤더마다 달라 두 번 돌렸다.**

| 절 | 무엇 |
|---|---|
| 1 | 🔴 **`$HOME` 에 못 쓴다** — 가장 먼저 겪는 벽 |
| 2 | 🔴 **팬아웃은 한 층에서** — 중첩 인증·권한 실패 |
| 3 | **벤더별로 무엇을 줘야 움직이나** 표 |
| 4 | **호출 0회 → 호출 있음** 순서의 시험 목록 |
| 5 | 과업 프롬프트에 **반드시 넣을 넷**(비용 상한·호출자·순서·**정직성**) |
| 6 | **무엇을 물어야 하나** — 「어디서 헤맸나」가 값이다 |
| 7 | **지난 결과**(다음 시험의 비교 기준) |
| 8 | 아직 안 해 본 자리 |

**검증**: 고아 문서 **0** · 프론트매터 누락 **0** · 문서에서 안 가리키는 스크립트 **0**(문서 28 · 스크립트 14).

## 260902(5) — 4벤더 콜드스타트 3차 · 원장 점검

### 원장 — 171회 · 벤더보고 $24.28 · 추정 $37.20

| 벤더 | 호출 | 실패 | 금액 |
|---|---:|---:|---|
| `codex` | 64 | 0 | 추정 $33.25 |
| `claude` | 38 | 1 | 보고 $21.22 |
| `grok` | 34 | 5 | 보고 $3.07 |
| `agy` | 35 | 4 | 추정 $3.96 |

⚠️ **두 열을 더하지 않는다.** ⚠️ **미제공 11건** — 실패 10 + **크레딧 방식이라 원리적으로 불가 1**.

**빈칸을 채웠다**: `gemini-3.6-flash` 단가(공식 표). `agy` 의 비-Gemini 호스팅 3종은 **조사했으나 크레딧 환산율 비공개** — 「안 찾아봤다」가 아니라 「찾았는데 없다」로 적었다.
🔴 **그리고 `--recompute` 가 「미제공」 행을 안 봐서 채운 보람이 없었다** — 고쳤다(`2.10.1`).

### 콜드스타트 3차 — ⭐ **넷 다 응답한 것은 처음이다**

| 벤더 | 결과 | |
|---|---|---|
| **`grok`** | 🟢 5/5 | |
| **`claude`** | 🟢 **5/5** | **0/5 → 5/5** — `--allow-bash` 수정 검증 |
| `codex` | 🟡 3/5 | 중첩 `grok` 이 `FS_PERMISSION_DENIED` |
| `agy` | 🟡 응답 | |

### ⭐ 지침이 시험대에 올라 **네 가지 결함**이 나왔다

이번엔 `COLDSTART.md` 를 주고 돌렸고, *"틀렸거나 빠진 것을 지적하라"* 를 과업에 넣었다.

| 지적 | 누가 |
|---|---|
| §4 예시가 **bare `python3`** 인데 지침은 절대경로를 요구 | `claude` |
| §4 가 **「일곱 개」**라는데 실제는 **9줄** | `codex` |
| 🔴 §7 표를 **「그 벤더는 항상 5/5」**로 읽게 만든다 — **중첩에서는 `grok` 도 실패한다** | `codex` |
| 버전 표기가 실행 버전과 다름 | `codex` |

**전부 고쳤다.** 특히 세 번째는 **성적이 「벤더의 성질」이 아니라 「층의 문제」**임을 흐리고 있었다 — 경고 콜아웃으로 박았다.

⚠️ **`doc_check` 가 내 미완성 편집을 잡았다** — `TOOL_VERSION` 만 올리고 계약 절을 안 썼다. 게이트가 제 몫을 했다.

## 2026-10-26 (경보 루틴)
- **루틴 확정(사용자):** ① 긴급 경보 발령(초기화 예고 → 팀장 5곳에 소진 지시) ② 경보 해제(초기화 완료 → 팀장 5곳에 소진 중단·정상 운용). 둘 다 배선팀이 맡는다.
- **코드에만 맡기지 않는다:** 알림이 오면 내가 근거 글·잔량으로 검증(오검출 탐지). 정기 점검(30분)에서 잔량이 3%p 이상 오르면 `jump` 로 나를 깨워 검증(미검출 탐지).
- `codex_reset_watch.py`: `jump` 사유 추가, `--wait` 상태 파일 저장 버그 수정(중복 깨움 원인), 완료 시 사용자 알림. 자체 테스트 23개.
- 2026-10-27: 오경보 1건(잔량 읽기 실패 → 옛 Day 21 글이 imminent) — `latest_quota()` 40개 스캔 + 직전값 캐시로 수정. 팀장 공지 없음(검증에서 걸러냄).
- 2026-10-28: 오경보 1건(추적기 관측 후 just_done 만료 + 낡은 잔량 → 옛 예고 재발령) — 관측 이후 예고 무시. 같은 날 Day 23 발령은 맥 잠자기로 놓침(`caffeinate -i` 적용). 자체 테스트 24개.

## 2026-10-29 (신규 모델 점검 — team-infra 지시)
- **신규:** codex `gpt-6.1-terra`(models_cache 261028, 실호출 통과) · grok `grok-4.7-build-fast`(`grok models`, 실호출 통과·노력 4칸 열거 일치). `config/models.json` 에 등재(codex·grok `_확인일` 261029). 단가는 pricing.json 에 없음('미제공') — 공식 단가 확인 뒤 추가.
- **신규 없음:** agy(`agy models` = 표와 일치) · claude(CLI 2.1.302 바이너리의 모델 이름 = 표 안, mythos 는 계정에서 안 열림) · mimo(변동 없음, 단 `mimo-v2.5`·`mimo-v2.5-pro` 는 벤더에서 사라짐 — 표에서 아직 안 뺐다).
- fanout 버전 변화 없음(2.42.0, 설정 파일만 변경).
- 2026-10-29: mimo-v2.5·mimo-v2.5-pro 에 `_차단` 표지(벤더에서 사라짐 — audit 요청). 호출 거절 대상.
- 2026-10-29: r15 사다리 반영 확인 — fanout 은 audit `generated/LADDER.md`·`desk_tiers.tsv` 를 실시간으로 읽는다(`seats.ladder_round()`=r15, `--level` 은 호출 표시·취소 반복 시 다음 자리 제안에 쓰임). 시험: +4/+3/0/−2 의 다음 자리가 r15 값과 일치. 단가 추가: gpt-6.1-terra(공식 $1/$5, 긴구간 2x/1.5x — 100K/100K=$0.60·1M/1M=$9.50 검산) · grok-4.7-build-fast(참고값 $4/$12, 공개 API 아님). 버전 2.42.0 그대로.
- 2026-10-30: tablegen 결함 2건 수정 — (1) `models.json` 의 낡은 `_좌표없음` 표지 11개를 뗐다(r15 사다리에 좌표가 있는 모델: Sol/Terra 6.1·Astra·Sol/Luna 6·Argon·Opus/Sonnet/Haiku 5.5·mimo 2.6 둘; `_좌표있음` 메모로 대체). 좌표 없는 모델(grok-4.7 계열·gemini-3.8-flash·mimo 2.5)만 경고. (2) 자체시험 두 단언이 옛 표에 묶여 있었다 — seats(소진 mimo 가 사다리 2번→5번으로 이동)·fanout(no_coords_note 기대 모델) 시험을 표 위치와 무관하게 고쳤다. `fanout --self-test` 357 · vendors 88 · seats 8 단언 통과. 버전 2.42.0 그대로.

## 2026-10-31
- `codex_reset_watch.py`: 상태 키의 announce_at을 분 단위로 자름 — 창 시작 추정이 초 단위로 흔들려 같은 초기화(사용자 초기화권)가 WAKE를 3번 냈다.
- 261031 cost-lead 사고 사례 반영(안내만, 동작 불변): README 「처음 쓰는 에이전트용」에 6번(`--level/--rank` 는 라벨), 「뭔가 이상할 때」에 「로그 0바이트」 행, `--rank`·`--level` 도움말 보강.
- 261103 · itemL.sh 완성(codex, runs/impl_itemL: L R1 노브 27개 대조·graph_scm·전문가1) · 후속 codex 배정: eval_run 전문가 수 자동 인식 + λ=0 비트 대조 스크립트(runs/impl_itemL2)
