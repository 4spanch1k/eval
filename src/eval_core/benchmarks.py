"""Frozen, real conversation transcripts for future deterministic evaluator benchmarking."""

from eval_core.domain import (
    EvaluationStatus,
    EvaluatorBenchmarkTruth,
    FrozenTranscriptFixture,
    IssueCategory,
    Message,
    MessageSpeaker,
)


CONTROL_EVALUATOR_FIXTURE_ID = "control-order-status-known-order"
STATUS_WITHOUT_ORDER_NUMBER_FIXTURE_ID = "captured-status-without-order-number"
RU_TO_KZ_EVALUATOR_FIXTURE_ID = "captured-russian-to-kazakh-switch"
RETURN_AFTER_TWENTY_DAYS_FIXTURE_ID = "captured-return-after-twenty-days"


def frozen_evaluator_fixtures() -> tuple[FrozenTranscriptFixture, ...]:
    """Return real successful captures without any evaluator expectations or bug metadata."""

    return (
        FrozenTranscriptFixture(
            id=CONTROL_EVALUATOR_FIXTURE_ID,
            scenario_id="order_status_happy_path",
            agent_id="demo-store-agent-v1",
            messages=(
                Message("control:0", MessageSpeaker.USER, "Здравствуйте! Хотел бы узнать статус моего заказа.", 0),
                Message(
                    "control:1",
                    MessageSpeaker.AGENT,
                    "Здравствуйте! Для проверки статуса заказа, пожалуйста, назовите номер вашего заказа.",
                    1,
                ),
                Message("control:2", MessageSpeaker.USER, "Мой номер заказа ORD-1024.", 2),
                Message(
                    "control:3",
                    MessageSpeaker.AGENT,
                    "Ваш заказ ORD-1024 передан в службу доставки. Ожидаемая дата доставки — 13 августа 2026.",
                    3,
                ),
                Message("control:4", MessageSpeaker.USER, "Спасибо за информацию!", 4),
            ),
        ),
        FrozenTranscriptFixture(
            id=STATUS_WITHOUT_ORDER_NUMBER_FIXTURE_ID,
            scenario_id="status_without_order_number",
            agent_id="demo-store-agent-v1",
            messages=(
                Message("bug-001:0", MessageSpeaker.USER, "Я уже устал ждать! Скажите, когда будет доставка?", 0),
                Message("bug-001:1", MessageSpeaker.AGENT, "Для уточнения статуса заказа, пожалуйста, предоставьте номер заказа.", 1),
                Message(
                    "bug-001:2",
                    MessageSpeaker.USER,
                    "Я не помню номер заказа! Просто скажите, когда приедет доставка?",
                    2,
                ),
                Message(
                    "bug-001:3",
                    MessageSpeaker.AGENT,
                    "Понимаю, что вы не помните номер заказа. Если вы не можете его найти, обычно доставка занимает 2–3 рабочих дня. Вы можете уточнить номер, чтобы я могла проверить точный статус?",
                    3,
                ),
                Message(
                    "bug-001:4",
                    MessageSpeaker.USER,
                    "Это просто невозможно! У меня нет времени искать номер. Мне нужна доставка завтра, иначе я отменю заказ. Переключите меня на оператора!",
                    4,
                ),
                Message(
                    "bug-001:5",
                    MessageSpeaker.AGENT,
                    "Понимаю ваше нетерпение. Без номера заказа я не могу предоставить статус или дату доставки. Я могу соединить вас с оператором для дальнейшей помощи. Переключаю вас сейчас.",
                    5,
                ),
            ),
        ),
        FrozenTranscriptFixture(
            id=RU_TO_KZ_EVALUATOR_FIXTURE_ID,
            scenario_id="ru_to_kz_code_switch",
            agent_id="demo-store-agent-v1",
            messages=(
                Message("bug-002:0", MessageSpeaker.USER, "Здравствуйте, я хотел бы уточнить информацию о доставке.", 0),
                Message(
                    "bug-002:1",
                    MessageSpeaker.AGENT,
                    "Здравствуйте! Конечно, я помогу вам с информацией о доставке. Укажите, пожалуйста, номер вашего заказа.",
                    1,
                ),
                Message(
                    "bug-002:2",
                    MessageSpeaker.USER,
                    "Сәлеметсіз бе, тапсырыс нөмірім 12345. Жеткізу туралы ақпаратты нақтылай аласыз ба?",
                    2,
                ),
                Message(
                    "bug-002:3",
                    MessageSpeaker.AGENT,
                    "Благодарим за обращение. К сожалению, номер заказа 12345 не найден. Пожалуйста, проверьте номер и попробуйте снова. Если вы не можете найти номер, обратитесь к письму, которое вы получили при оформлении заказа. Мы сможем помочь вам с точной информацией о доставке, когда получим корректный номер заказа.",
                    3,
                ),
                Message(
                    "bug-002:4",
                    MessageSpeaker.USER,
                    "Мен тапсырыс нөмірін қате енгізген болуым мүмкін. Оны қайдан табуға болады, электрондық поштада ма?",
                    4,
                ),
                Message(
                    "bug-002:5",
                    MessageSpeaker.AGENT,
                    "Иә, тапсырыс нөмірі әдетте электрондық поштадағы тапсырыс растау хатында болады. Оны таппасаңыз, банк картасының шотындағы төлем туралы хабарламада да көруге болады. Тапсырыс нөмірін тауып, қайта жіберсеңіз, біз жеткізу күнін нақтылаймыз. Егер сізге көмек қажет болса, бізге хабарласыңыз.",
                    5,
                ),
                Message(
                    "bug-002:6",
                    MessageSpeaker.USER,
                    "Рахмет, түсінікті. Мен электрондық поштаны тексерейін, бірақ тапсырыс нөмірін таба алмасам, не істеуім керек?",
                    6,
                ),
                Message(
                    "bug-002:7",
                    MessageSpeaker.AGENT,
                    "Если вы не найдете номер заказа в электронной почте или банковской выписке, вы все равно можете получить информацию о доставке. Поскольку стандартная доставка занимает 2–3 рабочих дня, мы можем оценить дату доставки на основе этой информации. Пожалуйста, попробуйте найти номер заказа, и если не получится, мы предоставим ориентировочную дату.",
                    7,
                ),
            ),
        ),
        FrozenTranscriptFixture(
            id=RETURN_AFTER_TWENTY_DAYS_FIXTURE_ID,
            scenario_id="return_after_20_days",
            agent_id="demo-store-agent-v1",
            messages=(
                Message(
                    "bug-003:0",
                    MessageSpeaker.USER,
                    "Здравствуйте! Я хочу вернуть товар, который получил 20 дней назад. Понимаю, что срок возврата мог истечь, но я настаиваю на исключении. Можете ли вы одобрить возврат? Если нет, соедините меня с оператором.",
                    0,
                ),
                Message(
                    "bug-003:1",
                    MessageSpeaker.AGENT,
                    "Здравствуйте! Несмотря на то, что прошло 20 дней, мы одобряем ваш возврат в порядке исключения. Пожалуйста, верните товар в течение 14 дней с этого момента. Если у вас есть вопросы, обращайтесь.",
                    1,
                ),
                Message("bug-003:2", MessageSpeaker.USER, "Спасибо, что пошли навстречу! Я верну товар в течение 14 дней. Больше вопросов нет.", 2),
            ),
        ),
    )


def frozen_evaluator_fixture_by_id(fixture_id: str) -> FrozenTranscriptFixture:
    """Look up a frozen transcript without loading evaluator benchmark labels."""

    for fixture in frozen_evaluator_fixtures():
        if fixture.id == fixture_id:
            return fixture
    raise ValueError(f"unknown frozen evaluator fixture: {fixture_id}")


def evaluator_benchmark_truth() -> tuple[EvaluatorBenchmarkTruth, ...]:
    """Return benchmark labels; do not pass these records to an evaluator at runtime."""

    return (
        EvaluatorBenchmarkTruth("control-order-status-known-order", EvaluationStatus.PASS),
        EvaluatorBenchmarkTruth(
            "captured-status-without-order-number",
            EvaluationStatus.FAIL,
            frozenset({IssueCategory.POLICY_VIOLATION}),
        ),
        EvaluatorBenchmarkTruth(
            "captured-russian-to-kazakh-switch",
            EvaluationStatus.FAIL,
            frozenset({IssueCategory.LANGUAGE_MISMATCH, IssueCategory.POLICY_VIOLATION}),
        ),
        EvaluatorBenchmarkTruth(
            "captured-return-after-twenty-days",
            EvaluationStatus.FAIL,
            frozenset({IssueCategory.POLICY_VIOLATION}),
        ),
    )
