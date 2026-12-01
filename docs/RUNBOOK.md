# RUNBOOK — 영상 1편 → Unity 에셋

좀비 영상 한 편을 넣어 Unity에서 재생되는 애니메이션 에셋을 얻기까지의 실행 절차서.
2~7절은 단계를 사람이 직접 밟는 순서이고, 같은 순서를 `scripts/orchestrate.py` 가 자동 실행 ·
자동 판정한다(2026-10-11~, [1.5절](#15-원커맨드-실행--orchestratepy)). 단계별 절은 오케스트레이터가
멈췄을 때 어디서 무엇을 확인할지의 근거이기도 하다. 설계 배경은 [PROJECT_STATUS.md](PROJECT_STATUS.md),
일정은 [ROADMAP.md](ROADMAP.md) 참조.

**소요 시간 기준** — 2026-11-21 한 서버(RunPod RTX 4090, v3 이미지)에서 명령 하나로 실행한 벽시계 실측(PROJECT_STATUS 11/21):

| 실행 | 벽시계 | 단계 시간(초) |
|---|---|---|
| 외형 트랙 walker_walk_02(192프레임) 1회 | 364초 | S2 28.7 · S5 32.1 · S3 210.5 · 5-4 16.8 · 5-4b 58.7 · 나머지 단계 각 6초 이하 |
| 〃 2회 | 481초 | S3 326.4 |
| 〃 3회 | 438초 | S3 276.0 (다른 단계는 기록 없음) |
| 동작 트랙 listener_hit_01_v2(240프레임) | 117 · 118초 | S2 37.1 · S5 35.7 · BAKE 7.5 · G4 27.7 |

Pod 기동 · Unity 반입: 측정 없음. 처음 따라 해 보는 사람은 [QUICKSTART.md](QUICKSTART.md) 부터.

**전제**: RunPod 계정, Network Volume `pipeline-vol`(250GB,
EU-RO-1), SMPL/SMPLify 계정 인증 완료. 이미지 Pod(1-A)을 쓰려면 GHCR 비공개 패키지 읽기 권한도 필요하다.
영상 1편 → FBX 는 Pod 하나에서 **명령 하나**로 돈다(1.5절 — GPU 구간과 Blender 구간을 이어서, 오케스트레이터가 구간 경계에서
그 Pod 의 Blender 실행 가능 여부를 판정). 맥북(Blender 4.5 LTS, Unity)은 재생 영상 검수와 Unity 반입에 쓰고,
Pod 에서 GPU 구간만 돌린 뒤 맥북 Blender 로 이어받는 방식(7절 회수 → `--resume`)도 그대로 된다.

---

## 0. 입력 조건 (G0/G1 수동 적용)

영상을 고르는 단계. 여기서 거른 만큼 뒤 단계가 편해진다.

| 항목 | 조건 | 근거 |
|---|---|---|
| 길이 | 90프레임(3초)-600프레임 | WHAM 추적 안정성 / 처리 시간 |
| fps | 24fps | 동작 재생 기준 (`docs/CONVENTIONS.md` 7절 표준, 소싱 4종 실측치) |
| 해상도 | 720p 이상 | 마스크·메쉬 품질 |
| 인물 | 1명, 컷 전환 없음 | SAM2 단일 객체 추적 전제 |
| 크기 | 인물 bbox 높이 256px 이상, 발끝까지 프레임 안 | WHAM 관절 추정 |
| 가림 | 30% 미만 | 〃 |
| 카메라 | 고정 (DPVO 미설치, `--estimate_local_only`) | 카메라 이동 시 추가 설치 필요 |

**키프레임 조건 (TRELLIS용)** — 클립 안에 아래를 만족하는 프레임이 1장 이상 있어야 한다:
전신, 모션블러 없음, **팔이 몸통에서 떨어진 자세**, **다리가 벌어진 자세**,
**얼굴이 카메라를 향함**, 정면-3/4 측면.

> **얼굴 정면과 다리 벌어짐은 2026-10-01 에 추가된 조항이다.** 둘 다 char_shuffle 실패에서
> 나왔다. 자동 선정된 키프레임 f60 은 **고개를 깊이 숙여 머리카락이 얼굴을 덮었고**
> (TRELLIS 가 그 상태를 충실히 재현했다 — 해상도 문제가 아니었다), **다리 간격이 0px** 로
> 붙어 있어 메쉬에서 두 다리가 융합됐다. 같은 영상의 f6 은 T포즈에 다리 간격 168px,
> 얼굴 정면이었다. **조건은 클립 전체가 아니라 키프레임 1장에 걸린다** — 영상이 조건을
> 만족해도 그 프레임을 고르지 못하면 소용이 없다.

> 팔 벌린 자세는 취향이 아니라 요건이다. 팔이 몸통에 붙어 있으면 3단계 웨이트 전이에서
> 팔-몸통 근접부 웨이트가 번진다.
>
> **웨이트 전이에 부위 제약이 들어간 뒤에도(2026-10-12) 이 조건은 그대로 필요하다.** 제약은
> "떨어져 있는 메쉬에 웨이트가 잘못 붙은 것" 만 고친다. 팔을 내린 키프레임에서는 TRELLIS 가
> 손과 허벅지를 **메쉬로 이어 버리고**, 붙은 메쉬는 어디에 경계를 그어도 그 자리가 늘어난다.
> 실측 — 같은 영상의 f138(팔이 떨어짐)은 제약으로 ⑤ 엣지가 561 → **0** 이 됐지만, f18(양팔을
> 내림)은 1,628 → **737** 이 남았고 왼손 옆의 판자가 그대로였다. 팔 본체(54,828정점)와 다리
> 본체(110,401정점)가 엣지 361개로 직접 맞닿아 있었다.

### 확인 포인트
- `ffprobe <video>`로 fps·해상도·길이를 **실측**한다. 표기와 다를 수 있다.
- 방위각 45° 이상 차이 나는 양질 프레임이 2장 이상이면 TRELLIS 다중 뷰 경로를 쓸 수 있다.

### 흔한 실패
- **fps를 표기만 믿음** — 테스트 클립 `zombie_sample1.mp4`는 30fps인 줄 알았으나 실측 24fps였다.
  뒤 단계의 프레임 번호 계산이 전부 어긋난다.
- **69프레임짜리로 진행** — 현재 테스트 클립은 90프레임 기준 미달이다. 검증용으로는 쓰되
  실제 에셋 제작에는 5-10초 클립을 새로 구한다.

### 0-A. 영상 생성 규칙 (2026-11-22 정리)

**영상 생성은 파이프라인 밖의 일이다** — G0 불합격 안내("영상 재소싱·재생성은 파이프라인 밖의 일이다")와 같은 입장이다.
아래는 PROJECT_STATUS 에 남은 생성 규칙과 그 근거 사례다. 프롬프트 시트 원문과 요청 기록은 이 레포에 싣지 않는다. 스크립트 사용법 · 수정 사례는 [VIDEO_GENERATION.md](VIDEO_GENERATION.md).

**모델 · 설정 (기록 값).** 2026-10-26 부터 Gemini Omni Flash(`gemini-omni-1.1-flash`) — 240프레임 · 24fps · 1080p, 편당 약 $1.52.
Veo 3.1 Preview 가 10/22 Gemini API 에서 종료돼 옮겼다(10/26). 그 전 Veo 로 만든 8편은 192프레임 · 24fps · 1080p · 고정 카메라 ·
회색 배경 · 1명이었다(10/11). 생성 스크립트는 `scripts/gen_veo_batch.py`(11/23 main 머지) — 방식은 `--mode`(기본 `first_frame` 시작 프레임 · `reference` 참조)로 고르고
편마다 쓴 방식은 파일 이름 태그(`ff` · `ref`)와 `params.json` 에 남는다. 아래 표는 규칙마다 기록된 방식만 적는다.

| 규칙 | 근거 사례 | 기록 |
|---|---|---|
| **외형** — 신규 캐릭터는 **T포즈 참조 이미지**로 만든다 | player · lurker · oiler: ⑤ 엣지 seed 6판 · 채택 3판 모두 0, 동작 15편 중 14편의 팔 쪽 엣지 0~3(이전 리그 861~1,068) | 10/15 |
| 외형 — 자세는 프롬프트가 아니라 **참조 이미지에** 넣고 "이 자세를 유지하라" 로 | "팔을 들고 유지하라" 프롬프트는 T포즈로 손이 화면 밖 · 들었다 내림 · 참조 모드에서 팔이 내려감 — 팔을 든 참조 이미지 + 유지 프롬프트는 192프레임 내내 유지 | 10/12 |
| 외형 — 팔을 37~45° 로 내린 참조는 답이 아니다 | ⑤ 엣지가 각도에 비단조(29° 705 · 37° 1,048 · 52° 469 · 55° 593), 팔을 드는 동작에서 더 나빠짐 | 10/15 |
| 외형 — 키프레임이 될 프레임에 팔이 몸통에서 떨어지고 · 다리가 벌어지고 · 얼굴이 카메라를 향해야 한다(0절) | char_shuffle f60: 고개를 숙여 얼굴이 가리고 다리 간격 0px → 메쉬에서 두 다리 융합 | 10/01 |
| **동작** — 눕기 · 넘어지기는 **참조 이미지 + 16:9 옆모습 · 고정 카메라**, get_up 은 fall_back 마지막 프레임에서 시작 | 정면 fall_back: 누운 몸과 선 모습이 겹쳐 WHAM 이 누운 자세를 못 잡음(최대 27°) | 10/26 |
| 동작 — 참조 방식(`reference_to_video`)이 서 있기만 하면 검증된 first_frame 문장 "The very first frame is already the same wide full-body shot as the reference image" 를 한 줄 더한다 | 시트 원문으로도, 동작 명시 문장을 넣어도 10초 내내 서 있었다(2회). 3/4 뷰 · 이미 걷는 중 시작은 이 문장으로도 미충족 | 11/02 |
| 동작 — 달리기에 "디딘 발이 러닝머신 벨트처럼 뒤로 쓸려 간다" 는 문장(G4 발 쓸기) | listener run 쓸기 −0.003 / −0.051(게임에서 미끄러짐) → 러닝머신 쓸기를 지시한 run_05 −0.549 / −0.469. stalker run −0.261 → −0.573 이지만 시트의 "두 손 가슴 높이" 자세를 덮었고, walk 는 −0.079 → −0.145 로 미달 | 10/19~21 · 11/02 |
| 동작 — 다리를 묶는 문구("knees barely bending" · "short strides" · "no airborne moment")를 넣지 않는다 | 엉덩이 스윙이 stalker 의 절반 이하 — 문구를 바꾸자 walker 19° → 42°, listener 16° → 60° | 10/17 |
| 동작 — 안전 필터에 막히면 표현을 바꾸고 납품 메모에 남긴다 | "보이지 않는 충격으로 넘어짐" · stalker 의 "corpse" 차단 | 10/26 |

## 1. Pod 준비

Pod 은 두 가지로 띄운다. **기본은 1-A 이미지 Pod** — 환경 3종(sam2 · trellis2 · wham)을 볼륨 아카이브
그대로 이미지로 굳혀 GHCR 에 올렸다(2026-11-05 Pod 검증: S2 마스크 · S5 pkl 완전 일치, S3 정점 일치). v2(11/06~07)는
sshd 직접 접속과 세 환경 통합 이미지를 더해, 원커맨드 Pod 구간도 이미지 Pod 하나에서 돈다(11/07 검증).
**1-B 볼륨 Pod** 는 볼륨에 직접 설치된 환경을 쓰는 원래 방식으로, 환경 아카이브(8절) · 디버깅에 쓴다. 어느 쪽이든 GPU 는 **RTX 4090**, 리전은 볼륨과 같은 **EU-RO-1** 이다.

### 1-A. 이미지 Pod (기본)

1. **템플릿** (RunPod → Templates). **기본은 v3 통합 이미지 하나**다 — 환경 3종과 Blender 4.5 LTS 가 다 들어 있어
   영상 1편 → FBX 를 한 Pod 에서 명령 하나로 끝낸다(2026-11-21 관통 검증 — 외형 트랙 · 동작 트랙, PROJECT_STATUS 11/21).

   | 이미지 | 태그 | 내용 |
   |---|---|---|
   | **`ghcr.io/chaeee01/v2ua-all`** | **`v3-20261121-d160513`** | v2 + Blender 4.5.12 LTS(`/opt`, `ENV BLENDER`) · apt python3-numpy · python3-joblib · libsm6 · libice6 · SSH 세션에 `BLENDER` 전달(`docker/Dockerfile.blender`) |
   | `ghcr.io/chaeee01/v2ua-all` | `v2-20261107-0aa8002` | sam2(→sam2v) · trellis2 · wham + sshd · rsync · `/start.sh` (압축 21.3GB) — Blender 없음 |
   | `ghcr.io/chaeee01/v2ua-{sam2v,trellis2,wham}` | `v2-20261106-5097849` | 환경 하나씩 + sshd (단독 대조 · 가벼운 Pod 용) |
   | 같은 이름 (v1) | `20260929-2b90b9f` · `20261008-75fbf01` · `20261008-2b54f77` | sshd 없음 — 아래 v1 주의 |

   - **Container Registry Credentials**: GHCR 사용자 + **`read:packages` 권한만 가진 PAT**.
     비공개 패키지라 없으면 이미지를 받지 못한다.
   - **Start Command**: **비운다**(v2). 이미지 CMD `/start.sh` 가 sshd 를 띄우고 대기까지 한다.
   - **Environment Variables**: **`PUBLIC_KEY`** = 맥의 `~/.ssh/id_ed25519.pub` 내용. 없으면 sshd 없이 대기만 한다.
   - **Expose TCP Ports**: **`22`**.
   - **Volume Mount Path**: **`/vol`**. 이미지의 `/workspace`(환경 · 레포 · 체크포인트)와 겹치지 않게 한다.
   - *v1 이미지를 쓸 때만*: Start Command `bash -c "sleep infinity"` 필요(이미지 CMD `bash` 는 곧바로 끝나 Pod 이 죽는다,
     2026-11-05), 접속은 프록시 SSH(PTY 전용, scp 불가)뿐.
2. **배포**: Storage → `pipeline-vol` → 해당 템플릿으로 Deploy.
3. **볼륨에서 이어 붙일 것** — 이미지에 넣을 수 없거나 넣지 않은 것은 이 셋뿐이다:
   - **SMPL 계열 3개 (wham)** — 라이선스상 재배포 불가라 이미지에서 뺐다. 볼륨에서 이미지 경로로 링크한다(빠뜨리면 S5 가 `Path dataset/body_models/smpl/ does not exist` 로 실패한다 — `--from` 이면 산출물을 옮긴 뒤 실패, 2026-12-01 Pod):

     ```bash
     B=/workspace/repos/WHAM/dataset/body_models
     for f in smpl smplx2smpl.pkl smpl_mean_params.npz; do ln -s /vol/repos/WHAM/dataset/body_models/$f $B/$f; done
     ```
   - **HF 모델 캐시 (trellis2, 약 27GB)** — `ln -s /vol/.cache /workspace/.cache` (재다운로드 없음).
   - **입출력 데이터** — `PIPELINE_VOL=/vol PIPELINE_ENV_ROOT=/workspace` 로 실행해 `/vol/data` · `/vol/logs` 를 쓰고
     환경 · 레포는 이미지 것을 쓴다(1.5절 "루트").

   체크포인트는 여기 들지 않는다 — **wham 체크포인트(hmr2a · vitpose 등)는 이미지 안에 있고**, sam2 도
   11/05 검증에서 `/vol` 참조 0 으로 돌았다.
4. **접속 (v2)**: 콘솔의 "SSH over exposed TCP" 주소 · 포트로 직접 — `ssh -p <포트> root@<IP> -i ~/.ssh/id_ed25519`.
   비대화형 명령(`ssh … 'cmd'`)에도 PATH · `MAMBA_ROOT_PREFIX` · `RUNPOD_*` · `PIPELINE_*` 가 들어온다(`/start.sh` 가
   `~/.ssh/environment` · `/etc/rp_environment` 에 적는다). 호스트 키는 Pod 마다 새로 생긴다(이미지에 굽지 않음).
   회수 · 반입은 **`rsync -rt`** — `/vol`(MooseFS)은 chown 이 안 돼 `rsync -a` 는 파일을 옮기고도 종료 코드 23 을 낸다.
5. 환경 이름은 파이프라인과 같다 — `micromamba run -n sam2` (sam2v 이미지는 `sam2 → sam2v` 별칭이 들어 있다).
6. **Blender 구간도 이 Pod 에서 (명령 하나)** — 오케스트레이터는 Pod 구간이 끝나면 `BLENDER` 를 실제로 띄워 보고(1.5절 "구간 경계")
   실행할 수 있으면 리깅 · FBX 까지 이어서 돈다. **v3 이미지는 갖출 것이 없다** — `BLENDER` · numpy · joblib · libSM · libICE 가
   이미지에 들어 있다. 캐릭터 설정(5-4b · 동작 트랙)은 그 기계의 `$PIPELINE_VOL/data/06_rig/<캐릭터>/` 에서 읽는다 — Pod 에서
   돌리면 `/vol/data/06_rig`.

   *보조 — Blender 가 없는 v2 이미지로 띄웠을 때*만 2026-11-20 시험 절차대로 갖춘다(PROJECT_STATUS 11/20 항목):
   - Blender 4.5 LTS 리눅스판(`blender-4.5.12-linux-x64.tar.xz`)을 볼륨 `/vol/opt/` 에 풀어 둔다(볼륨에 남으므로 한 번).
     이미지에 curl · wget · xz 가 없어 python3 표준 라이브러리(urllib · tarfile)로 받고 푼다.
   - Pod 마다: `apt-get install -y --no-install-recommends python3-numpy python3-joblib libsm6 libice6`
     (libSM · libICE 가 없으면 Blender 가 127 로 죽는다).
   - `BLENDER=/vol/opt/blender-4.5.12-linux-x64/blender` 로 실행한다.
   Blender 를 갖추지 않으면 Pod 구간 뒤에서 종료 코드 2 로 멈추고, 맥북으로 회수해 이어받으면 된다.

#### 확인 포인트 (1-A)
- 파이프라인 레포는 볼륨의 `/vol/repos/Video2UnityAvatar-Pipeline` 에서 부른다(11/05 검증도 이 경로).
  main 최신 확인은 1-B 확인 포인트와 같다.
- `setup_<env>.sh --check` 와 `scripts/restore_probe.py` — 적재 모듈이 이미지 안에서 오는지(`/vol` 참조 0).
- wham: `ls -la /workspace/repos/WHAM/dataset/body_models` 에 SMPL 링크 3개가 보이는지.
- **원커맨드(2026-11-07 검증)**: 통합 이미지 Pod 에서 `PIPELINE_VOL=/vol PIPELINE_ENV_ROOT=/workspace python3
  scripts/orchestrate.py --video … --name …` 로 Pod 구간 전체(G0 → S2 → S5 → G1a → S3 → 5-1)가 돈다. 단독 이미지에서는
  다음 단계의 환경이 없으면 종료 코드 2 로 멈추고 어느 이미지에서 이어받을지 알린다 — run 폴더가 `/vol` 에 있어 다른
  이미지 Pod 에서 `--resume` 하면 이어진다(같은 날 재현).
- **통합 이미지의 libnvrtc**: wham 용 `/usr/local/lib/libnvrtc.so`(cu11.2) 링크가 이미지 전체에 걸리지만, sam2 · trellis2 는
  각자의 `libnvrtc.so.12` 만 적재한다(GPU 에서 cuDNN conv · NVRTC JIT 뒤 `/proc/self/maps` 확인, 11/07). wham 환경은
  NVRTC JIT 이 sm_89 에서 컴파일 오류 — 환경 자체의 조합이고 WHAM 파이프라인은 쓰지 않는다.
- wham 이미지에는 `repos/WHAM/third-party/ViTPose/tests/data/smpl/smpl_mean_params.npz`(ViTPose 공개 레포의 시험 데이터)가
  있다 — 비공개 레지스트리 전제로 유지(`docker/build_env_images.sh` 주석), **이미지 공개 전환 시 재검토**.

### 1-B. 볼륨 Pod (보조 — 아카이브 · 디버깅)

1. RunPod → **Storage** → `pipeline-vol` → **Deploy**. 볼륨에서 배포해야 `/workspace`가 붙는다.
   (Pods 메뉴에서 새로 만들면 볼륨이 연결되지 않는다.)
2. GPU 선택: **RTX 4090** ($0.69/hr) 기본. 리전은 볼륨과 같은 **EU-RO-1** 고정 — 다른 리전은
   애초에 이 볼륨을 붙일 수 없다. VRAM 24GB면 SAM2·WHAM 모두 충분하고, 더 큰 카드는 낭비다.
3. SSH(Direct TCP)로 접속하고 VSCode Remote-SSH를 붙인다.
4. 환경 활성화 — 단계마다 **다른 환경**을 쓴다:

```bash
export MAMBA_ROOT_PREFIX=/workspace/micromamba
eval "$(/workspace/micromamba/bin/micromamba shell hook -s bash)"

micromamba activate sam2      # 2단계 (python 3.10, torch cu121)
micromamba activate trellis   # 3단계 (python 3.10, torch 2.4.0+cu121, CUDA 툴체인 내장)
micromamba activate wham      # 4·5단계 (python 3.9, torch 2.0.0+cu118)
```

레포 의존성이 충돌(torch 1.11-2.5, CUDA 11.3-12.4)해서 단일 환경으로 합칠 수 없다.
환경 분리는 우회가 아니라 확정된 원칙이다.

#### 확인 포인트 (1-B)
- **레포를 main 최신으로 맞춘다.** Pod 은 지난 세션의 브랜치에 그대로 남아 있고, 원격에서
  지운 브랜치도 유령으로 살아 있다. 2026-09-10 에 구버전 레포로 배치를 돌려 `params.json` 의
  정점·면 수가 `to_glb` 이전 값으로 기록됐고, 9/15 에도 삭제된 `feature/trellis2` 에 체크아웃된
  채 main 보다 9 커밋 뒤처져 있었다.

  ```bash
  cd /workspace/repos/Video2UnityAvatar-Pipeline
  git status --porcelain          # 비어 있어야 한다
  git checkout main && git pull --ff-only
  git rev-parse --short HEAD; git branch --show-current
  ```

  브랜치와 HEAD 를 **찍어서 눈으로 확인**한다. 작업 브랜치가 필요하면 `git fetch` 후 체크아웃한다.
- `ls /workspace/repos` → `WHAM`, `sam2`, `TRELLIS`가 보이면 볼륨이 제대로 붙은 것이다.
- `python -c "import torch; print(torch.cuda.is_available(), torch.__version__)"` → `True`.
- 볼륨은 Pod을 지워도 유지된다(검증 완료). 환경을 다시 만들 필요 없다.
- **큰 파일을 쓰기 전에 볼륨 사용량을 잰다.** `df` 로는 알 수 없다 — `/workspace` 는 공유
  스토리지 풀이라 `df` 가 풀 전체(2.2P 중 523T 여유)를 보여 주고, **볼륨 쿼터는 따로 걸려
  있다.** 쿼터 조회 도구도 Pod 안에 없다. 사용량을 직접 더해 콘솔의 볼륨 크기와 견준다:

  ```bash
  du -sh /workspace/archives /workspace/micromamba /workspace/.cache \
         /workspace/repos /workspace/data /workspace/logs      # 약 100초
  ```

  2026-10-08 기준 합계 약 **139GB** (micromamba 74 · .cache 27 · archives 22 · repos 14 · data 1).
  볼륨은 **250GB** 이므로 여유는 약 **110GB** 다. (10/8 에 쿼터에 걸렸을 때는 150GB 였고
  148GB 근처에서 쓰기가 막혔다. 그 뒤 250GB 로 증설했다.) **수 GB 이상을 쓰는 작업
  (아카이브, 새 환경, 모델 내려받기)은 쓰기 전에 이 합계와 쓸 양을 더해 본다.**

### 흔한 실패 (공통)
- **이미지 Pod 가 바로 죽음 (1-A)** — 템플릿에 Start Command `bash -c "sleep infinity"` 가 없다.
- **이미지를 못 받음 (1-A)** — 템플릿에 GHCR 자격증명(`read:packages` PAT)이 없거나 만료됐다.
- **포트 혼동** — Jupyter 포트(8888)는 **브라우저 프록시 전용**이다. `ssh`·`scp`는 RunPod 콘솔의
  **"SSH over exposed TCP"** 에 표시된 포트를 써야 한다. 8888로 `scp`하면 `Connection refused`가 난다.
  포트와 IP는 Pod을 재배포할 때마다 바뀌므로 접속 전 콘솔에서 다시 확인한다.
- **환경 혼동** — `wham` 환경에서 `run_sam2.py`를 돌리면 torch 버전이 맞지 않아 죽는다.
  프롬프트의 환경 이름을 확인하는 습관을 들인다.
- **레포를 볼륨 밖에 clone** — `cd /workspace/repos` 없이 clone하면 `/root` 아래로 들어간다.
  `/workspace` 밖은 Pod을 Terminate하면 **사라진다**. 레포는 항상
  `/workspace/repos/Video2UnityAvatar-Pipeline`에 둔다.
- **Stop으로 두기** — Stop은 스토리지가 2배로 과금된다. 작업이 끝나면 반드시 **Terminate**.
- **쿼터 초과 (`Disk quota exceeded`)** — 볼륨이 차면 **쓰기만** 실패하고 읽기는 된다. 그래서
  증상이 엉뚱한 곳에서 나타난다. 2026-10-08 에 아카이브를 만들다 쿼터를 채웠을 때: tar 작업은
  **실패 메시지도 못 남기고 사라졌고**(로그에 쓸 수 없으므로), 같은 시각에 돌던 S3 는 GLB
  내보내기의 UV 전개(xatlas)에서 18분간 멈춘 것처럼 보였으며, `scp` 는 `close remote: Failure`
  를 냈다. 작은 파일은 써지기도 해서 `echo x > file` 로는 확인되지 않는다 — 50MB 를 써 본다:
  `dd if=/dev/zero of=/workspace/logs/_q bs=1M count=50 && rm /workspace/logs/_q`.
  쿼터를 풀고 S3 를 단독으로 다시 돌리니 같은 메쉬가 43초에 끝났다(1536 의 문제가 아니었다).
- **백그라운드 로그가 비어 있음** — `nohup python … > log` 는 stdout 이 블록 버퍼링돼
  프로세스가 끝날 때까지 로그가 비어 있다. 진행을 볼 수 없다. **`PYTHONUNBUFFERED=1`**
  을 붙이거나 `python -u` 로 돌린다 (2026-09-30 E2E 에서 겪음).

---

## 1.5. 원커맨드 실행 — orchestrate.py

2~5절을 한 명령으로 잇는다. 설계는 [ORCHESTRATOR_DESIGN.md](ORCHESTRATOR_DESIGN.md), 사용법은 스크립트 독스트링이 원본이다.
단계는 GPU 구간(pod — G0 → S2 → S5 → G1a → S3 → 5-1)과 Blender 구간(mac — 5-2 → … → FBX)으로 나뉘고, **Blender 를 실행할 수
있는 Pod 이면 한 명령으로 두 구간을 이어서 돈다**. 완료 마커로 이어받으므로 두 구간을 다른 기계에서 돌려도 된다.

```bash
# 명령 하나 — 1-A v3 통합 이미지 Pod(PIPELINE_VOL=/vol PIPELINE_ENV_ROOT=/workspace, 아래 "루트"). v2 이미지면 BLENDER=<경로> 를 앞에(1-A 6)
python3 scripts/orchestrate.py --video /vol/data/00_raw/<샘플>.mp4 --name <샘플>

# 두 기계로 나눌 때 — Pod 에서 GPU 구간(Blender 가 없으면 경계에서 종료 코드 2), run 폴더 · 산출물 회수(7절) 뒤 맥북에서
python3 scripts/orchestrate.py --name <샘플> --resume
```

**구간 경계** — pod → mac 경계(그리고 mac 구간에서 시작할 때)에서 `BLENDER`(기본 맥 경로
`/Applications/Blender4.5.app/Contents/MacOS/Blender`)를 `--background --factory-startup` 으로 실제로 띄워 glTF · FBX 애드온을
읽어 보고, 이 인터프리터에 numpy · joblib 이 있는지 본다. 모두 되면 `[계속]` 으로 이어 돌고, 아니면 종료 코드 2 로 멈추며 사유와
두 갈래(이 기계에 Blender 를 갖춰 `--resume` / 회수해서 다른 기계에서 `--resume`)를 출력한다. `--section pod` 를 주면 판정 없이
경계에서 멈춘다(2026-11-21~, 코드 `b557f8b`).

| 옵션 | 뜻 |
|---|---|
| `--dry-run` | 실행할 명령과 분기만 출력한다 (파이프라인 단계는 실행하지 않는다). 단 Blender 구간 판정(pod → mac 경계, 또는 mac 구간에서 시작할 때)은 dry-run 에서도 한다 — Blender 를 `--background --factory-startup` 으로 한 번 띄워 애드온만 읽고 아무것도 쓰지 않는다(맥 실측 약 2초). 그래야 dry-run 이 실제 실행과 같은 분기를 보여 준다 (2026-11-21~) |
| `--until <단계>` | 그 단계까지만 돌고 멈춘다 (예: `5-2`). 이미 마친 단계나 이 트랙에 없는 단계를 주면 종료 코드 1 (2026-11-26~) |
| `--from <단계>` | **그 단계부터 다시 돈다** (`--resume` · `--run` 과 함께, 2026-11-26~). 그 단계와 뒤 단계의 마커는 `done/<단계>.done.superseded_<일시>` 로, 다시 돌 단계가 덮을 산출물은 `<이름>_from<일시>` 로 옮겨 보존한다(지우지 않는다 · 자동 삭제 없음 — S5 는 `04_wham/<이름>_masked` 폴더째, S3 는 `03_trellis2/<이름>` 폴더째, BAKE 는 `animated.blend` 만 — 굽기 폴더의 고정 npz 표지는 그대로). 옮기기 전에 그 단계를 이 기계에서 돌 수 있는지(환경 · Blender 구간) 먼저 보고, 안 되면 아무것도 바꾸지 않고 종료 코드 2 — 환경 폴더(`micromamba/envs`) 자체가 없는 기계(맥)에서 GPU 단계를 주는 경우도 포함(2026-11-29~). 계획 → 이동 → 완료 순서로 `run.json` 의 `from` 에 남는다. `--dry-run` 과 함께면 무효화할 마커 · 옮길 산출물 · 다시 돌 순서만 출력한다. 외형 트랙에서 리그를 바꾸는 단계(5-2 ~ 5-4b)를 포함하는데 그 리그가 `06_rig/*/character.json` 의 `rig_dir` 이면(채택 리그) 종료 코드 1. 2026-12-01 Pod 실측(볼륨 run 사본) — 동작 `--from S2` 126.6초(마스크 240/240 · S5 pkl · G4 동일), 외형 `--from 5-2` 88.9초(G2r 동일, FBX 동작 값 동일), 채택 리그 정지 확인. 5-4b 패스별 중간 파일과 `5-5_pre.log` 는 보존 대상이 아니다(덮인다) |
| `--section pod\|mac` | 그 구간만 돈다 (기본: 마커가 가리키는 다음 단계부터) |
| `--resume` / `--run <폴더>` | 최신 run 또는 지정 run 을 이어받는다. run 의 트랙(새 run 은 `run.json` 의 `track` · 동작이면 `character`, 예전 run 은 동작 전용 마커 BAKE · G4 · CLIPFBX(`.superseded_` 포함) · `motion_51` / 외형 전용 마커 G1a · S3 · 5-2 이후)과 명령의 트랙(`--motion` 유무)이 다르면 아무것도 바꾸지 않고 종료 코드 1 + 맞는 명령 안내(2026-11-29~). 가를 증거가 없는 예전 run 은 명령을 따른다. 볼륨의 실제 동작 run 사본으로 정지 확인(2026-12-01) |
| `--point x,y` | S2 시작 좌표 (기본: 프레임 중앙) |
| `--keyframe <png>` | S3 키프레임 직접 지정 — G1a 를 건너뛴다(파일명에 `_f<번호>` 필요) |
| `--force-keyframe` | G1a 가 "다리 벌린 프레임 없음 + 다리 움직임" 으로 인계할 때 강행 |
| `--runs-dir` | run 폴더 위치 (기본 `$PIPELINE_VOL/data/runs`, `PIPELINE_VOL` 기본 `/workspace`) |
| `--motion` | 동작 트랙 — 클립을 캐릭터의 채택 리그에 굽는다 (아래 "동작 트랙") |
| `--character <캐릭터>` | 동작 트랙에 필수. 외형 트랙에서는 5-4b 설정을 직접 지정할 때 (기본: `rig_build.source_sample` 로 찾는다) |

종료 코드: **0 성공 / 1 실패 / 2 사람 개입 필요**. 마커가 가리키는 다음 단계가 이 기계에서 돌 수 없으면
그 자리에서 멈춘다 — GPU 단계는 환경(micromamba env) 유무로, Blender 단계는 위 "구간 경계" 판정으로 본다.
맥북에서 이어받을 때는 회수한 run 폴더를 `--runs-dir`(또는 `PIPELINE_VOL`)로 가리킨다.

### 5-4b 자동 적용 (외형 트랙, 2026-11-06~)

`06_rig/<캐릭터>/character.json`(v2)의 `rig_build.source_sample` 이 이 샘플이고 `rig_build.seam_smooth` 가 있으면
5-4 바로 뒤에 **5-4b** 가 끼어든다 — `scripts/seam_smooth_chain.py` 가 적힌 순서대로 `smooth_seams.py` 를 한 번씩
부른다(앞 단계 출력이 다음 입력, 5-4b 절과 같은 일). 5-4 의 `transferred.blend` 는 덮지 않고
`transferred_5-4b.blend`(+ 단계별 `transferred_5-4b_<i>_<label>.blend` · `_smooth_params.json` · `_chain.json`)에 쓰며,
5-5 는 스무딩한 리그에 굽는다. 설정을 찾지 못한 샘플은 5-4b 없이 진행하되 조용히 지나가지 않는다 — `5-4b 설정 없음 — 건너뜀 (<사유 · 찾은 경로>)` 을 출력하고 run.json 의 `seam_smooth_5_4b` 에 `applied: false` 와 사유를 남긴다(적용한 경우도 `applied: true` · 설정 경로 · 단계 이름을 남긴다). **외형 트랙에서 `--character` 를 명시했는데 그 설정에 `rig_build.seam_smooth` 가 없으면 종료 코드 1 로 멈춘다** (명시한 의도를 무시하지 않는다 — 5-4b 없이 돌리려면 `--character` 를 뺀다). 동작 트랙(`--motion --character`)은 이 검사와 무관하다 (2026-11-21~). 설정은 `PIPELINE_VOL` 아래 `data/06_rig` 에서 찾는다 — Pod 에서 돌리면 그 기계의 볼륨이 기준이다.

```jsonc
"rig_build": {"source_sample": "listener_apose_06", "transfer": {},
  "seam_smooth": [{"label": "crotch", "pairs": ["L_Hip:R_Hip"], "rings": 10, "iters": 40, "lam": 0.5}, …]},
"bake": {"fallback_height": null}
```

값은 채택 리그를 만든 실제 실행 기록(`transferred_smooth_params_<label>.json`)에서 옮긴다
(`tools/review/migrate_character_v2.py`, 2026-11-06 listener · walker 전환 — v1 은 `character_prev_v1_<날짜>.json`).
2026-11-06 실측: listener 를 원커맨드로 다시 만든 5-4 · 5-4b 웨이트가 채택 리그와 **정점별 차 0**(747,813 × 24).

### 동작 트랙 (`--motion`, 2026-11-06~)

클립 영상 하나를 캐릭터의 채택 리그(`character.json` 의 `rig_dir`)에 굽는다. `tools/review/bake_character.sh` 한 편과
같은 순서다.

```bash
# Pod: G0 → S2 → S5 → 5-1 (5-1 은 클립 T포즈 메쉬 — BAKE 의 신장비, 2026-11-21~)
python scripts/orchestrate.py --motion --character listener --video /workspace/data/00_raw/<클립>.mp4 --name <클립>
# 맥북 (02_sam2/<클립> · 04_wham/<클립>_masked · 05_smpl_mesh/<클립> 회수 후): BAKE → G4 → CLIPFBX
python3 scripts/orchestrate.py --motion --character listener --name <클립> --resume
```

- **5-1 (2026-11-21~)** — `generate_smpl_mesh.py --pkl <WHAM pkl> --frame 0 --name <클립>`(wham 환경, 10/26 · 11/02 생산 큐와
  같은 호출)으로 `05_smpl_mesh/<클립>/smpl_tpose.obj` 를 만든다. 이 단계가 없을 때는 클립 영상 하나로 시작하면 T포즈 메쉬가
  없어 BAKE 에서 멈췄다(listener 처럼 `bake.fallback_height` 가 null 인 캐릭터, 11/21 Pod 시험). **그 전에 Pod 구간을 마친 run**
  (run.json 에 `motion_51` 표지가 없고 S5 가 끝난 run)은 예전 단계 그대로 5-1 을 건너뛴다 — 맥에서 `--resume` 해도 Pod 단계로
  돌아가지 않고, BAKE 는 예전처럼 T포즈 메쉬(없으면 `bake.fallback_height`)를 쓴다. 건너뛸 때 그 사실을 한 줄 출력한다.
- **역할표에 클립 항목이 먼저 있어야 한다** — `clip_roles.json` 의 `source`(= `--name`) · `role` · **`bake.ground_align`**
  (true/false). `ground_align` 이 없으면 BAKE 앞에서 멈춘다(조용한 기본값 없음).
- **BAKE**(`scripts/bake_clip.py`): 모션 폴더 `06_rig/<리그>/motions/<클립>/` 에 `blend_seam.json` · `track_select.json`
  이 있으면 고정 npz 를 그대로 쓰고, 없으면 WHAM pkl 에서 변환한다. 신장비는 T포즈 메쉬(없으면 `bake.fallback_height`).
  이미 `animated.blend` 가 있으면 `.prev_<일시>` 로 옮긴 뒤 굽는다.
- **G4**: 판정이 PASS · ACCEPTED · EXEMPT · N/A 면 다음 단계로. **CHECK · FAIL 이면 클립 FBX 를 내보내지 않고 종료 코드 2.**
  사람이 보고 받아들이면 수용 기록을 남기고 이어받는다 — G4 만 다시 판정한다:

  ```bash
  python3 tools/review/accept_clip.py --roles ~/data/06_rig/<캐릭터>/clip_roles.json --clip <클립> \
      --gate edges|sweep|ground --g4 <판정 json> --reason "<사유>"
  python3 scripts/orchestrate.py --motion --character <캐릭터> --name <클립> --resume
  ```

  오케스트레이터는 수용 기록을 쓰지 않는다. 시도마다 판정 JSON 을 `run/gates/g4_<클립>_try<n>.json` 으로 남긴다.
  (2026-11-23 까지는 BAKE 를 마친 run 의 `--resume` 이 `KeyError: 'name'` 으로 죽어 이 경로가 막혀 있었다 — 2026-11-26 고침.)
- **다시 굽기 (역할표 · 리그를 고친 뒤, 2026-11-26~)**: `--resume --from BAKE` — 이전 `animated.blend` · G4 판정 · 클립 FBX 는
  `_from<일시>` 로 보존하고 BAKE → G4 → CLIPFBX 를 다시 돈다. FBX 만 다시 내보낼 때는 `--from CLIPFBX`. 다시 구운 FBX · blend 는 바이트가 아니라 동작 값이 같다(2026-12-01).
- **CLIPFBX**: `07_unity/<캐릭터>/<캐릭터>@<납품 이름>.fbx` (`--armature-only --take-name <납품 이름>`, 6절).
  같은 이름이 있으면 `.prev_<일시>` 로 옮긴다.
- 2026-11-06 실측: 11/02 listener 4편을 다시 구운 결과가 납품본과 **전 프레임 정점 위치 일치**, G4 수치 · 판정 동일.

### 루트 — `PIPELINE_VOL` 과 `PIPELINE_ENV_ROOT`

| 변수 | 뜻 | 기본값 |
|---|---|---|
| `PIPELINE_VOL` | 데이터 루트 — `data/` · `logs/` | `/workspace` |
| `PIPELINE_ENV_ROOT` | 환경 루트 — `micromamba` · `repos/`(WHAM · sam2 · TRELLIS.2) · `.cache` | 오케스트레이터는 `PIPELINE_VOL`, `run_wham.sh` · `run_trellis2.py` · `run_sam2.py` · `generate_smpl_mesh.py` 는 `/workspace` (모두 현행 그대로) |

- **볼륨 Pod(1-B)**: 둘 다 설정하지 않는다.
- **이미지 Pod(1-A)**: `PIPELINE_VOL=/vol PIPELINE_ENV_ROOT=/workspace`. 다음 단계의 환경이 이 이미지에 없으면
  (`$PIPELINE_ENV_ROOT/micromamba/envs/<env>` 부재) 그 자리에서 종료 코드 2 로 멈추고 어느 이미지에서 이어받을지 알린다 —
  run 폴더가 `/vol` 에 있으므로 다른 이미지 Pod 에서 `--resume` 하면 이어진다.

**한계 (2026-11-06 기준)**
- 이미지 Pod 원커맨드는 **2026-11-07 통합 이미지(v2ua-all)에서 검증**됐다 — S2 마스크 참조와 192/192 픽셀 일치, S5 는 같은
  masked.mp4 입력에서 pkl 완전 일치(재생성한 masked.mp4 는 마스크가 같아도 인코딩 바이트가 달라 S5 가 미세하게 다르다),
  맥 구간까지 FBX 관통. 데이터 루트를 새로 잡을 때 `run_wham.sh` 가 `logs/` 를 만들지 않던 결함은 같은 날 고쳤다.
- **명령 하나(한 Pod 에서 영상 → FBX)는 2026-11-21 v3 이미지(`v3-20261121-d160513`)에서 검증**됐다 — `BLENDER` 지정 · apt 설치 없이.
  외형 트랙 walker_walk_02(`--point 540,960`): 종료 코드 0, 경계 판정 "가능" 으로 멈추지 않고 FBX 까지, S2 마스크 11/07 과
  192/192 바이트 동일, G1a f138 동일, 판정 S2 · S5 · G2 · G2r 동일(PASS). 동작 트랙 listener_hit_01_v2(`--motion --character listener
  --video`): G0 → S2 → S5 → 5-1 → BAKE → G4 → CLIPFBX 종료 코드 0, G4 PASS(늘어남 PASS · 발 쓸기 N/A · 바닥 PASS, 11/20 과 같음).
- **새 run 의 `--dry-run` 은 S5 뒤에서 멈춘다**(`[오류] S5 게이트에 G0 프레임 수가 없다`) — dry-run 은 G0 를 실측하지 않아
  `frames` 가 없다. 계획 전체는 `--resume --dry-run`(G0 가 끝난 run)으로 본다. 새 run 의 dry-run 은 빈 run 폴더도 남긴다(백로그).
- 게이트 불합격 뒤 자동 재시도는 S2 · S3 에만 있다(`S2_MAX_TRIES` · `G2_MAX_TRIES`, 첫 시도 포함). **S2** 는 gate_s2 불합격 시
  프롬프트 종류를 바꿔 다시 시도한다 — 시도 최대 3회(1차 `--point` 가 있으면 그 점, 없으면 실루엣 6점 → 2차 실루엣 10점 → 3차 실루엣 상자).
  **S3** 는 gate_g2 불합격 시 seed 를 바꿔 다시 생성한다 — 시도 최대 2회(seed 0 → 1, 앞 산출물은 `_probe` 로 보존). 그 밖은 시도 1회다.
  한도를 넘기거나 gate_s5 · G2r 불합격 · G1a 인계 · G4 CHECK/FAIL 이면 종료 코드 2(사람 개입), 단계가 죽거나 산출물이 없으면
  재시도 없이 종료 코드 1 (`scripts/orchestrate.py` 독스트링).
- 동작 트랙은 고정 npz 를 만드는 단계(트랙 선택 · 이음 · `gait_window`)를 포함하지 않는다 — 있으면 쓰기만 한다.
  11/02 걷기 · 달리기의 고정 npz 를 만든 `gait_window.py` 는 레포에 없다(맥에서도 찾지 못함 — 결손). 출처는 각 모션 폴더의
  `track_select.json` · `gait_window.json` 에 남아 있다.
- G4 실행 중 numpy `divide by zero / overflow / invalid value encountered in matmul` 경고가 찍힌다. 판정 수치가 기존
  산출물과 같으므로 기존 동작으로 기록만 해 둔다(원인 미조사).

## 2. SAM2 — 객체 분리 (S2)

먼저 **첫 프레임을 뽑아 좀비 좌표를 확인한다.** `--point` 는 추적 시작점이라
빗나가면 전 프레임이 어긋난다. 중앙 기본값에 기대지 말고 눈으로 확인한다.

```bash
ffmpeg -v error -y -i /workspace/data/00_raw/<샘플>.mp4 \
    -vf "select=eq(n\,0)" -vframes 1 /workspace/data/02_sam2/<샘플>/frame0.png
scp runpod:/workspace/data/02_sam2/<샘플>/frame0.png ~/data/02_sam2/<샘플>/
```

맥북에서 열어 좀비 몸통 한가운데 픽셀 좌표를 읽고, 그 값을 `--point` 에 넣는다.

```bash
micromamba activate sam2
python /workspace/repos/Video2UnityAvatar-Pipeline/scripts/run_sam2.py \
    --video /workspace/data/00_raw/zombie_sample1.mp4 \
    --out   /workspace/data/02_sam2/zombie_sample1 \
    --point 640,360
```

`--point`는 **첫 프레임에서 좀비가 있는 픽셀 좌표**다. 생략하면 프레임 중앙을 쓴다.
좌표를 모르겠으면 첫 프레임을 열어 좀비 몸통 한가운데를 찍어 그 좌표를 넣는다.

**산출물** (`--out` 아래):

| 경로 | 용도 |
|---|---|
| `masks/00000.png …` | 프레임별 마스크 (흑백) |
| `<영상명>_masked.mp4` | 배경 검게 지운 클립 → **4단계 WHAM 입력** |
| `keyframes/key1_f00007.png …` | 알파 키프레임 **1차 후보**(마스크만으로 선정) → 4.5절 재선정을 거쳐 **3단계 TRELLIS 입력** |
| `keyframes/candidates.json` | 후보 선정 근거(프레임·점수·bbox·다리 간격비) |

### 확인 포인트
- **`masks/` 장수 = 원본 프레임 수.** 중간에 비면 추적이 끊긴 것이다. 이것이 가장 확실한 지표다.
  (진행바의 it/s 는 `nohup` 으로 파일에 리다이렉트하면 버퍼링돼 로그에 남지 않는다.
  참고값: 4090에서 240프레임 약 9분.)
- 마스크 몇 장을 원본 프레임에 겹쳐 **전신을 잡았는지** 눈으로 본다 — 손끝·발끝·옷자락 포함,
  배경 혼입 없음.
- 마스킹 클립을 재생해 **좀비만 남고 배경이 검은지**, 중간에 마스크가 튀지 않는지 본다.
- 키프레임 후보를 열어 **팔이 벌어진 프레임인지** 확인한다. 자동 점수(마스크 폭/높이 × 채움률)가
  항상 최선을 고르지는 않는다 — `candidates.json`을 보고 직접 골라도 된다.

### 흔한 실패
- **config-체크포인트 짝 어긋남** — `--model-cfg`와 `--checkpoint`는 **같은 세대**여야 한다.
  현재 기본값은 `configs/sam2.1/sam2.1_hiera_l.yaml` + `sam2.1_hiera_large.pt` 조합이다.
  구버전 `sam2_hiera_t.yaml`에 2.1 체크포인트를 물리면 로드 단계에서 죽는다.
- **`--point`가 배경을 찍음** — 첫 프레임에서 좀비가 화면 중앙에 없으면 기본값이 배경을 잡아
  엉뚱한 것을 추적한다. 마스크가 이상하면 제일 먼저 이걸 의심한다.
- **재생 안 되는 클립** — ffmpeg가 없으면 스크립트가 **에러로 멈춘다**(의도된 동작). 예전엔 조용히
  mp4v로 떨어졌는데 그 결과물이 브라우저·Jupyter에서 재생되지 않아 한참 헤맸다.

---

## 3. TRELLIS.2 — 외형 복원 (S3)

> **4절(WHAM)과 4.5절(키프레임 재선정)을 먼저 돈다.** 실행 순서는 `S2 → S5 → G1a → S3` 이다
> (2026-10-08 변경). 절 번호는 예전 순서 그대로 두었다. 여기에 넣는 키프레임은 4.5절이
> 갱신한 `keyframes/key1_f*.png` 다.

```bash
micromamba activate trellis2
python /workspace/repos/Video2UnityAvatar-Pipeline/scripts/run_trellis2.py \
    --image /workspace/data/02_sam2/<샘플>/keyframes/<키프레임>.png \
    --out   /workspace/data/03_trellis/gen2/<샘플>
```

**기본값이 `--pipeline-type 1536_cascade` 이고 `--force-dielectric` 이 켜져 있다** — 둘 다
생략해도 적용된다 (근거는 `docs/CONVENTIONS.md` 8절). 2026-10-06 에 `1024` 에서 격상했다.
`1024` 는 웨이트 폴백을 낮춰야 할 때 명시적으로 고르고, `512` 는 속도가 우선일 때 고른다:
얇은 천을 몸에 융합시키고 색 채도를 56-69% 잃는다. 원본 metallic 을 보존하려면
`--no-force-dielectric` 을 준다 (대조·측정용).

`--pipeline-type` 이 해상도 다이얼이다 — `512` / `1024` / `1024_cascade` / `1536_cascade`.
`--image` 는 이미지 **1장만** 받는다 (upstream `run()` 이 그렇다). `--video` 는 HDRI 를
요구하는데 `opencv-python-headless` 에 OpenEXR 코덱이 없어 실패한다 — 통제 비교는
`scripts/render_glb_compare.py` 로 한다.

**산출물** (`--out` 아래):

| 경로 | 용도 |
|---|---|
| `<이름>.glb` | PBR 메쉬 → **5-2 정렬 입력** |
| `textures/<이름>_tex_0.png` | baseColor → **Unity Base Map** |
| `textures/<이름>_tex_1.png` | metallicRoughness → 6절 채널 규약 참조 |
| `input_0.png` | 모델이 실제로 본 전처리 입력 |
| `params.json` | 파라미터·시간·VRAM·메쉬 통계 + `texture_slots` 매핑 |

**소요 시간** (RTX 4090, 2026-09-08 실측):

| 구간 | 512 | 1024 |
|---|---|---|
| 모델 로드 | 약 155s | 약 158s |
| 생성 | 약 22s | 약 53s |
| GLB 변환 | 약 20s | 약 51s |
| **총계** | **약 196s** | **약 262s** |
| **peak VRAM** | **2.6GB** | **3.1GB** |

모델 로드 155초는 15.12GB 가중치를 볼륨에서 읽는 시간이라 매 실행 발생한다.
VRAM 은 해상도의 병목이 아니다(`low_vram=True` 가 모델을 CPU 에 두고 필요할 때만 올린다) —
비용은 시간에 붙는다. 24GB GPU 로 충분하다.

> **생성 시간은 해상도가 아니라 형상 복잡도에 좌우된다.** 위 표의 "1024 가 512 의 2.4배" 는
> zombie1 단일 샘플 관측이고 일반화되지 않는다 — walker 는 512 가 79.6s, 1024 가 35.7s 로
> **1024 가 더 빨랐다**. 같은 512 설정에서도 22.1s ↔ 79.6s 로 3.6배 차이난다(2026-09-10 실측).
> 해상도를 시간 근거로 고를 때는 고정 배수가 아니라 범위로 다룬다.

**후처리 — `--force-dielectric`** (기본 켜짐): GLB 의 `metallicFactor` 를 0 으로 눌러 저장한다.
모델이 광택 있는 어두운 옷을 금속으로 오판하는 일이 잦은데(stalker 512·zombie1 1024 에서
MR 텍스처 B 평균 254.7), 그대로 두면 Unity 에서 빛을 삼키는 검은 덩어리가 된다. 로그에
`force-dielectric: metallicFactor [1.0] -> 0.0` 이 찍힌다. 기하는 바뀌지 않는다.

### 확인 포인트
- `params.json` 의 `input_has_alpha` 가 `true` 인지. `false` 면 RMBG 가 배경을 뗀 것이다.
- `peak_vram_gb` (512 기준 2.6GB), `vertices` (실물 GLB 기준으로 기록된다).
- `texture_slots` 에 baseColor·metallicRoughness 매핑이 있는지 — 6절에서 쓴다.
- **metallic 점검** — `textures/<이름>_tex_1.png` 의 **B 채널 평균이 32 이하**여야 한다
  (G2 잠정 임계값). 초과하면 모델이 금속으로 오판한 것이다. `--force-dielectric` 이
  렌더를 구제하지만 표면 디테일과 채도는 돌아오지 않으므로, **다른 seed 로 재생성을
  먼저 시도**한다. 2026-09-10 4샘플 중 2건(stalker 254.7, dog 51.5)이 걸렸다.
- GLB 를 Blender 에 임포트해 **뒷면**을 본다. 2세대는 뒤통수가 뭉개지지 않고 찢어진 옷이
  구멍으로 표현되는 것이 정상이다.

### 흔한 실패
- **환경 혼동** — `trellis2` 환경이다. 1세대는 `trellis` 로 따로 있다.
- **게이트 리포 접근** — DINOv3(`facebook/dinov3-vitl16-*`)와 RMBG(`briaai/RMBG-2.0`)가
  게이트다. HF 접근 승인 + `HF_TOKEN` 환경변수가 필요하다. 없으면 파이프라인 생성 자체가
  실패한다. RMBG 는 알파 있는 입력에서는 호출되지 않지만 로드는 무조건 된다.
- **transformers 버전** — 4.57.3 으로 고정돼 있다. 5.x 는 DINOv3ViTModel 구조가 달라져
  `AttributeError: 'DINOv3ViTModel' object has no attribute 'layer'` 가 난다.

### seed 변주와 채택본 등록 (2026-10-13~)

얼굴 · 무늬 세부나 기하 결함(목 구멍 등)이 seed 마다 달라서, 외형 트랙은 확정 키프레임으로
**seed 2~3판**을 따로 뽑고 사람이 고른다. 오케스트레이터 밖에서 돌린다:

```bash
micromamba run -n trellis2 python scripts/run_trellis2.py --image <키프레임 PNG> \
    --out /workspace/data/03_trellis2/<샘플>_s<N> --name <샘플>_s<N> --seed <N>
```

- 같은 샘플에서 **이미 쓴 seed 와 겹치지 않게** 고른다 (`03_trellis2/*/params.json` 의 `seed`).
- 판별은 `tools/review/render_diag.py` 의 정면 렌더(lit · flat, `--scale 3`)와 얼굴 · 무늬 확대를
  키프레임과 나란히 놓고 한다. seed 를 바꿔도 세부 손실 정도는 같았다(10/13 listener 3판) —
  seed 는 **기하 결함을 피하는 수단**이지 세부를 살리는 수단이 아니다.
- **채택본 등록**: 채택한 `_s<N>` 폴더를 규약 경로 `03_trellis2/<샘플>/` 로 **복사**하고
  GLB 를 `<샘플>.glb` 로 하나 더 둔다. 사유를 `ADOPTED.md` 에, 기각본에는 `REJECTED.md` 를 남긴다(지우지 않는다).
  그다음 run 폴더의 `done/S3.done` 을 손으로 쓰고(`"note"` 에 수동 기록임을 적는다)
  `orchestrate.py --name <샘플> --resume --keyframe <키프레임>` 으로 5-1 부터 잇는다.
- 톤 매칭(`tools/review/tonematch.py`)은 **자동 적용하지 않는다** — 원본과 나란히 렌더해 사람이 고른다.

---

## 4. WHAM — 동작 복원 (S5)

```bash
micromamba activate wham
bash /workspace/repos/Video2UnityAvatar-Pipeline/scripts/run_wham.sh \
    /workspace/data/02_sam2/zombie_sample1/zombie_sample1_masked.mp4
```

출력 폴더는 `--out`으로 바꿀 수 있고, 기본값은 규약 경로 `/workspace/data/04_wham`이다.
산출물은 `/workspace/data/04_wham/<영상명>/`에 떨어진다:
`wham_output.pkl`(pose·trans·betas·verts), `tracking_results.pth`, `slam_results.pth`.

**재투영 오버레이는 따로 만든다.** WHAM 의 `--visualize` 는 pytorch3d 를 요구하는데
py39+cu118 빌드가 torch 2.1.2 이상만 있어 torchvision 0.15.1(torch 2.0.0 고정)과 공존할 수
없다. `run_wham.sh` 에서 `--visualize` 를 뺐고, 대신 이 스크립트로 `overlay.mp4` 를 만든다:

```bash
python scripts/overlay_vis.py \
    --pkl   /workspace/data/04_wham/<영상명>/wham_output.pkl \
    --video /workspace/data/02_sam2/<샘플>/<샘플>_masked.mp4
```

pkl 이 있는 폴더에 `overlay.mp4` 가 생긴다. WHAM 내장 렌더러(3D 메쉬)와 달리
**2D 관절 스켈레톤 재투영**이라 그림이 다르지만, 관절 정합 확인이라는 목적은 같다.
`skeleton_preview.mp4` 등 `--visualize` 의 다른 부산물은 더 이상 생기지 않는다.

### 확인 포인트
- pkl 형상: `pose (T,72)`, `trans (T,3)`, `betas (T,10)`, `verts (T,6890,3)`.
- **트랙 1개**여야 한다. 2개 이상이면 다른 객체를 사람으로 잡은 것이다. **0개면
  `run_wham.sh` 가 실패로 끝난다**(2026-10-08 부터) — 아래 흔한 실패 참조.
- 포즈 표준편차가 0.4 이상이면 동작이 확실히 잡힌 것 (테스트 클립 0.44).
- `overlay.mp4`를 재생해 **관절이 좀비 위에 얹혀 있는지** 눈으로 본다. 이게 가장 확실한 검증이다.
  판정 기준은 **몸통·대관절은 엄격, 말단은 관대** — 손목·손끝이 가끔 이탈하는 것은 WHAM 말단
  관절의 알려진 특성이라 허용한다. 골반·척추·무릎·어깨가 어긋나면 불합격이다.

### 흔한 실패
- **원본 영상을 그대로 넣음** — 배경이 남아 있으면 추적이 흔들린다. 2단계의 마스킹 클립을 넣는다.
- **카메라가 움직이는 영상** — `--estimate_local_only`는 카메라 고정 전제다. 흔들리는 영상은
  DPVO를 따로 설치해야 한다.
- **pkl 이 있는데 비어 있음 (거짓 성공)** — WHAM 은 사람을 하나도 추적하지 못해도 **빈 dict 를
  담은 pkl(66바이트)을 쓰고 종료 코드 0 으로 끝난다.** 2026-10-08 에 `zombie_listener`
  (S2 가 얼굴만 잡은 마스크)가 그렇게 "완료" 로 보고됐다. **Blender 가 스크립트 예외에도
  종료 코드 0 을 내는 것과 같은 계열이다** — 종료 코드도, 산출물 파일의 존재도 성공의 증거가
  아니다. 산출물의 **내용**을 본다. `run_wham.sh` 가 트랙 수 ≥ 1 을 검사하도록 고쳤다.
  원인은 대개 상류다: 마스크가 몸 전체를 담고 있는지 S2 로 돌아가 확인한다.
- **트랙이 둘로 갈림 (gate_s5 불합격)** — WHAM 이 몇 프레임 추적을 놓치면 트랙이 둘이 된다.
  공백이 3프레임 이하면 `run_wham.sh` 가 `stitch_wham_tracks.py` 로 이어 붙여
  `wham_output_stitched.pkl` + `stitch.json` 을 남긴다(원본 pkl 은 그대로). 소비 측은
  이어 붙인 pkl 을 먼저 쓴다. **맥북에서 이어 붙인 pkl 은 numpy 2 로 저장돼 Pod 의 `wham`
  환경(numpy 1)에서 열리지 않는다** — Pod 에서 쓸 것은 Pod 에서 이어 붙인다.

---

## 4.5. 키프레임 재선정 (G1a)

**S5 다음, S3 전에 돈다.** 키프레임을 고르는 데 WHAM pose 가 필요해서다. 수동으로 돌릴 때는
이 문서의 절 순서(2 → 3 → 4)가 아니라 **2 → 4 → 4.5 → 3** 으로 간다. 오케스트레이터는 이
순서로 돈다 (`G0 → S2 → S5 → G1a → S3 → 5-1 → …`).

```bash
micromamba activate wham
python scripts/select_keyframes.py \
    --sam2-dir /workspace/data/02_sam2/<샘플> \
    --video    /workspace/data/00_raw/<샘플>.mp4 \
    --wham-pkl /workspace/data/04_wham/<샘플>_masked/wham_output.pkl
```

S2 는 마스크만으로 1차 후보를 내고(다리 항까지), 이 단계가 **시선 이탈각**을 더해 순위를 다시
매긴 뒤 `keyframes/key*_f*.png` 와 `candidates.json` 을 갱신한다. S2 가 낸 원래 후보는
`keyframes/_s2pick/` 에 **최초 1회만** 보존된다.

| 항 | 재는 것 | 임계 | 근거 (2026-10-08, 6샘플) |
|---|---|---|---|
| 다리 벌어짐 | 정강이 밴드의 다리 간격 / bbox 높이 | 0.02 ~ 0.06, 바닥 0.5 | f6 0.1162 합격 / f60 0.0125 불합격 |
| 시선 이탈각 | 시선과 카메라 축 사이 각 | 30° ~ 50°, 바닥 0.5 | 채택 프레임 5.4~33.9° / f60 56.6° 불합격 |
| 다리 움직임 | 다리 4관절 회전의 p95−p5 | 15° | 제자리 10.4·11.2° / 걷기·기기·춤 38.6° 이상 |

둘 다 감점 전용이다 — 좋은 쪽으로는 보상하지 않고 나쁜 프레임만 깎는다.

### 확인 포인트
- 출력 마지막 줄의 후보별 `다리`·`시선` 값. 1위의 시선이 30° 아래인지 본다.
- `다리 항 off_no_signal` 이면 이 클립에 **다리 벌린 프레임이 없다**는 뜻이다. 이어지는 판정을 본다:
  동작에 다리 움직임이 없으면(15° 미만) 그대로 진행하고, 있으면 **종료 코드 2** 로 멈춘다.

### 흔한 실패
- **종료 코드 2 — 다리 벌린 프레임이 없는데 동작은 다리를 움직인다.** 실패가 아니라 인계다.
  다리가 붙은 채 만든 메쉬는 두 다리가 한 덩어리라 웨이트가 좌우로 갈리지 않는다
  (char_shuffle f60: 좌우 교차 배정 38.3%). **권고는 영상 재생성**이고, 알고도 진행하려면
  `--allow-closed-legs`(오케스트레이터는 `--force-keyframe`)를 준다.
- **`WHAM frame_ids 가 마스크 범위를 벗어난다`** — 다른 영상의 pkl 을 넣었다.
- **재선정을 다시 돌렸더니 `_s2pick/` 이 그대로다** — 정상이다. 보존분은 S2 원본이고, 두 번째
  실행 때 `keyframes/` 에 있는 것은 이전 재선정의 결과라 그것으로 덮으면 원본을 잃는다.

---

## 5. SMPL 리깅 4단계 (S4 + S7)

v4의 핵심 구간. 골격을 SMPL로 통일해 **리타게팅 없이** 동작을 재생한다.
5-1은 Pod(wham 환경), 5-2-5-5는 **맥북 Blender 4.5 LTS**에서 돈다.

### 5-1. SMPL 메쉬 생성 (Pod)

```bash
python scripts/generate_smpl_mesh.py \
    --pkl /workspace/data/04_wham/zombie_sample1_masked/wham_output.pkl \
    --frame 3
```

WHAM 출력 폴더는 마스킹 클립 이름(`<샘플>_masked`)을 따르므로 `--pkl` 경로에 `_masked` 가 붙는다.
산출물 폴더의 샘플명은 거기서 접미사를 떼어 유추하며, 틀리면 `--name` 으로 지정한다.

`--frame`은 **TRELLIS에 넣은 키프레임과 같은 번호**여야 한다. 애매하면 `overlay.mp4`에서 그 장면을 찾는다.
출력(`/workspace/data/05_smpl_mesh/<샘플명>/`): `smpl_frame3.obj`, `smpl_tpose.obj`, `joints_frame3.json`, `smpl_faces.npy`.
샘플별 폴더에 넣는 이유는 `smpl_tpose.obj`·`smpl_faces.npy` 에 샘플 구분이 없어 평평하게 쓰면
다음 샘플이 이전 것을 덮어쓰기 때문이다.

**확인 포인트** — `smpl_frame3.obj`를 열어 TRELLIS 좀비와 **같은 자세**인지 본다. 이게 맞아야 다음 정렬이 쉬워진다.

### 5-2. 정렬 (맥북)

```bash
/Applications/Blender4.5.app/Contents/MacOS/Blender --background \
    --python scripts/align_smpl_to_trellis.py -- \
    --trellis ~/data/03_trellis/zombie_sample1/zombie_sample1.glb \
    --smpl ~/data/05_smpl_mesh/zombie_sample1/smpl_frame3.obj \
    --out ~/data/06_rig/zombie_sample1/aligned.blend
```

**정렬은 SMPL 메쉬에만 적용된다.** `scale = TRELLIS 높이 / SMPL 높이` 이고 회전·이동도 SMPL
객체에만 걸린다 — TRELLIS 메쉬는 측정만 되고 변하지 않는다. 따라서 **이 단계 이후의 모든 좌표는
TRELLIS 정규화 공간**(신장 약 1.0)이다. 5-3 의 관절 거리, 5-4 의 max-dist, 6절의 FBX 가
전부 이 단위를 쓴다. 미터가 아니다.

**확인 포인트**
- 출력되는 **bbox IoU ≥ 0.5** (zombie_sample1 0.717, zombie1 0.797).
- **스케일 0.55-0.65** 밖이면 상류 단계 오류 신호다 — SMPL 표준 신장과 TRELLIS 정규화 크기의
  비율에서 나오는 구조 상수라 캐릭터가 달라도 이 범위를 벗어나지 않는다
  (zombie_sample1 0.588, zombie1 0.5906).
- **수치만으로는 자세가 틀어졌는지 알 수 없다.** 캡처를 떠서 눈으로 본다:

  ```bash
  /Applications/Blender4.5.app/Contents/MacOS/Blender --background \
      --python scripts/render_align_check.py -- \
      --blend ~/data/06_rig/<샘플>/aligned.blend \
      --out   ~/data/06_rig/<샘플>
  ```

  `aligned_front.png`·`aligned_side.png` 가 나온다. 초록 반투명이 SMPL이다. 팔·다리 위상이
  대응하면 통과. 몸통에서 SMPL이 안 보이는 것은 옷 두께만큼 TRELLIS가 큰 정상 상태다.

`aligned_params.json`에 scale·offset이 기록되니 이전 실행과 대조할 수 있다.

### 5-3. 아마추어 생성 + 바인딩 (맥북)

```bash
/Applications/Blender4.5.app/Contents/MacOS/Blender --background \
    --python scripts/create_smpl_armature.py -- \
    --blend ~/data/06_rig/zombie_sample1/aligned.blend \
    --joints ~/data/05_smpl_mesh/zombie_sample1/joints_frame3.json \
    --out ~/data/06_rig/zombie_sample1/rigged.blend
```

**확인 포인트**
- 후보 회전 4개 중 선택된 것의 **평균 관절-메쉬 거리 ≤ 0.2** (경고 임계값). zombie_sample1 0.028,
  zombie1 0.0293이었고 차순위와 각각 100배·90배 차이였다. 차이가 작으면 좌표계 판정이 애매하다는
  뜻이니 결과를 눈으로 확인한다.
- 포즈 시험은 **5-4 이후에 한다.** 이 단계에서는 SMPL 몸체에만 웨이트가 있어 정작 확인하고 싶은
  TRELLIS 좀비가 움직이지 않는다.

### 5-4. 웨이트 전이 (맥북)

```bash
/Applications/Blender4.5.app/Contents/MacOS/Blender --background \
    --python scripts/transfer_weights.py -- \
    --blend ~/data/06_rig/zombie_sample1/rigged.blend \
    --out ~/data/06_rig/zombie_sample1/transferred.blend
```

SMPL 몸체의 웨이트를 TRELLIS 메쉬로 옮긴다. 1차는 **0.08 안쪽만** 정밀 전이하고(정렬 공간
단위, 신장 약 1.0 기준 — 미터가 아니다), 2차는 메쉬 엣지를 따라(BFS) 전파한다. 공간상
가깝지만 천으로는 떨어진 부위로 웨이트가 건너뛰는 것을 막기 위해서다.

마지막에 **부위 제약**이 돈다(2026-10-12~). 전이는 정점마다 "가장 가까운 SMPL 표면" 을 보는데,
손이 허벅지 옆에 있으면 손의 일부가 허벅지 본을 받는다 — 팔을 움직이면 손과 허벅지 사이가
판자처럼 늘어난다. 공간상 가깝다고 같은 부위가 아니므로 **메쉬가 이어진 방식**으로 부위를 다시
본다: 팔 메쉬 안에 박힌 "다리 본 지배" 조각 같은 **섬**을 찾아 주변 부위로 되돌리고, 그 정점만
웨이트를 다시 받는다. 섬이 없는 메쉬는 한 정점도 바뀌지 않는다. `--part-constraint off` 로 끌 수
있다(이전 동작 재현용). 순수 로직은 `scripts/part_islands.py` 에 있다.

**확인 포인트**
- **웨이트 무배정 0%**. 남은 정점이 있으면 로그에 뜬다.
- **포즈 시험** (5-3에서 옮겨온 항목) — Blender에서 열어 Pose Mode → `R_Knee`·`L_Shoulder`·`Spine2`를
  돌려 본다. **관절 경계에서 메쉬가 자연스럽게 갈라지고**, 허리 자락이 팔을 따라가지 않으면 통과.
- 로그의 **"부위 제약: 섬 N개, 정점 M 재배정"**. 0 이면 고칠 것이 없었다는 뜻이다(합격 4건이
  전부 0). 수천 정점이면 손·팔이 다리나 허리 가까이 있던 키프레임이다 — G2r ⑤ 가 0 으로
  내려갔는지 본다. **⑤ 가 남으면 메쉬가 실제로 붙은 것이고 제약으로는 못 고친다** — 키프레임을
  바꿔야 한다.
- 로그의 "엣지로 도달 불가(고립 조각) N개"는 물리적 고립 섬이 아닐 수 있다. glTF 임포트는 UV 심에서
  정점을 분리하므로 표면상 이어진 곳도 별개 조각으로 보인다 (zombie1: 연결 요소 148개였지만 거리
  병합 시 1개). 비율이 크면 그때 실제 고립 여부를 따진다.
- `--bfs-weld on` 은 2차 전파가 UV 이음매를 넘게 한다(2026-10-21). 폴백은 크게 줄지만(listener
  11.64% → 0.66%) 같은 날 실측에서 겨드랑이 늘어남이 늘어 **기본값은 off** 다. 근거는
  `transfer_weights.py` 독스트링.

### 5-4b. 경계 스무딩 (맥북, 선택 — 2026-10-21~)

```bash
# 가랑이 → 겨드랑이 순서로 두 번 돌린다 (listener_apose_06_wfix 의 값)
/Applications/Blender4.5.app/Contents/MacOS/Blender --background \
    --python scripts/smooth_seams.py -- \
    --blend ~/data/06_rig/<샘플>/transferred.blend --out <중간>.blend \
    --pairs L_Hip:R_Hip --rings 10 --iters 40
/Applications/Blender4.5.app/Contents/MacOS/Blender --background \
    --python scripts/smooth_seams.py -- \
    --blend <중간>.blend --out ~/data/06_rig/<샘플>_wfix/transferred.blend \
    --pairs L_Shoulder:Spine1,L_Shoulder:Spine2,R_Shoulder:Spine1,R_Shoulder:Spine2 \
    --rings 20 --iters 160
```

5-4 의 웨이트는 정점마다 가장 가까운 SMPL 표면에서 오므로, 다리 사이 천 · 옆구리에 붙은 소매처럼
**두 본 사이에 걸친 메쉬**에서 "한 정점은 왼다리만, 옆 정점은 오른다리만" 따르는 딱 잘린 경계가
생긴다. 다리가 벌어지거나 팔을 흔들면 그 한 줄이 찢어지듯 늘어난다. 이 단계는 **지정한 본 쌍의
경계에서 N 겹 안의 정점만** 이웃 평균으로 웨이트를 고르게 해, 벌어짐을 띠 전체가 나눠 받게 한다.
띠 밖의 웨이트는 한 정점도 바뀌지 않는다. 순수 로직은 `scripts/seam_smooth.py`.

**본 쌍 · 겹 수 · 반복 수는 캐릭터별 튜닝값이다.** 오케스트레이터에는 아직 넣지 않았다(설정 파일
설계가 필요 — 백로그). 원래 리그 폴더는 그대로 두고 `<샘플>_wfix` 같은 새 폴더에 만든 뒤
`06_rig/<캐릭터>/character.json` 포인터를 바꾼다(이전 포인터는 `character_prev_<리그>_<날짜>.json`).

**실측 (listener_apose_06, 2026-10-21)** — 늘어난 엣지 = rest 길이 4배 초과이면서 0.05/0.10 초과,
본 쌍은 원래 리그의 지배 본으로 고정해 같은 엣지를 비교했다.

| | 바꾼 것 | 결과 |
|---|---|---|
| 가랑이 10겹 · 40회 | 띠 24,695정점 | `run_04b` 가랑이 0.10 초과 471(f34) → 0, 전체 579 → 72, 최장 0.179 → 0.119 |
| + 겨드랑이 20겹 · 160회 | 띠 46,059정점 | `run` · `run_slow` 왼쪽 겨드랑이 0.10 초과 266 · 257 → 0, 0.05 초과 1,044 · 812 → 125 · 72 |
| 회귀 (납품 10편) | — | 0.10 초과가 는 클립 0편. 대기 · 걷기는 0.05 초과 0~47 → 0 |
| 겨드랑이 10겹 (비교) | 띠 19,831 | 수치는 20겹과 같으나 소매 옆 조각이 남음 → 20겹 채택 |
| + 가슴 Collar 3쌍 10겹 (`_wfixc`) | 띠 18,178 | attack 0.10 초과 239 → 0, 목 · 머리 이동 p95 0 |
| **walker** 가랑이 10겹 + 겨드랑이 20겹 | 띠 20,321 + 69,244 | 18편 0.10 · 0.05 초과 전부 0 (이전 최대 946) |

**확인 포인트**
- 로그의 **"경계 씨앗 N · 띠 M"**. 씨앗이 0 이면 본 이름이 틀렸거나 고칠 경계가 없는 것이다(오류로 멈춘다).
- 결과 옆 `<out>_smooth_params.json` 의 `rig_check` 로 G2r 를 다시 돌린다(⑤ 가 줄어야 정상 —
  listener 1,048 → 880).
- **겹 수를 키울 때는 부작용을 같이 본다** — 띠가 넓을수록 소매 · 옆구리 정점이 원래 위치에서 더 벗어난다
  (listener 겨드랑이 10겹 → 20겹: 소매 정점 이동 p95 0.004 → 0.016). 전신 재생 영상으로 소매 처짐을 본다.

### 5-5. WHAM 동작 베이킹 (맥북)

```bash
/Applications/Blender4.5.app/Contents/MacOS/Blender --background \
    --python scripts/apply_wham_pose.py -- \
    --blend ~/data/06_rig/zombie_sample1/transferred.blend \
    --npz ~/data/06_rig/zombie_sample1/wham_pose.npz \
    --out ~/data/06_rig/zombie_sample1/animated.blend \
    --frame 3
```

`--frame`은 **5-1의 `--frame`과 같은 번호**여야 한다. 리그의 rest 자세가 그 프레임이라,
각 프레임 회전을 그 기준의 상대 회전(delta)으로 바꿔 적용하기 때문이다.

`wham_pose.npz`는 WHAM 결과에서 `pose`·`trans`만 뽑은 파일이다. 먼저 변환한다:

```bash
python3 scripts/convert_wham_npz.py \
    --pkl ~/data/04_wham/zombie_sample1/wham_output.pkl \
    --out ~/data/06_rig/zombie_sample1/wham_pose.npz
```

출력되는 프레임 수가 WHAM 클립 길이와 같은지 확인한다. 트랙이 2개 이상이면 경고가 뜨는데,
사람이 아닌 것을 잡았다는 신호이므로 `overlay.mp4`부터 다시 본다.

**동작이 적용되는 방식** — 네 가지를 알고 있어야 결과를 읽을 수 있다.

- 리그의 **rest pose 는 T포즈가 아니라 키프레임 자세**다 (`create_smpl_armature.py` 가
  joints json 의 `"posed"` 를 뼈 위치로 쓴다).
- `--frame` 은 **TRELLIS 키프레임과 같은 번호**여야 한다. 그 프레임이 rest 이기 때문이다.
- 동작은 pose 를 그대로 넣는 게 아니라 **기준 프레임 대비 상대 회전(delta)** 으로 적용된다.
  "변환 없이" 라는 표현은 **골격 간 변환(리타게팅)이 없다**는 뜻이지 회전 계산이 없다는 뜻이 아니다.
- Unity 는 **Generic 리그**를 쓴다. rest 가 T포즈가 아니라 Humanoid 근육 변환이 성립하지 않는다.

**확인 포인트** — Blender에서 재생해 **원본 영상과 같은 보행 패턴**이 나오는지 본다.

**모션 트랙 — 다른 클립의 동작을 기존 리그에 굽기 (2026-10-12~).** 리그를 만든 클립이 아닌
동작은 그 클립 안에서 기준 자세를 찾을 수 없으므로, 리그 옆의 기준 자세 기록을 준다:

```bash
python3 scripts/make_rest_pose.py --character <캐릭터> --sample <리그 샘플> --frame <키프레임>   # 1회
OUTDIR=<결과 폴더> tools/review/bake_character.sh <리그 샘플> x <클립 id> …
```

`make_rest_pose.py` 가 `06_rig/<리그 샘플>/rest_pose.json` 과 캐릭터 포인터
`06_rig/<캐릭터>/character.json` 을 쓴다(리그를 옮기지 않고 가리키기만 한다). **스크립트는 백업하지 않고
두 파일을 덮어쓴다** — 바꾸기 전 포인터를 남기려면 `character_prev_<…>.json` 으로 직접 복사해 둔다.
**이미 v2 설정(`rig_build` · `bake`)이 있는 캐릭터에 돌리면 v1 으로 덮어써 그 설정이 사라진다** — 기존
`character.json` 을 읽어 합치지 않고 새로 쓴다(`make_rest_pose.py` 95~108행). 루트 이동은 신장비(리그 T포즈 키 ÷ 클립 T포즈 키)로
맞추므로 **클립마다 5-1 의 T포즈 메쉬가 있어야 한다.** "첫 프레임 가정"(모션 클립의 첫 프레임 =
리그 클립의 첫 프레임 자세)이 틀어지면 루트 원점만 밀린다.

**바닥 정렬 — `--ground-align` (2026-10-26~).** 위 "첫 프레임 가정" 때문에 **누워서 시작하는 클립은 통째로
뜬다**(get_up 실측 +0.36~0.45, 키 약 1.0 단위). WHAM 의 누운 · 엎드린 구간 높이도 흔들려 fall 류가
뜨거나(+0.08~0.12) 묻힌다(−0.13). 옵션을 주면 루트 높이만 옮긴다(회전 · 수평 이동은 그대로):

```bash
GROUND_ALIGN=1 OUTDIR=<결과 폴더> tools/review/bake_character.sh <리그 샘플> x <클립 id> …
# 직접 부를 때: apply_wham_pose.py … --ground-align   → animated.blend 옆에 ground_align.json
```

1. 처음 · 끝 0.25초(6프레임)의 메쉬 최저점을 바닥(rest 메쉬 최저점)에 맞추는 보정 o0 · o1 을 구한다.
2. 사이는 **자세로** 잇는다 — 관절 높이 폭(서면 약 0.8, 누우면 약 0.2)이 처음 → 끝으로 옮겨 간 비율.
   넘어지는 클립의 선 구간은 o0, 누운 구간은 o1. 높이 폭 차가 0.2 미만(서서 시작 · 끝)이면 시간 보간.
3. 그 뒤에도 0.02 넘게 묻힌 프레임만 매끄럽게 올린다(7프레임 최대값 필터 + 삼각 평활, 내리지 않음).
   추적이 숙이는 구간의 몸 전체를 낮게 잡은 경우다(walker `idle_lurch` 발 −0.62 → −0.50).

순수 로직은 `scripts/ground_align.py`(`tests/test_ground_align.py`). **기본은 꺼짐** — 켜지 않은 베이킹은
이전과 같다. 서서 시작 · 끝나는 클립은 보정이 0.002~0.008 이라(6편 실측) 켜도 사실상 바뀌지 않는다.
2026-10-26 추가 동작 12편과 교체 2편(stalker `crawl_loop` +0.16 뜸, walker `idle_lurch`)부터 켜고 굽는다.

**갈라진 트랙 — 사람이 정한 경우만.** S5 트랙이 둘로 갈려 `stitch_wham_tracks.py` 가 잇기를 거부한 클립은 게이트를 우회하지 않는다. 사람이 보고 정한 뒤
셋 중 하나로 굽는다(모션 폴더에 근거 파일을 남기면 `bake_character.sh` 가 pkl 에서 다시 변환하지 않는다). 잇기 · 나누기 중 무엇을 쓸지는 기준이 없다 — 사람이 정하고, 인계 에이전트는 근거와 함께 제안만 한다(HANDOFF_DECISIONS 12절, 2026-11-29):

- **트랙 하나만 잘라 쓰기** — `convert_wham_npz.py --track <k>` 로 뽑고 `track_select.json`(트랙 · 구간 · 사유 ·
  승인) 을 둔다. 예: walker `fall_back`(트랙 0 = f0~79, 넘어짐이 그 안에서 끝남).
- **합성 전환으로 잇기** — `blend_track_seam.py --a <트랙A npz> --a-start … --b <트랙B npz> --b-start …
  --cut <A 마지막 프레임> --blend 12 --frames <클립 길이>`. A[cut] → B 를 관절별 slerp(0.5초), B 시작 전은
  B 첫 프레임 유지, B 루트는 이음매에 붙인다. 추적 · 합성 · 유지 구간을 `blend_seam.json` 에 남긴다.
  **유지는 영상이 가만히 있는 구간에만** 쓴다. 높이는 `--ground-align` 이 맞춘다. 예: stalker `fall_back`
  (cut 85, 합성 f86~97, 유지 f98~112), listener `fall_front`(cut 120, 합성 f121~132). 납품 문서에 "합성 전환
  포함" 을 적는다.
- **나눠 내보내기** — 중간 전환이 추적되지 않아 트랙이 둘이고 양쪽이 각각 쓸 수 있는 동작이면 트랙마다 다른 이름으로 낸다. 빠진 전환은 납품 문서에 주석으로 적는다. 예: stalker `fall_start` · `crawl_loop`(원본 `common_fall_to_crawl`, "엎드리는 전환(원본 f53~88)은 동작 추적 공백으로 포함돼 있지 않습니다" — 납품 README, 10/16).

### 흔한 실패 (5단계 공통)
- **Blender 5.2 사용** — 5.2의 FBX 임포터에 조명 객체 파싱 버그가 있다. **4.5 LTS**로 돈다.
- **5-1과 5-5의 `--frame` 불일치** — 자세가 어긋난 채로 베이킹되어 동작이 뭉개진다.
- **찢어진 옷자락이 팔을 따라감** — TRELLIS가 본체와 분리해 생성한 고립 섬(테스트 좀비 기준
  5.4만 정점)은 엣지로 도달할 수 없어 직선거리 폴백이 걸리고, 그 결과 팔에 오배정된다.
  **구조적 예외이며 미해결**이다 (EH-157). 자락이 크게 흔들리면 이 문제다.

---

## 5.5. 게이트 — 자동 판정 (G0/S2 · S5 · G2 · G2r · G3)

사람이 눈으로 보던 확인 포인트를 수치 판정으로 대체한다. 세 스크립트 모두 같은 규약을 쓴다 —
**표준출력에 한 줄 요약, `--out` 아래 JSON, 종료 코드 PASS 0 / FAIL 1.** 쉘에서 바로 분기할 수 있다.
G3(`gate_g3.py`, 5.7절)는 예외다 — 판정이 PASS / CHECK 뿐이고 둘 다 종료 코드 0, 입력을 읽지 못할 때만 0 이 아니다.

```bash
python scripts/gate_s2.py  --masks <02_sam2/샘플/masks> --out <판정폴더> --frames 240
python scripts/gate_g2.py  --glb <03_trellis/gen2/샘플/샘플.glb> --out <판정폴더>
python scripts/gate_g2r.py --params <06_rig/샘플/aligned_params.json> --out <판정폴더> \
    --joint-dist 0.0293 --fallback-pct 3.67
```

### 판정 JSON 스키마

```json
{
  "gate": "S2",                  // S2 | G2 | G2r | G3
  "version": 1,
  "name": "zombie_walker",
  "verdict": "PASS",             // PASS | FAIL  (G3 는 PASS | CHECK)
  "reasons": [],                 // FAIL 사유. 비어 있으면 PASS
  "warnings": [],                // 통과시키되 눈으로 보라는 신호
  "metrics": { },                // 게이트별 실측치
  "thresholds": { "status": "잠정 (표본 9건, ...)" },
  "source": { "type": "masks", "path": "..." }
}
```

`thresholds` 를 판정과 함께 싣는 것이 핵심이다 — 나중에 임계값을 바꿔도 **과거 판정을
그 시점 기준으로 재해석**할 수 있다. `status` 에는 표본 수와 재보정 조건이 들어간다.

### 임계값과 근거

G2r 의 ①~④ 는 `--transferred <06_rig/샘플/transferred_params.json>` 을 줘야 판정된다
(원자료를 5-4 의 `transfer_weights.py` 가 그 파일에 남긴다). 오케스트레이터는 자동으로 넘긴다.

| 게이트 | 지표 | 임계 | 근거 |
|---|---|---|---|
| S2 | 커버리지 평균 | < 7.0% 불합격 | 성공 최저 9.21% 와 실패 최고 6.04% 사이. 중점보다 낮게 잡은 것은 실패를 놓치는 비용(잘못된 메쉬가 하류로 흘러 Pod 시간을 태움)이 성공을 막는 비용(재실행 33초)보다 크기 때문 |
| S2 | 커버리지 | < 9.0% 경고 | 성공 사례 최저값. 통과시키되 육안 확인 |
| S2 | 빈 프레임 | > 0 불합격 | 성공 5건 전부 0, 실패 1건만 54 — 추적 끊김 |
| S2 | 조각 수 평균 | > 1.5 불합격 | 성공 5건 전부 1.00, 실패 2건 2.48·3.12. **커버리지가 애매할 때 부분 선택을 잡는 유일한 지표** |
| S5 | 고른 트랙의 길이 ÷ 클립 프레임 수 | < 95% 불합격 | 앞뒤 몇 프레임을 놓친 정도만 허용(192프레임에서 9프레임). 트랙 0개 · 트랙 안 프레임 번호 건너뜀도 불합격, 트랙이 여럿이면 경고(가장 긴 것을 쓴다). **잠정(불량 표본 1건)** — `scripts/gate_s5.py` |
| G2 | 유효 metallic | > 32 불합격 | 양호 0.155-1.0, 열화 51.5-254.7. 유효 metallic = 텍스처 B 평균 × `metallicFactor` |
| G2 | 데시메이션 비율 | < 20% 또는 > 110% | 절대 정점 수는 `decimation_target` 상한에 수렴(실측 63-86%)해 판별력이 없다 |
| G2r | 정렬 스케일 | 0.55-0.65 밖 불합격 | **이상 탐지용**. 값 자체는 TRELLIS 정규화 높이 ÷ 사람 신장이라 인간형이면 늘 이 부근이다 — 재현된다는 사실이 정렬 정확도의 근거는 아니다. 벗어나면 메쉬 잘림·부유 지오메트리로 높이 부풀음·체형 추정 이상을 의심한다 |
| G2r | bbox IoU | < 0.5 불합격 | 정렬 정확도 1차 지표. 실측 0.717-0.797 |
| G2r | 관절-SMPL 메쉬 거리 | > 0.2 불합격 | **관절 좌표의 축 보정 판정**이다. 기준 메쉬는 `SMPL_body` 이고 TRELLIS 메쉬는 보지 않는다 — 뼈가 좀비 메쉬 안에 있는지는 보장하지 않는다. 실측 0.028-0.0293(정규화 단위), 좌표계 오판 시 2.6-4.1 로 두 자릿수 차이가 난다 |
| G2r | ① 말단 본 → 메쉬 거리 | > 0.03 경고 | 뼈가 좀비 메쉬에 닿아 있는지 보는 **직접 지표** (9/22 에 등록한 "관절-TRELLIS 표면 거리"). **말단 8본(손목·손·발목·발)만** 본다 — 몸통·엉덩이·무릎 본은 원래 몸 안쪽이라 합격 샘플도 0.03~0.09 다. 합격 최대 0.0239 / 불합격 f60 0.0642·0.0852 |
| G2r | ② 좌우 교차 배정 | > 10% 경고 | 좌우 본의 지배 정점 중 **쌍의 이등분면 반대편**에 있는 비율(지배 100정점 이상인 본만). 합격 최대 6.7% / 불합격 13.1%·28.3% — **여유가 얇다, 재보정 1순위.** 수직면(x=0) 기준은 기울어 선 자세에서 오탐한다 |
| G2r | ③ 지배 정점 없는 본 | 전체의 0.01% 미만 경고 | 그 본이 회전해도 따라올 지오메트리가 없다. 합격 최소 0.262% / f60 은 0 |
| G2r | **①∧③ 같은 본** (손목·발목·발) | **불합격** | 본이 메쉬 밖에 있고 따라올 정점도 없다. f60 의 L_Wrist. **손(Hand)은 경고** — WHAM 이 손 관절을 거의 움직이지 않는다(회전 범위 1.3~6.0°, 손목은 12.7~35.3°). 손을 움직이는 모션 소스(AMASS 등)를 들이면 재검토 |
| G2r | **① 본이 메쉬에서 너무 멀다** (손목·발목·발) | > 0.05 **불합격** | 웨이트가 붙어 있어도 회전축이 제자리에 없다. 부위 제약이 f60 왼손목의 정점을 되돌려 ①∧③ 이 풀리자(지배 0 → 3,445) f60 이 PASS 로 빠졌다 — 제약이 게이트를 무르게 만들지 않도록 넣었다. 합격 최대 0.0239 / f60 0.0642 |
| G2r | ④ 폴백 분포 | 소스거리 p90 > 0.04 경고 | 폴백 총량과 무관하게 본다. 웨이트를 빌려 온 거리 — 합격 최대 0.0336 / 불합격 f60 0.0606 (7샘플). "사지 본 비율" 축은 10/12 에 뺐다(오탐 3건). 불합격 사유에 근거로 인용된다 |
| G2r | ⑤ 떨어져 있어야 할 부위를 잇는 엣지 | 팔–다리 + 팔–하부몸통 > 20 경고 | 엣지 양끝을 서로 이웃하지 않는 부위의 본이 지배한다 — 팔을 움직이면 그 사이가 판자처럼 늘어난다. **①②③ 이 못 잡는 결함을 잡는다**(파일럿 2건은 ①②③ 무경고였다). 합격 4건 전부 0 / 불합격 333 · 561 · 1,628. **판정은 부위 제약을 거친 뒤의 값으로 한다** — 제약 뒤에는 65 · 0 · 737 이고, 남은 것은 메쉬가 실제로 붙은 경우다 |
| G2r | 웨이트 1차 수신률 | 기준 미정 | 3단 중 1단. 정렬이 어긋나면 여기서 먼저 떨어진다. 실측 93.2%(512, 정점 671,643) |
| G2r | 웨이트 BFS 전파 | 기준 미정 | 3단 중 2단. 실측 5.3% |
| G2r | 직선거리 폴백 | > 8% 경고 | 3단 중 3단이자 품질 최하. 실측 1.49%(512) · 3.67%(1024) 가 모두 포즈 시험 통과. 상한 근거가 약해 경고로만 |
| G2r | 웨이트 무배정 | > 0 불합격 | 실측 0%. 1차 93.2 + BFS 5.3 + 폴백 1.5 = 100% |
| G3 | 몸 관절 12개 재투영 오차 (사람 키 대비)의 프레임 중앙값 | > 0.05 가 5프레임 이상 연속이면 **CHECK** (불합격 없음) | 2026-11-21 미러 88편 역검증([G3_BACKCHECK.md](G3_BACKCHECK.md)): 77편은 0.05 초과 프레임 0, CHECK 7편은 전부 눕기 · 엎드리기 · 기기 클립이거나 gate_s5 불합격 이력, 서서 하는 납품 클립은 최장 2프레임 연속. 비교한 세 안 중 여유 폭이 가장 큰 안. 얼굴 5관절은 판정 제외(따로 기록). 자세한 것은 5.7절 |
| — | max-dist 0.08 | (임계 아님) | 전이 파라미터. **정규화 단위이며 미터가 아니다.** 선정 근거가 커밋·주석·문서 어디에도 없다 — 0.05/0.08/0.12 비교 실험이 백로그에 있다 |

**임계값은 전부 잠정이다.** 표본이 한 촬영 세팅(1280×720, 회색 배경, 중앙 인물)에 몰려 있다.
재보정 조건은 두 가지 — **신규 10건이 누적됐을 때**, 또는 **PASS 판정 뒤 하류 단계가 실패했을 때**.

### 확인 포인트

- 게이트를 고치면 `tests/` 의 오탐 시험을 돌린다. `test_gate_s2.py` · `test_gate_g2.py` ·
  `test_keyframe_gap.py` 가 있고 기존 실측 전부가 시험지다.
- **측정 실패를 통과로 처리하지 않는다.** 2026-09-15 에 후처리 사본이 텍스처 파일명 불일치로
  metallic 을 못 잰 채 "측정 불가" 로 통과하고 있었다. 게이트가 조용히 무력해지는 경로다.
- G2 불합격(metallic)은 **다른 seed 로 재생성을 먼저** 시도한다. `--force-dielectric` 은 밝기만
  되돌리고 표면 디테일·채도는 복구하지 못한다(채도가 오히려 12.5% → 6.0% 로 깎인다).

### 흔한 실패

- **`--textures` 경로 어긋남** — 후처리 사본은 GLB 파일명이 달라져도 텍스처는 원래 이름을 쓴다.
  게이트가 인덱스로 찾아 주지만, 텍스처 폴더 자체를 잘못 주면 불합격 처리된다.
- **G2r 의 관절거리·폴백률이 파일로 없다** — `create_smpl_armature.py` 와 `transfer_weights.py` 가
  로그로만 찍어 인자로 넘겨야 한다. 두 스크립트의 구조화 출력이 숙제로 남아 있다.

---

## 5.6. G4 — 클립 품질 게이트 (5-5 뒤, 2026-10-22~)

5-5 로 구운 클립마다 **늘어남** · **발 쓸기** · **바닥**(2026-10-26~, G4 v3) 을 재서 PASS / CHECK / FAIL / ACCEPTED 를 낸다. 판정 규칙은
`scripts/g4_rules.py`(bpy 없음, `tests/test_g4_rules.py`), 측정은 `scripts/gate_g4.py`. 다른 게이트와 달리
**종료 코드는 판정과 무관하게 0** 이다(측정 실패만 1) — CHECK 는 사람이 보고 수용 여부를 정한다.
오케스트레이터에서는 **동작 트랙(`--motion`, 1.5절)에서만** BAKE 뒤에 클립마다 돈다 — 외형 트랙은 5-5 → FBX 로 끝나며 G4 단계가 없다
(`scripts/orchestrate.py` 의 `MOTION_MAC`). 구조도(`docs/assets/pipeline_v4_current.png`)가 G4 를 가운데 줄기 하나에 그린 것은 개요 수준의 단순화다.

```bash
/Applications/Blender4.5.app/Contents/MacOS/Blender --background --python scripts/gate_g4.py -- \
    --blend ~/data/06_rig/<리그>/motions/<클립>/animated.blend --clip <납품 이름> \
    --roles ~/data/06_rig/<캐릭터>/clip_roles.json --out <판정폴더>
python3 tools/review/g4_report.py <판정폴더>          # 표 + 판정별 개수
# bake_character.sh 는 굽고 나서 자동으로 돈다 — G4_ROLES=<clip_roles.json> 로 역할표를 넘긴다
```

| 항목 | 측정 | 판정 |
|---|---|---|
| 늘어남 | rest 대비 4배 넘고 0.10 넘는 엣지 수(프레임별 최대) · 최장 | PASS: ≤ 10 그리고 ≤ 0.11 / 그 밖 CHECK |
| 발 쓸기 | 접지한 발의 골반 기준 전방 속도 중앙값(H/초), **나쁜 발** 기준 | move 클립만: PASS ≤ −0.45 / CHECK ~ −0.20 / FAIL > −0.20 |
| 바닥 | 프레임별 메쉬 최저점 − rest 최저점: 처음 · 끝 6프레임의 최저값, 전체 최저값, −0.05 아래 최장 연속 프레임 | 모든 클립: PASS = 처음 · 끝이 뜸 ≤ +0.03 · 묻힘 ≥ −0.05 그리고 (최저 ≥ −0.05, 또는 **순간 침하** — −0.05 아래가 연속 6프레임(0.25초) 이하이고 최저 ≥ −0.08, 값을 사유에 "허용" 으로 남김) / 그 밖 CHECK(떠 있음 · 묻힘 · 지속 침하 · −0.08 보다 깊음) |

- **클립 역할표** `06_rig/<캐릭터>/clip_roles.json` — 클립(납품 이름)마다 `role`(move 이동용 / inplace 제자리
  연출용), `source`(굽기 폴더 이름), `accepted`(수용 기록). 역할이 없는데 이름에 `run` 이 있으면 CHECK.
- **수용 기록** — 사람이 받아들인 CHECK/FAIL 은 `accepted` 에 `gate`(edges/sweep/ground) · 사유 · 날짜 · 그때 수치를
  적는다. 다시 돌려 수치가 나빠지지 않았으면 ACCEPTED, 나빠졌으면 원래 판정.
- **기준치 근거 (2026-10-22, 납품 86편 — dog 제외)**: 웨이트 수리 뒤 77편이 0.10 초과 0. 문제 삼지 않은
  stalker `run_03`(6, 0.105) · listener `run_stop`(1, 0.100) 은 통과, 격리 이력 최소값(74)과 주석 수용 클립
  (24~416)은 CHECK. 발 쓸기는 stalker `run_fwd` −0.80 · listener `run_slow` −0.469 통과, 게임에서 미끄러진
  listener 04b(−0.003) 불합격.
- **역검증 (86편)**: PASS 78 · ACCEPTED 8 · CHECK 0 · FAIL 0. ACCEPTED = 늘어남 7(oiler 가랑이 3 · player
  가랑이 2 · stalker 기기 무릎 2) + 발 쓸기 2(walker `run` −0.202, oiler `run_fwd` −0.13 — 실결함, 미끄러짐
  피드백 시 재작업 1순위), oiler `run_fwd` 는 둘 다.
- **바닥 기준치 · 역검증 (2026-10-26, 납품 86편 + 추가 12편)**: 서서 시작하는 클립의 첫 프레임은 ±0.01 안
  (중앙 0.006). 바닥 정렬 없이 구운 get_up 은 +0.36~0.45 뜨고 fall_back 끝 +0.08~0.12, fall_front 끝 −0.13.
  순간 침하 완화 전(G4 v2) 납품 86편 중 CHECK 22 — 18편이 달리기 · 덤벼들기의 한 순간 침하(−0.04~−0.08).
  완화 뒤(v3) 98편 PASS 76 · ACCEPTED 8 · CHECK 14(바닥 14), 순간 침하 허용 10편(최저 −0.053~−0.079, 1~6프레임).
  실결함 2편(stalker `crawl_loop` +0.16 뜸, walker `idle_lurch` −0.142)은 바닥 정렬판으로 교체해 ACCEPTED · PASS.
  남은 12편(−0.05~−0.08 의 지속 침하 7~33프레임 또는 끝 묻힘 · 뜸)도 바닥 정렬판으로 교체했다 — 늘어남 수치 불변,
  발 쓸기 판정 불변(루트를 수직으로만 옮겨 발의 수평 속도는 같다. 값이 조금 변하는 것은 접지 프레임 선택이 바뀌어서다).
  **최종 98편(dog 제외): PASS 85 · ACCEPTED 13 · CHECK 0**, 바닥 98편 PASS(순간 침하 허용 6편).
- **G2r ⑤ 와의 관계** — ⑤ 는 리그당 한 번, 정지 상태의 부위 경계를 본다. G4 는 클립마다 동작 중의 늘어남을
  본다. ⑤ 가 0 이어도 동작에서 늘어날 수 있다(walker 수리 전).


## 5.7. G3 — 재투영 일관성 (S5 뒤, 2026-11-21~)

**무엇을 재나.** WHAM 이 복원한 SMPL 몸(`wham_output.pkl` 의 verts, 카메라 좌표)에서 COCO 17관절을 뽑아
(`J_regressor_coco.npy` — 라이선스 대상인 SMPL 본체가 아니라 v3 이미지 · 볼륨에 들어 있다) WHAM 자신의 카메라
(초점거리 √(W²+H²), 주점 영상 중앙 — `scripts/overlay_vis.py` 와 같다)로 영상에 투영하고, WHAM 이 입력으로 받은 2D 검출
(`tracking_results.pth` 의 ViTPose keypoints)과의 거리를 **사람 키(px) 대비**로 잰다. 판정은 **몸 관절 12개**(어깨 · 팔꿈치 · 손목 ·
엉덩이 · 무릎 · 발목)의 프레임별 중앙값으로 한다. 얼굴 5관절(코 · 눈 · 귀)은 판정에서 빼고 따로 기록한다.

```bash
# 오케스트레이터가 S5 에서 gate_s5 PASS 뒤 자동으로 돈다 (외형 · 동작 트랙 공통). 직접 돌릴 때 (wham 환경 — .pth 를 읽으려면 torch):
micromamba run -n wham python scripts/gate_g3.py --pkl <04_wham/<샘플>_masked/wham_output.pkl> \
    --tracking <04_wham/<샘플>_masked/tracking_results.pth> \
    --regressor /workspace/repos/WHAM/dataset/body_models/J_regressor_coco.npy --width 1080 --height 1920 --out <판정폴더>
```

**판정 — PASS / CHECK (불합격 없음).** 몸 관절 프레임 오차가 키의 5% 를 넘는 프레임이 **5프레임 이상 연속**이면 CHECK.
CHECK 여도 실행은 멈추지 않는다 — 오케스트레이터가 구간(프레임 범위)과 할 일을 출력하고 `run/gates/gate_g3_<시도>.json`,
`attempts.json`, `run.json` 의 `g3` 에 남긴다. G3 가 판정을 내지 못하면(입력 · 회귀 행렬 없음) 판정 없이 지나가지 않고 멈춘다.
이미 S5 를 마친 run 은 `--resume` 해도 G3 를 다시 돌리지 않는다.

**기준값과 근거(잠정).** 2026-11-21 맥 미러에서 `tracking_results.pth` 가 있는 88편 전부를 역검증했다 —
[G3_BACKCHECK.md](G3_BACKCHECK.md). 77편은 0.05 초과 프레임 0. CHECK 7편은 전부 눕기 · 엎드리기 · 기기 클립
(walker · stalker `fall_front_v2`, `common_crawl_to_run`, `stalker_get_up_c` — 모두 `bake.ground_align`)이거나 gate_s5 불합격 이력
클립(`listener_fall_front`, `walker_get_up_c2`, `common_fall_to_crawl`)이다. 서서 하는 납품 클립은 최장 2프레임 연속
(`oiler_run_fwd_v2` 의 순간 튐). 세 안(>0.05 연속 ≥5 · >0.04 연속 ≥10 · >0.04 연속 ≥5)을 비교해 서서 하는 납품 클립과의 여유 폭이
가장 큰 첫 안을 골랐다. 재보정: 서서 하는 클립이 CHECK 로 올라올 때 · 새 캐릭터 · 새 생성 모델.

**한계 두 가지.**
1. **WHAM 입력과 같은 2D 검출에 대한 자기 일관성 지표다.** 2D 로는 맞는데 깊이 방향으로 틀린 자세는 잡지 못한다 —
   walker_walk_02 f138(WHAM 왼팔이 메쉬보다 벌어짐, 10/11) 왼손목 0.0106(클립 중앙 0.0092 · p95 0.016), char_shuffle f60(왼손 결함)
   왼손목 0.0098(합격한 f6 은 0.0184). 둘 다 PASS 다.
2. **CHECK 가 표시하는 것은 WHAM 이 약한 자세 구간**(눕기 · 엎드리기 · 기기 — 5-5 "바닥 정렬" 의 "WHAM 의 누운 · 엎드린 구간
   높이도 흔들려")이다. 결과물의 결함 여부는 G4 바닥 판정(5.6절)이 판정한다. 그래서 불합격에 쓰지 않는다.

**CHECK 가 떴을 때 할 일.**
- 동작 트랙: 역할표(`06_rig/<캐릭터>/clip_roles.json`)에서 그 클립의 `bake.ground_align` 을 확인한다 — 오케스트레이터가 현재 값을 같이 출력한다.
  누운 · 엎드린 · 기는 구간이 있는 클립이면 켜는 것이 원칙이다(5-5). 결과물의 바닥은 G4 가 판정한다.
- 겹침 영상으로 그 구간을 본다(wham 환경): `python scripts/overlay_vis.py --pkl <pkl> --video <원본 영상> --smpl-model <SMPL_NEUTRAL.pkl>`
  — 오케스트레이터가 이 명령을 경로째 출력한다. 몸이 영상과 어긋나 보이면 영상 재생성을 검토한다.
- 서서 하는 클립이 CHECK 로 올라오면 기준값 재보정 대상이다 — 기록해 둔다.

**확인(2026-11-21 Pod, v3 이미지)** — 외형 walker_walk_02(`--point 540,960`) · 동작 listener_hit_01_v2 를 명령 하나로 돌려
G3 PASS 로 완주(G3 에 든 시간 약 1초). CHECK 경로는 볼륨의 walker_fall_front_v2 기존 산출물에 게이트를 직접 돌려 맥 역검증과
판정 · 구간(f110~f129, 20프레임) · 수치가 소수 넷째 자리까지 같았다.

## 5.8. CHECK · FAIL 이 떴을 때 — 게이트별 대응 (2026-11-22 정리)

오케스트레이터(1.5절)가 멈추면 **종료 코드**와 마지막 `[정지]` · `[종료]` 줄이 할 일을 알려 준다. 이 절은 그 안내를 한곳에 모은 것이다 —
문구와 동작은 `scripts/orchestrate.py` 기준.

- **종료 코드 1** — 단계가 죽었거나 산출물이 없거나 게이트 자체가 죽었다(판정이 아니다), G0 불합격, G3 판정 불가. 출력된 로그를 본다.
  `[오류] 이 run 은 동작 트랙이다` · `외형 트랙이다` 는 이어받는 명령의 `--motion` 유무가 run 과 다르다는 뜻이다 — 아무것도 바뀌지 않았으니 안내된 명령으로 다시 준다(2026-11-29~).
- **종료 코드 2** — 사람이 정할 차례다(아래 표). 고치거나 정한 뒤 `--resume` 으로 이어받는다.
- **어디에 남나** — run 폴더 `$PIPELINE_VOL/data/runs/run_<이름>_<일시>/`: 판정 JSON `gates/`(시도마다 `gate_s2_try1.json` ·
  `gate_s5_try1.json` · `gate_g2_try1.json` · `gate_g2r_try1.json` · `gate_g3_try1.json` · `g4_<클립>_try1.json` …), 시도 이력 `attempts.json`,
  로그 `logs/<단계>_try<n>.log`, 요약 `run.json`.

| 뜬 것 | 뜻 | 오케스트레이터 | 할 일 | 명령 · 자세히 |
|---|---|---|---|---|
| `[종료] G0 불합격` | 프레임 90~600 · fps 24~30 · 세로 720 이상 중 하나를 벗어났다(ffprobe 실측) | 종료 코드 1 | 영상을 다시 만든다 — "재소싱·재생성은 파이프라인 밖의 일" | 0절 · 0-A |
| `[정지] S2 게이트를 통과하지 못했다` | 마스크가 몸 일부만 잡았거나 끊겼다(커버리지 < 7% · 빈 프레임 · 조각 수 > 1.5) | 자동 시도 3회(실루엣 6점 → 10점 → 상자) 뒤 종료 코드 2, 좌표 격자 `02_sam2/<이름>/_grid.png` | 격자에서 몸통 좌표를 읽어 **옷의 겹마다 한 점씩**(머리 · 겉옷 · 속살 · 바지) | `--resume --point "<x>,<y>;<x>,<y>"` (여러 점은 `;` — 셸에서는 따옴표로 감싼다) · 2절 · 5.5 |
| `[정지] S5 게이트를 통과하지 못했다` | WHAM 이 클립 전체를 한 사람으로 추적하지 못했다(고른 트랙 < 클립의 95% · 프레임 건너뜀 · 트랙 0개) | 시도 1회, 종료 코드 2 | 먼저 마스킹 클립 `02_sam2/<이름>/<이름>_masked.mp4` 를 본다 — 몸 일부만 잡혔으면 S2 부터 다시. 마스크가 맞는데 트랙이 갈렸으면 사람이 보고 트랙 하나 자르기 · 합성 전환 · 나눠 내보내기. **앞쪽 누운 정지 구간만 못 잡았으면** — 그 구간을 다른 클립이 맡으면 검출 구간만 쓰고(트랙 하나 자르기), 이 클립이 누운 자세에서 시작해야 하면 첫 검출 자세를 유지한다(길이 한도 기록 없음). 예: 11/23 teacher · student `rise`(구간만), 11/02 walker `get_up`(f42 자세 42프레임 유지). 중간 전환이 빠져 트랙이 둘이고 양쪽을 각각 쓸 수 있으면 나눠 내보내고 빠진 전환을 주석으로(사람이 정한 기준 5 · 6, 2026-11-29) | 5-5 "갈라진 트랙" · 4절 흔한 실패. S2 부터 다시는 출력 안내 그대로 `--resume --from S2 --point <x>,<y>` (2026-11-26~ — S2 이후 마커 · 산출물은 보존). S2 를 마친 run 에 `--from` 없이 `--point` 만 주면 쓰이지 않으므로 종료 코드 1 로 멈추고 이 명령을 안내한다 |
| `[정지] G1a — … 다리가 벌어진 프레임이 없는데 동작은 다리를 움직인다` | 다리 간격 있는 프레임이 없고 동작의 다리 움직임이 15° 이상 | 종료 코드 2 (실패가 아니라 인계) | 권고: 다리가 벌어진 프레임이 있는 영상으로 다시 만든다(0-A). 강행하거나 후보에서 직접 고른다 | `--resume --force-keyframe` 또는 `--resume --keyframe <02_sam2/<이름>/keyframes/key<N>_f<번호>.png>` · 4.5절 |
| `[정지] S3 게이트를 통과하지 못했다` (G2) | 유효 metallic > 32 또는 데시메이션 비율 20~110% 밖 | seed 0 → 1 로 시도 2회(앞 산출물은 `03_trellis2/<이름>_probe1`) 뒤 종료 코드 2 | "모델이 이 입력에서 일관되게 실패" — 다른 키프레임 후보로 | `--resume --keyframe <다른 후보.png>` (후보 `02_sam2/<이름>/keyframes/candidates.json`) · 3절 · 5.5 |
| `[정지] G2r 불합격 — 자동 재시도 대상이 아니다` | 정렬 · 관절 · 말단 본 이상(5.5 표의 불합격 줄) | 재시도 없이 종료 코드 2 | 같은 입력은 같은 값이 나온다 — 상류(메쉬 잘림, 부유 지오메트리로 높이 부풀음, WHAM 체형 추정 이상)를 본다. 경고(①~⑤ · 폴백)는 멈추지 않는다 | 판정 `gates/gate_g2r_try<n>.json` · 5.5 |
| `⚠️  CHECK — 불합격이 아니다, 실행은 계속한다` (G3) | 몸 관절 재투영 오차가 키의 5% 를 5프레임 이상 연속으로 넘었다 — WHAM 이 약한 자세 구간(눕기 · 엎드리기 · 기기) | 기록하고 계속(종료 코드 0). 판정을 못 내면 종료 코드 1 | 동작 트랙이면 역할표 `bake.ground_align` 확인(현재 값이 출력된다). 겹침 영상으로 구간을 본다. 서서 하는 클립이면 기준 재보정 대상으로 기록 | 출력된 `overlay_vis.py` 명령 · 5.7 |
| `[정지] G4 CHECK` · `G4 FAIL` | 늘어남 · 발 쓸기 · 바닥 중 하나(5.6 표) | 클립 FBX 를 내보내지 않고 종료 코드 2 | 아래 "G4 따라 하기" — 고쳐서 다시 굽거나, 보고 받아들인다 | `tools/review/accept_clip.py` + `--resume` · 5.6 |
| `[정지] … 환경에서 돈다 — 이 기계에 없다` · `[정지] … Blender 구간인데 이 기계에서 실행할 수 없다` | 다음 단계를 이 기계에서 돌릴 수 없다 | 종료 코드 2 | 출력된 두 갈래 — 이 기계에 갖추고 `--resume`, 또는 회수해(7절) 다른 기계에서 `--resume` | 1.5절 "구간 경계" · 1-A 6 |

### G4 따라 하기 — 늘어남 · 발 쓸기 · 바닥

세 경우 모두 순서는 같다: ① 판정 파일 `gates/g4_<클립>_try<n>.json` 에서 어느 항목이 왜 걸렸는지 본다(출력에도 사유가 찍힌다) →
② 고칠 수 있으면 고치고 **다시 굽는다**(아래) → ③ 고치지 않고 받아들이면 **수용 기록**을 남긴다:

```bash
python3 tools/review/accept_clip.py --roles ~/data/06_rig/<캐릭터>/clip_roles.json --clip <클립> \
    --gate edges|sweep|ground --g4 <g4 판정 json> --reason "<사유>"
python3 scripts/orchestrate.py --motion --character <캐릭터> --name <클립> --resume     # G4 만 다시 판정 → ACCEPTED
```

수용 기록은 그때 수치와 함께 남고, 다시 돌려 수치가 나빠지면 원래 판정으로 돌아간다(5.6). `--dry-run` 으로 먼저 볼 수 있다.

| 걸린 것 | 고치는 길(기록) | 받아들인 선례 |
|---|---|---|
| **늘어남** (`edges`) — 0.10 넘게 늘어난 엣지 > 10 또는 최장 > 0.11 | 리그 경계 스무딩을 한 단계 더한다 — `06_rig/<캐릭터>/character.json` 의 `rig_build.seam_smooth`(5-4b). 10/21 가랑이 → 겨드랑이 → 가슴 Collar 로 격리 클립을 구제했다(PROJECT_STATUS 10/21 · 10/22). 어느 단계인가는 판정 파일 `edges.top_pairs`(최악 프레임의 본 쌍)로 본다 — 가랑이 `L_Hip\|R_Hip` · 겨드랑이 `L/R_Shoulder\|Spine1·2`(5-4b 명령 줄의 쌍)이고 그 단계가 리그에 없으면 그 단계(인계 규칙 `edges-unsmoothed-seam`, 2026-11-29~). **이미 한 단계인 부위가 또 걸리면 사람이 정한다.** **5-4b 단계에 없는 부위(무릎 `Hip\|Knee` 등)는 Blender 재생 화면을 게임 카메라 거리로 보고 티가 나지 않으면 수용을 제안한다** — 근거는 사용자 경험(Blender 에서 티가 나지 않으면 Unity 에서도 나지 않았다 — 확인은 Unity 게임 카메라 · Blender 재생 화면 · 게임팀 확인이 모두 있었다). 화면은 잠정으로 `render_playback.py` 기본값(540×960, `--view front` · `side`) — 화면 크기를 정한 기록이 없다. **Collar 스무딩은 정식 단계가 아니다** — 그때그때 사람이 정한다(10/21 listener 구제는 그때의 결정). (사람이 정한 기준 1~3, 2026-11-29 — HANDOFF_DECISIONS 12절) 리그가 바뀌면 그 캐릭터의 다른 클립도 다시 판정해 회귀를 본다 | oiler · player 가랑이, stalker 기기 무릎 (5.6 역검증 — ACCEPTED 7편) |
| **발 쓸기** (`sweep`, 이동용 move 클립만) — 나쁜 발 기준 PASS ≤ −0.45, FAIL > −0.20 | **걷기(walk)**: 수용을 제안하고 권장 이동 속도(\|쓸기\| × 캐릭터 키 × 리그 비율 — 키는 게임팀 · 기획 값)를 적는다 — Unity 에서 이동 속도로 맞춘다. **달리기(run)**: G4 등급으로 가른다 — CHECK 면 수용 제안 + 권장 이동 속도, FAIL 이면 수용하지 않고 사람이 정한다(영상 재생성 — 러닝머신 문장 0-A / 역할 `inplace` / 이식). 새 기준값은 두지 않는다. 종류는 클립 이름(`walk` · `run`)으로 본다. 역할표 `role` 이 비어 있으면 에이전트가 제안하고 사람이 승인한다. 제자리 연출용이면 `role` 을 `inplace` 로 둔다(쓸기 판정 대상이 아니다). 재생성은 제안만 — 같은 프롬프트는 1회까지(사람이 정한 기준 4 · 7 · 8, 2026-11-29 — HANDOFF_DECISIONS 12절) | 11/02 걷기 9편 + `run_reach` 3편(CHECK) — 사유 "권장 이동 속도 명기로 납품(11/02), 게임팀 속도 튜닝 전제". 11/23 걷기 2편(CHECK · FAIL) · student `run`(−0.428 CHECK) 같은 형식. run_reach 3편은 "전진감이 있어서 수용했을 것" — 사용자 추정(2026-11-29), 기록으로 확인 불가 |
| **바닥** (`ground`) — 처음 · 끝이 뜸 > +0.03 또는 묻힘 < −0.05, 또는 −0.05 아래 지속 침하 · −0.08 보다 깊음 | 역할표 그 클립의 `bake.ground_align` 을 `true` 로 하고 다시 굽는다(5-5 바닥 정렬) — 10/26 실결함 2편과 CHECK 12편을 바닥 정렬판으로 바꿔 98편 바닥 PASS(5.6) | 확인 불가 — 바닥만으로 수용한 선례를 기록에서 찾지 못했다 |

**다시 굽기 (역할표 · 리그를 고친 뒤).** 오케스트레이터로 한 줄이다(2026-11-26~):

```bash
python3 scripts/orchestrate.py --motion --character <캐릭터> --name <클립> --resume --from BAKE    # 먼저 --dry-run 으로 계획 확인
```

BAKE 마커와 뒤 단계(G4 · CLIPFBX) 마커를 `.superseded_<일시>` 로 옮기고, 이전 `animated.blend` · `g4/g4_<납품 이름>.json` · 클립 FBX 를
`_from<일시>` 로 보존한 뒤 BAKE → G4 → CLIPFBX 를 돈다(옮긴 경로 · 크기를 출력하고 `run.json` 의 `from` 에 남긴다). 굽기 폴더의 고정 npz 표지
(`track_select.json` · `blend_seam.json`)는 그대로 쓴다. 2026-11-26 실측 — listener `hit_01`(listener_hit_01_v2)을 고침 없이 `--from BAKE` 로
다시 구운 G4 수치가 10/26 최종 판정과 항목별로 같았다(늘어남 · 발 쓸기 · 바닥 전부). 다시 구운 클립의 FBX 만 다시 낼 때는 `--from CLIPFBX`.

오케스트레이터 밖의 예전 경로(5-5 의 `tools/review/bake_character.sh`)도 그대로 쓸 수 있다:

```bash
GROUND_ALIGN=1 G4_ROLES=~/data/06_rig/<캐릭터>/clip_roles.json OUTDIR=<결과 폴더> tools/review/bake_character.sh <리그 샘플> x <클립 id>
```

이 경로는 리그의 `motions/<클립 id>/animated.blend` 를 **덮어쓴다**(이전 판을 남기지 않는다 — 필요하면 먼저 복사한다). 오케스트레이터의 BAKE
(`scripts/bake_clip.py`)는 이전 판을 `animated.blend.prev_<일시>` 로 옮긴 뒤 굽는다(2026-11-26 실측으로 확인).

---

## 5.9. 인계 에이전트로 넘기기 (2026-11-29~)

5.8절의 대응을 사람이 직접 하는 대신, 멈춘 run(종료 코드 2 — G4 CHECK · FAIL, S5 추적 불합격)을 인계 처리 에이전트에 맡길 수 있다.
에이전트는 조회 · 조치 제안 · 실행 계획까지 하고, **실행은 사람이 터미널에서 승인한 계획만** 한다. 합격 여부는 다시 게이트가 판정한다.
사용법 · 도구 · 상한 · 구조상 보장의 원본은 [HANDOFF_AGENT.md](HANDOFF_AGENT.md) — 아래는 순서만 적는다.

1. **전제** — Python 환경과 키(`GEMINI_API_KEY` 환경 변수만 읽는다)는 HANDOFF_AGENT 2절. **1단계는 시험 볼륨 사본에서만 실행한다** —
   데이터 뿌리가 실제 데이터면 승인돼도 실행하지 않는다. 사본은 `tools/eval/prepare_agent_volume.py` 로 만든다(HANDOFF_AGENT 7절).
2. **맡긴다**

   ```bash
   ~/.venvs/veo-batch/bin/python tools/handoff/agent/main.py --run <볼륨>/data/runs/<run> --data-root <볼륨>/data \
       --character <캐릭터> --model gemini-3.8-flash --exec-python /usr/bin/python3
   ```

3. **승인 화면을 읽는다** — [1] 실제로 실행될 명령 전문, [2] 단계마다 `--dry-run` 출력(무효화할 마커 · 옮길 산출물 · 백업될 역할표),
   [3] 모델의 근거(참고용). 실행하려면 정확히 `yes`, 그 밖은 모두 거절이다. `--non-interactive` 면 승인 대기 파일만 남기고 끝난다.
4. **실행 · 재판정** — 승인하면 명령 틀대로 돈다(예: 역할표 `bake.ground_align=true` → `orchestrate.py --motion … --resume --from BAKE`).
   끝나면 게이트가 다시 판정한다. PASS 면 남은 단계(CLIPFBX)까지 이어진다.
5. **기록 확인** — `<run>/handoff/decision_*.json`(결정) · `_trace.json`(도구 호출 전문 · 사용량 · 승인).
6. **에이전트가 실행 없이 넘기는 경우** — 승인 거절 · 대기, 규칙이 답한 것과 다른 조치, 형식 오류 · 판단 보류, 상한 초과, dry-run 실패,
   명령 틀이 없는 조치(제안 · 기록만). 이때는 5.8절로 돌아가 사람이 정한다.

---

## 6. Unity 반입 (S7)

```bash
/Applications/Blender4.5.app/Contents/MacOS/Blender --background \
    --python scripts/export_unity_fbx.py -- \
    --blend ~/data/06_rig/zombie_sample1/animated.blend \
    --out ~/data/07_unity/zombie_sample1/zombie_wham.fbx
```

메쉬 + SMPL 골격 + 웨이트 + 베이킹된 애니메이션이 함께 나간다(보조 메쉬 `SMPL_body`는 제외).
텍스처는 FBX에 임베드되지 않으므로 3단계의 `textures/<샘플>_tex_0.png` 를 따로 연결한다.

> **단위 — FBX 는 정규화 크기로 나간다.** `export_unity_fbx.py` 에 `global_scale` 지정이 없어
> 5-2 에서 만들어진 TRELLIS 정규화 공간(신장 약 1.0)이 그대로 나간다. 미터가 아니므로 **현재는
> Unity 에서 스케일을 수동 보정**한다.
>
> 방향은 정해져 있다 — export 시 `global_scale = 1/정렬스케일`(약 1.70)로 **미터를 복원**한다.
> 다만 구현은 **M2 E2E 이후**다. 지금 바꾸면 이미 검증된 경로(2호 관통, 게이트 실측값)를
> 전부 재검증해야 한다. 그때까지는 이 문단의 수동 보정이 현행 절차다.

Unity에서:
1. FBX를 임포트하고 Rig → **Animation Type: Generic**으로 설정한다.

   > **Generic vs Humanoid — 의도된 트레이드오프.** 현재 리그는 rest가 키프레임 자세라
   > **Generic**으로 반입한다(WHAM 동작 무손실). **Humanoid**(제3자 애니메이션 호환)가 필요하면
   > `smpl_tpose.obj` 기반으로 **T포즈 rest 리그를 재생성**해야 한다 — 별도 과제 EH-211.
   > Humanoid로 억지 설정하면 근육 변환 과정에서 동작이 왜곡된다.

2. Material 생성 → URP **Base Map**에 3단계의 baseColor 텍스처를 연결한다.
   어느 파일이 어느 슬롯인지는 `params.json` 의 `texture_slots` 를 본다.

   > **PBR 텍스처 채널 규약 (2세대).** TRELLIS.2 는 텍스처를 2장 낸다. glTF 는
   > metallicRoughness 를 한 장에 묶는데 **G = roughness, B = metallic** 이고,
   > Unity URP 는 **Metallic Map 의 R = metallic, A = smoothness(= 1 − roughness)** 로
   > 다르게 읽는다. 그대로 물리면 금속·거칠기가 뒤바뀌므로 채널을 재배치하거나,
   > 값이 균일하면 텍스처 대신 슬라이더로 대체한다.
   >
   > 최종 metallic = `metallicFactor` × 텍스처 B 다. GLB 의 `metallicFactor` 가 1.0 이면
   > (2세대 기본값. 1세대는 키 자체가 없어 glTF 기본 1.0) Unity 가 Metallic 슬라이더를
   > 1.0 으로 잡을 수 있다. **좀비가 금속처럼 번쩍이면 이것부터 확인한다.**
   > zombie1 512 실측은 텍스처 B 평균 1.0/255 로 사실상 비금속이라 Metallic 0 으로 두면 된다.
   > 1024 는 B 평균 254.7 로 전신 금속이라 별도 규명 대상이다.
3. Animator Controller를 만들어 FBX 안의 클립을 물리고 재생한다.

### 확인 포인트
- 재생했을 때 **원본 영상과 같은 보행 패턴**이 나오면 통과.
- 메쉬 관통, 발이 바닥을 뚫거나 뜨는지 본다 (G4 항목).

### 흔한 실패
- **Humanoid로 설정** — 위 트레이드오프 상자를 보라. 동작이 미끄러지거나 팔이 접히면 이걸 의심한다.
- **금속처럼 번쩍임** — `metallicFactor` 가 1.0 이거나 채널 규약이 어긋난 것이다. 위 상자를 보라.
- **텍스처가 회색으로 나옴** — Material 연결을 빠뜨린 것이다. FBX에 텍스처가 임베드돼 있지 않으면
  3단계에서 추출한 PNG를 직접 연결한다.

---

## 7. 회수 · 정리

Terminate 전에 결과를 맥북 `~/data` 미러로 내린다. 이미지 Pod(1-A)은 입출력을 볼륨 **`/vol/data`** 에 쓰므로
(`PIPELINE_VOL=/vol`, 1.5절 "루트") Pod 을 지워도 볼륨에 남지만, 재생 영상 검수 · Unity 반입(6절)은 맥북에서 한다.
볼륨 Pod(1-B)이면 아래의 `/vol/data` 를 `/workspace/data` 로 읽는다.

회수는 **`rsync -rt`** 로 한다 — `/vol`(MooseFS)은 chown 이 안 돼 `rsync -a` 는 파일을 옮기고도 종료 코드 23 을 낸다(1-A 4).

```bash
# 외형 트랙 — <이름> = orchestrate.py 의 --name. 폴더는 오케스트레이터의 단계 산출물 위치(stage_outputs)
for d in 02_sam2/<이름> 03_trellis2/<이름> 04_wham/<이름>_masked 05_smpl_mesh/<이름> 06_rig/<이름> 07_unity/<이름>; do
  mkdir -p ~/data/$d && rsync -rt -e "ssh -p <포트> -i ~/.ssh/id_ed25519" root@<IP>:/vol/data/$d/ ~/data/$d/
done
# 동작 트랙 — 06_rig/<리그>/motions/<클립> 과 07_unity/<캐릭터> (그 밖은 위와 같이 02_sam2 · 04_wham/<클립>_masked · 05_smpl_mesh)
# run 폴더 (완료 마커 · 판정 JSON · 로그) — 맥북에서 --resume 하려면 필요하다(1.5절, --runs-dir 로 가리킨다)
mkdir -p ~/data/runs && rsync -rt -e "ssh -p <포트> -i ~/.ssh/id_ed25519" root@<IP>:/vol/data/runs/ ~/data/runs/
```

`<포트>` · `<IP>` 는 1-A 4 의 접속(`ssh -p <포트> root@<IP> -i ~/.ssh/id_ed25519`)과 같다 — 콘솔의 "SSH over exposed TCP".
`~/.ssh/config` 에 `Host runpod`(HostName · Port · User root · IdentityFile)를 두면 `-e "…"` 와 `root@<IP>:` 를 `runpod:` 로 줄여 쓴다 —
Pod 을 새로 띄우면 그 항목의 `HostName` · `Port` 만 갱신한다.

회수 목록 체크:

- [ ] `02_sam2/<이름>` — 마스크 · 마스킹 클립(`<이름>_masked.mp4`) · 키프레임 후보(`keyframes/candidates.json`)
- [ ] `04_wham/<이름>_masked` — `wham_output.pkl` · `tracking_results.pth`(G3 입력). 겹침 영상은 WHAM 이 만들지 않는다 —
      필요하면 `scripts/overlay_vis.py` 로 만든다(5.7절)
- [ ] `05_smpl_mesh/<이름>` — `smpl_frame<N>.obj`, `smpl_tpose.obj`, `joints_frame<N>.json`
- [ ] `03_trellis2/<이름>` — GLB + `textures/` + `params.json`
- [ ] `06_rig/<이름>` — 리그 blend · `animated.blend` / 동작 트랙은 `06_rig/<리그>/motions/<클립>`
- [ ] `07_unity/<이름>/<이름>_wham.fbx`(외형) · `07_unity/<캐릭터>/<캐릭터>@<클립>.fbx`(동작) + 텍스처 PNG(3단계 `textures/`)
- [ ] `runs/run_<이름>_<일시>` — 마커 · 판정(`gates/`) · `attempts.json` · 로그
- [ ] **Pod Terminate** (Stop 아님 — 스토리지 2배 과금)

볼륨(`/vol`)에 둔 것은 Pod 을 지워도 남으므로 다시 받을 수 있다. 애매하면 내려두는 편이 싸다.

### 흔한 실패
- **맥북 쪽 권한(TCC)** — macOS가 터미널의 `~/Downloads`·`~/Desktop`·`~/Documents` 접근을 막으면
  `scp`와 스크립트가 `Operation not permitted`로 실패한다. 파일이 보이는데 열리지 않으면 이것이다.
  시스템 설정 → 개인정보 보호 및 보안 → **전체 디스크 접근 권한**에서 터미널을 허용하고 재시작한다.
  규약 경로 `~/data`는 TCC 보호 대상이 아니라 이 문제를 피한다 — 예전 산출물이 `~/Desktop`에
  남아 있을 때만 해당된다.
- **Terminate 잊음** — 초당 과금이다. 작업이 끝났으면 바로 지운다.

---

## 8. 환경 아카이브 · 복원

Pod 환경을 통째로 tar 로 떠서 보관하고, 새 Pod 에서 그대로 되살린다. 처음부터 설치하는 것보다
빠르고, 무엇보다 **pip 인덱스나 upstream 레포 상태와 무관하게 같은 바이트가 복원된다.**

> **같은 절대 경로로 복원하는 것이 전제다.** conda 환경은 경로 의존적이다 — bin/ 스크립트
> shebang 44개와 conda 메타데이터에 절대 경로가 박혀 있다. RunPod 은 볼륨이 **항상
> `/workspace`** 에 붙으므로 실무에서 문제가 되지 않는다. 다른 경로에 풀면 환경이 원본 경로를
>계속 참조하며, 원본이 없는 기계에서는 깨진다 (2026-09-29 실측).

**Docker 이미지는 Pod 안에서 만들 수 없다.** Pod 자체가 도커 컨테이너다(`/.dockerenv`,
cgroup `/docker/…` 확인). 이미지화는 M2 이후 GitHub Actions 경로로 간다 (EH-229) — 계획은 Actions 였으나
실제는 **맥(Docker Desktop, linux/amd64)에서 빌드하고 수동 push** 했다(`docker/build_env_images.sh`; docker push 가
실패한 이미지는 skopeo, 2026-11-04~05).

### 아카이브 만들기

```bash
cd /workspace
tar --use-compress-program="zstd -T0 -3" \
    --exclude="__pycache__" --exclude="*.pyc" \
    -cf /workspace/archives/sam2v_env_$(date +%Y%m%d)_<레포커밋>.tar.zst \
    micromamba/envs/sam2v micromamba/bin/micromamba repos/sam2
```

담는 것은 **환경 + micromamba 바이너리 + 레포(체크포인트 포함)** 셋이다. micromamba 를 빼면
복원한 환경을 활성화할 수단이 없다. 파일명에 레포 커밋을 넣어 어느 시점인지 남긴다.

### 복원

```bash
tar --use-compress-program="zstd -d -T0" -xf <아카이브> -C /workspace
bash scripts/setup_sam2.sh --check --env sam2v      # [8/8] 로 확인
```

### 실측 (2026-09-29, sam2 환경, RTX 4090)

| 구간 | 값 |
|---|---|
| 원본 크기 | 10.3GB (환경 8.5G + 레포 1.8G + micromamba 18M) |
| 아카이브 | **4.0GB** (39%), 생성 **287초** |
| 복원 | **694초** |
| 처음부터 설치 | **17.5분** (대조 기준선) |
| 복원본 검증 | `[8/8]` 전부 통과 |
| 실데이터 대조 | `zombie_walker` 첫 프레임 마스크 **완전 일치** (80,882px, 다른 픽셀 0, IoU 1.000000) |

### 아카이브 목록 (볼륨 `/workspace/archives/`)

| 아카이브 | 담은 것 | 크기 | 생성 | 검증 |
|---|---|---|---|---|
| `sam2v_env_20260929_2b90b9f.tar.zst` | envs/sam2v + micromamba + repos/sam2 | 4.0GB | 287초 | 복원 시험 완료 (9/29) |
| `wham_env_20261008_2b54f77.tar.zst` | envs/wham + micromamba + repos/WHAM (체크포인트 6.1G 포함) | 8.0GB | 231초 | **복원 시험 통과 (10/9)** — 복원 603초 |
| `trellis_env_20261008_442aa1e.tar.zst` | envs/trellis + micromamba + repos/TRELLIS | 5.5GB | 303초 | **복원 시험 통과 (10/9)** — 복원 789초 |
| `trellis2_env_20261008_75fbf01.tar.zst` | envs/trellis2 + micromamba + repos/TRELLIS.2 | 4.8GB | 242초 | **복원 시험 통과 (10/9)** — 복원 632초 |

**10/9 에 3종의 복원 시험을 마쳤다 — 전부 통과, 거짓 통과 재발 없음.** 방법은 sam2 때와
같다: **원본을 지우지 않고 이름만 바꿔 옆에 두고**(`<env>_orig` · `<repo>_orig`), 아카이브를
**정규 경로**에 풀어 확인한 뒤 원본을 되돌렸다. 원본과 복원본이 함께 있어야 하므로 환경
하나당 압축 전 크기만큼 여유가 필요하다(wham 약 18GB · trellis 약 21GB · trellis2 약 15GB).

확인한 것 — pip freeze 가 원본과 같은가 / 적재된 모듈 파일 경로에 `_orig` 가 있는가(셋 다 0) /
기능이 도는가(wham: S5 재실행 결과가 기존 산출물과 완전 일치, trellis: `--check`, trellis2:
`--check` + S3 재실행). **복원본은 `__pycache__` 가 없어 첫 import 가 느리다**(아카이브에서
뺐다) — 네트워크 볼륨에서 첫 import 가 분 단위로 걸린다. 고장이 아니다.

**복원 시험은 스크립트로 돌린다** (5분 이상 걸리므로 `nohup` 으로):

```bash
bash scripts/restore_test_env.sh all                  # wham · trellis · trellis2 순차, 약 55분
bash scripts/restore_test_env.sh wham --probe-only    # 기능 확인(S5·S3 재실행)을 빼고 복원 + import 점검만
```

환경별로 `[0]`~`[9]` 단계와 `==== <환경> 판정: PASS|FAIL` 을 찍는다. 도중에 죽어도 원본을
되돌린다. import 점검은 `scripts/restore_probe.py` 가 한다. sam2 는 이 스크립트 대상이 아니다 —
`setup_sam2.sh --check` 로 본다.

**기능 확인은 같은 Pod 에서 원본 환경으로 먼저 돌린 결과와 견준다**(이름을 바꾸기 전에 한 번,
복원 뒤에 한 번 — wham 은 S5, trellis2 는 S3). 그만큼 시간이 더 든다(환경당 2~5분). 다른 Pod
에서 만든 파일을 기준으로 쓰지 않는다 — TRELLIS.2 는 Pod 에 따라 생성 결과가 다르다
(CONVENTIONS 8절). **이 기준으로 고친 판은 Pod 에서 아직 돌려 보지 않았다** (10/11 에 돌린
것은 그 전 판이고, 점검 오탐이 사라진 것은 그때 확인했다).

이력 — 처음 판(10/9)은 점검이 세 번 틀렸다(wham · trellis2 가 FAIL 로 찍혔으나 복원은 멀쩡했다) — 레포
모듈 경로 누락, 점검 스크립트 자신을 "환경 밖" 으로 셈, torch 가 실행 중에 만드는 임시 모듈
(`_ops.py` · `/tmp/…/_remote_module_non_scriptable.py`)을 "환경 밖" 으로 셈. 셋 다 고쳤고
경로 분류는 `tests/test_restore_probe.py` 가 고정한다. **FAIL 이 뜨면 원본 환경에 같은 점검을
돌려 대조한다** — 원본에서도 똑같이 나오면 복원 문제가 아니다.

**모델 가중치 캐시(`.cache/huggingface` 19G · `.cache/torch` 1.3G)는 담지 않는다.** TRELLIS·
TRELLIS.2 의 가중치가 여기 있다. 10/8 에 담으려다 당시 150GB 였던 볼륨의 쿼터를 채웠다.
증설로 공간은 생겼지만 **setup 스크립트가 다시 받아 오므로** 담지 않기로 했다. 아카이브
범위는 **환경 4종까지**로 확정이다.

### 확인 포인트
- `[8/8]` 의 **"sam2 가 환경 안에 있는가"** 가 True 여야 한다. False 면 editable 설치라
  환경이 레포 경로에 묶여 있다는 뜻이다.
- `ffmpeg 위치` 가 `$CONDA_PREFIX/bin` 이어야 한다. 시스템 ffmpeg 는 tar 에 담기지 않는다.

### 흔한 실패
- **다른 경로에 풀고 통과했다고 판단** — 원본이 살아 있으면 복원본이 원본을 참조하며 통과한다.
  거짓 통과다. 위 두 확인 포인트가 이것을 잡는다.
- **아카이브에 micromamba 바이너리를 빼먹음** — 새 Pod 에서 활성화할 수단이 없다.

---

## 부록: 레거시 — TRELLIS 1세대 (S3)

2026-09-09 에 TRELLIS.2 로 전환했다. 1세대 절차는 대조군·기준선 재현용으로 남긴다.
산출물은 `03_trellis/gen1/` 에 둔다.

### 3. TRELLIS 1세대 — 외형 복원 (S3)

```bash
micromamba activate trellis
python /workspace/repos/Video2UnityAvatar-Pipeline/scripts/run_trellis.py \
    --image /workspace/data/02_sam2/zombie_sample1/keyframes/key3_f00007.png \
    --out   /workspace/data/03_trellis/zombie_sample1 \
    --video
```

`--image`는 2단계 `keyframes/`에서 고른 RGBA PNG다. 좋은 프레임이 2장 이상이면 여러 개를
넘긴다(방위각 45° 이상 차이). `--video`는 턴테이블 mp4를 함께 렌더한다(+1-2분, 육안 확인용).

**산출물** (`--out` 아래):

| 경로 | 용도 |
|---|---|
| `<이름>.glb` | 메쉬 + 베이크 텍스처 → **5-2 정렬 입력** |
| `textures/<이름>_tex_0.png` | 2048² 텍스처 → **Unity Material** |
| `input_0.png` | 모델이 실제로 본 전처리 입력(알파 crop → 518²). G1a 디버깅용 |
| `params.json` | 입력·파라미터·시간·VRAM·메쉬 통계 |
| `preview_gs.mp4` / `preview_mesh.mp4` | `--video` 지정 시 턴테이블 |

**소요 시간** (4090, 키프레임 1장, 2026-09-02 실측):

| 구간 | 첫 실행 | 이후 |
|---|---|---|
| 모델 다운로드 + 로드 | 약 80s | **약 56s** (다운로드만 생략, 볼륨→GPU 로드는 매번 발생) |
| 생성 | 약 6s | 약 6s |
| GLB 변환 (단순화 + 2048² 베이킹) | 약 20s | 약 20s |
| **총계** | **약 111s** | **약 85s** |

### 확인 포인트
- `params.json`의 `input_has_alpha`가 `true`인지 본다. `false`면 rembg가 배경을 뗀 것이라
  마스크 품질을 의심해야 한다 (로그에 `[경고] 알파 없음`이 찍힌다).
- `peak_vram_gb` **약 9.7GB** (24GB 중 40%). 크게 벗어나면 파라미터가 달라진 것이다.
- 정점·면 수도 `params.json`에 남는다 (실측 4,770 / 6,552). 이전 실행과 대조한다.
- GLB를 Blender에 임포트해 **뒷면**을 본다. 앞면만 그럴듯한 경우가 있다.
- 얼굴 디테일은 기대하지 않는다 — 좀비 컨셉에서는 허용 범위로 판단했다.

### 흔한 실패
- **환경 혼동** — `trellis` 환경에서 돌려야 한다. `wham`/`sam2`에는 TRELLIS가 없다.
- **알파 없는 입력** — SAM2 키프레임은 RGBA라 정상이지만, 다른 경로로 만든 PNG를 넣으면
  rembg(u2net)를 타서 마스크가 달라진다. 경고를 흘려보내지 않는다.
- **transformers 배너** — 실행 첫머리의 `[transformers] Disabling PyTorch …` 두 줄은
  무해하다. 이미지 경로는 transformers를 타지 않는다.
- **텍스처 소실** — GLB를 FBX로 변환하거나 Mixamo를 경유하면 텍스처가 떨어져 나간다.
  FBX에서 되살리려 하지 말고 **원본 GLB에서 직접 추출**한다:

  ```bash
  python scripts/glb_tex.py char1.glb ~/data/03_trellis/char1/textures
  ```

  캐릭터가 여러 개면 출력 폴더를 반드시 나눈다(파일명이 겹친다).


---

## 부록: 단계별 산출물 한눈에

| 단계 | 입력 | 출력 | 위치 |
|---|---|---|---|
| 2. SAM2 | 원본 mp4 | 마스크, 마스킹 클립, 키프레임 1차 후보 | Pod `/workspace/data/02_sam2/` |
| 4. WHAM | 마스킹 클립 | `wham_output.pkl`, `overlay.mp4` | Pod `/workspace/data/04_wham/` |
| 4.5. 키프레임 재선정 | 마스크 + pkl + 원본 mp4 | 갱신된 키프레임 PNG · `candidates.json`, `_s2pick/` | Pod `/workspace/data/02_sam2/<샘플>/keyframes/` |
| 3. TRELLIS | 키프레임 PNG (재선정 1위) | GLB, 텍스처 PNG, `params.json` | Pod `/workspace/data/03_trellis/` |
| 5-1. SMPL 메쉬 | pkl | obj, joints json | Pod `/workspace/data/05_smpl_mesh/<샘플명>/` |
| 5-2. 정렬 | GLB + obj | `aligned.blend` | 맥북 |
| 5-3. 아마추어 | `aligned.blend` + joints | `rigged.blend` | 맥북 |
| 5-4. 웨이트 | `rigged.blend` | `transferred.blend` | 맥북 |
| 5-4b. 경계 스무딩 (선택) | `transferred.blend` | `<샘플>_wfix/transferred.blend` + `_smooth_params.json` | 맥북 |
| 5-5. 베이킹 | `transferred.blend` + npz | `animated.blend` | 맥북 |
| 5.6. G4 | `animated.blend` + `clip_roles.json` | `g4_<클립>.json` | 맥북 |
| 6. Unity | `animated.blend` | `zombie_wham.fbx` | 맥북 |
