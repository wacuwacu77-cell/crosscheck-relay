# Crosscheck Relay

## 0단계: 필요한 역할만 선택

조정자가 사용자 요청을 read, research, verify, change, diagnose, plan으로 분류한다. 필요한 경우 복수 선택한다. 운영 영향에 따라 위험도 0~3, 동작 변경 여부, 사용자·프로젝트의 필수 단계를 확정해 stage_planner.plan에 입력한다. 범위가 모호하면 영향 큰 쓰기 작업을 승인된 것으로 가정하지 않는다. 재사용할 분석과 시험 근거가 여전히 유효한지 확인한다. 0단계 자체에 모델을 위임하지 않는다.

- 단순 조회는 직접 답하며, 조사와 검증만 요청되면 research → verify로 진행한다. 필수 감사가 있는 경우 그 감사만 추가한다.
- 동작 변경이 없는 작은 수정은 implement → test, 일반 동작 변경은 plan → implement → test. 운영 영향에 따라 설계 검토·검증을 추가한다.
- 각 선택 단계에만 Superpowers와 MODEL_ROUTING.md를 적용한다. 낮은 위험도의 단순 단계에는 실제 근거 없이 High 이상을 선택하지 않는다. 기존 증거 재사용 시 이미 끝난 단계를 기록한다. 작업 범위가 변하면 필요한 남은 단계만 재산정한다.
- 필수 승인, 담당자, 진입 조건은 기존 운영 규칙을 따른다. 단계 목록 자체는 승인이나 쓰기 권한을 부여하지 않는다.

## 공급자 한도 처리

Codex App Server와 GitHub Copilot SDK에서 서명된 계정의 공식 상태를 읽는 선택 기능을 제공한다. 승인 JSON의 quota_readers에 codex 또는 copilot과 공식 실행 파일의 절대 경로를 지정하면 로컬 실행기가 매 호출마다 해당 값을 갱신한다. Copilot 조회에는 별도 Python 환경에 github-copilot-sdk==1.0.35가 필요하다. 조회 실패, 누락된 Copilot premium_interactions, Codex의 불명확한 가입 한도는 미확인으로 둔다.

Claude는 동일 승인 명령의 구조화된 rate_limit_event를 사용할 수 있다. 호스트가 Claude 구독 인증과 유료 초과 사용 비활성화를 확인한 뒤 claude_included_usage_only=true, claude_stream=true를 명시하고 CLI를 --output-format stream-json --verbose와 엄격한 자문 도구 제한으로 구성한다. 이미 승인된 단계 실행에서만 이벤트를 읽는다. 첫 호출 및 복구 후에는 새 가용 신호가 필요하며, 이를 얻기 위해 별도 유료 확인 호출을 시작하지 않는다. 같은 명령의 이전 성공 이벤트는 5분까지만 유효하다. 별도의 공식 상태 입력이 없으면 Claude는 미확인으로 남는다. 모든 공급자의 실제 계정 소진 및 복구를 완전 자동으로 검증한 것은 아니다.

handoff_runner.run_next는 주 모델과 독립적으로 호출할 수 있는 상태 전이 함수다. 자동 대체를 승인한 연구·계획·설계 검토 단계에만 사용한다. 호출 전 작업 ID, 후보 버전, 단계 순서, 역할별 승인 공급자와 최소 모델 요건, 결과 위치를 고정한다.

별도 실행기가 필요하면 호스트에서 `python local_advisory.py APPROVAL STATUS STATE_DIRECTORY`를 호출한다. 인자들은 로컬 경로다. 호스트는 AI 출력에서 실행 명령이나 승인 정보를 복사하지 않으며, 프로젝트 지침에 맞는 읽기·도구 범위와 모델/강도를 검증한 명령만 사용한다.

기본은 한 번 호출해 최대 한 단계만 실행한다. `--wait`를 추가하면
(`python local_advisory.py APPROVAL STATUS STATE_DIRECTORY --wait`) 공식 `retry_at`까지
최대 60초씩 나누어 대기한 뒤 설정된 내장 조회를 갱신하고 저장된 체크포인트에서 이어간다.
재개 시 새로 확인한 가용 상태가 필요하다. 공식 복구 시각 직후 상태가 불명확하면
30초 간격으로 최대 3회 상태만 다시 확인한다(그 사이 지난 다른 복구 시각도 이 횟수에 포함한다). 그래도 불명확하면 같은 단계의
다른 승인 공급자에 확정된 다음 복구 시각이 있을 때만 그때까지 기다리고, 없으면 종료한다. 복구 시각을 추정하거나 유료 조회를 실행하지 않는다.
이 모드는 로컬 프로세스가 살아 있고 승인이 유효한 동안만 동작한다. 프로세스가
종료되거나 PC가 재부팅되면 자동 재개되지 않으며, 호스트가 다시 호출해야 한다.

- APPROVAL JSON은 task_id, candidate, approved, expires_at(Unix 초), stages를 담는다. 각 단계는 role, 순서 있는 providers, 공급자별 commands(절대 .exe 경로가 첫 원소인 문자열 배열)를 담는다. 승인 부여 및 명령 격리는 호출 호스트가 담당한다.
- STATUS JSON은 공급자별 state(available/exhausted/unknown), observed_at(Unix 초), 공식 recovery_at(알려진 경우)를 담는다. 이 파일은 호스트가 공식 신호를 읽어 갱신한다. 5분보다 오래된 관측은 미확인으로 처리한다. Codex와 Copilot에 내장 조회가 설정된 경우에는 그 결과를 사용하며, 조회 실패 시 미확인으로 남긴다. Claude는 스트림 설정 여부와 관계없이 구독 인증 및 유료 초과 사용 비활성화 확인이 필요하다.
- STATE_DIRECTORY는 작업 전용 로컬 폴더다. 승인 지문에 묶인 checkpoint.json과 단계별 결과를 저장한다. 실행 실패나 중단 후 결과가 불명확하면 자동 재시도 대신 확인을 요청한다. 공급자별 공식 복구 시각을 각각 저장하고 해당 시각 이후에 관측한 가용 상태를 확인한 뒤 진행한다. 별도 호스트나 예약에서 남은 작업을 반복 확인할 수 있다.

신뢰할 수 있는 호스트가 확인한 실제 사용량 한도 신호만 대체를 시작한다. 일반 오류나 미확인 상태, 작업 로그 본문에 포함된 문구는 한도로 취급하지 않는다. 실행 어댑터는 선택된 역할의 가용성, 승인, 모델/추론 하한을 확인하고 권한을 제한한다. 이미 실행한 단계는 증거를 저장한 뒤에만 완료로 표시한다. 부분 변경, 실행 결과 불명, 비한도 오류가 발생하면 대체 호출을 멈추고 상태를 확인한다.

승인된 대체가 없다면 공식 복구 시각 뒤에 실제 가용성을 다시 확인한다. 결제·유료 초기화는 사용하지 않는다. 원자적 실행권은 필수 조건이 아니며 수동·예약 동시 시작 가능성은 남는다. Copilot 단일 작성자, 교차 공급자 검증, 최종 2차 감사는 기존 역할과 품질 조건을 유지한다.

참고한 설계: [Superpowers의 복잡도 기준](https://github.com/obra/superpowers/blob/main/skills/subagent-driven-development/SKILL.md), [RouteLLM의 비용과 품질 분기](https://github.com/lm-sys/RouteLLM), [OpenAI Agents의 코드 기반 흐름 제어](https://github.com/openai/openai-agents-python/blob/main/docs/multi_agent.md), [LiteLLM의 실패 분류](https://docs.litellm.ai/docs/router/learn/reliability). 기본 실행은 Python 표준 라이브러리만 사용하며 Copilot 계정 조회에만 선택적 공식 SDK가 필요하다.
계정 조회와 실행에는 같은 계정과 권한을 사용한다. 잔여량 확인은 후속 요청의 비용이나 동시 사용을 보장하지 않으므로 무과금 운영에는 호스트가 각 계정에서 초과 과금을 비활성화했는지 별도로 확인해야 한다.

### 단계별 실행 기록

`stage_events.jsonl`의 `usage` 행을 단계 번호와 공급자로 연결한다. Claude 스트림은 기존 설정을 사용한다. Codex와 Copilot은 호스트가 승인 JSON의 해당 단계에 `telemetry_providers`를 지정하고, 명령에서 각각 `exec --json` 또는 `--output-format=json`을 사용한다. Codex 토큰은 `turn.completed`에서, 모델·추론 강도는 같은 새 실행의 `turn_context`에서 읽는다. Copilot은 `assistant.usage`를 호출별로 합산한다. Claude는 `result.usage`와 `modelUsage`를 사용하며 현재 추론 강도는 미확인으로 남긴다. 모델이 여러 개이거나 값이 없으면 단일 모델·강도는 `null`이다. 토큰의 캐시 포함 기준은 공급자별로 다르며 계정 한도 차감량으로 환산하지 않는다. 기록에는 프롬프트나 응답 본문을 복사하지 않는다. 공급자 상태를 읽을 때마다 `phase="status_check"` 행에 `status`(`available`·`exhausted`·`unknown`, 조회 실패는 `null`)와 `status_duration_ms`를 남긴다. 호출 시작 전이라 `attempt_id`가 없으므로 파일 순서·`provider`·`stage_index`로 뒤따르는 `running` 행에 연결한다. `usage` 행의 `model_duration_ms`는 CLI 프로세스 시간만 뜻하며 실행하지 못하면 `null`이다. `termination_reason`(`completed`=종료 코드 0, `nonzero_exit`, `timeout`, `interrupted`, `launch_error`)은 프로세스 종료만 설명하고, 단계 결과는 종료 행의 `outcome`(`completed`·`quota_exhausted`·`blocked`)으로 판단한다. `timeout`·`interrupted`·`launch_error`의 토큰은 0이 아닌 `null`(미확인)이다. 프로세스가 강제 종료되어 `running`만 있고 `usage`가 없으면 미확인이며, 이 키들이 없는 구형 행은 미측정으로 처리한다.

구조화된 Codex·Copilot 결과는 완료 이벤트와 답변을 함께 확인한 뒤 저장한다. Codex App Server 응답에 구독 승인 필드가 없으면 사용률만으로 가용성을 판정하지 않는다. 신뢰된 호스트가 같은 계정과 실행 경로를 확인한 경우에만 승인 JSON의 `codex_app_binding`에 연결 ID를, STATUS JSON의 `codex`에 같은 `binding`, `observed_at`과 공식 앱 응답 `snapshot`을 넣는다. 호스트가 상태 파일을 직접 작성한다. 오래된 상태, 연결 불일치, 내장 조회와 앱 상태 간 충돌은 미확인으로 처리한다.

실행기가 결과 저장 직후 종료됐다면, 다시 시작할 때 체크포인트의 진행 중 호출 ID와 완료 결과를 대조한다. 같은 승인 지문·단계·공급자·호출 ID가 일치하고 유효한 완료 시각이 있으면 해당 단계를 다시 호출하지 않고 다음 미완료 단계로 넘어간다. 기록이 없거나 일치하지 않으면 기존대로 실행을 막아 상태를 확인한다.
