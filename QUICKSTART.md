---
type: guide
domain: code
status: active
program: agent-system
author: <주소>
created: 261113
updated: 261114
tags: [fanout, quickstart]
---

# fanout 한 장 안내 — 이것만 읽고 써도 된다

> ## 🟢 이것만 — 한 화면 (나머지는 읽지 않아도 된다)
> ```bash
> python3 Code/d260817_multivendor_cli_wiring/src/fanout.py --plan "할 일 한 줄" --caller <내 주소>   # 복붙할 명령을 출력(실행 안 함)
> ```
> 1. **명령은 `--plan` 이 준 것을 쓴다** — 사다리·모드·단계는 도구가 고른다. 표를 읽지 않는다.
> 2. **`--plan` 이 낸 `--plan-ticket` 이 없으면, `--level`(+`--rank`) 이 없으면 거부된다**(12/22~) · 사다리 밖이면 `--no-ladder "사유"`.
> 3. **벤더 CLI 를 직접 부르지 않는다** — 막히면 도구가 그때 한 줄로 알려 준다. 안 되면 README 부록 「이상할 때」.
> 정상 호출은 결과 표 + 한도 한 줄만 나온다. 접힌 안내를 보려면 `--verbose`. **아래는 전부 부록(참조용).**

---

## 📚 부록 — 참조용 (읽을 필요 없다)

> ## 🔒 도구가 막는 것 (2.47.0 · 261220) — 읽지 않아도 fanout 이 지킨다
> | 번호 | 막는 것·알려 주는 것 | 통과하려면 |
> |---|---|---|
> | 1 | **사다리 자리 없음** — 시행일 **2026-12-22** 부터 거부(그 전엔 경고) | `--vendor codex --level -1 --rank 1`(칸의 모델·노력은 도구가 채운다 · `--tier B?`는 데스크 전용) · 사다리 밖이면 `--no-ladder "사유 한 줄"` |
> | 2 | **쓰기를 시키는데 `readonly*` 모드** — 못 쓰고 성공(exit 0)처럼 끝나는 것 | `--write-mode isolated`(결과는 `<out>/files/<벤더>/`) 또는 `project` |
> | 3 | **큰 프롬프트(2만자↑) + xhigh/max** — 「나눠 부르라」 경고, 잔량 30% 아래면 거부 | 나눠 부른다 · 그래도면 `--confirm-long` |
> | 4 | 시작 줄에 **계정(로그인 방식)·잔량** 표시 — 이메일·토큰은 안 찍는다 | (보기만 한다) |
> | 5 | 실패하면 README 「🚨 뭔가 이상할 때」에서 **같은 증상 줄의 대응을 바로 출력** | 출력된 ✅ 할 것을 따른다 |
> | 6 | `--stage research\|write\|critic\|defense` — 단계가 대장에 남는다. 집필이 아닌 단계에 `--expect-file` 을 얹으면 거절 | 집필은 `--stage write` 로 따로 부른다 |
>
> 시행일은 `config/limits.json` 의 `guards.ladder_enforce_from`. 모든 판정은 `src/guards.py`(자체 시험 23개).


> README 는 114KB 다. **처음 쓰는 사람은 이 장만 읽는다.** 2026-11-13 맹검 실험(정보 없는 에이전트 3명) 결과로 만들었다.

```bash
F="Code/d260817_multivendor_cli_wiring/src/fanout.py"     # 볼트 루트 기준
python3 $F --vendor <벤더> --caller <내 주소> --out <결과 폴더> [쓰기 모드] -p "지시"
```

## 1. 무엇을 시키느냐로 쓰기 모드를 고른다

| 하고 싶은 일 | 쓰기 모드 | 붙일 것 |
|---|---|---|
| 질문만 한다(파일 없음) | (기본) `readonly` | — 자료는 프롬프트에 직접 넣는다 |
| 폴더의 파일을 **읽기만** 시킨다 | `--write-mode readonly-project --project-dir <폴더>` | — |
| 새 파일을 **만들게** 한다(결과만 받기) | `--write-mode isolated` | `--expect-file <파일명>` + `--out <폴더>` → 파일은 **`<out>/files/<벤더>/`** 로 복사된다 |
| 폴더 안 파일을 **고치게/만들게** 한다 | `--write-mode project --project-dir <폴더>` | `--expect-file <파일명>` |
| 고치고 **커밋**까지 | `--write-mode project --project-dir <저장소>` | `--expect-commit` |
| 웹 조사 | `--web --write-mode isolated` | — |
| 인터넷 API·URL 접속(codex) | `--write-mode isolated` 또는 `project` | `--allow-net` |

🔴 **파일을 쓰라고 시킬 때는 항상 `--expect-file` 을 준다.** 안 주면 「못 썼다」도 exit 0 으로 끝난다. 주면 파일이 없을 때 **실패(exit 1)** 로 끝난다.

## 2. 벤더 × 모드 — 되는 것 (261113 실호출 확인)

| 벤더 | readonly | isolated(임시 폴더에 씀) | readonly-project(읽기만) | project(폴더 안 씀) | 웹 `--web` | 네트워크 |
|---|---|---|---|---|---|---|
| codex | ✅ | ✅ 씀 | ✅ 쓰기 막힘 | ✅ | ✅(기본 켜짐) | `--allow-net` 필요(호출 전 카나리로 확인) |
| grok | ✅ | ✅ 씀 | ✅ 쓰기 막힘(커널) | ✅ 폴더 밖 차단 | ✅ 페이지 가져오기 됨 | 열려 있음 |
| agy | ✅ | ✅(커널 샌드박스) | ✅ | ⛔ **거절**(쓰기 봉쇄 수단 없음) | ✅ | 열려 있음 |
| claude | ✅ | ✅ | ✅ | ✅ | ✅ | 열려 있음 |

- isolated 는 **벤더마다 제 임시 폴더**를 쓴다(여러 벤더가 같은 파일 이름을 써도 안 겹친다). `--out` 없이 부르면 파일은 임시 폴더에만 남는다.
- **git 워크트리**에서 고치게 하면 파일만 바뀌고 커밋은 안 된다 — 끝에 🔴「커밋 안 됨」과 직접 커밋할 명령이 뜬다.

⛔ **안 되는 것 — 도구가 호출 전에 거절한다**
- `--expect-file` + `readonly`·`readonly-project` (쓸 수 없는 모드)
- `--expect-commit` + **git 워크트리** — 샌드박스가 워크트리의 `.git` 쓰기를 막는다. 커밋은 호출 뒤 직접 `git -C <워크트리> commit`.
- agy + `project`
- codex `--allow-net` + `readonly-project`

## 3. 모델

- `--model` 을 빼면 **사다리(LADDER) 칸인 기본값**으로 돈다: codex `gpt-6.1-terra·medium` · claude `claude-haiku-5-5·high` · agy `gemini-4-hydrogen·low` · grok `grok-4.6·low`.
- 사다리 밖이거나 하위(4번 이하) 칸을 부르면 시작에 `🪜` 경고와 정독 링크가 뜬다 — [[LADDER]](../d260810_multivendor_audit_harness/generated/LADDER.md) · [[MODEL_CHOICE]](../../_meta/MODEL_CHOICE.md).
- codex·agy 는 실제로 돈 모델을 보고하지 않는다. 표의 `(요청)` 은 **요청한 이름**이다.

## 4. 시간

- 한 시도 상한은 모델별로 정해져 있다(1200초, 최상위 모델 2400초). `--deadline` 은 **재시도를 포함한 총 상한**이다.
- **시간 초과는 다시 걸지 않는다**(재시도는 처음부터라 한도만 탄다). 오래 걸리는 일은 쪼개서 건다. 꼭 다시 걸려면 `--retry-timeouts`.

## 4.5 안전장치 (261114)
- **처음 쓰는 조합**(벤더·모델·쓰기 모드·웹)이면 시작에 `🆕` 가 뜬다 → 큰 일 전에 **`--smoke`**: 같은 조합으로 아주 작은 호출 1건을 먼저 걸고, 실패하면 본 호출을 안 건다(exit 1).
- 같은 조합이 기기 전체에서 **40개**(웹 조합 **6개**) 돌고 있으면 `⏳` 를 띄우고 자리가 날 때까지 기다린다. 상한은 `config/limits.json` `combo_limits`.
- 쓰기 모드인데 `--expect-file` 이 없으면 시작에 `⚠️` 가 뜬다.
- 끝에 `📉 할당 변화`(호출 앞→뒤 %p)가 뜬다. 다른 세션이 쓴 몫도 섞인다. 대장·summary 의 `quota_delta_pp`.
- **긴 연구가 끊겨도 남기기**(261118 실측): 프롬프트에 「절마다 파일로 바로 써라(01_*.md…)」 + `--write-mode isolated --out <폴더>`(또는 project 모드 실파일 — kbo-sim 방식). **시간 초과로 끊긴 호출도** 그때까지 쓴 파일이 `<out>/files/<벤더>/` 로 복사된다. 단 fanout 자체를 강제 종료하면 복사가 안 되고 `~/.brain_runs/fanout_ws_*/<벤더>/` 에만 남는다.
- **바깥 `sandbox-exec` 안에서 codex 를 부를 때만**(261118): `--sandbox-outer <바깥 프로필이 막는 실재 경로>`. 그 경로가 EPERM 으로 막혀야 시작하고, codex 는 `danger-full-access` 로 돈다(macOS 는 샌드박스 중첩 불가). `--allow-net` 카나리는 건너뛴다. 대장·summary `outer_sandbox: true` · 시작에 `🧱 바깥 샌드박스 의존`.

## 5. 결과 확인

- `--out <폴더>` 에 `<벤더>.txt`(답) · `summary.json` · `exit.json`(`exit_code`·`failed_vendors`).
- 비용: 요약은 `estimated_cost_usd`, 대장(`~/.brain_runs/ledger.jsonl`)은 `usd` 열. `추정` = 토큰×단가, 청구액 아님. agy 는 `미제공`.
- 한도: `python3 $F --quota`.
- 끝 줄의 `호출 N/12회` 는 **이번 실행 안의** 횟수다(누적 예산 아님).

## 웹 조사를 정말 했나
- `--web` 이면 끝에 벤더별로 `🌐 웹 도구 N건 — 도구:URL` 이 뜬다(grok·agy, 셸 `curl` 도 센다). 0건이면 `⚠️ 웹 도구 호출 0건` — 답이 모델 기억에서 나왔다.
- 같은 목록이 `summary.json` 의 `web_trace` 에 있다.
