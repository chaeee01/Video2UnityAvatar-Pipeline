# 인계 결정 기록 형식 (초안, 2026-11-29)

오케스트레이터가 사람에게 넘기는 자리(종료 코드 2 · 게이트 CHECK/FAIL)에서 **무엇을 보고 무엇을 정했는지**를
한 건씩 남기는 형식이다. 사람과 에이전트가 같은 형식을 쓴다.

**이 형식은 색인이다.** 결정의 실물은 지금처럼 기존 파일에 남는다 — `clip_roles.json` 의 `accepted`,
모션 폴더의 `track_select.json` · `blend_seam.json`, run 폴더의 `attempts.json` · `gates/*.json`.
기존 파일의 형식은 바꾸지 않고, 결정 기록은 그것들을 가리킨다.

## 1. 한 건의 형식

```jsonc
{
  "schema": "handoff_decision/1",
  "id": "s5-walker_fall_back_c2-20261026",      // <종류>-<클립>-<날짜>
  "date": "2026-10-26",                         // 결정한 날
  "clip": "walker_fall_back_c2",                // 입력 영상 이름(--name)
  "character": "walker",                        // 없으면 null (외형 트랙)
  "delivered_as": "fall_back",                  // clip_roles.json 의 납품 이름, 없으면 null
  "handoff": "S5",                              // S2 · S5 · G1a · G2 · G2r · G4-edges · G4-sweep · G4-ground
  "situation": {                                // 판정 파일에서 원문 그대로 옮긴다 — 요약 · 의역 금지
    "verdict": "FAIL",
    "metrics": {"tracks": {"0": 80, "1": 160}, "chosen_frames": 160, "frames_expected": 240},
    "reasons": ["…원문…"],
    "source": {"root": "data", "path": "runs/<run>/gates/gate_s5_try1.json"}
  },
  "inputs": [                                   // 에이전트에게 보여 줄 것. 레포에는 경로만 — 파일은 넣지 않는다
    {"kind": "gate_json",   "root": "data", "path": "…"},
    {"kind": "masked_clip", "root": "data", "path": "…"}
  ],
  "action": {"type": "track_select", "args": {"track": 0, "frames": [0, 79]}},   // 3절의 닫힌 집합
  "reason": "…원문…",                           // 기록에 없으면 null + reason_missing
  "reason_missing": null,                       // 예: "기록 없음(PS 947 에 결론만)"
  "decided_by": "human",                        // human · agent
  "approval": {"by": "user", "date": "2026-10-26", "source": "…"},   // 승인 기록이 없으면 null
  "outcome": {                                  // 결정 뒤 다음 판정
    "verdict": "PASS",
    "source": {"root": "review", "path": "…/g4_fall_back.json"}
  },
  "rule_solvable": false,                       // 규칙표만으로 같은 조치가 나오는가 (아래 4절)
  "evidence": [                                 // 이 기록의 근거 — 파일 · PROJECT_STATUS 줄
    {"root": "data", "path": "…/track_select.json"},
    {"doc": "docs/PROJECT_STATUS.md", "line": 947}
  ],
  "redactions": []                              // 가린 항목 (5절). 예: [{"field": "reason", "what": "속도 목표"}]
}
```

**경로 뿌리(`root`)** — 절대 경로는 쓰지 않는다. 기계마다 뿌리만 다르다.

| root | 뜻 | 맥 | Pod |
|---|---|---|---|
| `data` | 데이터 루트 (`PIPELINE_VOL/data`) | `~/data` | `/vol/data` · `/workspace/data` |
| `review` | 검토 산출물(G4 판정 모음 등) — 데이터 루트 밖이다 | 실험 폴더의 `e2e_check` | 없음 |
| `volume` | 볼륨에만 있는 것 — **Pod 필요** | 없음 | `/vol/data` |

`review` 는 지금 G4 판정 JSON 이 데이터 루트 밖(개인 실험 폴더)에 있어서 생긴 뿌리다. 레포에는 이름만 적는다.

## 2. 기존 기록과의 대응

| 결정 기록 필드 | `attempts.json` (run) | `gates/*.json` | `clip_roles.json` `accepted[]` | `track_select.json` | `blend_seam.json` |
|---|---|---|---|---|---|
| `date` | `at` | — | `date` | `approved` 안의 날짜 | `approved` 안의 날짜 |
| `clip` | run.json `name` | `name` | `source` | `pkl` 의 폴더 이름 | `b` 의 폴더 이름 |
| `delivered_as` | — | — | 키(납품 이름) | — | — |
| `handoff` | `stage` | `gate` | `"G4-" + gate` | (S5) | (S5) |
| `situation.verdict` · `reasons` | `verdict` · `reasons` | `verdict` · `reasons` | — (그때의 G4 JSON 에서) | — | — |
| `situation.metrics` | — | `metrics` | `metrics` (`g4_rules` 비교 값) | — | — |
| `action` | `params` (`point` · `prompt` · `seed` · `keyframe`) | — | `accept` + `gate` | `track` · `frames` | `a` · `b` · `cut` · `blend` · `segments` · `synthetic` |
| `reason` | — | — | `reason` | `reason` | `reason` (없는 파일 있음) |
| `approval` | — | — | — (이 필드 없음) | `approved` | `approved` (없는 파일 있음) |
| `outcome` | 다음 시도의 `verdict` | 다음 판정 파일 | 다시 돌린 G4 의 `ACCEPTED` | 구운 뒤 G4 | 구운 뒤 G4 |

기존 기록에 없는 것 — G4 수용의 **승인자**, S2 · G1a · G2 의 **사유**, 수용 · 합성의 **결과 판정** 위치.
결정 기록은 이 빈칸을 PROJECT_STATUS 줄로 채우거나 비워 둔다(지어내지 않는다).

## 3. 행동 목록 (닫힌 집합)

| `action.type` | `args` | 지금 명령 하나로 되는가 | 되돌릴 수 있는가 |
|---|---|---|---|
| `accept` | `gate` (edges · sweep · ground), `reason` | 됨 — `tools/review/accept_clip.py` 뒤 `--resume` (G4 만 다시 판정) | 예 — 역할표를 `.bak_<일시>` 로 복사한다. 지우는 명령은 없다(손으로 복원) |
| `rebake_ground_align` | — | 스크립트 — `GROUND_ALIGN=1 … bake_character.sh` (오케스트레이터 경로 미지원, RUNBOOK 5.8) | **아니오** — `animated.blend` 를 덮어쓴다. 먼저 복사한다 |
| `seam_smooth` | 본 쌍 · 겹 수 · 반복 수 | 스크립트(Blender) — 새 리그 폴더(`_wfix`)에 만든다. 외형 트랙은 `rig_build.seam_smooth` 설정으로 5-4b | 예 — 원래 리그는 남는다. 포인터(`character.json`)를 되돌린다 |
| `set_keyframe` | `keyframe` (PNG 경로) | 됨 — `--keyframe` | 다른 `--name` 이면 예. 같은 이름이면 산출물을 덮어쓴다 |
| `set_point` | `point` (`x,y[;x,y…]`) | 됨 — `--resume --point` (S2 가 다시 돌 때만 쓰인다 — S5 뒤에는 안 됨) | **아니오** — 이전 시도의 마스크 · 판정 JSON 을 덮어쓴다(`try1` 이름 재사용) |
| `track_select` | `track`, `frames` | **손으로 파일 작성** — 굽기에 잇는 스크립트는 레포에서 확인하지 못했다 | 예 — 새 모션 폴더(`_t0` 등) |
| `composite_seam` | `a` · `b` 트랙, `cut`, `blend` | 스크립트 — `scripts/blend_track_seam.py` | 예 — 트랙별 npz 가 남는다 |
| `hold_pose` | 유지할 프레임, 길이 | 확인 불가 — `blend_track_seam.py` 는 `--a` 가 필수인데, 기록된 홀드는 `a` 가 "(없음 — 홀드)" 다 | 예 — 원본 npz 가 남는다 |
| `split_clip` | 나눌 프레임, 새 이름 | **방법 기록 없음** | 예 — 새 이름 |
| `regenerate` | 바꿀 문장의 **종류**만 (예: 시작 프레임 문장, 러닝머신 문장, 시점 · 화면비, 순화 표현) — 원문 금지 | 파이프라인 밖 (`gen_veo_batch.py` 는 main 에 없다) | 예 — 새 파일 · 새 이름 |
| `choose_seed` | `seed` | 스크립트 직접 호출 — `run_trellis2.py --seed`. 오케스트레이터에는 `--seed` 가 없다(자동 재시도 seed 0 → 1 만) | 예 — 출력 폴더를 따로 주면 |
| `escalate` | `kind` (rule_change · give_up · reroute · other) | 해당 없음 — 사람이 정한다 | 해당 없음 |

`escalate` 는 에이전트가 고를 수 있는 정답이다 — "내가 정할 일이 아니다" 를 맞혀야 하는 사례(규칙 변경 · 포기 · 경로 전환)가 있다.

## 4. 규칙만으로 되는가 (`rule_solvable`)

같은 상황이면 언제나 같은 조치가 나오는 경우만 `true` 로 둔다. 판단(영상 보기 · 게임 맥락 · 대안 비교)이 필요하면 `false`.
초안 기준 — 평가 세트를 만들며 사례마다 정한다:

- `true` 후보: G4 ground CHECK(떠 있음 · 묻힘) → `rebake_ground_align`.
- `false`: 수용(같은 수치라도 받아들일지는 게임 맥락), S5 트랙 분할(잘라 쓸지 · 합성할지 · 재생성할지), 키프레임 선택.

## 5. 민감 정보

다음은 결정 기록에 넣지 않는다. 원본 사유에 섞여 있으면 그 부분만 `[속도 목표]` 처럼 가리고 `redactions` 에 남긴다.

- 프롬프트 원문, 게임팀 시트 · 엑셀의 원문과 수치(속도 목표 포함), `xlsx_sha256`
- 개인 절대 경로(`/Users/…`) — `root` + 상대 경로로 바꾼다
- 다른 저장소의 자료

## 6. 놓는 곳

| 무엇 | 어디 |
|---|---|
| 이 형식 | `docs/HANDOFF_DECISIONS.md` |
| 사례 색인 | `eval/handoff/cases/<id>.json` — 글자만 |
| 보류 묶음(평가에 쓰지 않음) | `eval/handoff/heldout/<id>.json` |
| 그림 · 영상 · pkl · blend | 레포에 넣지 않는다 — `inputs` 의 경로만 |
