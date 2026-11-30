# 전체 시스템 구조

영상 생성부터 Unity FBX 까지, 그리고 품질 게이트가 사람에게 넘긴 자리를 맡는 에이전트까지를 한 장으로 본다.
단계별 실행 절차는 [RUNBOOK.md](RUNBOOK.md), 오케스트레이터의 설계 근거는 [ORCHESTRATOR_DESIGN.md](ORCHESTRATOR_DESIGN.md)가 원본이다.
이 문서는 개요와 설계 변천만 담는다.

## 1. 한눈에

```
[입력 영상 생성 — 파이프라인 밖, 사람의 평가를 거친다]
  참조 이미지 + 동작 프롬프트(사람)
    → Veo 3.1 / Gemini Omni Flash — scripts/gen_veo_batch.py 로 일괄 요청
    → 영상 조건 확인(G0 수치 기록) · 동작 평가 · 프롬프트 수정(사람)
    → 최종 영상 선택(사람)
                │ 선택한 영상 1편
                ▼
[Python Orchestrator — scripts/orchestrate.py, 명령 하나]
  단계      Input Video → SAM2(S2) → WHAM(S5) → TRELLIS.2(S3) → Blender(S4 리깅 · S7 베이킹) → Unity FBX
  게이트    G0          gate_s2     gate_s5·G3   G1a · G2         G2r · G4
            PASS → 다음 단계 / 불합격 → 정해진 횟수만 자동 재시도 / 넘으면 멈추고 사람에게 인계(종료 코드 2)
                │ CHECK · FAIL 로 멈췄을 때만
                ▼
[인계 처리 에이전트 — tools/handoff/agent/, Gemini API Function Calling]
  ① 조회 · 판단   상태 조회 → 규칙 대조 · 조치 선택 → 실행 계획(명령 틀 argv + dry-run)
  ② 승인 · 실행   사람 승인(터미널 yes) → 승인된 계획만 실행(기존 오케스트레이터 재실행) → 게이트 재판정
  결과            게이트 PASS → 멈췄던 자리의 다음 단계부터 이어서 / 그 밖 → 실행 없이 사람에게 넘김
```

- 게이트를 PASS 한 실행은 에이전트를 거치지 않는다.
- 합격 여부는 에이전트가 아니라 게이트가 정한다. 에이전트는 조치를 제안하고, 실행은 사람이 승인한 계획만 한다.
- 에이전트 1단계는 시험 볼륨 사본에서만 실행한다(실제 데이터는 바꾸지 않는다 — [HANDOFF_AGENT.md](HANDOFF_AGENT.md) 5절).

같은 구조의 그림은 공개 페이지 <https://chaeee01.github.io/Video2UnityAvatar-Pipeline/#architecture> 에 있다.

## 2. 구성 요소와 코드 위치

| 구성 요소 | 하는 일 | 코드 | 문서 |
|---|---|---|---|
| 영상 일괄 생성 | 프롬프트 시트 · 참조 이미지 → 영상 + 요청 기록 + G0 수치 | `scripts/gen_veo_batch.py` | [VIDEO_GENERATION.md](VIDEO_GENERATION.md) |
| 오케스트레이터 | 단계 실행 · 게이트 판정 · 재시도 · 이어받기 · 재진입 | `scripts/orchestrate.py` | [ORCHESTRATOR_DESIGN.md](ORCHESTRATOR_DESIGN.md) · [RUNBOOK 1.5절](RUNBOOK.md#15-원커맨드-실행--orchestratepy) |
| 모델 단계 | SAM2 분할 · WHAM 동작 복원 · TRELLIS.2 외형 생성 · SMPL 리깅 · 베이킹 | `scripts/` | RUNBOOK 2~5절 |
| 품질 게이트 | G0 · gate_s2 · gate_s5 · G1a · G2 · G2r · G3 · G4 | `scripts/gate_*.py` · `scripts/g3_rules.py` | RUNBOOK 5.5~5.8절 · [G3_BACKCHECK.md](G3_BACKCHECK.md) |
| 실행 환경 | 환경 3종(sam2 · trellis2 · wham) + Blender 를 이미지 하나로, RunPod RTX 4090 | `docker/` · `scripts/setup_*.sh` | RUNBOOK 1 · 8절 |
| CI | push 때 스크립트형 시험 실행(경로 필터) | `.github/workflows/tests.yml` · `tests/ci/` | README "CI 및 회귀 테스트" |
| 인계 처리 에이전트 | 멈춘 run 의 조회 · 조치 제안 · 승인 뒤 실행 · 결정 기록 | `tools/handoff/agent/` | [HANDOFF_AGENT.md](HANDOFF_AGENT.md) |
| 규칙 층 · 평가 | 규칙 4개 · 평가 세트 · 채점기 · 비교 기준 | `tools/handoff/` · `tools/eval/` · `eval/handoff/` | [HANDOFF_DECISIONS.md](HANDOFF_DECISIONS.md) · [AGENT_EVALUATION.md](AGENT_EVALUATION.md) |
| 공개 페이지 | 기술 소개 웹사이트(GitHub Pages) | `site/` · `.github/workflows/pages.yml` | — |

## 3. 자동화된 것과 사람이 하는 것

| 구간 | 자동 | 사람 |
|---|---|---|
| 영상 생성 | API 일괄 요청 · 내려받기 · 요청 기록 · G0 수치 측정 | 참조 이미지 · 프롬프트 작성, 동작 평가, 프롬프트 수정, 최종 영상 선택 |
| 영상 → FBX | 단계 실행 · 게이트 판정 · 정해진 횟수의 재시도 · 이어받기 | 게이트가 CHECK · FAIL 로 넘긴 건의 확인 · 수용 기록 |
| 인계 처리 | 상태 조회 · 규칙 대조 · 실행 계획(dry-run) 작성 · 결정 기록 | 실행 승인(터미널 `yes`) |
| 배포 | CI 시험 실행, 공개 페이지 배포 | Docker 이미지 빌드 · 레지스트리 push(수동 — RUNBOOK 1-A · 8절), Unity 반입 |

"영상 생성 자동화"는 요청 · 기록까지이고, 어떤 영상을 쓸지는 사람이 정한다. "영상 → FBX 자동화"는 오케스트레이터가 맡는 구간이다.

## 4. 파이프라인 v4 — 단계와 게이트

현재 구현된 모습의 그림과 텍스트 도식은 [README](../README.md#전체-시스템-아키텍처)에 있다. 핵심 두 가지:

- **골격 통일.** WHAM(S5)이 복원한 SMPL 몸(체형 포함)을 S4 리깅에 그대로 써서 외형 경로와 동작 경로의 골격이 같다.
  골격이 같으므로 S7 에 리타겟팅 단계가 없다 — v3 와의 유일한 차이.
- **실행 순서 `S2 → S5 → G1a → S3`.** 외형에 쓸 키프레임을 고르는 데 WHAM pose(시선각 · 다리 움직임)가 필요해 동작 경로가 먼저 돈다
  (2026-10-08 변경 — [ORCHESTRATOR_DESIGN.md 10절](ORCHESTRATOR_DESIGN.md)).

G4 는 동작 트랙(`--motion`)에서 클립마다 돈다. 외형 트랙은 베이킹 뒤 FBX 로 끝난다.

## 5. 설계 변천

| 버전 | 핵심 구성 | 전환 사유 |
|---|---|---|
| v1 (기획, 미실행) | SAM2 + SuGaR + WHAM, 가우시안 LOD 렌더링 | 조사 단계에서 SuGaR의 동적 인물 부적합 확인, 배경 3D 불필요 → 착수 전 배제 |
| v2 | Mixamo 리깅 + SMPL→Mixamo 리타겟팅 | 세 방식(Unity Humanoid, 행렬 계산, 컨스트레인트) 모두 자세 붕괴로 실패 → 폐기 ([상세](PROJECT_STATUS.md#3-단계별-검증-결과)) |
| v3 | 품질 게이트(G0-G4)·재시도 오케스트레이터 추가 | 평가·재시도 체계 확립, 리깅 방식은 v2 유지 |
| v4 (현재) | SMPL 골격 직접 리깅, WHAM 의 SMPL 몸(체형 포함)을 리깅에 그대로 사용해 골격 통일 | 리타겟팅 단계의 구조적 제거 |

<details><summary>v1 구조도 (기획)</summary>

![v1](assets/pipeline_v1.png)
</details>

<details><summary>v2 구조도 (리타겟팅 방식)</summary>

![v2](assets/pipeline_v2.png)
</details>

<details><summary>v3 구조도 (게이트 추가)</summary>

![v3](assets/pipeline_v3.png)
</details>

11/14 판 v4 그림(설계 당시)은 [pipeline_v4_final.png](assets/pipeline_v4_final.png), 지금 구현된 모습은 [pipeline_v4_current.png](assets/pipeline_v4_current.png).
상세 이력과 각 결정의 검증 근거는 [PROJECT_STATUS.md](PROJECT_STATUS.md)에 있다. 폐기한 리타겟팅 시도는
[`scripts/deprecated/README.md`](../scripts/deprecated/README.md)를 본다.
