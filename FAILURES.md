# Crosscheck Relay — 실패 모드와 안전장치

## 1. 실패 모드 13종

### 시스템(루프) 레벨

| # | 실패 모드 | 증상 | 출처 |
|---|-----------|------|------|
| 1 | Nodding Loop (끄덕임 루프) | 독립 검증 없이 자기 결과에 스스로 동의, machine-speed 로 실수 누적 | Loop Engineering: The Anthropic Playbook |
| 2 | Amnesiac Loop (건망증 루프) | 상태를 디스크에 저장하지 않아 매 세션 똑같은 작업 반복 | Loop Engineering: The Anthropic Playbook |
| 3 | Kitchen Sink (키친 싱크) | 수도꼭지 고쳐달라니 주방 전체 리모델링 — 작업 범위 무단 확장 | AI미래통섭클럽 - 카르파시가 쏘아올린 루프 엔지니어링 |
| 4 | Token Blowout (토큰 폭주) | 정지 조건 부재로 밤새 무의미한 수정 반복, 수천 달러 비용. 예산 상한이나 검증이 없으면 비용이 크게 늘 수 있으며, 검증 없는 루프는 compounding errors·hallucinated progress·goal drift·doom loop 생산 | Ziggle Script / Developers Digest (2026-07-19 확인) |
| 5 | Cognitive Surrender (인지적 항복) | 루프 결과에 무비판적 의존 → 인간 판단력 퇴화 | Addy Osmani |
| 6 | Context Exhaustion (컨텍스트 고갈) | **루프를 실제로 부수는 주범.** 컨텍스트 창이 차면 성능 저하 — 잘 설계된 루프도 쓰레기를 생산. 오케스트레이터 컨텍스트는 서브에이전트 왕복마다 누적(예: 3에이전트×2,000토큰×10사이클 = 6만 토큰)  | Developers Digest / MindStudio (2026-07-19 확인) |
| 7 | Stop hook 무한 루프 | Stop hook 이 exit 2 로 강제 계속시킬 때 `stop_hook_active` 플래그를 확인하지 않으면 이미 강제 계속 상태에서 또 차단 → 무한 반복 | claudefa.st (2026-07-19 확인) |

### 위임(서브에이전트) 레벨

| # | 실패 모드 | 증상 | 출처 |
|---|-----------|------|------|
| 8 | 토큰 소모 배수 | 서브에이전트 약 1.5~2배, 에이전트 팀 약 3~7배로 알려진 추정치([SOURCES.md](SOURCES.md) §8) | LaoZhang AI Blog / Nimbalyst |
| 9 | 조율 병목 (Orchestration bottleneck) | 5개 이상 스폰 시 결과 요약·병합 과정에서 메인 컨텍스트 포화, 조율 오버헤드 | Totalum Blog / hidekazu-konishi.com |
| 10 | 요약으로 인한 정보 손실 | 서브에이전트가 상세를 버리고 요약만 반환 → 메인이 세부 단서를 놓침 | 짐코딩 YouTube / Hacker News |
| 11 | 잘못된 자동 위임 | description 이 모호하면 엉뚱한 에이전트가 스폰되거나 필요한 에이전트가 무시됨 | Claude Code Docs / hidekazu-konishi.com |
| 12 | 승인 미비 자동 거부 | 백그라운드 에이전트는 승인 프롬프트를 띄울 수 없어 권한 필요 도구 호출이 자동 거부 → 작업 실패 | hidekazu-konishi.com / Claude Code Docs |
| 13 | 동일 파일 이중 배정 | 병렬 에이전트 머지 충돌·무음 덮어쓰기의 최다 원인. **워크트리 격리는 충돌을 지연시킬 뿐 제거하지 않음** — 다만 리뷰 가능한 git 충돌로 표면화됨 | Intility Engineering / Developers Digest worktrees 플레이북 (2026-07-19 확인) |

## 2. 안전장치 13종

1. **3대 하드 스톱** — ①최대 반복 횟수(Max iterations) ②무진척 감지(No-progress detection) ③토큰/달러 예산 상한. **하나라도 없으면 설계 미통과.** (🤖 The Agentic Loop - Practical Field Guide)
2. **메이커-체커 분리** — 검증을 코드 짠 모델이 아닌 별도 모델·별도 지시문에 맡김 (페블러스)
3. **Human Checkpoint** — 머지·배포 등 비가역 행동 전 반드시 사람 승인 (Loop Engineering: The Anthropic Playbook)
4. **외부 기억 장치** — `learnings.md`/`STATE.md` 로 세션 간 지식 영속화, 중복 작업 방지 (MindStudio)
5. **description 튜닝** — "use proactively" 같은 트리거 문구 + 결과물 형식 명시로 호출·반환 신뢰도 향상 (Claude Code Docs / Professor Glitch)
6. **도구 최소권한** — 연구용 에이전트에는 Write 권한을 아예 박탈 (hidekazu-konishi.com / InfoQ)
7. **SubagentStop 훅** — 종료 시 테스트 통과·보안 키 포함 여부 체크, 메인 병합 전 차단 (Totalum Blog / hidekazu-konishi.com)
8. **파일 반환** — 상세 결과는 파일로 저장하고 요약 + 파일 경로만 반환 (실무 보완책)
9. **스폰 상한** — 병렬 스폰 3~5개 스위트 스팟 준수 ([SOURCES.md](SOURCES.md) §6)
10. **컴팩션·상태 외부화** — 구조화 요약으로 컨텍스트 60~80% 축소, 반복 간 상태는 파일·git 으로 외부화 (MindStudio / Developers Digest, 2026-07-19 확인)
11. **stop_hook_active 확인** — Stop hook 스크립트에서 이 플래그가 true 면 추가 차단 금지 (claudefa.st, 2026-07-19 확인)
12. **파일 배정 분리** — 두 에이전트에 같은 파일을 배정하지 않는다. 머지 위생(coordination + merge hygiene)은 설계로 확보하는 것이지 가정하는 것이 아님 (Intility / aakashx, 2026-07-19 확인)
13. **일일 지출 상한** — `/schedule` 루틴에는 **떠나기 전에** 일일 예산 상한을 설정 (Developers Digest, 2026-07-19 확인)

## 3. 실패 모드 ↔ 안전장치 대응표

| 실패 모드 | 1차 안전장치 |
|-----------|--------------|
| 1 끄덕임 루프 | 2 메이커-체커 분리 |
| 2 건망증 루프 | 4 외부 기억 장치 |
| 3 키친 싱크 | 1 하드 스톱(범위·정지 조건 명세) |
| 4 토큰 폭주 | 1 하드 스톱 + 13 일일 지출 상한 |
| 5 인지적 항복 | 3 Human Checkpoint |
| 6 컨텍스트 고갈 | 10 컴팩션·상태 외부화 + 8 파일 반환 |
| 7 Stop hook 무한 루프 | 11 stop_hook_active 확인 |
| 8 토큰 배수 | 9 스폰 상한 (+ DECISION.md 계층 판정: 낮은 계층 우선) |
| 9 조율 병목 | 9 스폰 상한 |
| 10 정보 손실 | 8 파일 반환 |
| 11 잘못된 자동 위임 | 5 description 튜닝 |
| 12 승인 미비 자동 거부 | 6 최소권한 (승인 필요 도구 배제) |
| 13 동일 파일 이중 배정 | 12 파일 배정 분리 |
