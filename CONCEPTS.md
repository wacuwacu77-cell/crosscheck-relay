# Crosscheck Relay — 개념 레퍼런스

> 2026년 신생 개념군. 정의가 유동적이며 출처 간 견해 차이는 [SOURCES.md](SOURCES.md) 에 병기. 답변 시 출처를 함께 인용할 것.

## 1. 루프 엔지니어링

### 정의

개발자가 AI 에이전트에게 직접 프롬프트를 입력하는 **조작자(Operator)** 에서 벗어나, 에이전트에게 지시를 내리는 **시스템(루프)을 설계하는 설계자(Designer)** 로의 전환.
(출처: Addy Osmani - Loop Engineering / The New Stack - "The Anthropic leader who built Claude Code says he ditched prompting")

### 기원 타임라인

1. **2026년 6월 초** — Peter Steinberger(OpenClaw 창시자)가 에이전트에 직접 지시하기보다 지시를 반복해 내리는 루프를 설계하자는 취지의 글을 게시 (출처: Loop Engineering: The Anthropic Playbook)
2. **며칠 뒤** — Boris Cherny(Anthropic Claude Code 팀장)도 자신의 업무가 루프 작성으로 옮겨 갔다는 취지로 언급
3. **2026-06-07** — Addy Osmani 블로그 포스트로 '루프 엔지니어링' 명칭 정식화 (출처: Addy Osmani / 페블러스 - 루프 엔지니어링이란)

### 엔지니어링 계보 4단계

| 단계 | 시기 | 핵심 질문 | 초점 | 출처 |
|------|------|-----------|------|------|
| 프롬프트 엔지니어링 | 2022~2024 | 무엇을 말할 것인가? | 개별 지시문의 품질 | Loop Engineering: The Quiet Revolution |
| 컨텍스트 엔지니어링 | 2025 | 무엇을 창에 채울 것인가? | 모델이 보는 맥락(문서·히스토리) 관리 | Gerald Chen's Tech Blog |
| 하네스 엔지니어링 | 2025~2026 | 어떤 환경을 구축할 것인가? | 단일 에이전트 실행 환경(도구·권한·메모리) | 요즘IT - "제가 정말 루프 엔지니어링까지 알아야 할까요?" |
| 루프 엔지니어링 | 2026~ | 어떤 시스템을 구축할 것인가? | 하네스를 스케줄로 돌리고, 스스로 도우미를 생성하며 피드백을 처리하는 외부 시스템 | Loop Engineering: The Anthropic Playbook |

### 하네스 vs 루프 경계

- **하네스** = 단일 에이전트 실행을 무장시키는 **작업장**
- **루프** = 그 하네스를 타이머에 맞춰 가동하고 결과를 스스로에게 다시 먹이는 **공장/시스템**
- 루프는 하네스보다 한 층 위의 상위 개념으로 구분됨 — 단, 이견 존재([SOURCES.md](SOURCES.md) §1)
(출처: Addy Osmani / 메이커 에반 - 루프 엔지니어링이 답이다 / Loop Engineering: Why Everyone is Talking About Agentic Loops?)

### 루프의 해부학 — 구성요소 명칭 대응표

소스별로 부품 명칭·분류가 상이함. 답변 시 어느 소스 기준인지 밝힐 것.

| 구분 요소 | Addy Osmani / Claude Code | Shubham Saboo / Gerald Chen | Anthropic Docs / 기타 |
|-----------|---------------------------|------------------------------|------------------------|
| 시작 장치 | Automations (스케줄, 트리거) | Trigger (언제 시작하는가) | Heartbeat (심장박동) |
| 작업 단위 | Worktrees (격리된 작업 공간) | Execution (무엇을 수행하는가) | Act (실행) |
| 지식 저장 | Skills (프로젝트 암묵적 지식) | (명시 없음) | Playbook (각본) |
| 외부 연결 | Connectors (MCP 기반 도구 연결) | (명시 없음) | Hands (손) |
| 검증 주체 | Sub-agents (메이커-체커 분리) | Verification/Proof (성공의 증거) | Checker (검수관) |
| 상태 유지 | State/Memory (디스크 기반 영속성) | Memory/State (다음 실행에 남길 것) | Notebook (기록장) |
| 정지 조건 | /goal (검증 가능한 종료 기준) | Stop Condition (종료 조건) | Termination Logic (종료 로직) |

- 기본 사이클: **발견(Discover) → 계획(Plan) → 실행(Execute) → 검증(Verify) → 반복(Iterate)** (출처: PyTorchKR 학습 자료)
- **모든 소스 공통 필수 요건: 검증(Verification) + 상태 보존(Persistence/Memory)** (출처: Loop Engineering: The Anthropic Playbook)

## 2. 서브에이전트

### 정의와 격리 컨텍스트

메인 세션이 특정 작업을 위해 스폰(spawn)하는 **별도의 Claude 인스턴스**. 독립적인 컨텍스트 윈도우, 커스텀 시스템 프롬프트, 도구 권한 및 권한 범위를 가짐. 주 대화의 기록이나 이미 읽은 파일을 보지 못하며, **오직 위임 메시지(Task message)를 통해서만** 브리핑을 전달받음.
(출처: Claude Code Docs - Create custom subagents / Subagents in the SDK / hidekazu-konishi.com / Professor Glitch)

### 생성 방법

- `.claude/agents/*.md` 마크다운 파일 내 YAML frontmatter 로 정의
- 또는 대화창 내 `/agents` 명령어로 인터랙티브 생성
(출처: Claude Code Docs / Engineering Blog by Dale Seo)

### frontmatter 주요 필드

| 필드 | 역할 |
|------|------|
| name | 식별자 |
| description | 위임 트리거 (자동 위임의 매칭 기준) |
| tools | 허용 도구 |
| model | 모델 선택 |
| maxTurns | 최대 턴 수 (무한 루프 방지) |
| memory | 지속성 메모리 |
| background | `true` 시 상시 백그라운드 실행 — 린터·테스트 감시처럼 메인 작업과 항상 병렬로 도는 에이전트용 (2026-07-19 확인, 출처: Claude Code Docs ko/agents) |
| isolation | `worktree` 시 임시 Git worktree(격리된 체크아웃)에서 실행 — 메인 작업 디렉토리에 영향 없음 (출처: Claude Code Docs / AI Sparkup) |

(출처: Claude Code Docs - Create custom subagents / Engineering Blog by Dale Seo)

### 호출 방식 3가지

1. **자동 위임(Automatic delegation)** — Claude가 작업 설명과 서브에이전트 description 을 비교해 적합 판단 시 자동 할당 (Claude Code Docs / Professor Glitch)
2. **명시적 호출(Explicit invocation)** — 자연어로 이름 지정 또는 @-mention 으로 특정 서브에이전트 실행 보장 (Claude Code Docs / hidekazu-konishi.com)
3. **세션 와이드 모드** — `--agent <name>` 플래그로 전체 세션이 해당 서브에이전트의 시스템 프롬프트·도구 제한을 기본값으로 사용 (hidekazu-konishi.com / Claude Code Docs)

### 모델 라우팅

`model` 필드로 에이전트별 모델 할당. 저비용/고속 작업 → haiku, 복잡한 추론 → opus 식으로 비용·품질 균형 조절. (출처: Nimbalyst / Engineering Blog by Dale Seo)

### 빌트인 에이전트

- **Explore** — 코드 탐색용 (Haiku 기반)
- **Plan** — 계획 수립용
- **general-purpose** — 복합 작업용
(출처: Claude Code Docs / hidekazu-konishi.com)

## 3. 인접 개념과의 경계

| 비교 | 구분 | 출처 |
|------|------|------|
| vs **에이전트 팀** | 서브에이전트 = 허브 앤 스포크(Hub-and-spoke), 부모에게만 보고하고 사라짐. 에이전트 팀 = 팀원 간 직접 통신(P2P) + 공유 작업 목록을 통한 자율 조정 | LaoZhang AI Blog / Claude Code Docs - Orchestrate teams / MadPlay |
| vs **스킬(Skills)** | 스킬 = 주 대화 컨텍스트 **내에서** 실행되는 재사용 절차/프롬프트. 서브에이전트 = **격리된 별도 윈도우**의 독립 워커 | Totalum Blog / Professor Glitch / Dale Seo |
| vs **훅(Hooks)** | 훅 = 에이전트 루프 특정 시점의 **결정론적 코드(스크립트)**. 서브에이전트 = **확률적 추론**을 하는 AI 모델 인스턴스 | Totalum Blog / Dale Seo |

### 통신·스폰 제약

- **직접 통신 불가**: 형제 서브에이전트끼리 대화 불가 — 반드시 부모 에이전트 경유 (MadPlay / 짐코딩 YouTube)
- **중첩 깊이 제한**: 최대 5레벨. 단, 특정 버전 문서는 "생성 불가"로 명시하기도 함 → [SOURCES.md](SOURCES.md) §7 (hidekazu-konishi.com / Claude Code Docs)
- **포크(Forks)**: 일반 서브에이전트와 달리 **부모의 대화 기록 전체를 상속**받아 시작하는 특수 워커 (Claude Code Docs / hidekazu-konishi.com)

## 4. 루프 안의 위임 구조 (루프 × 서브에이전트 접점)

### 위임 형태 5가지

| 형태 | 요지 | 출처 |
|------|------|------|
| 메이커-체커 분리 | 코드를 작성한 모델은 자기 작업에 너무 관대 → 다른 지시를 가진 두 번째 에이전트가 오류를 잡아야 함 | Addy Osmani |
| 병렬 위임 (Fan-out) | 단일 루프가 작업을 수십 개 에이전트에게 한꺼번에 뿌려 병렬 처리 | Why Everyone is Talking About Agentic Loops? |
| 워크트리 격리 | `isolation: worktree` 로 각자 독립된 체크아웃에서 작업, 충돌 방지 | AI Sparkup |
| 중첩 서브에이전트 | 재귀적 분해(Recursive decomposition) — 서브에이전트가 자신의 서브에이전트를 생성, Claude Code 최대 5단계 | Build Agent Loops in Claude Code |
| 전문가 배치 | 오케스트레이터 아래 리서치·엔지니어링·QA 전문가를 트리 구조로 배치 | PyTorchKR |

### 위임이 발생하는 단계 / 스폰 시점

| 시점 | 상황 | 출처 |
|------|------|------|
| 탐색/조사 — 병렬 탐색(Fan-out) | 독립적인 여러 조사 경로(프론트/백엔드/API)를 동시 실행해 시간 단축 | hidekazu-konishi.com / Claude Code Docs - Orchestrate teams |
| 탐색/조사 — 대량 출력 격리 | 고용량 로그 분석, 수백 개 파일 읽기, 대규모 grep 등 메인 컨텍스트 오염 위험 "노이즈" 작업 | Claude Code Docs - How the agent loop works / hidekazu-konishi.com |
| 실행/구현 — 순차 체인 | 분해된 하위 목표(Sub-goals)를 워커에게 할당, 앞 에이전트의 결과를 다음 입력으로 쓰는 파이프라인 | BigDatapediaAI - Google ADK Part 03 / Totalum Blog |
| 검증/리뷰 — 검증 전용 | 결과물이 시스템을 떠나기 전 '적대적 비평(Adversarial review)', 보안·스타일 독립 체크 — 반드시 독립 컨텍스트 | YouMind - 20가지 AI 루프 디자인 패턴 / Totalum Blog / Professor Glitch |

### 필수성

- 서브에이전트는 Osmani 의 6대 구성요소 중 하나. 특히 '자기 채점(Self-grading)' 문제 해결을 위한 필수 부품 (Addy Osmani)
- 단, 단일 에이전트 루프에서는 선택적 확장 요소로 설명되기도 함 (PyTorchKR)
- 반복 시스템 관점: 복잡한 프로젝트를 작고 관리 가능한 작업으로 나누어 반복 처리하는 "부품" (Dale Seo / 코딩알려주는누나 YouTube)
