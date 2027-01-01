# Crosscheck Relay — 아키텍처 패턴

계층 표기: **루프** = 시스템 레벨(트리거·반복·정지) / **위임** = 서브에이전트 레벨(스폰·격리·병합).

## 1. 실행 패턴

| 패턴 | 계층 | 동작 | 장점 | 단점 | 출처 |
|------|------|------|------|------|------|
| Plan → Execute → Verify | 루프 | 계획 작성 후 단계별 구현·검증. 대부분의 루프 출발점 | 기본형 | — | AI Sparkup |
| Loop-until-dry (= Loop until done) | 루프 | 새 발견이 없을 때까지(N회 연속 무진척) 파인더 에이전트를 계속 스폰. 버그 사냥·이슈 발굴 | 완전 탐색 | 무진척 감지 없으면 폭주 | AI Sparkup / LangChain Deep Agents |
| Self-correcting retry | 루프 | 실패 시 에러 로그 + 원래 계약을 다시 먹여 성공까지 반복 | 자동 복구 | 원인 미해결 시 doom loop | AI Sparkup |
| Morning Triage Loop | 루프 | 매일 아침 전날 CI 실패·오픈 이슈·커밋을 읽어 처리 항목을 상태 파일에 정리, 수정 초안 생성 | 정기 유지보수 | — | Addy Osmani |
| CI-triggered repair | 루프 | 빌드 실패 시 에러 로그를 계약으로 삼아 복제→수정→검증→푸시 | CI 연동 자동 수리 | — | AI Sparkup |
| Ralph Wiggum 루프 | 루프 | Geoffrey Huntley의 `while true` bash 루프(프롬프트 파일 반복 주입)에서 유래. 공식 플러그인은 **Stop hook 이 세션 종료 시도를 가로채 같은 프롬프트를 재주입** — 외부 bash 루프 없이 세션 내에서 완료까지 반복 | 구현 단순, 공식 지원 | 완료 판정 없으면 무한 반복 | anthropics/claude-code plugins/ralph-wiggum (2026-07-19 확인) |
| Isolate High-volume Operations (노이즈 격리) | 위임 | 대량 출력 작업을 서브에이전트에 밀어 넣어 주 창을 깨끗하게 유지 | 컨텍스트 보존 | 요약 시 정보 손실 가능성 | hidekazu-konishi.com |
| Parallel Fan-out (병렬 탐색/위임) | 위임 | 여러 독립적 조사·작업을 동시 수행. 루프 관점: 단일 루프가 수십 개 에이전트에게 작업을 한꺼번에 뿌림 | 실행 시간 단축 | 토큰 소모 증가, 요약 병합 병목 | Claude Code Docs / Why Everyone is Talking About Agentic Loops? |
| Sequential Pipeline (순차 파이프라인) | 위임 | 에이전트 A의 출력을 B에게 전달하며 단계별 진행 | 복잡한 워크플로우 구조화 | 단계별 대기 시간(Latency) | Totalum Blog |
| Role Panels (전문가 패널) | 위임 | 동일 사안을 보안·성능·테스트 등 다른 관점 에이전트들이 검토 | 다각도 검증 | 비용 최상 | hidekazu-konishi.com |
| Dynamic Subagents (동적 위임) | 위임 | 코드 인터프리터로 모델이 루프·조건문을 작성해 프로그래밍적으로 스폰 | 대규모(수백 개) 작업 자동화 | 제어 복잡도 증가 | LangChain Deep Agents |
| Scout then Build (정찰 후 구축) | 위임 | 읽기 전용 에이전트로 지도를 먼저 그린 후 메인 세션이 구현 | 구현 정확도 향상 | 초기 정찰 비용 | Professor Glitch |

## 2. 검증 패턴 (메이커-체커 계열)

공통 원리: **만든 쪽과 판정하는 쪽을 분리한다** — 코드를 작성한 모델은 자기 작업에 너무 관대함 (Addy Osmani / 페블러스).

| 패턴 | 동작 | 출처 |
|------|------|------|
| Two-stage review | 명세 준수 리뷰 + 코드 품질 리뷰를 각각 독립 서브에이전트가 수행 | AI Sparkup |
| Adversarial Verification (적대적 검증) | 한 에이전트의 결론을 다른 에이전트가 반박하도록 유도. 발견 내용을 독립 서브에이전트가 검증할 때까지 루프. 허위 정보 감소, 토큰 소모 극심 | LangChain Deep Agents / LaoZhang AI Blog / Totalum Blog |
| Evaluator-optimizer | 생성자가 응답 → 평가자가 피드백 → 생성자가 재개선하는 사이클 | State of AI Agents 2024 |
| Stop hook 검증 루프 | Stop hook 이 종료 시점에 테스트·빌드 상태를 검사, 미완료면 exit 2 로 강제 계속. 훅 타입에 command 외 prompt(단일턴 LLM 판정)·agent(멀티턴 도구 검증)도 존재 | claudefa.st / disler/claude-code-hooks-mastery (2026-07-19 확인) |
| Quality streak | 1회 통과가 아니라 **연속 N회(예: 10회) 클린 통과**를 종료 조건으로 — 산발적 실패 억제 | Developers Digest - Loop Engineering Definitive Guide (2026-07-19 확인) |
| 모델 패밀리 교차 검증 | 서로 다른 모델 패밀리가 상대 출력을 평가 | Developers Digest (2026-07-19 확인) |

## 3. 루프 3동사 — Claude Code 내장 루프 도구 (2026-07-19 확인)

> `/goal`의 가용성은 환경에 따라 다르다. [SOURCES.md](SOURCES.md) §9 참고.

| 동사 | 의미 | 특성 |
|------|------|------|
| `/goal` | **조건이 참이 될 때까지** 실행 후 정지 | 별도 판정자(기본 Haiku)가 외부 검증. 조건은 4요소(DECISION.md 참조), 4,000자 제한. `/goal`(상태 확인), `/goal clear`(종료) |
| `/loop` | **지켜보는 동안 반복** (타이머·자가 페이스) | 최소 간격 1분. Esc 로 중단 |
| `/schedule` | **부재 중 실행** (클라우드 크론) | 최소 간격 1시간. `claude/` 접두 브랜치로 격리. 일일 지출 상한 설정 가능. `/schedule list/update/run` |

- 방치된 루프는 7일 후 자동 만료. 세션이 바쁠 때 도래한 스케줄은 유휴 시 1회만 발화(백로그 없음).
- 커스텀 기본 루프 동작: `.claude/loop.md` 또는 `~/.claude/loop.md` 로 재정의.
(출처: Developers Digest - The Definitive Guide to Loop Engineering / Mervin Praison - Slash Loop Explained)

## 4. 실전 루프 사례 모음 (Developers Digest 11종 중 발췌, 2026-07-19 확인)

- Build-test-fix pair(`/loop`): 빌더가 코드 작성 ↔ 체커가 테스트·타입·린트 실행 후 깨진 곳만 보고, 깨끗해질 때까지 왕복
- Five-minute maintainer(`/loop 5m`): 사이클마다 작은 변경 1건을 검증하고 커밋 1개로 남김
- Production error sweep(`/goal`): 실행 가능한 에러만 분류(트랜지언트·서드파티 노이즈 무시), 회귀 테스트와 함께 수정
- Overnight PR routine(`/schedule`): 빌드 실패 자동 수정, 리뷰 코멘트 응답
- Human-in-the-loop approval queue(`/loop`): approve/revise/skip 대기 지점을 명시적으로 배치
