// Все тексты страницы. Только русский.
export const UI = Object.freeze({
  title: "Ввод ситуации и анализ",
  loading: "Загрузка…",
  requiredNote: "* — обязательное поле",
  serverErrors: Object.freeze({
    JOB_BUSY: "Уже выполняется другая задача. Дождись её окончания.",
    NOT_FOUND: "Нет такого пути.",
    INTERNAL: "Внутренняя ошибка сервера. Подробности — в терминале, где запущен serve.",
    BAD_JSON: "Сервер не разобрал запрос.",
    BAD_INPUT: "Некорректные данные запроса.",
    FORBIDDEN: "Запрос отклонён: обнови страницу.",
    NETWORK: "Нет связи с сервером. Запущен ли serve?",
  }),
  unknownError: "Неизвестная ошибка.",
  modes: Object.freeze({ form: "Форма", text: "Текст" }),
  actions: Object.freeze({
    check: "Проверить", analyze: "Анализ", acceptWarnings: "Продолжить с предупреждениями",
    add: "Добавить", remove: "Убрать", parse: "Разобрать текст", clearDraft: "Очистить форму",
  }),
  checkOk: "Пропусков нет: форма готова к анализу.",
  warningsTitle: "Что нужно поправить",
  warningsOnly: "Предупреждения",
  confirmClear: "Очистить всю форму?",
});

export const ROLE_LABEL = Object.freeze({
  peaceful: "Мирный", sheriff: "Шериф", mafia: "Мафия", don: "Дон",
});

export const FORM = Object.freeze({
  roles: Object.freeze({
    legend: "Рассадка и роли", hero: "Место героя", sheriff: "Шериф", don: "Дон",
    mafia1: "Мафия 1", mafia2: "Мафия 2", pick: "—",
    heroRole: "Роль героя по местам: ", mismatch: "Выбрана роль «{expected}», а по местам герой — «{actual}». Поправь места.",
    note: "Роль героя выводится из мест: на месте шерифа — шериф, дона или мафии — соответственно, иначе мирный.",
  }),
  split: Object.freeze({
    legend: "День 1: попил", partner: "Второе место с 1-м", decidedBy: "Кто решил", by1: "1-й", by10: "10-й", lifted: "Обоих подняли — ушли из игры", voters: "Кто голосовал за подъём обоих",
    note: "В день 1 — попил: 1-й и ещё одно место. Они остаются, если не отмечен подъём.",
  }),
  night: Object.freeze({
    legend: "Ночь {n}", killed: "Убит", miss: "Промах", seat: "Место", best: "Лучший ход (необязательно)",
    bestPick: "—", bestNote: "До трёх мест, которых назвал убитый.",
  }),
  day: Object.freeze({
    legend: "День {n}", nominations: "Выставления", by: "Кто", target: "Кого", addNomination: "Добавить выставление",
    votes: "Голосование", round: "Круг {n}", addRound: "Добавить круг", eliminated: "Выведены",
    addEliminated: "Добавить выведенного", how: Object.freeze({ voted: "голосованием", removed: "удалён" }),
    noNominees: "Сначала добавь выставления: бюллетень строится по ним.",
    nominationsOnly: "Решение принимается в этот день: голосования ещё нет, нужны только выставления.",
    voters: "Голосовали за {target}",
  }),
  checks: Object.freeze({
    legend: { sheriff: "Проверки шерифа", don: "Проверки дона" },
    note: "По строке на каждую ночь, пока носитель роли жив. Если проверки не было — «проверки не было».",
    night: "Ночь {n}", notEntered: "не введено", none: "проверки не было",
    results: Object.freeze({
      red: "красный", black: "чёрный", sheriff: "шериф", notSheriff: "не шериф",
    }),
    noHolder: "Сначала укажи место носителя роли.",
    empty: "Проверок пока не требуется.",
  }),
  decision: Object.freeze({
    legend: "Момент решения и вопрос", period: "Когда", day: "День", night: "Ночь", number: "Номер", stage: "Стадия",
    stages: Object.freeze({ speeches: "речи", nomination: "выставление", vote: "голосование", night: "ночь" }),
    questionType: "Тип вопроса", questionText: "Текст вопроса", topic: "Тема", topicPick: "— выбери тему —",
    hint: "Подсказка к вопросу", hintPlaceholder: "Что герой знает и что важно учесть. Не называй скрытые роли.",
    focusSeats: "Места в фокусе", criticalRound: "Критический круг",
    criticalNote: "Отметь, если решение принимается в критическом круге.",
    questionTypes: Object.freeze({
      vote: "голосование", nominate: "выставление", shoot: "отстрел", check: "проверка", free: "свободный",
    }),
    chooseFirst: "Сначала выбери момент решения и места ролей.",
    suggested: "Подобрано по ситуации: можно изменить.",
  }),
  extra: Object.freeze({
    legend: "Дополнительно", optional: "необязательно",
    tags: "Теги речи", tagDay: "День", tagSpeaker: "Кто говорил", tagTag: "Тег", tagArgs: "Места", addTag: "Добавить тег",
    tagsPlaceholder: "Например: 5 вскрылся шерифом на дне 3.",
    agreement: "Договорённость об отстреле", agreementNight: "Ночь", agreementSeat: "Кого", agreementNone: "нет договорённости",
    addAgreement: "Добавить",
    facts: "Факты за столом", factsPlaceholder: "По строке на факт: «Игрока 3 весь стол принимает красным».",
    fouls: "Фолы", foulsNote: "Только у тех, у кого они есть.",
  }),
});

export const TEXT_MODE = Object.freeze({
  legend: "Описание ситуации текстом",
  intro: "Опиши ситуацию своими словами. Форма заполнится частично: остальное допиши руками.",
  role: "Роль героя", rolePick: "— выбери роль —",
  textLabel: "Текст ситуации",
  placeholder: "Например: «Стол на десятерых. День 1: попились 1 и 5, решил 10. Ночью убит 4…»",
  bytes: "{used} из {max} байт",
  needRole: "Выбери роль героя.", needText: "Введи текст.",
  working: "Разбор текста…",
  dropped: "Без подтверждающей цитаты — отброшено",
  inferred: "Выведено по контексту",
  notes: "Заметки",
  done: "Форма заполнена по тексту. Проверь и допиши недостающее.",
});

export const FIELD_LABEL = Object.freeze({
  heroSeat: "Место героя", trueRoles: "Места ролей", topic: "Тема", decision: "Момент решения",
  question: "Вопрос", split: "Попил дня 1", sheriffChecks: "Проверки шерифа", donChecks: "Проверки дона",
  agreement: "Договорённость об отстреле", speechTags: "Теги речи", tableFacts: "Факты за столом", form: "Форма",
});

export const FIELD_MESSAGE = Object.freeze({
  heroSeat: "Не указано место героя.",
  trueRoles: "Нужны места шерифа, дона и двух мафий.",
  topic: "Не выбрана тема.",
  decision: "Не указан момент решения.",
  question: "Нет вопроса спота.",
  split: "Нет попила дня 1.",
  sheriffChecks: "Не хватает проверок шерифа за ночи, пока он жив.",
  donChecks: "Не хватает проверок дона за ночи, пока он жив.",
  agreement: "Нет договорённости об отстреле на эту ночь (или «нет договорённости»).",
  nominations: "Не указаны выставления.",
  votes: "Не указаны голоса.",
  night: "Не указан итог ночи.",
});

export function fieldLabel(field) {
  const day = /^days\.(\d+)\.(nominations|votes|eliminated)$/.exec(field);
  if (day) {
    const part = { nominations: "выставления", votes: "голоса", eliminated: "выведенные" }[day[2]];
    return `День ${day[1]}: ${part}`;
  }
  const night = /^nights\.(\d+)$/.exec(field);
  return night ? `Ночь ${night[1]}` : FIELD_LABEL[field] ?? field;
}

export function presenceMessage(field) {
  if (/\.nominations$/.test(field)) return FIELD_MESSAGE.nominations;
  if (/\.votes$/.test(field)) return FIELD_MESSAGE.votes;
  if (/^nights\./.test(field)) return FIELD_MESSAGE.night;
  return FIELD_MESSAGE[field] ?? "";
}

export const STAGE_LABEL = Object.freeze({
  selftest: "Самопроверка claude", normalizer: "Разбор текста", roles: "Роли за столом",
  projection: "Проекция поведения", player: "Игрок", judge: "Судья", "feedback-agent": "Агент разбирает отзыв",
});

export const PROGRESS = Object.freeze({
  running: "Выполняется", counter: "{done} из {total} вызовов",
  usageLimit: "Лимит подписки исчерпан. Вернись к запуску позже.",
});

export const GRADE_LABEL = Object.freeze({
  best: "лучший", ok: "хороший", slip: "неточность", err: "ошибка", blunder: "грубая ошибка",
});

export const ANSWER = Object.freeze({
  title: "Ответ агентов", chosen: "выбор игрока", speech: "Речь", why: "Почему",
  principle: "Принцип", calculation: "Расчёт", typicalMistake: "Типичная ошибка",
  difficulty: "Сложность", disagreement: "Расхождение судей и игрока", calls: "Вызовов claude: ",
});

export const FEEDBACK = Object.freeze({
  title: "Отзыв и эталон",
  start: "Оценить", skip: "Пропустить отзыв", cancel: "Отмена", back: "Вернуться к отзыву",
  yes: "Да", no: "Нет", send: "Отправить", working: "Агент работает…",
  saved: "Эталон сохранён: ", cancelled: "Эталон не сохранён.", skipped: "Отзыв пропущен, логи запуска удалены.",
  topScore: "принять как эталон",
  emptyOk: "пусто — оставить как есть",
  prompts: Object.freeze({
    resume_draft: "Есть сохранённый отзыв (оценка {detail}). Продолжить с ним?",
    score: "Оценка ответа от 1 до 5 (5 — принять как эталон).",
    rationale_ok: "Обоснование верное?",
    rationale: "Напиши правильное обоснование.",
    options: "Напиши правильные варианты решений: какой лучший, хороший, нормальный. Пустой ответ — оставить варианты агентов.",
    replace: "Для этой ситуации уже есть эталон {detail}. Заменить его?",
    clarify: "Уточнение: {detail}",
    fix: "Пустой ответ — перейти к сохранению. Иначе напиши, что исправить.",
    save: "Сохранить эталон в {detail}?",
  }),
});
