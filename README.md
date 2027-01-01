# Crosscheck Relay

Crosscheck Relay는 여러 AI 코딩 도구가 역할을 나누어 일하고 서로의 결과를 검증하도록 안내하는 스킬입니다. Claude Code와 Codex에 설치해 사용하며, 코드 작성은 GitHub Copilot에 맡깁니다. 이름은 결과를 교차 검증(crosscheck)하며 작업을 이어받는다(relay)는 뜻입니다.

> **In English:** A skill for Claude Code and Codex that splits work across AI coding tools, keeps the writer separate from the reviewers, and records enough state to resume safely after usage limits. The documentation is in Korean.

직접 사용하며 만든 스킬이라 모델 이름과 역할 배정이 제작자의 환경에 맞춰져 있습니다. 설치한 뒤 [모델 설정](#설치)을 본인의 환경에 맞게 고쳐 사용하세요.

## 만든 목적

AI 에이전트 하나에 조사, 구현, 검증을 모두 맡기면 다음 문제가 생기기 쉽습니다.

- 자신이 만든 결과를 스스로 검증해 같은 실수를 놓칩니다.
- 작은 작업에도 큰 모델과 많은 단계를 사용해 시간과 사용량을 낭비합니다.
- 사용량 한도에 걸려 중단되면 어디까지 끝났는지 알기 어렵고, 같은 작업을 반복할 수 있습니다.
- 승인받은 범위를 넘어 파일을 바꾸거나 확인하지 않은 일을 완료했다고 보고합니다.

이 스킬은 **작성자와 검증자를 분리하고, 필요한 단계만 실행하며, 진행 상태와 근거를 남기는 것**으로 이 문제를 줄이고자 합니다.

## 작동 방식

```mermaid
flowchart LR
    A[요청] --> B[필요한 역할만 선택]
    B --> C[research<br/>조사]
    C --> D[plan<br/>계획]
    D --> E[challenge<br/>계획 반박]
    E --> F{사용자 승인}
    F --> G[implement<br/>Copilot이 작성]
    G --> H[test<br/>시험]
    H --> I[verify<br/>Claude가 검증]
    I --> J[audit1 · audit2<br/>고위험 작업 감사]
    J --> K[완료 보고]
```

그림은 모든 역할을 사용하는 경우입니다. 실제로는 작업에 필요한 역할만 고릅니다. 예를 들어 단순 조회는 바로 답하고, 동작이 바뀌지 않는 작은 수정은 작성과 시험만 진행합니다.

1. **작업을 분류합니다.** 요청 유형, 위험도, 동작 변경 여부를 기준으로 필요한 역할을 정합니다.
2. **역할마다 모델을 배정합니다.** 난도, 불확실성, 위험도, 필요 역량을 평가하고 실제로 사용할 수 있는 모델과 추론 강도를 선택합니다.
3. **승인된 범위에서 실행합니다.** 파일은 Copilot 한 명만 작성합니다. 요구사항이나 파일이 바뀌면 이전 검증 결과를 무효로 처리합니다.
4. **작성자와 분리해 검증합니다.** 검증이 필요한 작업은 작성자인 Copilot과 분리된 Claude가 확인합니다. 고위험 작업은 서로 다른 두 모델이 새 대화에서 차례로 감사하며, 두 번째 감사에는 첫 번째 판정을 알리지 않습니다.
5. **상태를 남깁니다.** 중단된 작업은 저장된 기록을 확인한 뒤 남은 단계부터 이어갑니다.

## 사용 모드

| 모드 | 사용하는 때 | 요청 예시 |
|---|---|---|
| A. 개념 답변 | 용어와 개념의 차이를 알고 싶을 때 | "서브에이전트와 에이전트 팀은 뭐가 달라?" |
| B. 시스템 설계 | 자동화나 여러 에이전트의 구조를 정할 때 | "매일 보고서를 만드는 에이전트 루프를 설계해줘" |
| C. 에이전트 정의 | Claude Code나 Codex의 개인 에이전트를 만들 때 | "읽기 전용 리뷰 에이전트를 만들어줘" |
| D. 실패 진단 | 중복 실행, 지연, 계획 이탈의 원인을 찾을 때 | "이 작업이 왜 두 번 실행됐는지 진단해줘" |
| E. 실행 | 승인된 작업을 역할별로 수행할 때 | "이 기능을 구현하고 독립검증까지 해줘" |

구조를 설계할 때는 단일 프롬프트, 단일 에이전트, 서브에이전트, 에이전트 팀, 루프 순서로 검토하고 문제를 해결할 수 있는 가장 단순한 방식을 고릅니다.

## 구성

| 구분 | 파일 | 내용 |
|---|---|---|
| 시작점 | [SKILL.md](SKILL.md) | 사용 모드와 작업별로 읽을 문서 |
| 지식 | [CONCEPTS](CONCEPTS.md), [PATTERNS](PATTERNS.md), [FAILURES](FAILURES.md), [DECISION](DECISION.md), [SOURCES](SOURCES.md) | 개념, 설계 패턴, 실패 유형과 안전장치, 판단 기준, 출처 간 차이 |
| 실행 규칙 | [WORKFLOW](WORKFLOW.md), [ROUTING](ROUTING.md), [MODEL_ROUTING](MODEL_ROUTING.md), [OPERATIONS](OPERATIONS.md), [CHECKS](CHECKS.md) | 역할 선택, Superpowers 연결, 모델 배정, 승인과 검증 절차, 기록 양식 |
| 설정 | [stages.json](stages.json) | 역할별 기본 모델, 반복 한도, 필수 확인 항목 |
| 선택과 배정 | `stage_planner.py`, `model_router.py` | 필요한 역할과 사용할 모델 선택 |
| 한도 대기와 재개 | `local_advisory.py`, `handoff_runner.py`, `quota_status.py`, `stage_telemetry.py` | 사용량 한도 확인, 다른 도구로 대체, 중단 후 재개, 실행 기록 |
| 역할 파일 | [agents/codex](agents/codex), [agents/claude](agents/claude) | Codex용 역할 5개, Claude Code용 역할 2개 |

로컬 실행기(`local_advisory.py`)의 자동 대체와 재개는 조사, 계획, 계획 반박 단계에서만 사용합니다. 파일을 작성하는 단계는 다른 도구로 자동 전환하지 않습니다.

## 설치

Python 3.10 이상이 필요하며, Windows의 Python 3.13에서만 시험했습니다. 아래 명령은 이 저장소를 내려받은 폴더에서 PowerShell로 실행하며, 같은 이름의 기존 파일을 덮어씁니다. 이미 설치했다면 기존 폴더를 먼저 백업하세요.

**1. 스킬 파일 18개를 복사합니다.** Codex에 설치할 때는 첫 줄의 `.claude`를 `.codex`로 바꿉니다.

```powershell
$dest = "$HOME\.claude\skills\crosscheck-relay"
New-Item -ItemType Directory -Force $dest | Out-Null
Get-ChildItem -File | Where-Object { ($_.Extension -in '.md', '.py' -or $_.Name -eq 'stages.json') -and $_.Name -notmatch '^(README\.md|test_.*|smoke_handoff\.py)$' } | Copy-Item -Destination $dest
```

**2. 필요하면 역할 파일을 복사합니다.** `agents/claude/*.md`는 `~/.claude/agents/`에, `agents/codex/*.toml`은 `~/.codex/agents/`에 넣습니다.

**3. 모델 설정을 확인합니다.** [stages.json](stages.json)과 역할 파일에 적힌 모델을 본인의 계정에서 사용할 수 있는지 확인합니다. 사용할 수 없는 모델이 있으면 [MODEL_ROUTING.md](MODEL_ROUTING.md)와 `model_router.py`의 배정표도 함께 조정합니다.

[Superpowers](https://github.com/obra/superpowers)를 함께 설치하면 작업 유형에 맞는 개발 절차를 [ROUTING.md](ROUTING.md)에 따라 연결합니다. 설치하지 않으면 해당 절차가 필요한 단계는 중단되며, 승인된 대체 절차가 있어야 진행할 수 있습니다.

Copilot의 사용량 한도를 조회하려면 별도 Python 환경에 `github-copilot-sdk==1.0.35`가 필요합니다. 한도 설정 방법은 [WORKFLOW.md](WORKFLOW.md)에 있습니다.

## 안전 원칙

- 설치만으로 예약 작업, 무인 반복, 유료 호출, GitHub 변경이 시작되지 않습니다.
- 빌드, 배포, 푸시, 병합, 외부 발송은 각각 별도 승인이 필요합니다.
- 지정한 모델을 사용할 수 없으면 숨기지 않고 중단하거나, 승인된 대안임을 밝히고 사용합니다.
- 확인하지 못한 모델, 사용량, 결과는 추정하지 않고 "미확인"으로 기록합니다.
- 무인 반복은 기본적으로 꺼져 있으며, 사용하려면 사용자 승인, 토큰·비용 상한, 사용량을 측정하고 종료할 수단을 먼저 갖춰야 합니다.

## 시험

```powershell
python -B -m unittest test_model_router test_quota_status test_workflow
```

시험은 모의 데이터로 실행하므로 AI 모델을 호출하지 않습니다. `smoke_handoff.py`는 실제 AI 도구를 호출해 사용량이 발생하므로 필요할 때만 실행합니다.

## 알아둘 한계

- 대부분의 규칙은 AI에게 주는 지시문입니다. 운영체제 수준의 접근 통제나 파일 잠금을 제공하지 않습니다.
- 모델 배정표는 경험을 바탕으로 정한 기준이며, 정확도나 비용의 우열을 입증한 결과가 아닙니다.
- 한도 대기와 재개는 모의 시험으로 확인했습니다. 실제 계정의 한도가 소진된 뒤 자동으로 재개되는 과정은 아직 확인하지 못했습니다.
- `--wait` 대기는 프로그램이 실행 중이고 승인이 유효할 때만 작동합니다. PC를 다시 시작하면 직접 다시 실행해야 합니다.

## 함께 참고한 프로젝트

작업 절차는 [Superpowers](https://github.com/obra/superpowers)와 연결되며, 인계와 검증 방식은 [OpenSpec](https://github.com/Fission-AI/OpenSpec), [GSD](https://github.com/open-gsd/gsd-core) 등을 참고했습니다. 개념과 출처는 [SOURCES.md](SOURCES.md)에 정리했습니다.

## 라이선스

[MIT 라이선스](LICENSE)에 따라 자유롭게 사용, 수정, 배포할 수 있습니다. 링크된 외부 문서와 프로젝트에는 각각의 라이선스가 적용됩니다.
