# 영상 생성 및 프롬프트 설계

파이프라인의 입력 영상을 만드는 구간이다. **영상 생성은 파이프라인 밖의 일이다** — 오케스트레이터는 영상 1편을 받아 시작하고,
어떤 영상을 쓸지는 사람이 정한다. 자동화된 것은 API 일괄 요청 · 내려받기 · 요청 기록 · G0 수치 측정까지다
([ARCHITECTURE.md](ARCHITECTURE.md) 3절).

규칙과 근거 사례의 원본은 [RUNBOOK.md](RUNBOOK.md) 0절 · 0-A절, 날짜별 기록은 [PROJECT_STATUS.md](PROJECT_STATUS.md) 8절이다.
프롬프트 시트 원문과 요청 기록은 이 레포에 싣지 않는다(RUNBOOK 0-A). 아래 프롬프트는 공개 페이지에 실은 발췌뿐이다.

## 1. 후속 단계가 요구하는 입력 조건

영상이 보기 좋은지가 아니라 뒤 단계의 모델이 처리할 수 있는지가 기준이다. 조건의 원본은 RUNBOOK 0절 표.

| 후속 단계 | 필요한 조건 | 프롬프트 · 참조 이미지에 넣은 것 |
|---|---|---|
| G0 입력 검증 | 90~600프레임 · 24fps · 720p 이상 | 생성 뒤 ffprobe 로 실측(표기를 믿지 않는다) |
| SAM2 분할 | 인물 1명 · 컷 전환 없음 · 배경과 분리 | "Plain solid gray studio background" · "Only this one figure, alone in the frame" |
| WHAM 동작 복원 | 고정 카메라(DPVO 미설치) · 발끝까지 프레임 안 | "Fixed camera, no camera movement, no pan, no zoom, no cuts" · "The whole body from the top of the head to the soles of the feet stays inside the frame in every frame" |
| TRELLIS.2 외형 · 리깅 | 키프레임 1장에서 팔이 몸통에서 떨어지고 · 다리가 벌어지고 · 얼굴이 카메라를 향함 | 자세를 문장으로 지시하지 않고 T포즈 참조 이미지에 넣은 뒤 "유지하라" 로 |
| WHAM (눕기 · 넘어지기) | 누운 몸과 선 모습이 겹치지 않는 시점 | 참조 이미지 + 16:9 옆모습 · 고정 카메라 |
| G4 발 쓸기 | 접지한 발이 몸 아래로 뒤로 쓸림 | "exactly like running on a moving treadmill belt" (5절 사례) |

규칙마다의 근거 사례와 날짜(예: 다리를 묶는 문구를 넣지 않는다, 안전 필터에 막히면 표현을 바꾸고 기록한다)는 RUNBOOK 0-A 표에 있다.

## 2. 모델

| 모델 | ID | 쓴 기간 | 출력(기록 값) | 비고 |
|---|---|---|---|---|
| Veo 3.1 | `veo-3.1-generate-preview` | ~2026-10-22 | 192프레임 · 24fps · 1080p (8초) | 일부 구간에서 사용 |
| Veo 3.1 Fast | `veo-3.1-fast-generate-preview` | ~2026-10-22 | 〃 | 주로 사용 |
| Gemini Omni Flash | `gemini-omni-1.1-flash` | 2026-10-26~ | 240프레임 · 24fps · 1080p (10초) | 현행 |

- **모델 선정.** Google AI Studio 에서 영상 생성 모델을 비교해 골랐다(기록 출처: 사용자 제공 — 레포에 비교 기록은 없다).
- **전환.** Veo 3.1 Preview 가 2026-10-22 Gemini API 에서 종료돼 2026-10-26 Gemini Omni Flash 로 옮겼다(RUNBOOK 0-A · PROJECT_STATUS 10/26 항목).

### 모델별 요청 형식 (`scripts/gen_veo_batch.py`)

| | Veo 3.1 / Fast | Gemini Omni Flash |
|---|---|---|
| 호출 | `google-genai` SDK 의 영상 생성 호출 | Interactions API(REST) — 설치된 SDK 1.47.0 에 없어 직접 부른다 |
| 길이 | `--duration` 4 · 6 · 8초 | 길이 파라미터 없음(미지정 = 10초) |
| 방식 | `first_frame`(시작 프레임) · `reference`(참조 이미지) | `first_frame` → `image_to_video`, `reference` → `reference_to_video` |
| 프롬프트 한도 | — | 텍스트 입력 1,024토큰(`--count-tokens` 로 사전 측정) |

### 요청 상한 · 멈춤

- `--daily-cap N` — 이번 실행에서 접수된 생성 요청이 N 건이면 남은 편을 보내지 않고 `DAILY_CAP_REACHED` 로 정상 종료한다(재시도도 1건으로 센다).
- 429 는 기다렸다 다시 보낸다(`--max-429-waits`, 기본 5회). 메시지에 "quota" 가 든 429 는 일일 한도 소진으로 보고 `QUOTA_STOP` 으로 멈춘다(종료 코드 4).
- 인증 · 과금 · 등급 오류(401 · 402 · 403 등)는 다음 편도 똑같이 실패하므로 `FATAL_STOP` 으로 즉시 멈춘다(종료 코드 2).
- 안전 필터 차단 · 일반 오류는 기록하고 다음 편으로 넘어간다. 오류는 1회만 재시도하고 차단은 재시도하지 않는다.
- 요청이 접수된 뒤 폴링 · 다운로드가 실패하면 재생성하지 않는다(서버에서 완성돼 과금될 수 있다) — operation 이름을 기록에 남긴다.

## 3. 일괄 생성 스크립트 사용법

맥북에서 돈다(GPU 불필요). 의존성은 `scripts/requirements-veo.txt`. API 키는 레포 루트 `.env` 의 `GEMINI_API_KEY` 에서 읽고 출력 · 기록에 쓰지 않는다.

```bash
PY=~/.venvs/veo-batch/bin/python
X=<프롬프트 엑셀>      # 시트 prompts
R=<참조 이미지 폴더>

$PY scripts/gen_veo_batch.py --xlsx $X --refs $R --count-tokens                    # 프롬프트 토큰 수만 (무과금)
$PY scripts/gen_veo_batch.py --xlsx $X --refs $R --model omni --dry-run            # 요청 설정표만 (아무것도 쓰지 않는다)
$PY scripts/gen_veo_batch.py --xlsx $X --refs $R --model omni --ids walker_idle    # 생성
$PY scripts/gen_veo_batch.py --xlsx $X --refs $R --model omni --mode reference --ids walker_roar
```

| 옵션 | 뜻 |
|---|---|
| `--xlsx` · `--refs` | 프롬프트 엑셀 · 참조 이미지 폴더 (필수) |
| `--out` | 출력 폴더 (기본 `~/data/00_raw`) |
| `--model` | `std` · `fast`(Veo, 2026-10-22 종료) · `omni` — 생성 시 필수 |
| `--mode` | `first_frame`(기본) · `reference` |
| `--ids` | 쉼표로 구분한 id. 생략하면 엑셀 전체 |
| `--resolution` · `--aspect` · `--duration` | `720p`/`1080p` · `auto`/`9:16`/`16:9` · 4/6/8초(Veo) |
| `--concurrency` · `--poll` · `--timeout` | 동시 요청 수 · 폴링 간격 · 편당 대기 한도 |
| `--max-429-waits` · `--daily-cap` | 편당 429 대기 한도 · 실행당 요청 수 한도 |
| `--dry-run` · `--count-tokens` · `--token-model` | 무과금 사전 점검 |

출력(편마다):

- `<id>__<모델>-<방식>.mp4` — 예: `walker_idle__fast-ff.mp4` (모델 태그 `std` · `fast` · `omni`, 방식 태그 `ff` · `ref`)
- `<id>__<모델>-<방식>.params.json` — 프롬프트 전문 · 모델 · 방식 · 요청 설정 · 입력 파일 해시 · operation · 결과 · **G0 실측**

이어하기: mp4 와 성공 기록이 함께 있으면 건너뛴다. mp4 만 있고 기록이 없거나 기록된 프롬프트가 이번 엑셀과 다르면 **멈춘다**(기존 파일을 덮어쓰지 않는다).
종료 코드는 0 정상 · 1 인자 오류 · 2 즉시 중단 · 3 토큰 한도 초과 · 4 일일 한도 소진. 전체 동작 규칙은 스크립트 독스트링이 원본이다.

Pod 에 올릴 때는 `00_raw/<id>.mp4` 이름이어야 한다 — 맥 파일명(`__omni-ff`)으로 올리면 S2 뒤 "산출물 없음" 으로 실패한다(PROJECT_STATUS 11/23 항목).

## 4. G0 측정과 사람의 평가

- **G0 (자동).** 내려받은 직후 ffprobe 로 프레임 수 · fps · 해상도 · 길이 · 오디오 유무를 재서 `params.json` 에 남긴다. 판정 기준은
  오케스트레이터의 `probe_input` 과 같은 코드다(기준을 한 곳에 둔다).
- **동작 평가 · 영상 선택 (사람).** 동작이 사양에 맞는지, 뒤 단계가 처리할 수 있는지 보고 프롬프트를 고치거나 최종 영상을 고른다.
  수치로 볼 수 있는 것(발 쓸기 등)은 파이프라인을 돌린 뒤 G4 가 잰다.

## 5. 프롬프트 수정 사례 — listener 달리기

게임팀 피드백 "listener run 이 바닥을 미끄러지는 듯"(2026-10-19). 접지 중 발이 몸 아래로 쓸리는 속도(신장/초)로 재 보니
무릎만 드는 제자리걸음이었다. "미끄러지지 않게" 라는 문장을 빼고, 발이 닿아 있는 동안의 움직임을 직접 적었다.
모델 · 참조 이미지는 같다(Veo 3.1 Fast, 시작 프레임 방식).

수정 전 (`listener_run_04b`, 발췌):

```text
… on every step the leading knee drives forward and up and the trailing leg pushes far back …
every foot planting firmly with no sliding …
the feet lift and land on the same patch of floor …
```

수정 후 (`listener_run_05`, 발췌):

```text
… The knees lift only to a normal running height, never high …
Each foot touches down just in front of the body and, while it is on the ground, is pushed straight back
underneath the hips and out behind the body before it lifts again, exactly like running on a moving treadmill belt …
```

| 클립 | 왼발 | 오른발 | G4 발 쓸기 기준(−0.5 이하) |
|---|---|---|---|
| 수정 전 `run_04b` | −0.003 | −0.051 | 미달 |
| 수정 후 `run_05` | −0.549 | −0.469 | 왼발 충족 · 오른발 경계값 미달 |

- 수정 후에도 오른발은 기준에 못 미쳤다. 자동 합격이 아니라 **사용자 예외 승인**으로 굽고 느린 이동용(`run_slow`)으로 썼다.
  빠른 이동용(`run`)은 stalker `run_fwd` 의 동작을 listener 리그에 구운 이식판(−0.82 / −0.79)이다(PROJECT_STATUS 10/19 · 10/21 항목).
- 같은 문장을 stalker 에 넣으면 달리기 쓸기가 −0.261 → −0.573 으로 커지지만 시트의 "두 손 가슴 높이" 자세를 덮었고,
  걷기는 −0.079 → −0.145 로 미달이었다(RUNBOOK 0-A 표). 동작별로 접지 수치와 자세를 함께 보고 정한다.
- 전후 영상은 공개 페이지 <https://chaeee01.github.io/Video2UnityAvatar-Pipeline/#prompt> 에 있다.

## 6. 생성 결과 · 비용 · 제약

| 항목 | 값 | 기준 |
|---|---|---|
| 생성 성공률 | 전체 158/170 = 92.9% · 11월 40/40 | `params.json` 의 시도 기준 (PROJECT_STATUS 11/23 항목) |
| 영상 단가 — Omni | 편당 약 $1.52 (10초, 출력 86,880토큰 · $17.50/M토큰) | 2026-11 조회한 공식 가격 |
| 영상 단가 — Veo | Veo 3.1 Fast $0.10/초 · Veo 3.1 $0.40/초 (8초 기준 편당 $0.80 — Fast) | 〃 |
| 학교 좀비 2종 생성 | 22편 · 23회 시도 · 약 $35.19 | 2026-11-23, 요약본 단가 기준 |

제약:

- Omni 는 길이 파라미터가 없어 10초로만 만든다. 시작 프레임 고정은 프롬프트 문구에 기댄다.
- 모델이 지시를 따르지 않는 경우가 있다(같은 방향 지시가 캐릭터마다 반대로 나옴). 프롬프트만으로 통제하지 않고 생성 뒤 수치로 판정해 거른다.
- 참조 방식이 서 있기만 하면 검증된 문장 "The very first frame is already the same wide full-body shot as the reference image" 를 더한다(RUNBOOK 0-A).
- 안전 필터에 막히면 표현을 바꾸고 납품 메모에 남긴다.
- 영상 생성 시간은 파이프라인 실측(영상 → FBX 364초 등)에 포함하지 않는다.
