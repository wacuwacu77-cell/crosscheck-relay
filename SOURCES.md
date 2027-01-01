# Crosscheck Relay — 출처 간 불일치 병기

> 답변 시 아래 주제는 단정하지 말고 반드시 A안/B안을 병기할 것. 새 리서치에서 기존 항목과 충돌하는 정보가 나오면 여기에 추가한다 (덮어쓰기 금지).

## 1. 루프의 계층 위치

- **A안**: 루프 엔지니어링은 하네스 엔지니어링보다 한 층 위의 상위 레이어 (Addy Osmani, Loop Engineering: The Anthropic Playbook)
- **B안**: 별도 레이어가 아니라 하네스 엔지니어링의 핵심 부분 집합 (Gerald Chen's Tech Blog)

## 2. 서브에이전트의 정의

- **A안**: 메인 에이전트 내부 로직을 분리한 별도 호출 구조 (Claude Code Docs)
- **B안**: 루프라는 상위 시스템이 서로 다른 역할의 독립 에이전트들을 관리하는 형태 (BigDatapediaAI)

## 3. 개념의 신규성

- **A안**: 2026년 모델 신뢰도가 임계치를 넘으며 등장한 완전히 새로운 패러다임 (The New Stack)
- **B안**: 예전부터 있던 'while 루프 모델'·'크론잡'에 판단력을 얹은 것뿐인 용어 장난 (개발동생 - "클로드 만든 개발자는 이제 프롬프트를 안씁니다" / 🤖 The Agentic Loop)

## 4. 서브에이전트 유용성

- **A안(옹호론)**: 컨텍스트 오염을 막고 모델 집중력을 유지하는 "Week 3 wall"의 유일한 해결책 (Professor Glitch / Engineering Blog by Dale Seo)
- **B안(회의론)**: 결국 텍스트 조각을 조합하는 "프롬프트 연극"에 불과하며, 오케스트레이션 자체가 우발적 복잡성(Accidental complexity)을 만든다 (Hacker News)

## 5. 설정 파일 명칭

- **A안**: CLAUDE.md 가 표준 (대부분 소스)
- **B안**: CLAUDE.md 는 독점적(proprietary) — AGENTS.md 등 오픈 표준으로 전환해야 (Hacker News / ZazenCodes)

## 6. 병렬성 한계

- **A안**: 시스템적으로 10개까지 병렬 큐잉 가능 (Totalum Blog)
- **B안**: 실제 생산성 스위트 스팟은 3~5개 (GitHub - rahulvrane/awesome-claude-agents)
- 참고: 워크트리 기준 실전 안정 수치는 개발자당 4~8개 (Developers Digest, 2026-07-19 확인). 200+ 서브에이전트/35개 레포 동시 실행 필드 리포트도 존재 (2026-05)

## 7. 중첩 스폰 능력

- **구버전**: 서브에이전트는 다른 에이전트를 스폰할 수 없음 (hidekazu-konishi.com 및 초창기 소스)
- **최신 공식 문서**: 깊이 5단계까지 중첩 스폰 가능 (Claude Code Docs - Create custom subagents)
- → 최신 공식 문서 기준을 우선하되, 답변 시 변경 이력을 밝힐 것.

## 8. 에이전트 팀 토큰 배수

- 약 3~7배로 알려져 있으나 작업 구성에 따라 달라지는 추정치이며 직접 측정한 값이 아니다. 수치를 인용할 때 단정하지 말 것. (참고: LaoZhang AI Blog / Nimbalyst)

## 9. `/goal` 명령 가용성 (문서 vs 실측)

- **A안(문서 기준)**: PATTERNS.md는 `/goal`을 `/loop`·`/schedule`과 나란히 Claude Code 내장 "루프 3동사"로 기재 (2026-07-19 확인 표기).
- **B안(실측)**: 2026-07-19 Claude Agent SDK 세션에서 `/goal` 호출 시 스킬/명령 목록에 `goal`이 등록되어 있지 않아 실행되지 않음 (`loop`, `schedule`은 정상 등록·실행됨).
- → 환경(빌드 버전·플랫폼)에 따라 `/goal` 가용성이 다를 수 있음. 사용 전 해당 세션의 스킬 목록에서 `goal` 존재 여부를 먼저 확인할 것. 없으면 `/loop`(간격 생략 시 자기 페이싱)로 대체 가능.

---

## 참고 리소스 (2026-07-19 확인)

### 국외

- VoltAgent/awesome-claude-code-subagents — 100+ 서브에이전트 컬렉션: https://github.com/VoltAgent/awesome-claude-code-subagents
- anthropics/claude-code ralph-wiggum 공식 플러그인: https://github.com/anthropics/claude-code/tree/main/plugins/ralph-wiggum
- disler/claude-code-hooks-mastery — 훅 심화: https://github.com/disler/claude-code-hooks-mastery
- FlorianBruniaux/claude-code-ultimate-guide — 에이전트 팀 워크플로우: https://github.com/FlorianBruniaux/claude-code-ultimate-guide
- Developers Digest — 루프 엔지니어링 정본 가이드: https://www.developersdigest.tech/blog/loop-engineering-definitive-guide
- Developers Digest — 워크트리 병렬 에이전트 플레이북: https://www.developersdigest.tech/blog/git-worktrees-claude-code-parallel-agents-guide
- MindStudio — 토큰 예산 관리: https://www.mindstudio.ai/blog/ai-agent-token-budget-management-claude-code
- Intility — Agent Teams & git worktrees 필드 리포트: https://engineering.intility.com/article/agent-teams-or-how-i-learned-to-stop-worrying-about-merge-conflicts-and-love-git-worktrees

### 국내

- Dale Seo — 서브에이전트: https://daleseo.com/claude-code-sub-agents/ · 에이전트 팀: https://daleseo.com/claude-code-agent-teams/
- Hyperithm 기술 블로그 — Claude Code 심화 활용법: https://tech.hyperithm.com/claude_code_guides_2
- wikidocs — Claude Code 완벽 가이드(루프 엔지니어링): https://wikidocs.net/368497 · 서브에이전트: https://wikidocs.net/333425
- GPTers — 루프 엔지니어링 6가지 부품: https://www.gpters.org/nocode/post/rupeu-enjinieoringiran-keulrodeu-kodeuro-aireul-dolrineun-siseutem-AwQBU9ekif2tjEi
- 쏙쏙 — agents view·백그라운드 세션 가이드: https://ssockssock.com/claude-code-agents-view-guide/
