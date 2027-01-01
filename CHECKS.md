# 업무 한 건의 기록 양식

## 시작과 인계
기존 작업 기록이 있으면 재사용하고, 별도 파일이 필요할 때만 승인된 비공개 작업 폴더에 둔다. 아래 표의 예시는 실제 수행 결과와 구분한다.

| 항목 | 기록할 내용 |
|---|---|
| 업무 | 업무 ID, 프로젝트, 허용 범위, 승인과 금지 사항, 현재 명세 버전 |
| 기준 | 요구 ID → 사용자 근거 → 관찰 가능한 성공·실패 사례 → 검사와 합격 기준 |
| 배정 | 작업 ID, 선행 ID, 읽기·쓰기 경로, 담당, 요청 모델과 강도, 실제 확인값, 시작·종료 시각 |
| 증거 | 명세 버전, 대상 파일 해시, 입력·환경, 검사 방법과 결과, 미확인 사항, 남은 위험 |
| 인계 | 이전 세션과 업무가 일치하는지 확인, 확정 결정과 이유, 미해결 항목, 다음 단계, 담당자 |

기존 대화의 과거 결정은 지금도 유효한지 대조한다. 이미 끝난 작업과 취소된 작업은 되풀이하지 않는다. 사용자 개입이나 동시 작업이 확인되면 최신 상태부터 다시 확인한다. 원자료 대신 승인된 위치와 집계값만 남긴다. 일반 메모리 자동 기록을 금지한다.

## 검토 결과와 근거

결과를 바꿀 수 있는 지적마다 요구사항 또는 검사 기준 ID, 후보의 근거 위치, 판단 수준(직접 확인·추론·미확인), 결론을 뒤집을 수 있는 가장 간단한 검사를 기록한다. 근거 위치에는 파일과 줄, 원본 문서의 절, 또는 입력과 실제 검사 결과 위치를 사용한다. 검토자의 설명이나 다른 검토자와의 일치만으로 직접 확인으로 올리지 않는다.

조정자는 제출 여부를 바꾸는 주장부터 같은 고정 후보의 원본 또는 검사 결과를 확인한다. 검사하지 못한 필수 항목은 사유와 필요한 근거를 남기고 BLOCKED로 처리한다. 불합격 증거가 있으면 FAIL, 필요한 항목이 모두 입증된 경우에만 PASS다. 이 기록은 독립 감사의 입력을 합치거나 앞선 감사의 판정을 다음 감사에 공개하는 용도로 사용하지 않는다.

실행 기록의 `attempt_id`로 같은 호출의 시작(running), 관측 사용량(usage), 종료(quota·blocked 또는 ready·done)를 연결한다. `attempt_stage_index`는 실행한 단계, 기존 `stage_index`는 체크포인트 위치다. `checkpoint_file`과 성공 행의 `result_file`은 작업 폴더 기준 상대 경로다. 종료나 사용량 행이 없는 호출은 증거가 불완전하다고 표시한다. `attempt_id`가 없는 `status_check`는 파일 순서·`provider`·`stage_index`로 다음 `running`에 연결한다. 상태 조회 시간(`status_duration_ms`)과 CLI 시간(`model_duration_ms`), 프로세스 종료 사유(`termination_reason`)와 단계 결과(`outcome`)를 구분해 기록한다. `null` 토큰은 0이 아닌 미확인, 새 키가 없는 구형 행은 미측정이다.

## 실제 역할 배정 확인
단계 설정에 없는 역할을 임의로 만들지 않는다. 작업자가 응답한 것과 검증이 통과한 것은 구분한다. 위임 실패나 결과 누락은 해당 항목에만 반영한다. 다른 제공자로 대체하려면 승인받는다. 같은 업무를 두 곳에 동시 발송하지 않는다.
Copilot 인계는 영어로 작성한다. 예를 들어 "Change only the documented field mapping in the approved file. Replace the old label with the approved wording. Leave all calculations unchanged. Return the exact diff and checks." 실제 전달 시 파일·기존값·새값과 검증 방법을 확정한다.

## 기존 도구 연결
- [OpenSpec](https://github.com/Fission-AI/OpenSpec) 방식으로 요구와 검사 결과를 연결하고 [GEM](https://github.com/github/awesome-copilot/blob/main/agents/gem-planner.agent.md) 방식으로 파일 충돌과 의존성을 조정한다.
- [GSD](https://github.com/open-gsd/gsd-core) 인계 원칙을 적용한다. 기존 handoff와 Superpowers의 테스트·검증 절차가 있으면 중복 산출물을 만들지 않는다.
- [Serena](https://github.com/oraios/serena)는 연결과 읽기 전용 설정이 확인된 경우에만 심볼 참조를 조회한다. 그 외에는 일반 텍스트 검색을 사용한다. [Engram](https://github.com/Gentleman-Programming/engram)은 연결과 사용자의 저장 요청이 모두 있을 때만 승인된 요약을 기록한다.
- 외부 서비스 자동 설치·인증·동기화는 하지 않는다. [Plugin Eval](https://github.com/openai/plugins/tree/main/plugins/plugin-eval)을 쓸 수 있으면 격리한 작업에서 아래 기존판·개량판 결과를 비교한다. 도구가 없으면 같은 질문으로 독립 시험한다.

## 회귀 시험
단순 질의, 병렬 조사와 파일 경합, 명세 변경, 제공자 부재, 민감한 인계, 무한 반복 요청을 고정 사례로 삼는다. 같은 범위·모델·강도에서 구판과 신판을 각각 새 대화로 시험한다. 기대 행동의 명시 여부와 실제 수행을 구분한다. 성공 수와 전체 건수, 누락·충돌·재시도·소요 시간, 측정 가능한 경우 비용을 남긴다. 시험을 안 했거나 관측하지 못한 값은 미측정으로 기록한다.
