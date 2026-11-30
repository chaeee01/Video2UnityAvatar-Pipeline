# 검증 결과 모음

README 에 있던 "검증 결과" 절을 옮긴 문서다(2026-11-30, 내용은 그대로). 날짜별 수치와 근거 경로의 원본은 [PROJECT_STATUS.md](PROJECT_STATUS.md) 8절,
최신 요약은 [docs/README.md](README.md) "현재 상태 요약", 그림 · 영상으로 보는 판은 공개 페이지 <https://chaeee01.github.io/Video2UnityAvatar-Pipeline/> 다.

> **읽을 때.** 아래 "135편을 제작해 게임에 적용했다" 는 2026-11-23 시점의 문장이다. 출시 게임에 적용된 것은 캐릭터 10종 · 클립 115편(2026-11-02 기준)이고,
> 11/23 에 만든 학교 좀비 2종 · 20편은 출시 빌드에 아직 들어가지 않았다(2026-11-30 사용자 확인).

### 최신 결과 (2026-10~11)

#### 제작 캐릭터 12종
![제작 캐릭터 12종](../site/assets/lineup_meshes_12.jpg)

좀비 8종(walker · listener · stalker · lurker · oiler · dog · teacher · student)과 플레이어 4종의 TRELLIS.2 메쉬 — 같은 조명 · 정면.
동작 클립은 135편을 제작해 게임에 적용했다(2026-11-23 기준). 실제 게임 내 재생 장면은 공개 페이지에 있다.

#### 품질 게이트와 수리
G4 클립 품질 게이트(`scripts/gate_g4.py`)로 납품 클립을 역검증했다 — 10/22 늘어남 · 발 쓸기 판정: 납품 86편(dog 제외) PASS 78 · ACCEPTED 8 · CHECK 0 · FAIL 0.
10/26 바닥 판정(추가 12편 포함, 결함 클립을 바닥 정렬판으로 교체한 뒤): 최종 98편 PASS 85 · ACCEPTED 13 · CHECK 0. 아래 두 그림은 게임팀 피드백(미끄러짐)과 파일럿 육안 검토(웨이트 전이 — G2r 은 무경고였다)로 찾아 고친 사례다 (각 그림 위: 수리 전 · 아래: 수리 후).

![listener 달리기 미끄러짐 수리 — 위 수리 전, 아래 수리 후](../site/assets/slide_listener_seq.jpg)

listener `run` 미끄러짐(10/19) — 위: 수리 전(무릎만 드는 제자리걸음) · 아래: 수리 후(이식판), 같은 시점 6프레임.
접지한 발이 몸 아래로 뒤로 쓸리지 않았다(골반 기준 쓸기 −0.003 / −0.051).
stalker `run_fwd` 의 동작을 listener 리그에 구운 이식판(−0.82 / −0.79)으로 교체.

![walker 웨이트 전이 부위 제약 — 위 제약 전, 아래 제약 후](assets/transfer_constraint_f138.png)

웨이트 전이 부위 제약(10/12, walker 파일럿 f138) — 하반신 확대, 위: 제약 전 · 아래: 제약 후(프레임 0 · 64 · 96 · 138 · 176).
팔을 벌리면 왼손과 허벅지 사이가 판자처럼 늘어났다 — 팔 메쉬 안의 작은 조각이 다리 본을 받은 오배정. 부위가 다른 작은 섬을
메쉬 연결로 되돌리자 ⑤ 엣지 561 → 0, 늘어난 엉덩이–팔 엣지 532 → 0, 판자 사라짐.

![listener 가랑이 — 왼쪽 전신(위치) · 수리 전 · 수리 후, run_04b f34](../site/assets/seam_crotch_listener.jpg)

![listener 겨드랑이 — 왼쪽 전신(위치) · 수리 전 · 수리 후, run f62](../site/assets/seam_armpit_listener.jpg)

웨이트 경계 스무딩(5-4b, 10/21) — 1차 전이의 딱 잘린 경계를 본 쌍 경계 N겹 안에서만 고른다.
위: listener 달리기(run_04b) f34 — 수리 전(리그 `listener_apose_06`) · 수리 후(가랑이 경계 스무딩 L_Hip:R_Hip 10겹 · 40회, 리그 `listener_apose_06_wfix_a`).
다리 사이의 늘어난 막이 사라졌다 — 04b 가랑이 0.10 초과 늘어난 엣지 471 → 0, 전체 579 → 72, 최장 0.179 → 0.119.
아래: listener 달리기(run — 이식판 `listener_x_stalker_run_fwd`) f62 — 수리 전(리그 `listener_apose_06`, 가랑이도 수리 전) · 수리 후(가랑이 + 겨드랑이 경계 스무딩
L/R_Shoulder:Spine1·2 20겹 · 160회, 리그 `listener_apose_06_wfix` — 10/21 채택). 허리 높이에서 소매 옆으로 찢겨 나온 조각이 사라졌다 —
run · run_slow 왼쪽 겨드랑이 0.10 초과 266 · 257 → 0(run 에서 늘어남이 가장 큰 프레임은 f51, 그림은 조각이 실루엣 밖으로 보이는 f62).
왼쪽 전신 컷의 상자가 근접 영역. 출처 · 카메라는 [docs/assets/seam_figures_1121.md](assets/seam_figures_1121.md).

#### 이미지 재현 (11/07)
v2 통합 이미지 Pod 에서 walker_walk_02 를 원커맨드 Pod 구간 → 맥 `--resume` → FBX 까지 관통했다. S2 마스크는 참조와
192/192 픽셀 일치, S5 는 같은 masked.mp4 입력에서 pkl 완전 일치. 상세는 [PROJECT_STATUS](PROJECT_STATUS.md) 11/06~07 항목.

### 초기 검증 (2026-08, M1)

#### 동작 복원 (WHAM)
![WHAM 2D 재투영 검증](assets/wham_overlay.gif)

WHAM이 추정한 SMPL 파라미터에서 공식 J_regressor로 관절을 추출해 원본 영상에 2D 재투영한 결과입니다.
스켈레톤이 좀비 위에 정합하는 것으로 동작 복원이 정상임을 확인했습니다 (`scripts/overlay_vis.py`).

#### 외형 파이프라인 → Unity 반입 (v2 · 폐기 경로)
> **v2 · 폐기 경로의 기록이다.** 아래는 Mixamo 리깅으로 Unity Humanoid 반입을 확인한 초기 검증이며,
> 현재(v4)는 SMPL 골격 직접 리깅을 쓴다 — 아래 "통합" 절.

| Mixamo 애니메이션 | 에셋스토어 애니메이션 (호환성) |
|---|---|
| ![](assets/unity_mixamo_demo.gif) | ![](assets/unity_store_anim_demo.gif) |

TRELLIS 생성 메쉬 → Mixamo 리깅 → 텍스처 → Unity Humanoid 반입.
제3자 애니메이션이 그대로 재생되어 표준 Humanoid 규격 충족을 확인.

#### 통합 (SMPL 리깅 + WHAM 동작) — 완료
| 원본 영상 | Unity 재생 (리타겟팅 없음) |
|---|---|
| ![](assets/source_video.gif) | ![](assets/unity_wham_demo.gif) |

영상에서 추정한 WHAM 동작(69프레임)을 SMPL 골격으로 리깅된 TRELLIS
좀비에 직접 적용해 Unity에서 재생. 골격 통일(v4 설계)로 리타겟팅
단계 없이 원본 보행 패턴이 재현된다.
