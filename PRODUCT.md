# Eval — Product Specification

> **Eval is the automated reliability layer for multilingual voice AI agents.**
>
> До того как AI-оператор поговорит с тысячами реальных клиентов, платформа позволяет ему безопасно провалить сотни синтетических разговоров.

---

# 1. Product Vision

Компании всё чаще заменяют часть call-center операций голосовыми AI-агентами.

Но voice AI является недетерминированной системой.

Качество зависит одновременно от:

- speech recognition;
- language detection;
- turn-taking;
- LLM reasoning;
- system prompt;
- RAG;
- external tools;
- business rules;
- TTS;
- network latency;
- поведения реального человека.

Обычные software tests не покрывают эту систему полностью.

Поэтому Eval создаёт отдельный testing layer для conversational AI.

---

# 2. One-Line Product

> **Eval автоматически играет тысячи разных клиентов, разговаривает с voice AI агентом компании и показывает, где агент ошибается до того, как ошибку увидит реальный клиент.**

---

# 2.1 Current Repository Boundary

Этот repository реализует **headless core engine Eval** на Python. Начальная точка взаимодействия — CLI; landing page является отдельным независимым проектом и не входит в этот repository.

В первом milestone не создаются frontend/dashboard, HTTP API, authentication, billing, queues, telephony или voice runtime. Product loop остаётся неизменным:

```text
Scenario → Synthetic Tester → Dummy Agent → Conversation → Evaluator → PASS/FAIL → Regression
```

Domain core должен сохранять чистые интерфейсы, чтобы позднее без переписывания механики можно было добавить external agents, voice transport и API.

---

# 3. Проблема

Сегодня QA voice agents часто состоит из комбинации:

- ручных звонков;
- ручного прослушивания записей;
- нескольких happy-path сценариев;
- внутренних скриптов;
- ручного regression testing;
- production feedback от клиентов.

Проблема усиливается после каждого изменения:

- system prompt;
- LLM;
- STT;
- TTS;
- RAG;
- tool schema;
- business logic.

Изменение, которое улучшило один сценарий, может сломать другой.

---

# 4. Основной Customer Job

Пользователь хочет ответить на вопрос:

> **"Можно ли безопасно выкатывать новую версию voice agent в production?"**

Eval должен дать ответ:

```text
SHIP
или
DO NOT SHIP
```

с доказательствами.

---

# 5. Product Workflow

## Step 1 — Connect Agent

Пользователь подключает:

- phone number;
- SIP endpoint;
- WebRTC endpoint;
- WebSocket endpoint;
- API/staging agent.

Для MVP допускается обычный text endpoint.

---

## Step 2 — Describe Agent

Пользователь задаёт:

- цель агента;
- разрешённые действия;
- запрещённые действия;
- knowledge base;
- business rules;
- supported languages;
- escalation policy.

---

## Step 3 — Build Test Suite

Пользователь:

- выбирает готовые тесты;
- создаёт свои;
- просит AI сгенерировать тесты.

Категории:

```text
Happy Path
Language
Code Switching
Interruptions
Noise
Knowledge
Policy
Safety
Privacy
Tool Calling
Escalation
Adversarial
Latency
Regression
```

---

## Step 4 — Run

Пример:

```text
Run 100 calls
```

Eval автоматически создаёт synthetic users.

Каждый получает:

- persona;
- goal;
- language;
- mood;
- conversation strategy;
- constraints.

---

## Step 5 — Evaluate

Система оценивает каждый разговор.

Output:

```text
Task Completion
Policy Compliance
Language Quality
Tool Correctness
Hallucination
Latency
Interruption Handling
Escalation
Safety
```

---

## Step 6 — Report

Пользователь получает:

```text
Overall Quality Score
Pass Rate
Critical Failures
Regression Count
Language Breakdown
Failure Clusters
Evidence
Audio / Transcript
```

---

# 6. Первый Beachhead

Первая специализация:

> **Kazakh + Russian multilingual voice AI.**

Особенно:

```text
Russian
Kazakh
RU → KZ
KZ → RU
mixed utterances
```

Причина выбора:

мультиязычная и code-switching речь создаёт дополнительные failure modes для:

- ASR;
- language detection;
- reasoning;
- TTS;
- conversation flow.

Но Казахстан — не конечный рынок.

Это стартовый benchmark environment.

---

# 7. Global Vision

Позиционирование НЕ должно быть:

> "Сервис тестирования казахских голосовых ботов."

Правильнее:

> **Reliability infrastructure for multilingual voice AI.**

Expansion:

```text
Kazakh / Russian
        ↓
Uzbek / Russian
        ↓
Kyrgyz / Russian
        ↓
Azerbaijani / Russian / Turkish
        ↓
Hindi / English
        ↓
Arabic / English / French
        ↓
Spanish / English
```

---

# 8. Customer Segments

## ICP 1 — Voice AI Vendors / Integrators

Самый первый рынок.

Компании, которые сами создают voice agents для других компаний.

Почему привлекательны:

- уже понимают проблему;
- имеют staging agents;
- работают сразу с несколькими конечными клиентами;
- быстрее принимают devtools;
- procurement проще банковского.

Buyer personas:

```text
CTO
Head of AI
Voice AI Engineer
Conversational AI Lead
Engineering Manager
QA Lead
Founder
```

---

## ICP 2 — Companies Running Voice AI

Например:

- банки;
- fintech;
- telecom;
- insurance;
- marketplaces;
- delivery;
- healthcare;
- large service businesses;
- government contact centers.

Buyer personas:

```text
Head of Contact Center
Head of AI
Product Owner — Voice AI
CTO
QA Lead
Conversational AI Lead
```

---

## ICP 3 — Enterprise QA / Compliance

Позже.

Требования:

- on-prem;
- audit;
- private cloud;
- custom policies;
- compliance;
- SLA.

Не является приоритетом MVP.

---

# 9. Jobs To Be Done

## JTBD-1 — Pre-release regression

> После изменения агента я хочу автоматически проверить старые сценарии, чтобы новая версия не ухудшила production quality.

## JTBD-2 — Multilingual QA

> Я хочу знать, одинаково ли хорошо агент работает на разных языках.

## JTBD-3 — Failure discovery

> Я хочу найти edge cases до пользователей.

## JTBD-4 — Vendor comparison

> Я хочу сравнить модели / STT / TTS / prompts объективно.

## JTBD-5 — Continuous monitoring

> Я хочу автоматически находить новые production failure patterns.

Последний JTBD относится к более поздней версии продукта.

---

# 10. Основные Product Modules

## 10.1 Agent Registry

Хранит:

- agents;
- environments;
- versions;
- configuration.

---

## 10.2 Scenario Engine

Создаёт тестовые разговоры.

Scenario состоит из:

```text
Persona
Goal
Language
Behavior
Constraints
Expected Outcome
Forbidden Outcome
Environment
Difficulty
```

---

## 10.3 Synthetic Caller Engine

AI играет живого клиента.

Не читает system prompt тестируемого агента.

Должен уметь:

- адаптироваться;
- перебивать;
- менять решение;
- code-switch;
- задавать follow-up вопросы;
- ошибаться;
- быть раздражённым;
- вести себя непредсказуемо.

---

## 10.4 Voice Runtime

Позже отвечает за:

- TTS;
- STT;
- telephony;
- SIP/WebRTC;
- audio recording;
- timing events;
- interruption events.

---

## 10.5 Evaluation Engine

Самая важная часть продукта.

Сочетает:

### Deterministic Evaluations

Например:

```text
expected tool call
forbidden tool call
PII disclosure
timeout
latency threshold
required phrase/field
language switch
```

### AI Evaluations

Например:

```text
goal completion
factual correctness
policy adherence
conversation quality
tone
escalation quality
```

---

## 10.6 Failure Intelligence

Система должна группировать проблемы.

Пример:

```text
37 failed calls

→ 18 Language Switching
→ 9 Hallucination
→ 6 Tool Call Failure
→ 4 Interruption Handling
```

Позже система сможет показывать:

> "Это новый failure pattern после Agent v2.4."

---

## 10.7 Regression Engine

Запускает один и тот же suite против разных версий.

```text
Agent v1.8
vs
Agent v1.9
```

Показывает:

- fixed tests;
- new failures;
- score changes;
- language regressions;
- latency regressions.

---

# 11. Core Metrics

Главный пользовательский output:

## Pass Rate

```text
passed tests / total tests
```

## Task Completion Rate

Удалось ли агенту решить задачу пользователя.

## Policy Compliance Rate

Нарушал ли агент business/safety policies.

## Hallucination Rate

Давал ли unsupported information.

## Language Consistency

Насколько корректно работает язык / code-switch.

## Latency

Время ответа.

## Interruption Handling

Насколько корректно агент реагирует на barge-in.

## Escalation Accuracy

Передал ли разговор человеку в правильный момент.

---

# 12. Severity Model

## CRITICAL

Может привести к:

- утечке данных;
- финансовому ущербу;
- юридической проблеме;
- выполнению запрещённого действия.

## HIGH

Агент не выполняет важную customer task или выдаёт ложную информацию.

## MEDIUM

Серьёзно ухудшает UX, но не приводит к немедленному ущербу.

## LOW

Мелкие quality issues.

---

# 13. Regression Example

До обновления:

```text
Agent v12

Overall: 91
Kazakh: 88
Russian: 94
Code-switching: 84
Policy: 99

92 / 100 tests passed
```

После обновления:

```text
Agent v13

Overall: 86
Kazakh: 72
Russian: 95
Code-switching: 68
Policy: 99

84 / 100 tests passed
```

Product output:

```text
DO NOT SHIP

8 regressions detected.

Main regression:
Kazakh language switching

v12: 84%
v13: 68%
```

---

# 14. Competitive Positioning

Eval НЕ должен быть:

- voice-agent builder;
- call-center platform;
- generic observability platform;
- transcript dashboard;
- another chatbot builder.

Eval находится после разработки агента:

```text
BUILD
   ↓
Eval
   ↓
SHIP
```

или:

```text
Voice AI Platform
        ↓
Eval Testing Layer
        ↓
Production
```

---

# 15. Product Moat

На старте moat слабый.

Это нормально.

Потенциальный moat появляется через данные.

## 15.1 Failure Dataset

Накопленная база:

```text
language
industry
agent architecture
failure type
scenario
model
STT
TTS
result
```

---

## 15.2 Multilingual Benchmark

Публичный/частный benchmark качества voice agents.

Например:

```text
Kazakh Voice Agent Benchmark
RU/KZ Code-Switch Benchmark
Central Asian Voice AI Benchmark
```

---

## 15.3 Regression History

Компания постепенно хранит всю историю качества внутри Eval.

Переезд становится сложнее, потому что продукт содержит:

- tests;
- benchmarks;
- failures;
- historical scores;
- regression baselines.

---

## 15.4 Industry Scenario Packs

Например:

```text
Banking Voice QA Pack
Insurance Voice QA Pack
Collections Voice QA Pack
E-commerce Voice QA Pack
Healthcare Voice QA Pack
```

---

# 16. Business Model Hypothesis

Это пока гипотеза, не подтверждённый pricing.

## Free

Для разработчиков.

```text
1 agent
50 tests/month
basic reports
```

## Startup

Пример:

```text
$300–500 / month
```

- multiple agents;
- regression suites;
- more test minutes;
- CI integration.

## Growth

```text
$1k+ / month
```

- teams;
- production monitoring;
- custom evaluations;
- larger test volume.

## Enterprise

Custom.

- on-prem;
- private cloud;
- SLA;
- custom security;
- compliance.

---

# 17. Pricing Unit

Возможные units:

```text
test minute
test call
monthly platform fee
production call monitored
```

Для MVP pricing не реализуется.

Сначала доказать willingness to pay вручную.

---

# 18. Go-To-Market

Первый оффер:

> "Дайте staging voice agent. Мы бесплатно прогоним его через 50 сложных RU/KZ/code-switching звонков и вернём записи, failures и regression report."

Не продавать "AI platform".

Продавать конкретный результат:

> **Мы найдём ошибки вашего агента до клиентов.**

---

# 19. First Validation Goal

До масштабной разработки получить:

```text
15 interviews
2 staging agents
1 pilot commitment
```

Если после 12–15 разговоров никто не считает QA/regression проблемой — пересмотреть гипотезу.

---

# 20. Demo Vision

Лучший demo:

1. Есть простой voice agent.
2. Agent v1 проходит тест.
3. Меняем prompt/model.
4. Agent v2 начинает ломаться на code-switching.
5. Eval автоматически звонит обеим версиям.
6. Dashboard показывает regression.

На экране:

```text
NEW REGRESSION

RU → KZ switch

v1: PASS
v2: FAIL

Evidence:
User switched to Kazakh at turn 4.
Agent continued answering in Russian for 5 turns.
```

Пользователь должен понять ценность без объяснений.

---

# 21. North Star

В будущем:

> **Каждый релиз voice agent проходит Eval перед production.**

Так же естественно, как:

```text
code
→ unit tests
→ CI
→ deployment
```

должно стать:

```text
voice agent change
→ synthetic conversations
→ evaluations
→ regression check
→ deployment
```

---

# 22. Long-Term Product

После MVP:

## Phase 1

Text-based testing.

## Phase 2

Audio-native testing.

## Phase 3

Real telephony.

## Phase 4

Regression CI/CD.

## Phase 5

Production monitoring.

## Phase 6

Automatic failure discovery.

## Phase 7

Industry benchmarks.

## Phase 8

Global multilingual reliability platform.

---

# 23. Product Principles

## 1. Test behavior, not prompts

Пользователь должен тестировать реальное поведение агента.

## 2. Evidence over scores

Любой FAIL должен показывать:

- где;
- почему;
- evidence.

## 3. Deterministic where possible

LLM judge не должен решать всё.

## 4. Regression is more valuable than one-time scoring

Главная долгосрочная ценность — знать, что изменилось.

## 5. Voice-native

Transcript недостаточно.

Позже система обязана оценивать реальные audio properties.

## 6. Multilingual by design

Не добавлять языки как afterthought.

---

# 24. Current Product Scope

Сейчас цель проекта НЕ:

> построить enterprise voice QA platform.

Цель:

> **доказать core testing loop на собственном Dummy Agent.**

Текущий путь:

```text
Dummy Agent
    ↓
Synthetic Tester
    ↓
Automated Conversation
    ↓
Evaluator
    ↓
Failure Detection
    ↓
Regression
    ↓
Voice
    ↓
Pilot
```

Пока этот loop не работает, не расширять продукт.
