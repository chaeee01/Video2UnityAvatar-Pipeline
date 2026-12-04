# Video2UnityAvatar-Pipeline

[![tests](https://github.com/chaeee01/Video2UnityAvatar-Pipeline/actions/workflows/tests.yml/badge.svg)](https://github.com/chaeee01/Video2UnityAvatar-Pipeline/actions/workflows/tests.yml)

[Software Maestro] 좀비 영상 한 편을 입력하면 유니티 아바타 에셋(캐릭터 + 애니메이션)으로 자동 변환하는 파이프라인.
영상 생성 · 3D 복원 · SMPL 리깅 · 모션 베이킹을 명령 하나로 잇고, 단계마다 품질 게이트로 판정한다.
게이트가 사람에게 넘긴 자리에는 조치를 제안하는 LLM 에이전트(Gemini API Function Calling, 사람 승인 뒤 실행)와 그 평가 세트를 두었다.

**기술 소개 웹사이트**: <https://chaeee01.github.io/Video2UnityAvatar-Pipeline/> — 전체 구조 · 프롬프트 설계 · 파이프라인 한 바퀴 · 에이전트 · 평가 · 실제 게임 내 장면 (`site/`)

**적용 게임**: [Empty House (Steam)](https://store.steampowered.com/app/5029430/Empty_House/?l=koreana) — 이 파이프라인으로 만든 캐릭터 · 동작 에셋을 적용한 협동 공포 게임

**문서 인덱스 · 현재 상태 요약**: [`docs/README.md`](docs/README.md)

## 핵심 성과와 측정 조건

| 항목 | 값 | 측정 조건 |
|---|---|---|
| 제작 | 캐릭터 12종 · 동작 클립 135편 (누적) | 2026-11-23 기준 |
| 출시 게임 적용 | 캐릭터 10종 · 클립 115편 | 2026-11-02 기준. 이후 만든 2종 · 20편은 출시 빌드 미반영 |
| 영상 1편 → 리깅된 FBX | 364초 (3회 364 · 481 · 438초), 동작 클립 117 · 118초 | 2026-11-21 · 한 서버 · 명령 하나 · 벽시계. 영상 생성과 서버 기동 제외 |
| CI | 시험 파일 36개 중 28 통과 · 8 건너뜀 | 2026-12-04 · main `8f74b60`. 건너뜀은 데이터 미러 · Blender 가 필요한 시험 |
| 에이전트 회귀 평가 | 규칙 사례 조치 일치 12/38 → 38/38 | 2026-11-29 · 도구 선언만 바꾼 전후 비교. **일반화 정확도가 아니다** ([평가 문서](docs/AGENT_EVALUATION.md)) |

제작 시간 · 비용 참고 비교(수작업 수치는 외부 자료의 일반적인 범위이며 이 프로젝트에서 잰 값이 아니다):

| 산출물 | 수작업 제작 (외부 자료 참고 범위) | 본 파이프라인 (실측) |
|---|---|---|
| 캐릭터 1종 (리깅 포함) | 모델링·텍스처 3일~4주 + 리깅 수일 | 약 6~8분 · 약 $2 |
| 동작 클립 1편 (8~10초) | 키프레임 1~1.5일 / 모캡 $50~200+ | 약 2분 · 약 $1.7 |
| 영상 → Unity FBX 세트 | — | 약 8~10분 · 약 $4 · 명령 하나 |

- 메쉬 생성(TRELLIS.2) 단계가 실행마다 달라진다(2026-11-21 210 · 326 · 276초, 11/07 457초 — GPU 구간만 10.1분)
- GPU $0.90/시간(전 기간 2026.07–11.23 RunPod 총 $147: GPU $100 + 스토리지 $47 — 2026-11-23 조회 기준, 당일분 일부 미집계) · 영상 생성 편당 $1.52(Omni, 현행; 제공 종료 전 Veo $0.80)
- 영상 생성 성공률: 전체 기간 93% (158/170), 레시피 확립 후 11월 40/40
- 출처 · 상세: 공개 페이지와 [PROJECT_STATUS](docs/PROJECT_STATUS.md) 8절

## 전체 시스템 아키텍처

```
참조 이미지 + 동작 프롬프트 ──▶ 영상 생성 모델 ──▶ 입력 검증 · 사람 평가 ──▶ [ 영상 → FBX 파이프라인 ] ──▶ Unity FBX
   (사람)                    (API 일괄 생성)        (G0 실측 · 영상 선택)      (오케스트레이터 · 품질 게이트)
                                                                                  │ 게이트가 CHECK · FAIL 로 멈췄을 때만
                                                                                  ▼
                                                              LLM 에이전트: 조회 · 조치 제안 → 사람 승인 → 재실행 → 게이트 재판정
```

영상 생성과 에이전트 분기를 포함한 구조 · 자동/사람 구분 · 설계 변천(v1~v4)은 [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).
아래는 영상 → FBX 구간(파이프라인 v4)의 지금 구현된 모습이다.

![Pipeline v4](docs/assets/pipeline_v4_current.png)

```
입력 영상
  → G0 · 입력 검증                프레임 수 · fps · 해상도 실측
  → SAM2 분할 · 트래킹 (S2) ①     마스크와 원본 클립 모두 보존 · 키프레임 1차 후보
  → G1 · 분할 판정 (gate_s2)      마스크 커버리지 · 빈 프레임 · 조각 수
                                  불합격 시 프롬프트 바꿔 다시 시도 (시도 최대 3회)
      │
      ├─[마스크 영상] 동작 경로
      │   → WHAM 동작 복원 (S5) ②        고정 카메라 (local only, DPVO 미설치)
      │                                  betas, pose, transl 추정
      │        ├┄ pose 전달 (시선각 · 다리 움직임) ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄→ G1a
      │        └┄ SMPL 몸 전달 (체형 betas · 키프레임 자세 반영) ┄┄┄→ S4
      │   → G1 · 추적 판정 (gate_s5)     트랙 연속성 — 끊김 없이 전 프레임 추적
      │   → G3 · 재투영 일관성           몸 관절 12개 재투영 오차 (키 대비)
      │                                  PASS · CHECK 기록 · 안내 (불합격 없음)
      │        └─ pose 시퀀스 (θ, transl) ─→ S7
      │
      └─[마스크 + 원본 프레임] 외형 경로
          → G1 · 키프레임 선정 (G1a) ③   마스크: 다리 벌어짐 + WHAM pose: 시선각
                                         다리 움직임 없는 클립은 붙은 다리 허용
          → TRELLIS.2 외형 생성 (S3) ④   단일 뷰(키프레임 1장) 입력 · 메쉬 + 텍스처 생성
          → G2 · 메쉬 품질               유효 metallic · 데시메이션 비율
                                         불합격 시 seed 바꿔 다시 생성 (시도 최대 2회)
          → SMPL 골격 직접 리깅 (S4)     WHAM 키프레임 정점으로 SMPL 메쉬 (5-1)
                                         TRELLIS 메쉬와 정렬 (스케일, 회전)
                                         웨이트 전이 3단 → 경계 스무딩
          → G2 · 리깅 검증 (G2r)         정렬 스케일 · bbox IoU · 관절 거리
                                         말단 본 · 좌우 교차 · 부위 잇는 엣지 · 폴백 분포
  → 동작 결합 · 베이킹 (S7)       골격이 동일하므로 리타겟팅 없음
                                  SMPL pose 를 리깅 메쉬에 직접 적용 (Y-up, TRELLIS 정규화 단위)
                                  베이킹(클립 전 프레임) · 바닥 정렬
  → G4 · 클립 품질                동작 클립마다 — 늘어남 · 발 쓸기 · 바닥 수치 판정
                                  ┄→ CHECK · FAIL 이면 클립 FBX 를 내보내지 않음
                                     사람 확인 · 수용 기록 → G4 만 다시 판정 (종료 코드 2)
  → 에셋 반입 완료

R. 오케스트레이터 (orchestrate.py)   명령 하나로 전 구간
   단계별 자동 시도 S2 최대 3회 · S3 최대 2회 (그 밖 1회) → 넘으면 사람 개입 (종료 코드 2)
실행 순서  ① S2 → ② S5 → ③ G1a → ④ S3   키프레임 선정에 WHAM pose 가 필요해 동작 경로가 먼저
```

그림과 도식은 지금 구현된 모습의 개요다 — **G4 는 동작 트랙(`--motion`)에서 클립마다 돈다**(외형 트랙은 베이킹 뒤 FBX 로 끝난다). 트랙 구분과 단계 목록은 [RUNBOOK](docs/RUNBOOK.md) 1.5절(원커맨드 · 동작 트랙) · 5.6절(G4)이 원본이다. 11/14 판 그림(설계 당시)은 [pipeline_v4_final.png](docs/assets/pipeline_v4_final.png).

WHAM 의 SMPL 몸(체형 포함)을 외형 경로의 리깅에 그대로 사용해
두 경로의 골격을 SMPL로 통일한다. 골격이 동일하므로 골격 간 리타겟팅
단계가 구조적으로 제거된다.

**실행 순서는 동작 경로가 먼저다 — `S2 → S5 → G1a → S3`** (2026-10-08 변경).
외형에 쓸 키프레임을 고르는 데 WHAM pose 가 필요해서다: S2 가 마스크만으로 1차 후보를
내고, S5 뒤의 G1a 가 **시선각**(얼굴이 카메라를 향하는가)과 **다리 움직임**으로 다시
매긴다. 다리가 붙었거나 고개를 숙인 프레임으로 만든 메쉬는 리깅에서 깨진다. 경위와
근거는 [ORCHESTRATOR_DESIGN.md 10절](docs/ORCHESTRATOR_DESIGN.md).

## 영상 생성 및 프롬프트 엔지니어링

입력 영상은 2D 참조 이미지 1장과 동작 프롬프트로 만든다. 프롬프트는 뒤 단계의 모델이 처리할 수 있는 조건(고정 카메라 · 전신 · 단색 배경 · 인물 1명)에서 역산했다.

- 모델: Veo 3.1 · Veo 3.1 Fast → 제공 종료(2026-10-22) 뒤 Gemini Omni Flash 로 전환(10-26)
- `scripts/gen_veo_batch.py` — 프롬프트 시트와 참조 이미지로 여러 편을 일괄 요청, 모델별 요청 형식 처리, 요청 상한(`--daily-cap`), 편마다 요청 기록과 G0 실측 저장
- 동작 평가 · 프롬프트 수정 · 최종 영상 선택은 사람이 한다
- 사례: 달리기 프롬프트 수정으로 접지 중 발 쓸기 −0.003 → −0.549(왼발). 오른발은 기준 미달이라 예외 승인으로 썼다
- 이 사례는 조건마다 한 편이다. 프롬프트 문구의 효과를 반복 생성으로 검증하는 실험은 별도 저장소 [foot-sweep-prompt-study](https://github.com/chaeee01/foot-sweep-prompt-study)에서 진행한다 (2026-12-04 설계 완료 · 실험 전)

상세: [`docs/VIDEO_GENERATION.md`](docs/VIDEO_GENERATION.md)

## AI 모델 오케스트레이션

`scripts/orchestrate.py` 가 SAM2 → WHAM → TRELLIS.2 → SMPL 리깅 → 베이킹 → FBX 를 명령 하나로 잇는다.
단계마다 완료 마커 · 시도 이력 · 로그를 run 폴더에 남겨 실패한 단계부터 이어받고(`--resume`), 특정 단계부터 다시 돌릴 수 있다(`--from <단계>`).
외형 트랙(캐릭터 FBX)과 동작 트랙(`--motion`, 클립 FBX)이 있다.

상세: [`docs/ORCHESTRATOR_DESIGN.md`](docs/ORCHESTRATOR_DESIGN.md) · [RUNBOOK 1.5절](docs/RUNBOOK.md#15-원커맨드-실행--orchestratepy)

## 품질 게이트 및 실패 대응

| 게이트 | 단계 | 검사 |
|---|---|---|
| G0 | 입력 | 프레임 수 · fps · 해상도 (실측) |
| G1 — gate_s2 · gate_s5 · G1a | 분할 · 동작 추적 · 키프레임 선정 | 마스크 품질 · 트랙 연속성 · 키프레임 자동 선정(다리 벌어짐 · 시선각) |
| G2 — G2 · G2r | 메쉬 · 리깅 | 메쉬 재질 · 면 수 비율 · 골격–메쉬 거리 · 좌우 교차 · 폴백 분포 · 부위 경계 엣지 |
| G3 | 동작 복원 뒤 | 재투영 일관성 — PASS · CHECK 기록(불합격 없음) |
| G4 | 베이킹 뒤 (동작 트랙) | 메쉬 늘어남 · 발 쓸기 · 바닥 정렬 |

불합격이면 정해진 횟수만 자동으로 다시 시도하고(S2 최대 3회 · S3 최대 2회), 넘거나 G4 가 CHECK · FAIL 이면 멈추고 사람에게 넘긴다(종료 코드 2).
G4 납품 클립 역검증(2026-10-26, 98편 · dog 제외): PASS 85 · ACCEPTED 13 · CHECK 0.

상세: RUNBOOK [5.5~5.7절](docs/RUNBOOK.md)(게이트) · 5.8절(CHECK · FAIL 대응) · [`docs/G3_BACKCHECK.md`](docs/G3_BACKCHECK.md) · 수리 사례 그림 [`docs/RESULTS.md`](docs/RESULTS.md)

## Docker · RunPod 실행 환경

레포별 의존성이 충돌(torch 1.11-2.5, CUDA 11.3-12.4)해 환경을 sam2 · trellis2 · wham 으로 나누고, 세 환경 + sshd + Blender 4.5 LTS 를 통합 이미지 하나(GHCR 비공개, 약 22GB)로 굳혔다.
RunPod(RTX 4090) 한 Pod 에서 GPU 구간과 Blender 구간을 이어서 돈다. 재배포가 금지된 SMPL 계열 가중치 3개는 이미지에서 빼고 볼륨에서 붙인다.
**이미지 빌드와 레지스트리 push 는 수동이다.**

상세: [RUNBOOK 1절](docs/RUNBOOK.md#1-pod-준비)(Pod · 이미지) · 8절(환경 아카이브 · 복원)

## CI 및 회귀 테스트

게이트 판정 규칙, 오케스트레이터의 이어받기 · 재시도 · 재진입, 웨이트 경계 스무딩 계산, 평가 세트 채점기, 에이전트의 루프 · 승인 · 인자 검증 · 사람의 보는 판단 기록을 합성 입력으로 시험한다.
push 때 GitHub Actions(`tests.yml`, 경로 필터)가 `tests/ci/test_script_suite.py` 의 RUN 목록을 돌린다 — 시험 파일 36개 중 28개 실행 · 8개 건너뜀(2026-12-04).
건너뛰는 8개는 데이터 미러나 Blender 가 있어야 도는 시험이라 로컬에서 돌린다. 에이전트 시험은 가짜 모델로 돌려 CI 에서 LLM 을 부르지 않는다.
CI 는 시험 실행까지이고 이미지 빌드 · 배포는 포함하지 않는다. 문서만 바꾼 커밋에서는 경로 필터 때문에 돌지 않는다.

로컬 실행: `pip install -r requirements-ci.txt` 환경에서 `pytest tests/ci -v -rs`

## LLM 에이전트 및 Function Calling

오케스트레이터가 사람에게 넘긴 자리(종료 코드 2 — G4 CHECK · FAIL, S5 추적 불합격)를 맡는 에이전트다(`tools/handoff/agent/`, gemini-3.8-flash).
LLM 이 도구 12종을 불러 상태를 조회하고 규칙 4개와 대조해 닫힌 행동 집합 13종 안에서 조치를 제안한다.
**합격 판정은 에이전트가 아니라 기존 게이트가 한다.** 현재는 글자 정보(판정 JSON · 로그 · 이력)만 보고, MCP 는 쓰지 않는다.

### 사람 승인과 실행 안전장치

- **명령 틀** — 실행 명령(argv)은 코드가 만든다. 모델이 줄 수 있는 것은 닫힌 값뿐이고 임의 경로 · 자유 문자열 · 셸 실행은 없다
- **인자 검증** — 모든 도구 인자를 스키마로 거르고 정의되지 않은 인자는 거부한다
- **dry-run 계획 · 사람 승인** — 실행될 명령 전문과 dry-run 출력을 보여 주고, 터미널에서 정확히 `yes` 를 받아야 실행한다
- **계획 해시** — 승인한 계획의 sha256 과 실행 직전 계획이 같아야 한다
- **상한** — 인계 1건당 모델 호출 12회 · 도구 호출 16회 · $0.25 · 실행 2회. 넘으면 실행 없이 사람에게 넘긴다
- **기록** — 결정과 도구 호출 전문 · 사용량 · 승인을 run 폴더에 남긴다
- 1단계는 시험 볼륨 사본에서만 실행한다(실제 데이터는 바꾸지 않는다)

실행 검증: 2026-10-26 의 바닥 침하 인계를 사본에서 재현 — 조치 제안 → 사람 승인 → BAKE 부터 재실행 → G4 PASS → FBX. 모델 호출 8 · 도구 호출 8 · $0.0681.
새로 생긴 실패를 해결한 것이 아니라 과거 사례 1건의 재현이다.

상세: [`docs/HANDOFF_AGENT.md`](docs/HANDOFF_AGENT.md) · 설계안 [`docs/HANDOFF_AGENT_DESIGN.md`](docs/HANDOFF_AGENT_DESIGN.md) · 기준 [`docs/HANDOFF_DECISIONS.md`](docs/HANDOFF_DECISIONS.md)

## 평가 세트와 자동 평가 기반 반복 개선

- 과거 사람의 조치 결정으로 회귀 세트 52건(결정 묶음 18개)을 만들고, 만든 사례 8건을 더해 60건으로 평가한다
- 자동 채점기와 LLM 없는 비교 기준(규칙만 · 다수결 · 지름길)을 먼저 만들었다. 지름길 점검에서 내용과 무관한 칸 하나로 17/17 을 맞히는 경로를 찾아 3/17 로 줄였다
- 같은 모델 · 프롬프트 · 상한에서 최종 결정 도구의 선언만 바꾼 전후 비교(2026-11-29):

| 평가 항목 | 변경 전 | 변경 후 |
|---|---:|---:|
| 규칙 사례 조치 일치 (인자 포함) | 12/38 | 38/38 |
| 형식 오류로 넘김 | 12건 | 0건 |
| 만든 사례 일치 | 4/8 | 8/8 |

한계: 일반화 정확도가 아니라 기존 사례에 대한 회귀 평가다. 규칙 밖 사례에서 기준 문서를 통한 정답 누출 가능성을 발견했고,
보고 판단해야 하는 조치의 실행 차단은 후속 과제다.

상세 · 재현 방법: [`docs/AGENT_EVALUATION.md`](docs/AGENT_EVALUATION.md) · 결과 원문 [`eval/handoff/results/`](eval/handoff/results/)
(v1 요약 [`agent_v1_offline_gemini-3.8-flash_2026-11-29.md`](eval/handoff/results/agent_v1_offline_gemini-3.8-flash_2026-11-29.md) ·
[판 비교](eval/handoff/results/agent_compare_v1_declv2_2026-11-29.md) · [기준선](eval/handoff/results/baselines.md))

비전 모델 판단 검증(2026-12-04) — 늘어남이 눈에 띄는지에 대한 사람 1명의 판단(정면 재생 1초 구간, 1차 40건 · 2차 148건)과 두 회사 네 모델(Gemini 3.8 Flash · 4 Neon, Claude Fable 5.2 · Opus 5.5)의 12개 조건(모델 등급 · 예시 유무 · 영상 · 13장 · 25장)을 비교했다. 2차에서 사람 '모르겠음'을 뺀 143건 중 일치는 가장 높은 조건이 120건, 기준선 "항상 안 남" 113건 — 우연과 구별되지 않았고, 사람 "티 남" 30건 중 놓친 것이 조건에 따라 13 ~ 24건이었다. 결과 전에 고정한 승격 기준을 12개 조건 모두 넘지 못해 에이전트에 붙이지 않았다. 결과 [1차](eval/vlm_check/results/2026-12-04.md) · [2차](eval/vlm_check/results/2026-12-04_b.md) · 스크립트 [`tools/vlm_check/`](tools/vlm_check/)

## Quick Start

레포별 의존성이 충돌(torch 1.11-2.5, CUDA 11.3-12.4)해 환경을 하나로 합치지 않고 sam2 · trellis2 · wham 으로 나눈다.
GPU 단계(S2 · S3 · S5, 리깅 5-1 SMPL 메쉬 생성)와 Blender 단계(리깅 · 베이크 5-2~5-5, S7, FBX)를 RunPod(RTX 4090, EU-RO-1) 한 Pod 에서
**명령 하나**로 잇는다 — 오케스트레이터가 구간 경계에서 그 Pod 이 Blender 4.5 LTS 를 실행할 수 있는지 판정하고, 가능하면 이어서 돈다.
맥북은 재생 영상 검수와 Unity 반입에 쓴다. Pod 에서 GPU 구간만 돌리고 맥북 Blender 로 `--resume` 해 이어받는 방식도 그대로 된다.

- **Pod — 이미지 Pod(기본)**: GHCR 비공개 v3 통합 이미지 `ghcr.io/chaeee01/v2ua-all:v3-20261121-d160513`(sam2 · trellis2 · wham
  세 환경 + sshd + Blender 4.5.12 LTS) 하나로 영상 1편 → FBX 를 한 Pod 에서 끝낸다(2026-11-21 검증 — 외형 트랙 · 동작 트랙).
  v2 통합 이미지(`v2-20261107-0aa8002`, Blender 없음)와 환경 하나씩 든 `v2ua-{sam2v,trellis2,wham}` 은 보조 · 단독 대조용.
  템플릿: GHCR `read:packages` 자격증명 · Start Command 비움(이미지의 `/start.sh` 가 sshd 를 띄운다) · `PUBLIC_KEY` · TCP 22 ·
  볼륨 마운트 `/vol`. `bash -c "sleep infinity"` 는 sshd 가 없는 v1 이미지에서만 필요하다.
  SMPL 계열 3개(라이선스상 이미지에서 제외) · HF 모델 캐시 · 입출력 데이터는 볼륨에서 붙인다.
  → [RUNBOOK 1-A](docs/RUNBOOK.md#1-a-이미지-pod-기본)
- **Pod — 볼륨 Pod(보조)**: 볼륨 `/workspace` 에 설치된 micromamba 환경을 쓴다 — 환경 아카이브 · 디버깅용.
  → [RUNBOOK 1-B](docs/RUNBOOK.md#1-b-볼륨-pod-보조--아카이브--디버깅)
- **원커맨드 실행** — 영상 1편 → FBX 를 한 명령으로:

  ```bash
  python3 scripts/orchestrate.py --video /workspace/data/00_raw/<샘플>.mp4 --name <샘플>          # 외형 트랙 → 캐릭터 FBX
  python3 scripts/orchestrate.py --motion --character <캐릭터> --video <클립>.mp4 --name <클립>   # 동작 트랙 → 클립 FBX
  python3 scripts/orchestrate.py --name <샘플> --resume --dry-run                         # 실행 없이 명령 · 분기만
  ```

  Blender 를 실행할 수 없는 Pod 이면 GPU 구간 뒤에서 종료 코드 2 로 멈추고 사유와 두 갈래(그 Pod 에 Blender 를 갖춰
  `--resume` / run 폴더를 맥북으로 회수해 `python3 scripts/orchestrate.py --name <샘플> --resume`)를 알린다.
  v3 이미지는 `BLENDER` 가 이미지에 지정돼 있어 따로 줄 것이 없다. Blender 가 없는 v2 이미지로 띄웠을 때만 Blender 4.5 LTS
  리눅스판과 apt 4종을 갖춰 `BLENDER` 로 가리킨다([RUNBOOK 1-A](docs/RUNBOOK.md#1-a-이미지-pod-기본) 6 — 보조 절차).

  옵션 · 종료 코드 · 한계는 [RUNBOOK 1.5절](docs/RUNBOOK.md#15-원커맨드-실행--orchestratepy), 단계별 수동 절차는 RUNBOOK 2~7절.

처음 따라 한다면 짧은 판 [`docs/QUICKSTART.md`](docs/QUICKSTART.md)(검증된 범위 표시)부터 본다.

## 실제 게임 적용 결과

![제작 캐릭터 12종](site/assets/lineup_meshes_12.jpg)

좀비 8종(walker · listener · stalker · lurker · oiler · dog · teacher · student)과 플레이어 4종의 TRELLIS.2 메쉬 — 같은 조명 · 정면. dog 의 골격 · 동작은 Mixamo 다.

- 출시 게임(Empty House)에 캐릭터 10종 · 클립 115편을 적용했다(2026-11-02 기준). 10/17 게임팀 Unity 반입 확인.
- 2026-11-23 에 학교 좀비 2종(teacher · student)과 모션 20편을 만들었고 그중 대표 15편을 Unity 에 연결했다.
  신규 외형의 플레이 검증과 출시 빌드 반영은 아직이다.
- 실제 게임 내 재생 장면은 공개 페이지, 품질 수리 사례와 초기 검증 그림은 [`docs/RESULTS.md`](docs/RESULTS.md).

## 레포 구조

| 경로 | 내용 |
|---|---|
| `docs/` | 프로젝트 문서 — 목록과 역할은 [`docs/README.md`](docs/README.md) |
| `scripts/` | 파이프라인 단계 스크립트(SAM2 · TRELLIS.2 · WHAM · 리깅 · 베이크), 게이트(`gate_*.py`), 오케스트레이터(`orchestrate.py`), 환경 setup, 입력 영상 일괄 생성(`gen_veo_batch.py` — Veo 3.1 · Gemini Omni) |
| `scripts/deprecated/` | 폐기된 시도 — SMPL→Mixamo 리타겟팅 계열 |
| `tools/review/` | 검토 · 일괄 베이크 도구(`bake_character.sh`, G4 모아 보기, 수용 기록 `accept_clip.py`, 리그 머리–발목 비율 `rig_head_ankle_ratio.py` 등) |
| `tools/site/` | 공개 페이지 소재 생성 · 조립 |
| `tools/eval/` · `eval/handoff/` | 인계 결정 평가 세트 생성(`build_handoff_cases.py`) · 채점(`score_handoff.py`) · 지름길 점검 · 사례(`eval/handoff/cases`) · 점수표(`results/`) |
| `tools/handoff/` | 인계 처리 — 예측 형식 · 규칙 층 · 상황 묶음(멈춘 run → given) · 비교 기준(LLM 호출 없음), `agent/` 는 인계 처리 에이전트 1단계(Gemini API Function Calling). 오케스트레이터는 이것을 가져오지 않는다 |
| `tools/vlm_check/` · `eval/vlm_check/` | 비전 모델 판단 검증 실험(2026-12-04, 1차 · 2차) — 사례 · 표시 화면 생성(`make_cases.py` · `make_sheet2.py` · `page.html`), 모델 호출(`run_model.py` · `run_model_b.py`, 단가 `prices.py`), 채점(`score.py` · `score_b.py`) · 결과(`results/`). 영상 · 라벨 · 응답 원문은 레포 밖. 에이전트 코드와 독립 |
| `site/` | 공개 페이지(GitHub Pages, `.github/workflows/pages.yml` 로 자동 배포) |
| `.github/workflows/` | `pages.yml` 공개 페이지 배포 · `tests.yml` 시험 자동 실행(push 마다, ubuntu-24.04 · Python 3.9) |
| `docker/` | 환경 이미지 Dockerfile — 환경별(`Dockerfile.env` · `Dockerfile.env-split`), sshd 층(`Dockerfile.sshd` · `start.sh`), 통합(`Dockerfile.all`) — 와 빌드 스크립트 (GHCR 비공개) |
| `tests/` | 게이트 · 오케스트레이터 · 리깅 도구 시험 |
| `tests/ci/` | CI 러너(`test_script_suite.py`) — 스크립트형 시험을 하나씩 실행해 종료 코드 확인, 미러 · Blender 가 필요한 8개는 건너뜀(2026-11-29~ `test_handoff_live` 포함) |
| `requirements-ci.txt` · `pytest.ini` | CI 시험 의존성(버전 고정) · pytest 수집 범위(`tests/ci`) |
| `notebooks/sam2/` | SAM2 전처리 Colab 시행착오 노트북 (try1-try6) |
| `pipeline/qa/` | 빈 자리(`.gitkeep`) — 게이트와 오케스트레이터는 `scripts/` 에 구현됐다 |

시험 로컬 실행: `pip install -r requirements-ci.txt` 환경에서 `pytest tests/ci -v -rs`


## 상세 기술 문서

| 문서 | 내용 |
|---|---|
| [`docs/README.md`](docs/README.md) | 문서 인덱스 · 현재 상태 요약 · 문서를 고칠 때의 제약 |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | 전체 시스템 구조 · 설계 변천 |
| [`docs/VIDEO_GENERATION.md`](docs/VIDEO_GENERATION.md) | 영상 생성 · 프롬프트 설계 |
| [`docs/ORCHESTRATOR_DESIGN.md`](docs/ORCHESTRATOR_DESIGN.md) | 오케스트레이터 설계 |
| [`docs/RUNBOOK.md`](docs/RUNBOOK.md) · [`docs/QUICKSTART.md`](docs/QUICKSTART.md) | 실행 절차 · 장애 대응 · 게이트 기준 |
| [`docs/CONVENTIONS.md`](docs/CONVENTIONS.md) | 경로 · CLI · 좌표 · 단위 규약 |
| [`docs/HANDOFF_AGENT.md`](docs/HANDOFF_AGENT.md) · [`HANDOFF_AGENT_DESIGN.md`](docs/HANDOFF_AGENT_DESIGN.md) · [`HANDOFF_DECISIONS.md`](docs/HANDOFF_DECISIONS.md) | 에이전트 사용법 · 설계안 · 결정 기록과 기준 |
| [`docs/AGENT_EVALUATION.md`](docs/AGENT_EVALUATION.md) | 에이전트 평가 · 반복 개선 |
| [`docs/RESULTS.md`](docs/RESULTS.md) | 검증 결과 그림 모음 |
| [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md) | 날짜별 작업 기록의 원본(8절) · 백로그(9절) |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) · [`docs/VISION.md`](docs/VISION.md) | 일정 · 제품 방향 |

## 현재 한계 및 후속 과제

- **리깅** — 외형 메쉬와 추정 자세를 몸 전체 기준으로 한 번에 맞춘다. 팔다리 단위로 어긋난 차이는 리깅 품질에 남는다.
- **영상 생성** — 모델이 지시를 따르지 않는 경우가 있어 생성 뒤 수치로 거른다. 영상 평가와 선택은 사람이 한다.
- **세부 묘사** — 얼굴 같은 세부는 해상도 · 면 수 · 시드를 바꿔도 좋아지지 않았다. 사람의 리터치 영역이다.
- **골격** — SMPL 24관절이라 손가락 · 표정이 없다(SMPL-X 전환 검토). 네발 동물(dog)은 WHAM 이 추적하지 못해 Mixamo 를 썼다.
- **에이전트** — 글자 정보만 본다. 3차(정답 누출 차단)까지 구현 · 평가 완료(2026-12-01) — 글자 정보만 보는 1단계는 규칙 자리의 준수와 안전한 넘김까지다. 그림을 보여 주는 방식은 사람 라벨로 시험했지만(2026-12-04, 1차 40건 · 2차 148건, 두 회사 네 모델 · 12개 조건) 결과 전에 고정한 승격 기준을 넘은 조건이 없어 붙이지 않았다 — 2차 143건에서 가장 높은 일치 120건 대 "항상 안 남" 113건으로 우연과 구별되지 않았다. 넘길 때 사람에게 볼 프레임 위치를 붙이고 사람의 보는 판단을 기록하는 데까지다 — 모델은 여전히 글자만 본다. 다시 열 조건은 보는 화면 조건이 정해지는 것과 사람 2명 이상, 다음에 시험할 가설은 문제 부위를 확대해 주는 입력. 다음 과제는 미지 사례 측정 — 입력 고정 → 새 인계에서 에이전트 먼저 → 사람 결정과 비교(아직 하지 않음).
- **환경** — 빈 볼륨에서 시작하는 재현은 검증하지 않았다. 이미지 빌드 · push 는 수동이다.
- 백로그: EH-211 T포즈 rest 통일, gate_s2 보강 — [PROJECT_STATUS](docs/PROJECT_STATUS.md) 9절
