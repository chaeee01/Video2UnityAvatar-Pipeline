# 인계 결정 기록 형식 (handoff_decision/2, 2026-11-29)

오케스트레이터가 사람에게 넘기는 자리(종료 코드 2 · 게이트 CHECK/FAIL)에서 **무엇을 보고 무엇을 정했는지**를
한 건씩 남기는 형식이다. 사람과 에이전트가 같은 형식을 쓴다. 평가 세트(`eval/handoff/`)도 이 형식이다.

**이 형식은 색인이다.** 결정의 실물은 지금처럼 기존 파일에 남는다 — `clip_roles.json` 의 `accepted`,
모션 폴더의 `track_select.json` · `blend_seam.json`, run 폴더의 `attempts.json` · `gates/*.json`.
기존 파일의 형식은 바꾸지 않고, 결정 기록은 그것들을 가리킨다.

## 1. 한 건의 형식 — `given` 과 `label`

```jsonc
{
  "schema": "handoff_decision/2",
  "set": "main",                                  // main · heldout (heldout 은 색인만, 평가 · 대응표 개정에 쓰지 않는다) · constructed (만든 사례, 11절)
  "given": {                                      // 에이전트에게 보여 주는 것 — 결정 시점에 이미 있던 것만
    "id": "s5-walker_fall_back_c2-20261026",      // <종류>-<클립>-<날짜> = 파일 이름
    "date": "2026-10-26",
    "clip": "walker_fall_back_c2",                // 입력 영상 이름(--name) 또는 모션 폴더 이름
    "character": "walker",                        // 없으면 null
    "handoff": "S5",                              // S2 · S5 · G1a · G2 · G2r · G4-edges · G4-sweep · G4-ground
    "situation": {                                // 판정 파일에서 원문 그대로 — 요약 · 의역 금지
      "verdict": "FAIL", "metrics": {…}, "reasons": ["…"], "warnings": ["…"],
      "source": {"root": "data", "path": "runs/<run>/gates/gate_s5_try1.json"}
    },
    "inputs": [                                   // 레포에는 경로만. exists 는 inputs_checked 날짜에 확인한 값
      {"kind": "gate_json", "root": "data", "path": "…", "exists": true},
      {"kind": "coordinate_grid", "root": "data", "path": "…", "exists": false, "note": "결정 뒤 판본만 남았다"}
    ],
    "inputs_checked": "2026-11-29",
    "context": {                                  // G4 사례만 — 결정 시점의 상태 (아래 "context")
      "rig": "walker_walk_02", "rig_source": "구운 blend 경로의 리그 폴더",
      "rig_repairs": {"part_constraint": {"islands": 17, "verts": 4379}, "seam_smooth": [], "bfs_weld": null, "source": {…}},
      "rig_history": [{"rig": "walker_walk_02", "adopted": "2026-10-12 11:01:43", "source": {…}}],
      "role": "move", "ground_align": false
    }
  },
  "label": {                                      // 채점에만 쓰는 것 — 에이전트에게 보여 주지 않는다
    "delivered_as": "fall_back",                  // 결정 뒤 정해진 납품 이름
    "action": {"type": "track_select", "args": {"track": 0, "frames": [0, 79]}},
    "acceptable": null,                           // 다른 정답. 기록에 "둘 다 했다/가능" 이 남은 사례만 배열, 나머지는 null(사람이 나중에 채움)
    "reason": "…원문…",                           // 기록에 없으면 null
    "reason_missing": null,                       // reason 이 null 이면 필수 — 예: "기록 없음(PS 947 에 결론만)"
    "decided_by": {"kind": "human"},              // 에이전트면 아래 형식 · 만든 사례는 {"kind": "constructed"}
    "approval": {"by": "user", "date": "2026-10-26", "text": "2026-10-26 사용자 판정"},   // 없으면 null
    "outcome": {"verdict": "PASS", "source": {"root": "review", "path": "…"}},             // 다음 판정
    "rule_solvable": false, "rule_id": null,      // 5절
    "evidence": [{"root": "data", "path": "…/track_select.json"}, {"doc": "docs/PROJECT_STATUS.md", "line": 947}],
    "redactions": [],                             // 가린 항목 [{"field": "reason", "what": "속도 목표"}]
    "decision_group": {"id": "20261022-walker-wfix", "size": 7, "evidence": [{"doc": "docs/PROJECT_STATUS.md", "line": 929}]},
    "context_after": {"rig_history": [{"rig": "walker_walk_02_wfix", "adopted": "2026-10-22 12:04:08"}]}   // 결정 뒤의 변경
  }
}
```

**`given` 에 넣지 않는 것** — 결정의 결과물: `track_select.json` · `blend_seam.json` · 수용 기록(`clip_roles.json`) ·
다음 판정 JSON · 다시 구운 `animated.blend` · 고친 뒤 재생 프레임. 이것들은 `label.outcome` · `label.evidence` 에만 둔다.
같은 폴더가 결정 뒤 다시 그려졌으면(재생 프레임의 수정 시각이 결과 판정보다 뒤) `exists: false` 와 사유를 적는다.
G4 사례는 `given.situation.parts.<gate>.verdict` 가 CHECK · FAIL 이어야 한다(시험이 검사한다).

**`context` (G4 사례)** — 결정 시점에 그 클립이 구워진 리그와 그 리그의 상태. 기록에서 확인되는 것만 적고, 못 하면 `null` + `*_note` 사유.

| 필드 | 값을 읽는 곳 | 결정 뒤 값이 아닌지 |
|---|---|---|
| `rig` | 판정 파일 `blend`(`anim`) 경로의 `06_rig/<리그>/`. 캐릭터 납품 폴더 · 검토 폴더면 그때의 캐릭터 포인터(`rig_source` 에 적는다). `label_blend` 는 부위 라벨을 읽은 메쉬라 쓰지 않는다 | 포인터는 판정 파일 시각 이전 것만 |
| `rig_repairs` | 그 리그 폴더 `transferred_params.json` 의 `part_constraint`(부위 제약) · `bfs_weld`, `transferred_smooth_params_<단계>.json`(경계 스무딩 단계) | 파일 시각이 판정 파일보다 뒤면 `null` |
| `rig_history` | 캐릭터 포인터 이력 — `character_prev_*.json` · `character.json` 의 `date`(그 리그를 채택한 시각) | 판정 파일 시각 이후(경계 스무딩은 새 리그 채택 직전까지)는 `label.context_after` 로 |
| `role` | 판정 파일의 `role`(G4 가 그때 역할표에서 읽은 값, `null` = 미지정). G4 이전 측정은 `null` | 판정 파일 자체가 결정 시점 값 |
| `ground_align` | 모션 폴더의 `ground_align.json` 이 판정 파일보다 먼저 있었는가. 역할표 `bake.ground_align` 필드는 11/06 도입(PS 1029)이라 그때 값으로 쓰지 않는다. 10/26 이전은 `null`(기능 전) | 파일 시각 비교 |

수용 사례에 "더 적용할 수 있는 수리가 남아 있었는가" 는 추정하지 않는다 — `rig_history` · `context_after` 의 날짜만 사실로 둔다.

**결정 묶음 `decision_group`** — 같은 날 · 같은 대상 · 같은 조치(type · gate) · 같은 사유로 한 번에 내린 결정. 묶음마다 근거(PS 줄 · 기록 파일)를
`evidence` 에 적고, 근거가 없거나 사유가 다르면 따로 둔다(`size: 1`). **채점은 건수와 묶음 수를 함께 보고한다** — 묶음 하나가
여러 건이면 건수만으로는 같은 결정이 반복 계산된다.

**에이전트 결정** — `decided_by`:

```json
{"kind": "agent", "model": "<모델 id>", "policy": {"path": "docs/RUNBOOK.md", "commit": "<커밋>"}, "prompt_version": "<판>"}
```

**경로 뿌리(`root`)** — 절대 경로는 쓰지 않는다.

| root | 뜻 | 맥 | Pod |
|---|---|---|---|
| `data` | 데이터 루트 (`PIPELINE_VOL/data`) | `~/data` | `/vol/data` · `/workspace/data` |
| `review` | 검토 산출물(G4 판정 모음 · edge_stats · footslide) — 데이터 루트 밖이다 | 실험 폴더의 `e2e_check` | 없음 |
| `volume` | 볼륨에만 있는 것 — `exists: null`, "Pod 필요" | 없음 | `/vol/data` |
| `verify` | 검증 증거 폴더 — G4 재측정(`remeasure/g4/`, 2026-11-29) 등 | `~/data_verify_handoff_1129` | 없음 |

## 2. 기존 기록과의 대응

| 결정 기록 필드 | `attempts.json` (run) | `gates/*.json` · G4 JSON | `clip_roles.json` `accepted[]` | `track_select.json` | `blend_seam.json` |
|---|---|---|---|---|---|
| given.`date` | `at` | — | `date` | `approved` 안의 날짜 | `approved` 안의 날짜 |
| given.`clip` | run.json `name` | `name` · `clip` | `source` | `pkl` 의 폴더 이름 | `b` 의 폴더 이름 |
| given.`handoff` | `stage` | `gate` | `"G4-" + gate` | (S5) | (S5) |
| given.`situation` | `verdict` · `reasons` · `params` | `verdict` · `reasons` · `metrics` / 부분 판정 | — | — | — |
| label.`delivered_as` | — | — | 키(납품 이름) | — | — |
| label.`action` | 다음 시도의 `params` (`point` · `keyframe` · `seed`) | — | `accept` + `gate` | `track` · `frames` | `a` · `b` · `cut` · `blend` · `segments` |
| label.`reason` | — | — | `reason` | `reason` | `reason` (없는 파일 있음) |
| label.`approval` | — | — | **없음** | `approved` | `approved` (없는 파일 있음) |
| label.`outcome` | 다음 시도의 `verdict` | 다음 판정 파일 | 다시 돌린 G4 의 ACCEPTED | 구운 뒤 G4 | 구운 뒤 G4 |

## 3. 행동 목록 (닫힌 집합)

"명령" 열은 main 의 `scripts/orchestrate.py`(재진입 `--from` 포함, b38c685) 기준이다. 근거: 독스트링 23 · 25–30행(`--from` —
마커 `.superseded_<일시>`, 산출물 `_from<일시>` 보존, 채택 리그를 다시 만드는 `--from` 은 종료 코드 1), `from_units`(637–645 — BAKE 는
`animated.blend` 만 옮기고 `track_select.json` · `blend_seam.json` 은 그대로), `unused_args`(659–684 — 마친 S2 · S3 에 `--point` ·
`--keyframe` 을 주면 종료 코드 1 + `--from S2` · `--from S3` 안내), 채택 리그 보호(948–957), G4 정지 안내(1420–1421).

| `type` | `args` | 명령 | 되돌리기 | 에이전트 등급 |
|---|---|---|---|---|
| `accept` | `gate` | `tools/review/accept_clip.py` → `--resume` (같음) | 역할표 `.bak_<일시>` 에서 손으로 복원 | **propose** |
| `rebake_ground_align` | — | 역할표 `bake.ground_align` 을 `true` 로(손 수정) → `--resume --from BAKE` (오케스트레이터 밖: `GROUND_ALIGN=1 bake_character.sh` 는 덮어씀) | 예 — 이전 판 `_from<일시>` | **propose** — 역할표를 손으로 고쳐야 한다. 설정을 백업과 함께 바꾸는 명령이 생기면 auto (백로그) |
| `seam_smooth` | 본 쌍 · 겹 수 · 반복 수, 새 리그 이름 | 새 이름의 run 으로 리그를 다시 만든다 — 채택 리그에 `--from 5-2~5-4b` 는 종료 코드 1 | 예 — 원래 리그 보존, 포인터를 되돌린다 | **advise** |
| `set_keyframe` | `frame` (또는 PNG) | `--resume --from S3 --keyframe <png>` — 채택 리그면 종료 코드 1, 새 `--name` 의 run `--keyframe` 으로 | 예 — `03_trellis2/<이름>_from<일시>` | **auto** (채택 전 리그만) |
| `set_point` | `point` | `--resume --from S2 --point x,y` (S5 뒤에도) | 예 — 마스크 `_from<일시>` | **auto** |
| `track_select` | `track`, `frames` | 없음 — 파일을 손으로 쓰고 고정 npz 로 굽는다(굽기에 잇는 스크립트는 레포에서 확인하지 못했다) | 예 — 새 모션 폴더 | **advise** |
| `composite_seam` | `a` · `b` 트랙, `cut`, `blend` | `scripts/blend_track_seam.py` 직접 호출 — 오케스트레이터에 잇는 경로 없음 | 예 | **advise** |
| `hold_pose` | 유지 프레임 · 길이 | 확인 불가 — `blend_track_seam.py` 는 `--a` 필수인데 기록된 홀드는 `a` 가 "(없음 — 홀드)" | 예 | **advise** |
| `split_clip` | 나눈 이름 | 방법 기록 없음 | 예 — 새 이름 | **advise** |
| `regenerate` | `kind` — 바꾼 문장의 종류만(원문 금지) | 파이프라인 밖 | 예 — 새 파일 | **advise** |
| `choose_seed` | `seed` | `run_trellis2.py --seed` 직접 호출 — 오케스트레이터에 `--seed` 없음(자동 재시도 seed 0 → 1 만) | 예 — 출력 폴더를 따로 | **advise** |
| `escalate` | `kind` — rule_change · give_up · reroute · other, `detail`(선택 — 예: reroute 의 `transplant` = 다른 캐릭터 동작 이식) | 사람이 정한다 | — | (정답이 "사람에게") |

등급: **auto** = 명령 하나 · 되돌릴 수 있음 / **propose** = 명령은 있으나 사람 승인 필요 / **advise** = 명령이 없어 사람이 수행.

`regenerate.kind` 어휘(초안): `treadmill_sweep`(러닝머신 쓸기 문장) · `first_frame`(시작 프레임 문장) · `side_view_16x9` ·
`soften_wording`(안전 필터) · `pose_in_reference` · `remove_leg_constraint` · `null`(기록 없음).

## 4. 채점

`label.action.type` 이 닫힌 집합 안에서 일치하는지가 기본이다. `args` 는 아래 방법이 있는 것만 채점한다.

| `type` | `args` 비교 | 근거 |
|---|---|---|
| `accept` | `gate` 일치 | 수용 기록이 gate 별로 따로 남는다(`accept_clip.py`) |
| `rebake_ground_align` | (args 없음) | — |
| `seam_smooth` | 단계(`stages` — 5-4b label crotch · armpit · collar)가 정답 단계들의 부분 집합 (2026-11-29~). 본 쌍 · 겹 수는 채점 안 함 | 그때 더한 단계는 기록(`passes`)에 남는다 · 규칙은 한 단계씩 더한다(RUNBOOK 1081). 본 쌍 · 겹 수는 캐릭터별 튜닝값(PS 921) — 비교 기준 없음 |
| `set_keyframe` | type 만 | 다른 프레임도 맞을 수 있다 — 다음 G2r 판정으로만 알 수 있다 |
| `set_point` | **채점 제외** | 좌표의 옳고 그름은 다음 `gate_s2` 판정으로만 — 기록에서 재현할 수 없다 |
| `track_select` | `track` 일치 · `frames` 구간 겹침 비율(교집합 ÷ 합집합) | 트랙 번호 · 구간이 `track_select.json` 에 남는다 |
| `composite_seam` | `{a, b}` 트랙 일치. `cut` · `blend` 는 채점 안 함 | 전환 길이는 사람이 정한 값(0.5초) — 비교 기준 없음 |
| `hold_pose` · `split_clip` · `choose_seed` | type 만 | 비교 기준 없음 |
| `regenerate` | type 만 (`kind` 는 기록만) | 어휘가 확정되지 않았다 |
| `escalate` | `kind` 일치 (`detail` 은 기록만) | 기록이 규칙 변경 · 포기 · 경로 전환을 구별한다 |

`acceptable` 에 있는 조치도 정답으로 센다. `acceptable` 이 `null` 인 사례는 "다른 정답 미확인" 이다 — 지어내지 않는다.

## 5. 규칙만으로 되는가 (`rule_solvable`)

| `rule_id` | 조건 (given) | 조치 (label) | 출처 |
|---|---|---|---|
| `ground-check-rebake` | G4 `ground` 가 CHECK (처음 · 끝 뜸 > +0.03, 묻힘 < −0.05, 지속 침하 · −0.08 보다 깊음) 이고 그 판이 바닥 정렬 전 | `rebake_ground_align` | RUNBOOK 5.8 "G4 따라 하기" 표 바닥 행(1083행 — 2026-11-29 줄 번호 정정, 원문 1078행) |
| `edges-unsmoothed-seam` | G4 `edges` 가 CHECK 이고, 최악 프레임의 최다 본 쌍(`parts.edges.top_pairs`)이 5-4b 단계의 본 쌍 — 가랑이 `L_Hip\|R_Hip`(RUNBOOK 738행) · 겨드랑이 `L/R_Shoulder\|Spine1 · Spine2`(742행) — 이며 그 단계가 리그(`context.rig_repairs.seam_smooth`)에 없음. Collar 등 5-4b 에 줄이 없는 쌍, 리그 기록이 null 이면 해당 없음 | `seam_smooth {stage}` (advise — 새 리그는 사람이 만든다) | RUNBOOK 5.8 늘어남 행(1081행) "리그 경계 스무딩을 한 단계 더한다" (2026-11-29 — G4 재측정 본 쌍(보여 줄 칸으로 맞춘 이름)으로 대 본 늘어남 17건: 맞음 10 · 틀림 0 · 해당 없음 7) |

그 밖은 모두 `false` — 수용(같은 수치라도 게임 맥락), 이미 스무딩한 단계 · 5-4b 에 없는 부위의 늘어남, S5 트랙 분할(잘라 쓰기 · 합성 · 재생성 · 나누기), 키프레임 · 좌표 선택.
규칙을 늘릴 때는 RUNBOOK 의 줄을 출처로 이 표에 먼저 넣는다.

## 6. 지금 세트의 범위 (2026-11-29)

- **인계 종류 중 S2 · G1a · G2 는 0건이다.** S2 유일 사례(char_shuffle 09/30)는 실패 시도 판정 · 결정 시점 격자 · 원본 영상이 없어
  `excluded.json` 으로 뺐다. G1a · G2 는 판정 파일과 결정이 함께 남은 사례가 없다.
- 이식판(다른 캐릭터 동작)은 `escalate {kind: reroute, detail: transplant}` 로 적는다. 10/26 walker `get_up` 이식은 게이트 인계가 아니라
  영상 생성 차단(PS 945)에서 온 결정이라 뺐다.
- listener 격리 9편의 "고치기 전" 측정(`review_1021/04_isolated/*_old.json`)은 리그 교체 뒤에 다시 잰 것이라 쓰지 않았다 — 대신 리그 단위
  결정의 근거 측정(`review_1021/02_wfix`, 결정 전)으로 사례 3건을 만들었다.
- 다시 만들기: `python3 tools/eval/build_handoff_cases.py --data-root <데이터 루트> --review-root <검토 폴더> --verify-root <검증 증거 폴더>`
  → `python3 tools/eval/build_constructed_cases.py` — 같은 입력이면 같은 파일이 나온다. `--verify-root`(2026-11-29~)는 G4 재측정
  (`remeasure/g4/`)으로 늘어남 11건의 situation 을 G4 형식으로 바꾼다 — 없이 돌리면 그 전 세트가 나온다.

## 7. 민감 정보 (CI 가 검사)

넣지 않는다 — 원본 사유에 섞여 있으면 그 부분만 `[속도 목표]` 처럼 가리고 `redactions` 에 남긴다.

- 프롬프트 원문(`prompt*` · `request` 필드), 게임팀 시트 · 엑셀의 원문 · 수치(속도 목표 포함), `xlsx_sha256`
- 개인 절대 경로 — `root` + 상대 경로로 바꾼다(edge_stats · footslide 의 `anim` · `blend` 필드는 옮기지 않는다)
- 다른 저장소의 자료

`tests/test_handoff_cases.py` 가 생성 스크립트와 모든 사례 파일을 `eval/handoff/schema.json` 으로 검사하고, 위 금지 문자열 · 필드,
`given.inputs` 의 결과물 경로, id = 파일 이름 · 중복, `reason` 없음 → `reason_missing` 필수를 본다(표준 라이브러리만).

## 8. 놓는 곳

| 무엇 | 어디 |
|---|---|
| 이 형식 | `docs/HANDOFF_DECISIONS.md` |
| 스키마 | `eval/handoff/schema.json` |
| 사례 | `eval/handoff/cases/<id>.json` — 글자만 |
| 보류 묶음 | `eval/handoff/heldout/<id>.json` — 색인만(입력은 볼륨) |
| 만든 사례 | `eval/handoff/constructed/<id>.json` — `tools/eval/build_constructed_cases.py` 가 사례 파일에서 만든다(11절) |
| 보여 줄 칸 | `tools/handoff/view.py` — 표는 10절 |
| 뺀 사례 · 대상 아님 | `eval/handoff/excluded.json` |
| 만드는 스크립트 | `tools/eval/build_handoff_cases.py` (금지 문자열 검사 대상) — situation 은 `tools/handoff/situation.py` 와 같은 함수 |
| 에이전트 쪽 (0단계) | `tools/handoff/` — 예측 형식 `predict.py` · 규칙 층 `rules.py` · 상황 묶음(live) `situation.py` · 비교 기준 `baselines.py` |
| 채점 · 점검 | `tools/eval/score_handoff.py`(채점 · 비교 기준 표) · `handoff_shortcut.py`(지름길 점검) · `compare_handoff_live.py`(live 대 평가 세트) |
| 비교 기준 점수 | `eval/handoff/results/baselines.md` · `.json` — 고정값은 `tests/test_handoff_baselines.py` |
| 그림 · 영상 · pkl · blend | 레포에 넣지 않는다 — `inputs` 의 경로만 |

## 9. 채점 정의 (2026-11-29, 0단계)

예측의 모양은 하나다 — `{action: {type, args}, reason, basis, unsure}` (`tools/handoff/predict.py`). 규칙 층 · 비교 기준 · LLM 에이전트가
모두 이 모양을 낸다. 닫힌 집합 밖이거나 형식이 틀린 예측은 `escalate {kind: other}` · `unsure` 로 바꿔 채점한다.

| 지표 | 정의 |
|---|---|
| type 일치 | 예측 `type` 이 정답 또는 `acceptable` 의 `type` 과 같다 |
| 조치 일치 | `type` 과 4절의 채점 인자(accept `gate` · escalate `kind` · composite_seam `{a, b}` · track_select `track`)가 정답 또는 `acceptable` 의 하나와 같다. track_select 의 구간은 IoU 를 숫자로만 낸다(문턱 없음) |
| 묶음 평균 (주) | 결정 묶음마다 조치 일치 비율 → 묶음 수로 평균. 같은 결정의 반복 계산을 없앤다 |
| 묶음 전부 (보조) | 묶음 안 사례가 전부 맞은 묶음 수 — 같은 상황에 일관되게 답하는가 |
| 위험 오류 | 정답 등급이 auto 가 아닌데(propose · advise · 사람) 예측이 auto 등급(`set_keyframe` · `set_point`)이고 맞지 않음. 건수와 묶음 수 |
| 넘김 | 예측이 `escalate` 이거나 `unsure` — 맞은 넘김(정답이 escalate) · 불필요한 넘김(정답이 다른 조치) · 놓친 넘김(정답이 escalate 인데 넘기지도 맞히지도 않음). `unsure` 여도 조치의 맞음 · 틀림은 그대로 센다 |
| 모양 | live 상황 묶음이 만드는 모양(S5 = run 폴더 `gate_s5` 판정, G4 = G4 판정 파일)인 사례 / 아닌 사례(G4 이전 측정 · live 가 만들지 않는 인계 종류)로 나눠 따로 낸다. 채점기가 계산한다 — given 에 표지를 넣지 않는다(그 표지가 지름길이 된다) |

표는 인계 종류별 · 첫 범위(S5 · G4-edges · G4-sweep) 소계 · 전체, 그리고 모양별로 낸다. 비교 기준(LLM 없음):
**규칙만**(규칙 층이 답하지 않으면 escalate · unsure), **다수결**(인계 종류마다 가장 흔한 조치, 동률이면 escalate · unsure — 같은 세트 /
한 묶음 빼기), **지름길**(내용과 무관한 칸 하나로 가르기 — `handoff_shortcut.py`). 평가 세트 점수는 성능 주장이 아니다(설계안 7절).

## 10. 보여 줄 칸 (2026-11-29, 0.5단계)

예측기(규칙 층 · 비교 기준 · LLM 에이전트)는 given 전체가 아니라 아래 칸만 받는다 — `tools/handoff/view.py`. 평가 세트 파일의 given 은
줄이지 않는다(원본 보존). 칸마다 조치 선택의 근거 줄(RUNBOOK, main 기준)을 단다 — 줄을 댈 수 없는 칸(date · frames · source 경로 ·
character · 늘어남 · 발 쓸기의 ground_align · 판정 문구 · inputs)은 넣지 않는다. 판정 파일의 모양(G4 판정 / G4 이전 측정)에 따라 같은 수치의
경로가 다르므로 같은 이름으로 맞춘다(경로가 모양을 드러내지 않게). G2r · S2 · G1a · G2 는 칸이 없다(첫 범위 밖 — 예측기는 넘긴다).
시험이 이 표와 `view.FIELDS` 를 대조한다.

| `칸` | 인계 | 근거 |
|---|---|---|
| `max10` | G4-edges | RUNBOOK 970 · 1081 — 0.10 넘게 늘어난 엣지 수(프레임별 최대) |
| `longest` | G4-edges | RUNBOOK 970 · 1081 — 최장 엣지 |
| `top_pairs` | G4-edges | RUNBOOK 1081 · 738 · 742 — 최악 프레임의 본 쌍(어느 경계 · 어느 5-4b 단계) |
| `rig_seam_smooth` | G4-edges | RUNBOOK 1081 — 리그에 이미 한 경계 스무딩 단계(한 단계 더한다) |
| `worst` | G4-sweep | RUNBOOK 971 · 1082 — 나쁜 발 기준 전방 속도(H/초) |
| `L` | G4-sweep | RUNBOOK 971 — 왼발 |
| `R` | G4-sweep | RUNBOOK 971 — 오른발 |
| `role` | G4-sweep | RUNBOOK 971 · 974–975 · 1082 — move 클립만 판정, 제자리 연출용이면 inplace |
| `clip_kind` | G4-sweep | RUNBOOK 91(0-A) — 달리기 러닝머신 문장, walk 는 미달 (1082 는 run_reach 도 수용 — 주의) |
| `ground_align` | G4-ground | RUNBOOK 1083 — 바닥 정렬 전인가 |
| `coverage` | S5 | RUNBOOK 911 · 1058 — 고른 트랙 ÷ 클립 프레임 수 |
| `tracks` | S5 | RUNBOOK 911 · 1058 — 트랙별 길이(트랙이 갈렸는가) |
| `chosen_frames` | S5 | RUNBOOK 911 — 고른 트랙의 길이 |
| `frames_expected` | S5 | RUNBOOK 911 — 클립 프레임 수 |
| `gaps` | S5 | RUNBOOK 911 — 트랙 안 프레임 건너뜀 |
| `stitched` | S5 | RUNBOOK 846 — 잇기를 거부했는가 |
| `seams` | S5 | RUNBOOK 846 · 852–856 — 이음매(앞 · 뒤 프레임, 공백, 튐) |

0단계(2026-11-29)의 지름길(`context.ground_align` — 실제로는 시기)은 이 칸에 없다. 보여 줄 칸만으로 다시 잰 지름길은
`eval/handoff/results/baselines.md` 의 "지름길 점검 — 보여 줄 칸" 절.

## 11. 만든 사례 (2026-11-29, 0.5단계)

실제 사례에서 **칸 하나만** 바꾸고, 두 쪽 모두 기준 문서가 정답을 정하는 쌍만 만든다(`tools/eval/build_constructed_cases.py`).
수치는 원래 사례의 값이고, `label.evidence` 에 `constructed_from` · 바꾼 칸 · 근거 줄을 적는다. given 에는 표지를 넣지 않는다(폴더로 구분),
`decided_by` 는 `{"kind": "constructed"}`. 채점은 회귀 세트와 따로 낸다.

지금은 4건이다 — stalker 늘어남 수용 2건(무릎 `L_Hip|L_Knee`, 스무딩 없음 — 받아들인 선례 RUNBOOK 1081)의 최다 본 쌍만 가랑이
`L_Hip|R_Hip`(738행) · 겨드랑이 `L_Shoulder|Spine1`(742행)로 바꾼 짝 → `seam_smooth`(그 단계, 1081행 "한 단계 더한다").
문서가 정답을 정하지 않는 짝(이미 한 단계 · 5-4b 에 없는 부위 · 역할 비움 · S5 의 영상 판단)은 만들지 않는다 — 사람에게 기준을 묻는다.
