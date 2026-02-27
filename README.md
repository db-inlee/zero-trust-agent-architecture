# MCP · A2A 기반 Zero-Trust Agent Governance Architecture

---

## 1. Executive Summary

멀티 벤더 AI Agent 협업 환경에서는 에이전트 간 직접 통신이 허용되는 순간 신뢰 경계가 붕괴된다.
내부 자산(SKU, 마진율, 예산 코드)이 외부 파트너에게 그대로 노출되고, 승인 절차가 우회되며, 통신 이력 추적이 불가능해진다.

본 프로젝트는 이 문제를 **프로토콜과 아키텍처 수준**에서 해결한다.

- **A2A**(Agent-to-Agent) 프로토콜을 벤더 확장 계약 계층으로 설계
- **MCP**(Model Context Protocol)를 중앙 거버넌스 Tool Server로 설계
- **Zero-Trust Gateway**의 10단계 강제 파이프라인으로 모든 통신을 통제
- **Knowledge Graph** 기반 시맨틱 일반화로 보안과 LLM 추론 성능을 동시 확보

이 구조는 단순 보안 통제를 넘어 멀티 Agent Orchestration 환경에서 확장성과 규제 준수를 동시에 만족시키는 기반 아키텍처를 제시한다.

---

## 2. Problem: Multi-Vendor Agent Collaboration Risk

엔터프라이즈 조달 프로세스에서 세 업체의 에이전트가 협업한다.

| Agent | Trust Level | 역할 |
|-------|:-----------:|------|
| Requester | High Trust | 구매 요청 발의, 최종 결과 수신 |
| Approver | High Trust | 구매 요청 승인/거절 |
| Vendor | **Low Trust** | 견적 산출, 납기 응답 |

에이전트 간 직접 통신을 허용하면 다음 문제가 발생한다.

- **데이터 주권 붕괴** — 내부 SKU, 마진율, 예산 코드가 외부 Vendor에게 원문 노출
- **승인 우회** — 어떤 에이전트든 어떤 에이전트에게든 직접 접근 가능
- **감사 불가** — 통신 이력이 파편화되어 규제 준수 감사 대응 불가
- **거버넌스 편차** — 벤더별 보안 구현이 제각각, 일관된 정책 적용 불가능

---

## 3. Architecture Overview

High Trust / Governance Boundary / Low Trust를 구조적으로 분리하고,
모든 통신을 Gateway 단일 진입점으로 강제한다.

```mermaid
flowchart LR

subgraph HighTrust["Enterprise (High Trust)"]
    REQ[Requester]
    SUP[Supervisor<br/>LangGraph]
    APR[Approver]
end

subgraph Governance["Zero-Trust Gateway"]
    GW[Proxy Gateway<br/>10-Stage Pipeline]
    MCP[MCP Tool Server]
    KG[Knowledge Graph]
end

subgraph LowTrust["Vendor (Low Trust)"]
    VEN[Vendor Agent<br/>A2A Contract]
end

REQ -->|A2A| SUP
SUP -->|/relay| GW
GW -->|approval| APR
APR --> GW
GW <--> MCP
MCP <--> KG
GW -->|sanitized payload| VEN
VEN --> GW
GW --> SUP
SUP --> REQ
```

- Agent는 서로의 네트워크 주소를 알 수 없다
- Gateway가 보안 변환, 정책 적용, 감사 기록을 일괄 수행
- 신규 벤더는 `agent_registry`에 등록만으로 편입

High Trust와 Low Trust 간 직접 연결은 구조적으로 차단되며 모든 협업은 Gateway의 통제 하에서만 수행된다.

---

## 4. Zero-Trust Enforcement Pipeline

모든 통신은 10단계 파이프라인을 강제로 통과한다.
3단계(Scope)와 4단계(Policy)에서 위반 시 즉시 차단된다.

```mermaid
flowchart TD
    IN(["요청 수신"]) --> S1["① Authentication"]
    S1 --> S2["② Role Mapping"]
    S2 --> S3["③ Scope Validation ⛔"]
    S3 --> S4["④ Policy Enforcement ⛔"]
    S4 --> S5["⑤ Semantic Generalization"]
    S5 --> S6["⑥ Schema Mapping"]
    S6 --> S7["⑦ Field Masking"]
    S7 --> S8["⑧ Relay"]
    S8 --> S9["⑨ Trace Binding"]
    S9 --> S10["⑩ Audit Logging"]
    S10 --> OUT(["응답 반환"])

    S3 -.->|차단| B1([403])
    S4 -.->|차단| B2([403])
```

| Stage | 역할 |
|:-----:|------|
| 1-2 | 신원 확인 → 역할 부여 (EMPLOYEE / MANAGER / EXTERNAL_PARTNER / ORCHESTRATOR) |
| 3 | 역할별 허용 통신 방향만 허가. 일반 직원의 외부 접근 차단 |
| 4 | 비즈니스 규칙 + KG 정책 실시간 적용. 승인 필수, restricted material, 금액 threshold |
| 5-7 | KG 시맨틱 일반화 → 스키마 변환 → 등급별 마스킹. 데이터 주권 보호의 핵심 구간 |
| 8 | 가공 완료된 페이로드만 대상 에이전트에 전달 |
| 9-10 | trace_id 상관관계 기록 + JSONL 감사 로그. 전 구간 추적 확보 |

Zero-Trust를 정책이 아니라 **네트워크 구조 차원에서 강제되는 아키텍처 패턴**으로 설계했다.

---

## 5. Data Sovereignty via Semantic Generalization

단순 마스킹(`***`)은 LLM 추론 성능을 저하시킨다.
Knowledge Graph의 의미 구조를 활용하여 **원본은 은닉하되 추론에 필요한 의미는 보존**하는 일반화 전략을 설계했다.

```mermaid
flowchart LR
    INT["Internal Payload<br/>─────────────<br/>sku: OFFIC-ERG-001<br/>internal_margin: 0.14<br/>budget_code: BC-042<br/>requester_email: a@b.com"]

    KG["KG Semantic Engine<br/>─────────────<br/>PUBLIC → 유지<br/>INTERNAL → 일반화<br/>CONFIDENTIAL → 버킷화<br/>RESTRICTED → 제거"]

    EXT["External Semantic View<br/>─────────────<br/>product_family: chair<br/>margin_band: mid<br/>budget_code: removed<br/>email: removed"]

    INT -- "원본 입력" --> KG -- "변환 출력" --> EXT
```

| 보안 등급 | 변환 방식 | 설계 근거 |
|:---------:|-----------|-----------|
| PUBLIC | 원본 유지 | 추론 성능 극대화 |
| INTERNAL | KG 상위 개념 일반화 | SKU → product_family. 의미 보존, 원본 은닉 |
| CONFIDENTIAL | 버킷화 | margin 0.14 → "mid". 범위 추론 가능 |
| RESTRICTED | 제거 | budget_code, email 등 완전 차단 |

Vendor LLM은 "premium tier 가구류, 중간 마진대, 3개"로 견적을 산출하지만,
원본 SKU(`OFFIC-ERG-001`)나 정확한 마진율(`0.14`)은 알 수 없다.

Semantic Engine을 파이프라인 5단계에 고정 배치하여 정책 우회가 구조적으로 불가능하도록 설계했다.

---

## 6. MCP as Governance Infrastructure

MCP를 단순 연동 채널이 아니라 **중앙 거버넌스 Tool Server**로 설계했다.
Agent는 보안 로직을 구현하지 않는다. MCP Contract만 맞추면 동일한 보안 정책이 강제 적용된다.

```mermaid
flowchart LR

AG[Agents]

subgraph MCP["Gateway MCP Server"]
    T["Tools<br/>relay · check_policy<br/>lookup_sku · generalize_sku<br/>get_trace · get_audit_log"]
    R["Resources<br/>policies · agent-registry<br/>traces · audit-log<br/>kg/sku · field-security"]
    P["Prompts<br/>security_audit_review<br/>procurement_summary"]
end

AG -->|MCP Tool Call| MCP
```

| 계층 | 역할 |
|------|------|
| **Tools** | 정책 실행, KG 조회, 릴레이, 감사 조회 |
| **Resources** | 정책·추적·KG 데이터를 읽기 전용 API로 노출 |
| **Prompts** | 감사 분석, 조달 요약 등 분석 컨텍스트 제공 |

보안 정책의 추가·변경 시 Gateway만 업데이트하면 전체 에이전트 생태계에 즉시 반영된다. 이를 통해 Agent 교체나 신규 벤더 추가와 무관하게 동일한 보안 정책을 일관되게 유지할 수 있다.


---

## 7. A2A as Contract Layer

REST 기반 개별 API 연동은 벤더 추가 시 코드 수정을 요구한다.
Google A2A 프로토콜을 **벤더 확장 계약 계층**으로 도입하여 이 문제를 해결했다.

| 계약 요소 | 내용 |
|-----------|------|
| **Agent Card** | `/.well-known/agent.json` — 이름, 스킬, URL 등 표준 메타데이터 |
| **message/send** | JSON-RPC 2.0 기반 메시지 전송 → Task 생성 및 처리 |
| **Task Lifecycle** | `submitted → working → completed / failed / canceled` |

신규 벤더는 내부 구현과 무관하게 **A2A Contract만 준수하면 협업 생태계에 편입**된다.
코드 수정 없이 Hot-Swap이 가능한 확장 구조를 확보했다.
A2A는 통신을 단순 HTTP 호출이 아닌 상호운용성 계약 계층으로 격상시켰다.

---

## 8. System Characteristics

| 특성 | 설명 |
|------|------|
| **Proxy Microservice** | Gateway는 Agent 계층과 물리적으로 분리된 독립 배포 단위 |
| **중앙 정책 관리** | 보안 정책은 Gateway에 선언적으로 집중. 벤더별 분산 구현 불필요 |
| **End-to-End Trace** | trace_id 기반 통신 상관관계 기록. 성공·차단·오류 전부 JSONL 감사 로그 저장 |
| **망 분리 환경 대응** | LLM 미설정 시 규칙 기반 fallback으로 100% 동작. 거버넌스는 LLM에 의존하지 않음 |
| **환경변수 기반 설정** | 비즈니스 임계값, 인증 토큰, LLM 모델 등을 재배포 없이 조정 가능 |

---

## 9. Validation

**97개 단위·통합 테스트 100% 통과**

| 영역 | 테스트 수 | 범위 |
|------|:---------:|------|
| Gateway 10단계 | 25 | Auth, Role, Scope, Policy, Schema, Mask, Trace, Audit |
| Knowledge Graph | 17 | 카테고리, Tier, Compliance, 보안 등급, 시맨틱 일반화 |
| 시맨틱 엔진 통합 | 17 | 등급 판정, 마스킹, 스키마, KG 정책, 트레이스 |
| LLM 통합 | 6 | Fallback 동작, 팩토리 비활성화, import 실패 처리 |
| A2A 프로토콜 | 11 | Agent Card, message/send, tasks/get, tasks/cancel, lifecycle |
| MCP 확장 | 21 | Tools 7종, Resources 7종, Prompts 2종 |

**정책 위반 차단 검증:**

- 일반 직원 → 외부 Vendor 직접 접근 시도 → **Stage 3 Scope 차단**
- 승인 없이 외부 Vendor 발신 시도 → **Stage 4 Policy 차단**
- restricted material SKU 미승인 → **Stage 4 KG Policy 차단**
- 전자제품 금액 threshold 초과 미승인 → **Stage 4 KG Policy 차단**
- LLM 미설정 환경에서 전체 파이프라인 → **100% 정상 동작**

---

## 10. Design Principles

1. **Trust must be enforced structurally** — 신뢰는 정책 문서가 아니라 네트워크 구조로 강제한다.
2. **Governance should not depend on Agents** — 거버넌스 책임은 Agent가 아니라 Gateway가 담당한다.
3. **Protocol is a contract, not just transport** — A2A와 MCP는 통신 방식이 아니라 확장 계약이다.
4. **Security and AI performance are architectural problems** — 보안과 추론 성능은 상충이 아니라 설계 문제다.

---

## License

MIT
