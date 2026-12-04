# 문서 인덱스

레포의 문서가 각각 무엇을 맡는지, 지금 프로젝트가 어디까지 왔는지를 한 장으로 본다.
날짜별 기록의 원본은 [PROJECT_STATUS.md](PROJECT_STATUS.md) 8절 "최근 작업"이고, 이 문서의 요약은 그 기록을 가리키는 색인이다.

## 현재 상태 요약

- **기준**: 2026-11-30 · main `1a0f19b` 위에서 정리(이 문서가 들어간 머지 직전 커밋)
- 요약을 PROJECT_STATUS 맨 위가 아니라 여기에 두는 이유는 아래 "문서의 네 가지 역할" 참조(평가 사례가 PROJECT_STATUS 의 줄 번호를 인용한다).

### 구현 완료 범위

| 영역 | 상태 | 문서 |
|---|---|---|
| 영상 → Unity FBX 원커맨드(외형 트랙 · 동작 트랙), 이어받기 · `--from` 재진입 | 완료 | [RUNBOOK 1.5절](RUNBOOK.md#15-원커맨드-실행--orchestratepy) |
| 품질 게이트 G0 · gate_s2 · gate_s5 · G1a · G2 · G2r · G3 · G4 | 완료 | RUNBOOK 5.5~5.8절 |
| 통합 실행 이미지 v3(환경 3종 + sshd + Blender 4.5 LTS), RunPod | 완료 — 이미지 빌드 · push 는 수동 | RUNBOOK 1 · 8절 |
| CI — push 때 시험 실행(경로 필터) | 완료 | [README](../README.md#ci-및-회귀-테스트) |
| 입력 영상 일괄 생성 스크립트(Veo 3.1 · Gemini Omni Flash) | 완료 — 영상 평가 · 선택은 사람 | [VIDEO_GENERATION.md](VIDEO_GENERATION.md) |
| 인계 결정 기록 형식 · 평가 세트 · 채점기 · 비교 기준 | 완료 | [HANDOFF_DECISIONS.md](HANDOFF_DECISIONS.md) |
| 인계 처리 에이전트 1단계(Gemini API Function Calling, 사람 승인 실행) | 완료 — 시험 볼륨 사본에서만 실행 | [HANDOFF_AGENT.md](HANDOFF_AGENT.md) |
| 인계 HTTP 승인 창구(승인 대기 계획을 HTTP 로 승인 · 실행) | 완료 — 127.0.0.1 전용 · 사람이 직접 띄운 서버 · 시험 볼륨 사본 | [HANDOFF_AGENT 10절](HANDOFF_AGENT.md#10-http-승인-창구-2026-12-02--설계-b) |
| 공개 페이지(GitHub Pages) | 운영 중 | <https://chaeee01.github.io/Video2UnityAvatar-Pipeline/> |

### 최신 검증 결과

| 무엇 | 결과 | 날짜 · 조건 | 근거 |
|---|---|---|---|
| 단일 서버 관통(영상 1편 → FBX) | 외형 364 · 481 · 438초, 동작 클립 117 · 118초, 종료 코드 0 | 2026-11-21 · RunPod RTX 4090 · v3 이미지 · 영상 생성과 서버 기동 제외 | PROJECT_STATUS 11/21 항목 |
| CI | 시험 파일 36개 중 28 통과 · 8 건너뜀(미러 · Blender 필요) | 2026-12-04 · main `8f74b60` 실행 로그 | Actions `tests` |
| G4 납품 클립 역검증 | 98편 PASS 85 · ACCEPTED 13 · CHECK 0 (dog 제외) | 2026-10-26 | PROJECT_STATUS 10/26 항목 |
| 에이전트 폐루프 재현 1건 | G4 바닥 CHECK → 승인 → BAKE 재실행 → PASS · 모델 호출 8 · 도구 호출 8 · $0.0681 | 2026-11-29 · 과거(10/26) 사례를 사본에서 재현 | HANDOFF_AGENT 7절 |
| 에이전트 HTTP 승인 재현 1건 | 같은 사례 · HTTP 승인 → 실행 19초 → G4 PASS · 모델 호출 6 · $0.0486 | 2026-12-02 · agent_v2 · 사람이 직접 띄운 서버 | HANDOFF_AGENT 10절 |
| 에이전트 오프라인 평가(60건) | 규칙 사례 인자 포함 일치 12/38(1차) → 38/38(2차 · 3차), 위험 오류 0 | 2026-11-29 · 12-01 · gemini-3.8-flash · 판마다 1회 · **성능 주장이 아닌 회귀 평가** | [AGENT_EVALUATION.md](AGENT_EVALUATION.md) |
| 비전 모델 판단 검증(늘어남 "티 남 / 안 남") | 2차 사람 '모르겠음' 제외 143건 중 일치 최고 120(12개 조건) · 기준선 "항상 안 남" 113 — 우연과 구별되지 않음, 사람 "티 남" 30건 중 놓친 것 13 ~ 24건. 결과 전에 고정한 승격 기준 12개 조건 모두 미달 → 에이전트에 붙이지 않음(1차 40건: 38건 중 31 · 31 대 27) | 2026-12-04 · Gemini 3.8 Flash · 4 Neon · Claude Fable 5.2 · Opus 5.5 · 사람 1명 · 정면 재생 1초 구간 · 비용 어림 Gemini $54.74 · Claude $109.32 · **성능 주장이 아님** | [1차](../eval/vlm_check/results/2026-12-04.md) · [2차](../eval/vlm_check/results/2026-12-04_b.md) |
| 제작 현황 | 캐릭터 12종 · 클립 135편 누적 제작 / 출시 게임 적용 10종 · 115편 | 2026-11-23 / 2026-11-02 | PROJECT_STATUS 11/02 · 11/23 항목 |

### 진행 중 · 알려진 문제

- **에이전트 3차 — 정답 누출 차단(2026-12-01 구현 · 평가 완료)** — 보는 판단 자리 장치(plan 거부 · decide 넘김), 모델에게 주는 기준 문서에서 평가 사례의 결정 · 결과 문장 거르기(F1~F7), 프롬프트 agent_v2, 실행 계획의 일반 조건.
  글자 정보만 보는 1단계는 규칙 자리의 준수와 안전한 넘김까지다(HANDOFF_AGENT 9절). 그림을 보는 도구는 2026-12-03 검토 뒤 만들지 않았고, 넘길 때 사람에게 볼 프레임 위치 · 사람의 보는 판단 기록을 넣었다(2026-12-04, HANDOFF_AGENT 6절). 모델에게 재생을 보여 준 실험(12/04, 사람 라벨 1차 40건 · 2차 148건, 12개 조건)도 승격 기준을 넘은 조건이 없었다.
- **에이전트 평가의 한계** — 평가 세트 점수는 성능 주장이 아니다. 3차에서 거른 뒤 규칙 밖의 확정 제안(unsure 아님) 중 정답이 9 → 3 으로 줄었고, 글자 정보만 보는 1단계는 규칙 자리의 준수와 안전한 넘김까지다. 보는 판단은 사람 라벨로 따로 쟀다(2026-12-04, 1명 · 정면 재생 1초 구간): 2차 143건에서 12개 조건의 일치 최고 120 대 "항상 안 남" 113 — 우연과 구별되지 않았다. 흔들림 · 실행 계획 조건 · S5 는 [AGENT_EVALUATION 5절](AGENT_EVALUATION.md#5-확인된-문제와-한계).
- **신규 캐릭터 2종(teacher · student)** — 모션 20편 제작(11/23), 그중 대표 15편 Unity 연결. 신규 외형의 플레이 검증과 출시 빌드 반영은 아직이다(2026-11-30 사용자 확인).
- **빈 볼륨 재현 미검증** — SMPL 배치 · 모델 첫 다운로드부터 시작하는 절차는 돌려 본 기록이 없다([QUICKSTART.md](QUICKSTART.md) 3단계).
- **Docker 이미지 빌드 · 레지스트리 push 는 수동**이다. CI 는 시험 실행까지다.
- 그 밖의 미해결 항목은 PROJECT_STATUS 9절 백로그.

### 후속 우선순위 (PROJECT_STATUS 9절 기준)

1. 에이전트 미지 사례 측정 — 입력 고정 → 새 인계에서 에이전트 먼저 → 사람 결정과 비교(아직 하지 않음). 그림을 보는 도구(1b)는 12/04 사람 라벨 실험(1차 · 2차)에서 승격 기준을 넘은 조건이 없어 붙이지 않았다 — 다시 열 조건: 보는 화면 조건이 정해짐 · 사람 2명 이상, 다음에 시험할 가설: 문제 부위를 확대해 주는 입력(PROJECT_STATUS 9절)
2. EH-211 T포즈 rest 통일(walker · stalker · listener) — 캐릭터 간 모션 공유의 전제
3. gate_s2 보강 — 실루엣-마스크 면적 차 · 좌우 팔 점검
4. 빈 볼륨 재현 검증, G2 seed 재시도 실전 검증

## 문서 목록

### 처음 읽는 순서

1. [README](../README.md) — 무엇을 하는 프로젝트인지, 핵심 수치, 빠른 실행
2. [ARCHITECTURE.md](ARCHITECTURE.md) — 전체 구조(영상 생성 → 파이프라인 → 게이트 → 에이전트 분기), 설계 변천
3. [QUICKSTART.md](QUICKSTART.md) → [RUNBOOK.md](RUNBOOK.md) — 실행 절차
4. 이 문서의 "현재 상태 요약" → [PROJECT_STATUS.md](PROJECT_STATUS.md) 8절

### 역할별

| 문서 | 목적 |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | 전체 시스템 구조 · 구성 요소와 코드 위치 · 자동/사람 구분 · 설계 변천(v1~v4) |
| [VIDEO_GENERATION.md](VIDEO_GENERATION.md) | 입력 영상 생성 — 입력 조건, 모델, 일괄 생성 스크립트, 프롬프트 수정 사례, 비용 |
| [ORCHESTRATOR_DESIGN.md](ORCHESTRATOR_DESIGN.md) | 실행 제어 설계 — 단계 · 재시도 · 종료 코드 · 실행 순서의 근거 |
| [RUNBOOK.md](RUNBOOK.md) | 실행과 장애 대응 — 환경(1 · 8절), 원커맨드(1.5절), 단계별 절차(2~5절), **품질 게이트(5.5~5.7절)**, **CHECK · FAIL 대응(5.8절)**, 에이전트로 넘기기(5.9절), Unity 반입(6절) |
| [G3_BACKCHECK.md](G3_BACKCHECK.md) | G3 재투영 일관성 기준값의 근거(88편 역검증) |
| [QUICKSTART.md](QUICKSTART.md) | 영상 1편 → 리깅된 FBX 짧은 판(검증된 범위 표시) |
| [CONVENTIONS.md](CONVENTIONS.md) | 경로 · CLI · 좌표 · 단위 규약과 틀리기 쉬운 곳 |
| [HANDOFF_AGENT.md](HANDOFF_AGENT.md) | 인계 처리 에이전트 — 사용법 · 도구 · 상한 · 사람 승인 · 구조상 보장 · 판 이력 · HTTP 승인 창구 |
| [HANDOFF_AGENT_DESIGN.md](HANDOFF_AGENT_DESIGN.md) | 에이전트 설계안 — 범위 · 안전 원칙 · 평가 설계 · 단계 |
| [HANDOFF_DECISIONS.md](HANDOFF_DECISIONS.md) | 결정 기록 형식 · 행동 목록 · 규칙 · 채점 정의 · 사람이 정한 기준 |
| [AGENT_EVALUATION.md](AGENT_EVALUATION.md) | 에이전트 평가 안내 — 평가 세트 · 비교 기준 · 지름길 점검 · 60건 결과 · 한계 · 재현 방법 |
| [RESULTS.md](RESULTS.md) | 검증 결과 모음(그림) — 제작 캐릭터, 품질 수리 사례, 초기 검증 |
| [PROJECT_STATUS.md](PROJECT_STATUS.md) | 설계 · 인프라 요약과 **날짜별 작업 기록의 원본**(8절) · 백로그(9절) |
| [ROADMAP.md](ROADMAP.md) · [VISION.md](VISION.md) | 일정 · 마일스톤 / 제품 방향 기록 |
| [HANDOFF.md](HANDOFF.md) · `2026-09-22_발표준비_중_발견한_불일치.md` | 2026-09 시점의 기록 문서(갱신하지 않는다) |

실행 환경과 CI 는 따로 문서를 두지 않았다 — RUNBOOK 1절(Pod · 이미지) · 8절(환경 아카이브 · 복원)과 README 의 CI 절이 그 역할이다.
품질 게이트 기준도 RUNBOOK 5.5~5.8절이 원본이다(5.8절은 에이전트 입력이라 옮기지 않는다).

## 문서의 네 가지 역할 — 고치기 전에 확인

| 역할 | 해당 | 고칠 때 |
|---|---|---|
| ① 사람을 위한 설명 · 실행 문서 | README · ARCHITECTURE · VIDEO_GENERATION · AGENT_EVALUATION · RESULTS · QUICKSTART · CONVENTIONS · 이 문서, RUNBOOK 의 5.8절 밖 | 자유롭게. 다만 아래 줄 번호 제약을 본다 |
| ② 에이전트에 주는 실행 규칙 · 판단 기준 | **RUNBOOK `## 5.8.` 절**, **HANDOFF_DECISIONS `## 3.` · `## 5.` · `## 12.` 절**, `tools/handoff/agent/prompts/agent_v1.md` | **문서 정리로 고치지 않는다.** 별도 개발 과제로 분리하고 같은 조건 재평가가 필요하다 |
| ③ 과거 사례와 평가 정답 | `eval/handoff/cases/` · `constructed/` · `heldout/` · `excluded.json` | 손으로 고치지 않는다(생성 스크립트가 만든다) |
| ④ 평가 결과 · 개발 기록 | `eval/handoff/results/` · `eval/vlm_check/results/`, PROJECT_STATUS 8절 | 덮어쓰지 않는다. 새 결과는 새 파일, 새 기록은 맨 아래에 추가 |

**②가 읽히는 방식.** `tools/handoff/agent/prompt.py` 가 실행할 때마다 위 네 절을 **제목 문자열로 찾아 통째로** 시스템 프롬프트에 붙인다
(제목부터 다음 `## ` 전까지). 그 절의 글자를 바꾸거나 제목을 바꾸면 에이전트의 입력이 바뀐다 — 기존 평가 결과와 같은 조건이 아니게 된다.

**줄 번호 제약.** 평가 사례의 근거가 문서의 줄 번호를 인용한다 — PROJECT_STATUS 116곳 · RUNBOOK 12곳 · HANDOFF_DECISIONS 4곳.
사례 생성 스크립트(`tools/eval/build_handoff_cases.py`)는 "PROJECT_STATUS N번째 줄에 이 문구가 있다" 를 확인하며 돈다. 그래서:

- PROJECT_STATUS 는 **8절 끝(9절 바로 앞)에만 추가**한다. 위쪽에 줄을 끼우거나 과거 기록을 다른 파일로 옮기지 않는다.
- RUNBOOK 은 5.8절 끝까지 줄 수를 유지한다. 그 위를 고칠 때는 같은 줄 수로 고친다. 새 절은 5.8절 뒤에 둔다.
- HANDOFF_DECISIONS 는 시험(`tests/test_handoff_score.py` · `test_handoff_agent.py`)이 3 · 4 · 5 · 9 · 10절의 표를 코드와 대조한다.

## 외부에서 직접 참조하는 경로 — 이름을 바꾸거나 옮기지 않는다

| 경로 | 참조하는 곳 |
|---|---|
| `docs/HANDOFF_AGENT.md` | 제출한 포트폴리오, 공개 페이지 |
| `eval/handoff/results/agent_v1_offline_gemini-3.8-flash_2026-11-29.md` | 제출한 포트폴리오 |
| `eval/handoff/results/agent_compare_v1_declv2_2026-11-29.md` · `baselines.md` | 공개 페이지 |
| `docs/PROJECT_STATUS.md` · `docs/RUNBOOK.md` · `docs/HANDOFF_AGENT_DESIGN.md` · `tools/handoff/agent/` | 공개 페이지 |
| 레포 루트 · 공개 페이지 URL | 제출한 이력서 · 포트폴리오 |
