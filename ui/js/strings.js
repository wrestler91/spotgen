// Все тексты страницы. Только русский.
export const format = (template, values) => template.replace(/\{(\w+)\}/g, (match, key) => values[key] ?? match);

export const GAP = Object.freeze({
  revote: "Равенство {seats}: нужно переголосование.",
  lift: "{seats} поделили дважды: отметь, кто голосовал за подъём, или «никто».",
  closed: "День уже решён голосованием: решать нечего.",
});

export const SETTLE = Object.freeze({
  applied: "Итог дня {days} применён.", appliedOther: "Изменения применены.", removed: "Убрано: {list}.",
  voters: "голоса мест {seats} в день {n}", rounds: "голосование дня {n}, круги {seats}",
  lift: "голоса за подъём в день {n}", checks: "проверка {role} в ночь {n}",
  roles: Object.freeze({ sheriff: "шерифа", don: "дона" }),
});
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
  actions: Object.freeze({
    text: "Текст", hideRoles: "Скрыть роли", next: "Дальше: {step}", analyze: "Проверить и разобрать", acceptWarnings: "Продолжить с предупреждениями",
    add: "Добавить", remove: "Убрать", parse: "Разобрать текст", clearDraft: "Очистить форму",
  }),
  warningsTitle: "Что нужно поправить",
  warningsOnly: "Предупреждения",
  confirmClear: "Очистить всю форму?",
});

export const BOARD = Object.freeze({
  steps: Object.freeze({
    roles: "Роли", question: "Вопрос", day: "День {n}", night: "Ночь {n}", notes: "Заметки", result: "Результат",
  }),
  strip: "Этапы игры",
  tabs: Object.freeze({ split: "Попил", speeches: "Речи", nominations: "Выставления", votes: "Голосование" }),
  hasGaps: "есть пропуски",
  links: Object.freeze({
    nom: "выставил", vote: "голос против", intent: "будет голосовать", accuse: "обвиняет", defend: "защищает",
    check: "проверка", kill: "отстрел", best: "лучший ход",
  }),
  host: "Ведущий",
  seat: "Игрок {n}",
  hero: "герой",
  roleWords: Object.freeze({ peaceful: "мирный", sheriff: "шериф", don: "дон", mafia: "мафия" }),
  gone: Object.freeze({
    killed: Object.freeze({ short: "убит Н{n}", long: "убит в ночь {n}" }),
    voted: Object.freeze({ short: "голос. Д{n}", long: "выведен голосованием в день {n}" }),
    removed: Object.freeze({ short: "удалён Д{n}", long: "удалён ведущим в день {n}" }),
    lifted: Object.freeze({ short: "попил Д1", long: "поднят в день 1" }),
  }),
  badges: Object.freeze({
    split: "на попиле", nominated: "выставлен", killed: "убит", focus: "в фокусе",
    votes: Object.freeze(["голос", "голоса", "голосов"]),
    tags: Object.freeze(["тег", "тега", "тегов"]),
    fouls: Object.freeze(["фол", "фола", "фолов"]),
    checks: Object.freeze({ red: "красный", black: "чёрный", sheriff: "шериф", notSheriff: "не шериф" }),
  }),
});

export function plural(n, [one, few, many]) {
  if (n % 10 === 1 && n % 100 !== 11) return `${n} ${one}`;
  const isFew = n % 10 > 1 && n % 10 < 5 && (n % 100 < 10 || n % 100 > 20);
  return `${n} ${isFew ? few : many}`;
}

export const ROLE_LABEL = Object.freeze({
  peaceful: "Мирный", sheriff: "Шериф", mafia: "Мафия", don: "Дон",
});

export const FORM = Object.freeze({
  roles: Object.freeze({
    who: "Кто игрок {n}?",
    left: "Нажмите на игрока. Осталось назначить: {list}",
    whom: Object.freeze({ sheriff: "шерифа", don: "дона", mafia: "мафию" }),
    done: "Роли розданы. Нажмите на игрока, чтобы изменить",
    thirdMafia: "Мафий уже две: сначала снимите роль с одной из них",
    hero: "Герой", makeHero: "Сделать героем", isHero: "Это герой", mafia1: "Мафия 1", mafia2: "Мафия 2",
    mismatch: "Выбрана роль «{expected}», а по местам герой — «{actual}». Поправь места.",
    note: "Нажмите на номер и выберите карту. Все остальные за столом мирные.",
  }),
  split: Object.freeze({
    note: "В день 1 — попил: 1-й и ещё одно место. Они уходят, если за подъём не меньше 6 голосов.",
    onPair: "На попиле с 1-м", voters: "За подъём обоих", by1: "Решил 1-й", by10: "Решил 10-й", decided: "решил {n}-й",
    whoPartner: "Кто на попиле вместе с 1-м?", pair: "Попил: 1 и {n}. Кто решил?", whoLifts: "Кто голосовал за подъём обоих?",
    firstFixed: "1-й всегда в паре",
    lifted: "Пару подняли: оба уходят.", stays: "Пара остаётся.",
    nameVoters: "Пара поднята, но голоса не названы: отметьте не меньше {n} голосовавших.", stayed: "Пара осталась",
  }),
  night: Object.freeze({
    note: "Выберите строку, затем игрока на столе. Результат проверки берётся из ролей.",
    kill: "Отстрел", miss: "Промах", missed: "Промах. Все живы", who: "В кого стреляли?", victim: "Убит игрок {n}",
    stale: "Игрок {n} выбыл раньше этой ночи: выберите другого.",
    best: "Лучший ход", bestNeedsVictim: "Сначала отметьте, кого убили",
    bestLeft: "Лучший ход игрока {n}: выберите ещё {left}", bestDone: "Лучший ход игрока {n} отмечен",
    bestTaken: "Лучший ход уже есть в ночь {n}",
    unavailable: "сейчас выбрать нельзя",
    decisionNote: "Ночь решения: вводится только договорённость об отстреле. Итог и проверки ещё неизвестны.",
    nothing: "Ночь решения: вводить ничего не нужно.",
  }),
  day: Object.freeze({
    nominations: "Выставления", nominees: "Выставлены: {seats}", who: "Нажмите на игрока, который выставляет", whom: "Кого выставил игрок {n}?",
    self: "Сам себя", selfNamed: "Выставил сам себя", removeNomination: "Убрать выставление {by} → {target}",
    nominationsOnly: "Решение принимается в этот день: голосования ещё нет, нужны только выставления.",
    twoTargets: "Для вопроса о голосовании нужно минимум два разных выставленных.",
    noNominees: "Сначала добавьте выставления: бюллетень строится по ним.",
    round: "Круг {n}", revote: "Переголосование{n}", liftTab: "Подъём", goto: "Дальше: {name}",
    pickTarget: "Против кого голосуют? Нажмите на выставленного", against: "Кто голосовал против {n}?",
    other: "Другой кандидат", rest: "Остальные против {n}",
    votedFor: "против {n}", notVoted: "не голос.", votes: "голоса: {seats}", noVotes: "нет голосов",
    lift: "Кто голосовал за подъём {seats}?", noLift: "Никто", liftCount: "За подъём {count}, нужно {needed}.",
    wholeTable: "Поделил весь стол: все остаются.",
    outcome: "Итог дня", out: "Уходят: {seats} — {why}.", stay: "Все остаются — {why}.", unknown: "Итог пока неизвестен.",
    why: Object.freeze({ leader: "больше всего голосов", lifted: "подняли", stayed: "подъём не прошёл", "whole-table": "поделил весь стол" }),
    unconfirmed: "Уходят: {seats} — не подтверждён голосами.",
    pending: "К следующим дням применится, когда перейдёшь к другому шагу.",
    addRemoved: "Удаление ведущим", whoRemoved: "Кого удалил ведущий?", removed: "Удалён ведущим: {seat}",
    removeRemoved: "Убрать удалённого {seat}",
    removedNote: "Удалённый уходит после голосования, поэтому в этот день ещё голосует.",
    moment: Object.freeze({
      vote: "Герой решает на первом голосовании.", revote: "Герой решает на переголосовании.",
      lift: "Герой решает на подъёме.", closed: "День уже решён голосованием: решать нечего.",
    }),
    addPlayed: "Круг {n} уже сыгран", removeRound: "Убрать круг {n}",
  }),
  speeches: Object.freeze({
    who: "Чья речь? Нажмите на игрока", speaking: "Говорит игрок {n}", about: "{tag}: о ком говорит игрок {n}?",
    pick: "Выберите тег. Если он о другом игроке, нажмите его номер на столе.",
    done: "Готово", empty: "Тегов речи пока нет.", out: "игрок выбыл", remove: "Убрать тег игрока {n}: {text}",
  }),
  checks: Object.freeze({
    legend: { sheriff: "Проверка шерифа", don: "Проверка дона" },
    who: "Кого проверил {role}?", done: "{role} проверил {n}: {result}", none: "проверки не было",
    noHolder: "укажите роль на столе", notNeeded: "{role} выбыл, проверка не нужна", unneeded: "не нужна",
    optional: "в ночь гибели — необязательно",
    found: "шериф найден — необязательно",
    results: Object.freeze({ red: "красный", black: "чёрный", sheriff: "шериф", notSheriff: "не шериф" }),
  }),
  agreement: Object.freeze({
    title: "Договорённость", who: "В кого договорились стрелять?", done: "Договорились стрелять в {n}",
    none: "договорённости нет", noNights: "Прошедших ночей пока нет",
  }),
  decision: Object.freeze({
    period: "Когда", day: "День", night: "Ночь", number: "Номер", stage: "Стадия",
    stages: Object.freeze({ speeches: "речи", nomination: "выставление", vote: "голосование", night: "ночь" }),
    questionType: "Что решает герой", questionText: "Текст вопроса", topic: "Тема", topicPick: "— выбери тему —",
    hint: "Подсказка к вопросу", hintPlaceholder: "Что герой знает и что важно учесть. Не называй скрытые роли.",
    criticalRound: "Критический круг",
    questionTypes: Object.freeze({
      vote: "голосование", nominate: "выставление", shoot: "отстрел", check: "проверка", free: "свободный",
    }),
    liftType: "за или против подъёма",
    revote: "Переголосование между {seats}.",
    agreed: "Была договорённость: назовите в подсказке номер {seat}.",
    chooseFirst: "Сначала выберите роли на столе и момент решения.",
    focusPrompt: "Отметьте за столом игроков, о которых вопрос", focused: "В фокусе вопроса: {seats}",
  }),
  notes: Object.freeze({
    note: "Всё в этом разделе необязательно.",
    fouls: "Фолы", foulsPrompt: "Нажатие добавляет фол, после последнего счёт обнуляется",
    facts: "Факты за столом", factsPrompt: "Впишите факты справа", night: "Ночь {n}",
    factsPlaceholder: "По строке на факт: «Игрока 3 весь стол принимает красным».",
    factsHint: "Не называйте в фактах скрытые роли.",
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
  lift: "Не указаны голоса за подъём.",
  speeches: "Речь принадлежит выбывшему игроку.",
  night: "Не указан итог ночи.",
});

export function fieldLabel(field) {
  const day = /^days\.(\d+)\.(nominations|votes|eliminated|lift|speeches)$/.exec(field);
  if (day) {
    const part = {
      nominations: "выставления", votes: "голоса", eliminated: "выведенные", lift: "подъём", speeches: "речи",
    }[day[2]];
    return `День ${day[1]}: ${part}`;
  }
  const night = /^nights\.(\d+)$/.exec(field);
  return night ? `Ночь ${night[1]}` : FIELD_LABEL[field] ?? field;
}

export function presenceMessage(field, detail) {
  if (detail) return detail;
  if (/\.lift$/.test(field)) return FIELD_MESSAGE.lift;
  if (/\.speeches$/.test(field)) return FIELD_MESSAGE.speeches;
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

export const RESULT = Object.freeze({
  retry: "Повторить анализ", retryCalls: "Повторить анализ (заново, {total} вызовов)",
  changed: "Форма изменена после отправки: результат относится к прежней версии.",
  unknown: "Неизвестно, к какой версии формы относится этот ответ.",
  gone: "Ответ агентов больше не хранится.",
  flatGrades: "Судьи поставили всем вариантам одинаковую оценку. Повтори анализ или уточни подсказку к вопросу. "
    + "Дешевле — команда из сообщения ниже: она повторит только игрока и судей (4 вызова), ответ появится в терминале, не на странице.",
  noBestOption: "Ни один вариант не оценён выше «неточности». Повтори анализ или уточни подсказку к вопросу. "
    + "Дешевле — команда из сообщения ниже: она повторит только игрока и судей (4 вызова), ответ появится в терминале, не на странице.",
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
