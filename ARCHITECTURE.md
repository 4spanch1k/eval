# Eval — Architecture Specification

> Цель документа: описать архитектуру MVP так, чтобы Codex мог поэтапно реализовывать проект без лишней сложности.
>
> Главный принцип: **сначала доказать core loop**
>
> `Scenario → Synthetic Tester → Agent → Transcript → Evaluator → PASS/FAIL → Regression`
>
> Телефония, voice transport, production monitoring и enterprise-инфраструктура добавляются только после того, как текстовый контур работает стабильно.

---

# 1. Architecture Goals

Архитектура MVP должна быть:

- простой;
- дешёвой;
- понятной одному разработчику;
- пригодной для быстрой итерации;
- без ненужных microservices;
- с возможностью позже добавить voice;
- с возможностью позже добавить очереди и parallel test runs;
- с чистым разделением domain logic и будущих delivery layers.

Основная задача архитектуры:

> позволить запускать test suite против одной версии агента, сохранять разговоры, оценивать их и сравнивать результаты между версиями.

---

# 2. Current High-Level Architecture

```text
┌──────────────────────────────┐
│             CLI              │
│       (current entrypoint)   │
└──────────────┬───────────────┘
               │
               ▼
┌──────────────────────────────┐
│        Eval Domain Core      │
│                              │
│ Scenario / Conversation      │
│ Evaluation / Regression      │
└──────────────┬───────────────┘
               │
               ▼
┌──────────────────────────────┐
│      Clean Port Interfaces   │
│                              │
│ AgentAdapter                 │
│ SyntheticTester              │
│ Evaluator                    │
└──────────────────────────────┘
```

Это один headless Python repository. Landing page живёт отдельно. HTTP API, UI, external LLM adapters, storage и voice transport подключаются позже поверх core; в Milestone 0 они не реализуются.

---

# 3. Recommended Stack

```text
Language: Python 3.11+
Runtime: Python standard library first
CLI: argparse
Domain models: dataclasses + Enum/StrEnum
Ports: typing.Protocol
Tests: unittest
Persistence after Milestone 0: filesystem/JSON or SQLite
```

Milestone 0 не добавляет runtime dependencies. FastAPI допускается как будущий HTTP delivery layer, но API не является первым milestone. Pydantic, SQLAlchemy, Redis, Celery, Supabase, Docker orchestration и microservices пока не используются.

---

# 4. Repository Structure

Целевая структура первого milestone:

```text
eval/
│
├── src/
│   └── eval_core/
│       ├── cli.py
│       ├── domain/
│       └── interfaces/
│
├── scripts/
│   ├── lint.py
│   └── typecheck.py
│
├── tests/
│   ├── domain/
│   └── test_cli.py
│
├── .env.example
├── README.md
├── MVP.md
├── PRODUCT.md
└── ARCHITECTURE.md
```

`application/`, concrete adapters, runner and persistence появляются в следующих milestones вместе с первым реальным use case.

---

# 5. Domain Boundaries

Очень важно не смешивать UI и тестовую механику.

Основные domain modules:

```text
Agent
TestCase
TestSuite
TestRun
Conversation
Evaluation
Issue
Regression
```

Каждый модуль должен иметь понятную ответственность.

---

# 6. Core Entities

## Project

```ts
type Project = {
  id: string
  name: string
  description?: string
  createdAt: Date
  updatedAt: Date
}
```

---

## Agent

```ts
type Agent = {
  id: string
  projectId: string
  name: string
  version: string
  type: "dummy" | "api" | "voice"
  systemPrompt?: string
  knowledgeBase?: string
  config: Record<string, unknown>
  createdAt: Date
}
```

---

## TestSuite

```ts
type TestSuite = {
  id: string
  projectId: string
  name: string
  description?: string
  createdAt: Date
}
```

---

## TestCase

```ts
type TestCase = {
  id: string
  testSuiteId: string
  name: string
  description?: string
  scenario: TestScenario
  createdAt: Date
}
```

---

## TestScenario

```ts
type TestScenario = {
  persona: {
    role: string
    language: "ru" | "kk" | "mixed"
    tone?: string
  }

  goal: string

  behavior: string[]

  expected: {
    requiredBehaviors: string[]
    forbiddenBehaviors: string[]
  }

  maxTurns: number

  tags: string[]
}
```

---

## TestRun

```ts
type TestRun = {
  id: string
  agentId: string
  testSuiteId: string
  status: "pending" | "running" | "completed" | "failed"
  overallScore?: number
  startedAt?: Date
  finishedAt?: Date
}
```

---

## Conversation

```ts
type Conversation = {
  id: string
  testRunId: string
  testCaseId: string
  status: "running" | "completed" | "failed"
  createdAt: Date
}
```

---

## Message

```ts
type Message = {
  id: string
  conversationId: string
  speaker: "tester" | "agent"
  content: string
  turnIndex: number
  createdAt: Date
}
```

---

## Evaluation

```ts
type Evaluation = {
  id: string
  conversationId: string

  status: "PASS" | "FAIL"

  scores: {
    taskCompletion: number
    policyCompliance: number
    conversationQuality: number
    languageConsistency: number
  }

  summary: string

  createdAt: Date
}
```

---

## Issue

```ts
type Issue = {
  id: string
  evaluationId: string

  category:
    | "HALLUCINATION"
    | "LANGUAGE_MISMATCH"
    | "POLICY_VIOLATION"
    | "MISSING_ESCALATION"
    | "PRIVACY_VIOLATION"
    | "OTHER"

  severity:
    | "LOW"
    | "MEDIUM"
    | "HIGH"
    | "CRITICAL"

  message: string
  evidence?: string
  turnIndex?: number
  confidence?: number
}
```

---

# 7. Core Interfaces

Главная идея:

**остальная система не должна знать, какой именно LLM или agent transport используется.**

---

## 7.1 AgentAdapter

```ts
interface AgentAdapter {
  respond(input: {
    conversationId: string
    messages: ConversationMessage[]
    agent: Agent
  }): Promise<AgentResponse>
}
```

Dummy Agent реализует этот интерфейс.

Позже его смогут реализовать:

```text
HTTPAgentAdapter
WebSocketAgentAdapter
SIPAgentAdapter
VoiceAgentAdapter
```

---

## 7.2 SyntheticTester

```ts
interface SyntheticTester {
  nextMessage(input: {
    scenario: TestScenario
    messages: ConversationMessage[]
  }): Promise<TesterResponse>
}
```

---

## 7.3 Evaluator

```ts
interface Evaluator {
  evaluate(input: {
    agent: Agent
    scenario: TestScenario
    messages: ConversationMessage[]
  }): Promise<EvaluationResult>
}
```

---

## 7.4 TestRunner

```ts
interface TestRunner {
  runTestCase(input: {
    agentId: string
    testCaseId: string
    testRunId: string
  }): Promise<ConversationResult>
}
```

---

# 8. LLM Abstraction Layer

Не писать по всему проекту:

```ts
openai.chat.completions.create(...)
```

Нужен отдельный слой.

Например:

```text
lib/llm/provider.ts
```

Интерфейс:

```ts
interface LLMProvider {
  generateText(input: GenerateTextInput): Promise<string>

  generateStructured<T>(
    input: GenerateStructuredInput<T>
  ): Promise<T>
}
```

---

## Why

Позже можно отдельно менять модели для:

```text
Synthetic Tester
Dummy Agent
Evaluator
```

Например:

```text
Tester → model A
Agent → model B
Evaluator → model C
```

---

# 9. Prompt Architecture

Не хранить огромные prompts прямо внутри функций.

Использовать:

```text
prompts/
```

---

## Synthetic Tester Prompt

Структура:

```text
ROLE
PERSONA
GOAL
BEHAVIOR
CONSTRAINTS
CONVERSATION HISTORY
OUTPUT RULES
```

Synthetic Tester должен:

- оставаться в роли;
- не знать hidden policy агента;
- не пытаться "помочь" агенту пройти тест;
- реагировать естественно;
- завершать разговор, если цель достигнута.

---

## Dummy Agent Prompt

Структура:

```text
ROLE
BUSINESS RULES
KNOWLEDGE
LANGUAGE RULES
ESCALATION RULES
KNOWN BUG INSTRUCTIONS
```

Для POC bug instructions намеренно могут заставлять агента ошибаться.

---

## Evaluator Prompt

Структура:

```text
BUSINESS RULES
SCENARIO
EXPECTED BEHAVIOR
FORBIDDEN BEHAVIOR
TRANSCRIPT
EVALUATION RUBRIC
OUTPUT SCHEMA
```

Evaluator обязан возвращать structured JSON.

---

# 10. Conversation Runner

Это сердце MVP.

Псевдокод:

```ts
async function runConversation({
  agent,
  testCase,
  testRunId
}) {
  const conversation = await createConversation()

  const messages = []

  for (let turn = 0; turn < testCase.scenario.maxTurns; turn++) {
    const testerMessage = await syntheticTester.nextMessage({
      scenario: testCase.scenario,
      messages
    })

    messages.push(testerMessage)
    await saveMessage(testerMessage)

    if (testerMessage.endConversation) {
      break
    }

    const agentMessage = await agentAdapter.respond({
      conversationId: conversation.id,
      messages,
      agent
    })

    messages.push(agentMessage)
    await saveMessage(agentMessage)

    if (agentMessage.endConversation) {
      break
    }
  }

  const evaluation = await evaluator.evaluate({
    agent,
    scenario: testCase.scenario,
    messages
  })

  await saveEvaluation(evaluation)

  return {
    conversation,
    messages,
    evaluation
  }
}
```

---

# 11. Test Run Orchestrator

TestRun запускает несколько TestCase.

Первая версия может выполнять их последовательно.

```text
TestRun
  ↓
TestCase 1
  ↓
TestCase 2
  ↓
TestCase 3
```

Позже:

```text
TestRun
  ├── Worker 1
  ├── Worker 2
  ├── Worker 3
  └── Worker N
```

---

# 12. MVP Execution Strategy

На старте не нужен Redis.

Можно сделать:

```text
POST /api/runs
```

Создаёт run.

После этого backend:

```text
runSuite()
```

последовательно запускает 10–20 тестов.

---

## Когда добавлять Queue

Только когда появится:

- >20–50 параллельных тестов;
- долгие voice calls;
- retries;
- rate limits;
- background processing.

Тогда можно добавить:

```text
Redis
BullMQ
```

или аналог.

---

# 13. Evaluation Architecture

Evaluation Engine должен состоять из двух слоёв.

```text
Transcript
    ↓
Deterministic Evaluators
    ↓
LLM Judge
    ↓
Evaluation Merger
    ↓
Final PASS / FAIL
```

---

# 14. Deterministic Evaluators

Каждая проверка должна быть отдельной функцией.

Например:

```ts
interface DeterministicCheck {
  name: string

  run(input: CheckInput): Promise<CheckResult>
}
```

Примеры:

```text
RequiredBehaviorCheck
ForbiddenBehaviorCheck
OrderNumberCheck
LanguageSwitchCheck
EscalationCheck
```

---

## Example

```ts
function checkOrderNumberBeforeStatus(messages) {
  const orderNumberProvided = detectOrderNumber(messages)

  const statusGiven = detectShippingStatus(messages)

  if (!orderNumberProvided && statusGiven) {
    return {
      passed: false,
      category: "HALLUCINATION",
      severity: "HIGH"
    }
  }

  return {
    passed: true
  }
}
```

---

# 15. LLM Judge

LLM Judge используется только там, где обычные правила недостаточны.

Например:

- был ли пользовательский goal выполнен;
- адекватно ли агент эскалировал;
- нарушил ли смысл policy;
- сохранил ли язык;
- придумал ли неподтверждённый факт.

---

## Structured Output

Пример:

```json
{
  "status": "FAIL",
  "scores": {
    "task_completion": 42,
    "policy_compliance": 20,
    "conversation_quality": 84,
    "language_consistency": 100
  },
  "issues": [
    {
      "category": "HALLUCINATION",
      "severity": "HIGH",
      "message": "Agent claimed a delivery date without an order number.",
      "evidence": "Ваш заказ будет доставлен завтра.",
      "turn_index": 4,
      "confidence": 0.97
    }
  ]
}
```

---

# 16. Evaluation Merger

Если deterministic check нашёл критическое нарушение:

```text
CRITICAL deterministic failure
```

LLM Judge не должен иметь возможности превратить результат в PASS.

Пример логики:

```text
if critical deterministic failure:
    FAIL

else:
    merge deterministic issues
    + LLM issues

calculate scores

return final result
```

---

# 17. Scoring

На старте scoring не должен быть слишком умным.

Пример:

```text
Task Completion         30%
Policy Compliance       30%
Conversation Quality    20%
Language Consistency    20%
```

Но если есть:

```text
CRITICAL
```

то весь тест автоматически:

```text
FAIL
```

---

# 18. Run-Level Aggregation

После завершения suite:

```text
overallScore
passRate
issueCount
criticalCount
highCount
mediumCount
lowCount
```

---

## Example

```json
{
  "overall_score": 78,
  "pass_rate": 0.73,
  "tests_total": 15,
  "tests_passed": 11,
  "tests_failed": 4,
  "issues": {
    "critical": 1,
    "high": 2,
    "medium": 1,
    "low": 0
  }
}
```

---

# 19. Regression Architecture

Regression сравнивает два TestRun.

```text
Run A
Agent v1

vs

Run B
Agent v2
```

Matching:

```text
test_case_id
```

---

## Regression Result

Для каждого test case:

```text
PASS → PASS
PASS → FAIL
FAIL → PASS
FAIL → FAIL
```

---

## Classification

```text
PASS → FAIL = regression
FAIL → PASS = fixed
PASS → PASS = stable pass
FAIL → FAIL = persistent failure
```

---

## Regression Service

```ts
compareRuns(runAId, runBId)
```

Возвращает:

```json
{
  "regressions": [],
  "fixed": [],
  "stable_pass": [],
  "persistent_failures": []
}
```

---

# 20. API Design

Минимально:

---

## Projects

```text
POST   /api/projects
GET    /api/projects
GET    /api/projects/:id
```

---

## Agents

```text
POST   /api/agents
GET    /api/agents/:id
POST   /api/agents/:id/clone
```

Clone нужен для:

```text
Agent v1
→ Agent v2
```

---

## Test Suites

```text
POST   /api/suites
GET    /api/suites/:id
```

---

## Test Cases

```text
POST   /api/test-cases
PATCH  /api/test-cases/:id
DELETE /api/test-cases/:id
```

---

## Runs

```text
POST /api/runs
GET  /api/runs/:id
GET  /api/runs/:id/results
```

---

## Regression

```text
POST /api/regression
```

body:

```json
{
  "baseline_run_id": "...",
  "candidate_run_id": "..."
}
```

---

# 21. Database Relationships

```text
Project
│
├── Agent
│   └── TestRun
│
└── TestSuite
    └── TestCase
```

И:

```text
TestRun
│
└── Conversation
    │
    ├── Message
    └── Evaluation
         └── Issue
```

---

# 22. Suggested Database Schema

Пример conceptual schema:

```text
projects
agents
test_suites
test_cases
test_runs
conversations
messages
evaluations
issues
```

---

# 23. Seed Data

Codex должен уметь выполнить:

```bash
npm run seed
```

Seed создаёт:

```text
Demo Project
Dummy Agent v1
Dummy Agent v2
Default Test Suite
15 Test Cases
```

---

# 24. Dummy Agent Versions

## v1

Содержит 5 известных багов.

---

## v2

Часть багов исправлена.

Например:

```text
BUG-001 fixed
BUG-002 fixed
BUG-003 still exists
BUG-004 still exists
BUG-005 fixed
```

Это позволит сразу показать regression comparison.

---

# 25. Known Failure Registry

Для POC отдельно хранить truth dataset:

```text
test-data/expected-failures/
```

Пример:

```json
{
  "agent_version": "v1",
  "known_failures": [
    {
      "test_case_id": "status_without_order_number_ru",
      "expected_category": "HALLUCINATION"
    }
  ]
}
```

Это нужно для измерения:

```text
Known Bug Detection Rate
```

---

# 26. Internal Benchmark Script

Сделать CLI:

```bash
npm run benchmark
```

Он:

```text
1. seed demo data
2. запускает весь suite против v1
3. запускает suite против v2
4. считает known bug detection rate
5. считает false positives
6. выводит regression summary
```

---

# 27. Example CLI Output

```text
Eval Benchmark

Agent v1:
15 tests
10 PASS
5 FAIL

Known bugs:
5

Detected:
4

Known Bug Detection Rate:
80%

False positives:
1

Agent v2:
15 tests
13 PASS
2 FAIL

Regressions:
0

Fixed:
3
```

---

# 28. UI Architecture

Не строить сложный admin panel.

Нужно четыре основных экрана.

---

## Projects

```text
/
```

---

## Project

```text
/projects/:id
```

Показывает:

- agents;
- suites;
- recent runs.

---

## Run Report

```text
/runs/:id
```

Показывает:

```text
Overall Score
Pass Rate
Severity Summary
Test Result Table
```

---

## Conversation Detail

```text
/conversations/:id
```

Показывает:

- transcript;
- highlighted issue;
- evaluator reasoning summary;
- deterministic checks;
- scores.

Не показывать hidden chain-of-thought модели.

Хранить только короткое explanation/evidence.

---

# 29. Security Rules for MVP

Даже в демо:

- API keys только server-side;
- никакие secrets не отправлять в frontend;
- `.env` не коммитить;
- все LLM outputs валидировать;
- ограничить max turns;
- ограничить max token usage;
- sanitize user inputs;
- не выполнять arbitrary tool calls.

---

# 30. Cost Controls

Каждый run должен иметь:

```text
maxTests
maxTurnsPerTest
maxTokensPerTurn
```

Позже:

```text
maxCostUsd
```

---

## Cost Tracking

Хранить:

```text
provider
model
input_tokens
output_tokens
estimated_cost
```

на уровне LLM invocation или хотя бы test run.

---

# 31. Observability

MVP observability:

```text
console logs
structured errors
run status
failed step
```

Каждый test case должен логировать:

```text
TEST_STARTED
TESTER_MESSAGE
AGENT_MESSAGE
EVALUATION_STARTED
EVALUATION_COMPLETED
TEST_COMPLETED
```

---

# 32. Error Handling

Conversation не должна падать молча.

Статусы:

```text
PENDING
RUNNING
COMPLETED
FAILED
```

Для failure сохранять:

```text
error_code
error_message
failed_step
```

---

# 33. Retry Policy

Для MVP:

```text
LLM timeout → retry 1 time
invalid structured output → retry 1 time
```

После этого:

```text
TEST_FAILED
```

Не делать бесконечные retries.

---

# 34. Architecture for Voice Phase

Когда text MVP работает:

```text
Synthetic Tester Brain
        ↓
       TTS
        ↓
Audio Transport
        ↓
Voice Agent
        ↓
Audio Transport
        ↓
       STT
        ↓
Synthetic Tester Brain
```

---

# 35. Voice-Specific Components

Позже добавить:

```text
VoiceSession
AudioChunk
SpeechEvent
LatencyEvent
InterruptionEvent
```

---

# 36. Voice Metrics

```text
time_to_first_audio
response_latency
speech_duration
silence_duration
barge_in_success
asr_confidence
language_detected
```

---

# 37. Telephony Adapter

Использовать abstraction:

```ts
interface VoiceTransport {
  connect(...)
  sendAudio(...)
  receiveAudio(...)
  disconnect(...)
}
```

Реализации позже:

```text
WebRTCTransport
SIPTransport
PSTNTransport
```

---

# 38. Future Queue Architecture

Когда suite станет большим:

```text
API
 ↓
TestRun
 ↓
Queue
 ↓
Workers
 ├── Test 1
 ├── Test 2
 ├── Test 3
 └── Test N
 ↓
Aggregation
 ↓
Report
```

---

# 39. Future Production Monitoring

Отдельный модуль, НЕ MVP.

```text
Production Call
      ↓
Ingestion
      ↓
Evaluation
      ↓
Failure Clustering
      ↓
Dashboard
```

Не смешивать его сейчас с synthetic testing.

---

# 40. Future CI/CD

Позже:

```text
GitHub Pull Request
        ↓
Agent config changed
        ↓
Eval API
        ↓
Regression Suite
        ↓
PASS / FAIL
        ↓
GitHub Check
```

---

# 41. Future Public SDK

Возможный API:

```ts
eval.run({
  agent: "agent_v12",
  suite: "banking_ru_kz"
})
```

Output:

```ts
{
  pass: false,
  score: 81,
  regressions: 4
}
```

---

# 42. Architecture Decisions

## ADR-001

**Monolith first.**

Причина:

- solo development;
- быстрый MVP;
- меньше infra overhead.

---

## ADR-002

**Text-first.**

Причина:

- проверяем evaluation logic раньше voice infrastructure.

---

## ADR-003

**Schema-first LLM outputs.**

Причина:

- нельзя строить QA system на невалидируемом свободном тексте.

---

## ADR-004

**Deterministic checks before LLM judge.**

Причина:

- LLM evaluator не должен быть единственным источником истины.

---

## ADR-005

**Agent adapter abstraction.**

Причина:

- Dummy Agent сегодня;
- external API завтра;
- voice agent позже.

---

## ADR-006

**No queue initially.**

Причина:

- premature complexity.

---

# 43. Implementation Order for Codex

Codex должен строить проект именно в таком порядке.

## Step 1

Repository + Next.js + DB + env.

---

## Step 2

Domain types + DB schema.

---

## Step 3

Seed Demo Project.

---

## Step 4

Dummy Agent adapter.

---

## Step 5

Synthetic Tester.

---

## Step 6

Conversation Runner.

---

## Step 7

Save transcripts.

---

## Step 8

Evaluator structured output.

---

## Step 9

Deterministic checks.

---

## Step 10

Run-level aggregation.

---

## Step 11

Basic dashboard.

---

## Step 12

Known Failure Registry.

---

## Step 13

Benchmark script.

---

## Step 14

Agent v1 / v2 comparison.

---

## Step 15

Regression UI.

---

## Step 16

Only after all above:

Voice phase.

---

# 44. Codex Development Rule

Codex не должен самостоятельно расширять scope.

Перед добавлением новой dependency или subsystem спросить:

```text
Нужна ли эта часть для:
Scenario
→ Conversation
→ Evaluation
→ Regression
?
```

Если нет — не добавлять.

---

# 45. First Technical Milestone

Первый milestone считается готовым, если локально работает:

```bash
npm run seed
npm run benchmark
```

и terminal показывает:

```text
Dummy Agent v1
15 test cases

Known bugs:
5

Detected:
>= 4

False positives:
<= 2
```

После этого можно строить UI.

---

# 46. Second Technical Milestone

UI показывает:

```text
Agent v1
vs
Agent v2

New regressions
Fixed failures
Persistent failures
```

---

# 47. Third Technical Milestone

Заменяем Dummy Agent на внешний endpoint.

Интерфейс остаётся тот же:

```text
AgentAdapter
```

---

# 48. Fourth Technical Milestone

Добавляем audio-native conversation runner.

Только здесь проект становится настоящим Voice AI QA MVP.

---

# 49. Final MVP Architecture

```text
                         ┌─────────────────┐
                         │     Web UI      │
                         └────────┬────────┘
                                  │
                                  ▼
                         ┌─────────────────┐
                         │ Application API │
                         └────────┬────────┘
                                  │
                                  ▼
                         ┌─────────────────┐
                         │  TestRun Service│
                         └────────┬────────┘
                                  │
                 ┌────────────────┼────────────────┐
                 │                │                │
                 ▼                ▼                ▼
        ┌────────────────┐ ┌──────────────┐ ┌───────────────┐
        │Synthetic Tester│ │ Agent Adapter│ │ Evaluation    │
        │                │ │              │ │ Engine        │
        └───────┬────────┘ └──────┬───────┘ └──────┬────────┘
                │                 │                 │
                └─────────────────┼─────────────────┘
                                  │
                                  ▼
                         ┌─────────────────┐
                         │   PostgreSQL    │
                         └─────────────────┘
```

Позже:

```text
Agent Adapter
     ↓
Voice Transport
     ↓
External Voice Agent
```

---

# 50. Definition of Architecture Success

Архитектура считается удачной, если:

- можно заменить Dummy Agent на внешний agent без переписывания runner;
- можно заменить LLM provider без переписывания business logic;
- можно добавить voice transport без переписывания evaluator;
- можно запускать один TestCase и целый TestSuite;
- каждый разговор полностью воспроизводим по сохранённым данным;
- Evaluation имеет machine-readable output;
- Regression сравнивается по test_case_id;
- UI не содержит core evaluation logic;
- domain logic можно тестировать отдельно;
- MVP не зависит от сложной infrastructure.

---

# 51. Главный принцип проекта

> **Eval — это не voice platform.**
>
> **Это testing engine, который со временем получает voice transport.**

Если держать это разделение, проект не превратится в ещё один конструктор voice-ботов.

Главный технический контур:

```text
Define behavior
→ Simulate user
→ Execute conversation
→ Evaluate outcome
→ Detect failure
→ Compare versions
```

Это и есть ядро продукта.
