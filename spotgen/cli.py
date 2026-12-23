"""Точка входа: `python3 -m spotgen <команда>`."""
from __future__ import annotations

import argparse
import json
import sys

from . import config
from .errors import SpotgenError, UsageLimitError, format_issue

EXIT_OK, EXIT_ERROR, EXIT_NEED_INPUT, EXIT_USAGE_LIMIT = 0, 1, 2, 3


def _cmd_selftest(args: argparse.Namespace) -> int:
    from .llm import LlmClient
    from .selftest import SELFTEST_FILE, ensure_selftest

    if args.force:
        SELFTEST_FILE.unlink(missing_ok=True)
    ran = ensure_selftest(LlmClient(max_calls=40))
    print("Самопроверка изоляции пройдена." if ran else "Самопроверка уже пройдена (кэш), вызовов нет.")
    return EXIT_OK


def _cmd_prepare(args: argparse.Namespace) -> int:
    from .prepare import prepare

    sections, chapters = prepare()
    print(f"Разделов правил: {sections}; глав книги: {chapters}.")
    missing = [r for r in config.ROLES if not (config.COMPASS_DIR / f"{r}.md").is_file()]
    if missing:
        print("Нет компасов: " + ", ".join(missing), file=sys.stderr)
    return EXIT_OK


def _cmd_calibrate(args: argparse.Namespace) -> int:
    from .calibrate import run_calibration, summarize
    from .knowledge import load_knowledge
    from .llm import LlmClient
    from .runlog import RunLog
    from .selftest import ensure_selftest

    run = RunLog.open(args.resume) if args.resume else RunLog.create("calibrate")
    budget = LlmClient.call_budget(len(args.spot_ids) * args.judge_samples)
    client = LlmClient(budget, run)
    ensure_selftest(LlmClient(40))
    results = run_calibration(
        args.spot_ids, client, load_knowledge(), args.judge_samples, run.path / "summary.txt"
    )
    run.write("report.json", {"models": {"judge": config.MODEL_JUDGE}, "calls": client.stats})
    print(summarize(results))
    print(f"\nКаталог запуска: {run.path}")
    return EXIT_OK


def _confirm_warnings(pre, accept: bool) -> bool:
    for w in pre.warnings:
        print("ПРЕДУПРЕЖДЕНИЕ " + format_issue(w), file=sys.stderr)
    if not pre.warnings or accept:
        return True
    if not sys.stdin.isatty():
        print("Есть предупреждения: подтверди --accept-warnings или запусти в терминале.", file=sys.stderr)
        return False
    return input("Продолжить с предупреждениями? [y/N] ").strip().lower() in ("y", "д", "yes", "да")


def _cmd_views(args: argparse.Namespace) -> int:
    from . import projection, views
    from .preflight import preflight
    from .world import parse_world, read_json_object

    world = parse_world(read_json_object(args.input), args.role)
    pre = preflight(world)
    if pre.missing:
        for item in pre.missing:
            print(f"НЕ ХВАТАЕТ {item.path}: {item.message} (пример: {item.example})", file=sys.stderr)
        return EXIT_NEED_INPUT
    if pre.errors:
        for issue in pre.errors:
            print(format_issue(issue), file=sys.stderr)
        return EXIT_ERROR
    if not _confirm_warnings(pre, args.accept_warnings):
        return EXIT_NEED_INPUT
    h = projection.horizon(world)
    out = {
        "roleViews": {r: views.role_view(world, r) for r in config.ROLES},
        "heroView": views.hero_view(world),
        "horizon": {
            "nominate": sorted(h.nominate_seats), "stance": sorted(h.stance_seats),
            "vote": sorted(h.vote_seats),
            "voteTargets": None if h.vote_targets is None else sorted(h.vote_targets),
        },
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return EXIT_OK


def _interactive() -> bool:
    return sys.stdin.isatty()


def _save_and_stop(run, strict: dict, why: str) -> int:
    path = run.write("normalized.json", strict)
    print(f"{why}\nСохранено: {path}\nИсправь файл и запусти снова со строгим JSON.", file=sys.stderr)
    return EXIT_NEED_INPUT


def _gaps(strict: dict) -> list[str]:
    """Все пробелы сразу: голоса и недостающие данные (без вызовов ИИ)."""
    import copy

    from .errors import SpotgenError
    from .normalizer import unresolved_votes
    from .preflight import preflight
    from .world import parse_world

    lines = [f"НЕ НАЗВАНЫ ГОЛОСА дня {d}" for d in unresolved_votes(strict)]
    if strict["situation"].get("phase") is None:
        return lines + ["НЕ УКАЗАНА ФАЗА (пример: day 3 vote)"]
    probe = copy.deepcopy(strict)
    probe["situation"]["publicLog"] = [
        e for e in probe["situation"]["publicLog"] if not (e["type"] == "vote" and e.get("ballots") is None)
    ]
    try:
        pre = preflight(parse_world(probe))
    except SpotgenError as err:
        return lines + [format_issue(i) for i in err.issues]
    lines += [f"НЕ ХВАТАЕТ {m.path}: {m.message} (пример: {m.example})" for m in pre.missing]
    lines += [format_issue(i) for i in pre.errors if not lines]
    return lines


def _ask_gaps(strict: dict, ask, dialog) -> dict | None:
    from .normalizer import unresolved_votes
    from .preflight import preflight
    from .world import parse_world

    if unresolved_votes(strict):
        return dialog.fill_ballots(strict, ask)
    if strict["situation"].get("phase") is None:
        return dialog.fill_phase(strict, ask)
    missing = preflight(parse_world(strict)).missing
    if not missing:
        return None  # остались ошибки, которые диалог закрыть не может
    return dialog.complete(strict, missing, ask)


def _normalize_to_world(args: argparse.Namespace, run):
    """Возвращает (World | None, код выхода). Текст проходит нормализацию и подтверждение."""
    from . import dialog, interpret
    from .interpret import make_interpreter
    from .knowledge import load_knowledge
    from .llm import LlmClient
    from .normalizer import load_input, normalize
    from .selftest import ensure_selftest
    from .world import parse_world

    source = load_input(args.input, args.role)
    if source.kind == "strict":
        world = parse_world(source.data, args.role)
        return world, None
    ensure_selftest(LlmClient(40))
    client = LlmClient(LlmClient.call_budget(1), run)
    strict, dropped = normalize(source.text, args.role, client, load_knowledge(), args.normalizer_model)
    for item in dropped:
        label = "" if item.startswith("ВЫВЕДЕНО") else "Без подтверждающей цитаты, отброшено: "
        print(f"{label}{item}", file=sys.stderr)
    run.write("normalized.json", strict)
    ask = input if _interactive() else None
    if ask is not None:
        dialog.set_interpreter(make_interpreter(LlmClient(interpret.MAX_CALLS, run), source.text))
    while True:
        gaps = _gaps(strict)
        if not gaps:
            break
        if ask is None:
            for line in gaps:
                print(line, file=sys.stderr)
            return None, _save_and_stop(run, strict, "Не хватает данных.")
        answered = _ask_gaps(strict, ask, dialog)
        if answered is None:
            for line in gaps:
                print(line, file=sys.stderr)
            return None, _save_and_stop(run, strict, "Прервано или нужен ручной ввод (диалог такие пункты не закрывает).")
        strict = answered
        run.write("normalized.json", strict)
    world = parse_world(strict, args.role)
    run.write("normalized.json", strict)
    if ask is None or not dialog.confirm(world, ask):
        return None, _save_and_stop(run, strict, "Ситуация не подтверждена автором.")
    return world, None


def _cmd_normalize(args: argparse.Namespace) -> int:
    from .runlog import RunLog

    run = RunLog.create("normalize")
    world, code = _normalize_to_world(args, run)
    if world is None:
        return code
    print(json.dumps(world.raw, ensure_ascii=False, indent=2))
    _finish_run(run, not args.keep_run)
    return EXIT_OK


def _cmd_analyze(args: argparse.Namespace) -> int:
    import json as _json

    from .pipeline import forecast
    from .runlog import RunLog
    from .world import parse_world, read_json_object
    from .normalizer import load_input

    source = load_input(args.input, args.role)
    run = RunLog.open(args.resume) if args.resume else RunLog.create("analyze")
    if source.kind == "text":
        world, code = _normalize_to_world(args, run)
        if world is None:
            return code
    else:
        world = parse_world(read_json_object(args.input), args.role)
    if args.resume and run.read("world.json") not in (None, world.raw):
        raise SpotgenError.of("RESUME_MISMATCH", "Вход отличается от сохранённого в каталоге запуска")
    from .preflight import preflight

    pre = preflight(world)
    if pre.missing:
        for item in pre.missing:
            print(f"НЕ ХВАТАЕТ {item.path}: {item.message} (пример: {item.example})", file=sys.stderr)
        return EXIT_NEED_INPUT
    if not _confirm_warnings(pre, args.accept_warnings):
        return EXIT_NEED_INPUT
    if args.until == "roles":
        result = forecast(world, run)
        print(_json.dumps(list(result.projection), ensure_ascii=False, indent=2))
        print(f"\nКаталог запуска: {run.path}", file=sys.stderr)
        return EXIT_OK
    from .pipeline import analyze

    result = analyze(world, run, args.judge_samples, args.from_step, source.kind == "text")
    _print_analysis(result, run)
    saved = None if args.no_feedback else _offer_feedback(run)
    _finish_run(run, not args.keep_run and saved in (None, "saved"))
    return EXIT_OK


def _print_analysis(result, run) -> None:
    verdict = result.verdict
    grades = {k: (g, c) for k, g, c in verdict.grades}
    for o in result.options:
        g, c = grades[o["id"]]
        mark = " (выбор игрока)" if o["id"] == result.player.chosen else ""
        print(f"{g:<8} {o['action']} — {o['text']}{mark}\n         {c}")
    print("\nПринцип:", verdict.explanation.get("principle"))
    for key, name in (("calculation", "Расчёт"), ("typicalMistake", "Типичная ошибка")):
        if verdict.explanation.get(key):
            print(f"{name}: {verdict.explanation[key]}")
    print(f"Сложность: {verdict.difficulty}; disagreement: {verdict.disagreement}", "; ".join(verdict.reasons))
    print(f"Вызовов: {len(result.client.stats)}")


def _finish_run(run, delete: bool) -> None:
    """Запуск закончен: логи в runs/ больше не нужны. Оставляем, если к ним обещано вернуться."""
    if delete:
        run.remove()
        print("Логи запуска удалены.", file=sys.stderr)
    else:
        print(f"Каталог запуска: {run.path}", file=sys.stderr)


def _offer_feedback(run, show: bool = False) -> str:
    """Отзыв автора после ответа агентов: «saved» — эталон записан, «cancelled» — автор отказался,
    «skipped» — отзыва не было (нет терминала или прервано)."""
    from .feedback import run_feedback

    later = f"python3 -m spotgen feedback {run.path}"
    if not _interactive():
        print(f"Оценить ответ и сохранить эталон: {later}", file=sys.stderr)
        return "skipped"
    try:
        path = run_feedback(run, input, show)
    except (EOFError, KeyboardInterrupt):
        print(f"\nОтзыв прерван. Вернуться к нему: {later}", file=sys.stderr)
        return "skipped"
    except SpotgenError:
        print(f"Эталон не сохранён. Повторить: {later}", file=sys.stderr)
        raise
    print(f"Эталон сохранён: {path}" if path else f"Эталон не сохранён. Вернуться: {later}")
    return "saved" if path is not None else "cancelled"


def _cmd_serve(args: argparse.Namespace) -> int:
    from .server.app import run_server

    run_server(args.port)
    return EXIT_OK


def _cmd_clean(args: argparse.Namespace) -> int:
    from .runlog import RunLog

    runs = RunLog.all_runs()
    if not runs:
        print("В runs/ нет логов.")
        return EXIT_OK
    if not args.yes:
        if not _interactive():
            print("Нужен терминал или --yes.", file=sys.stderr)
            return EXIT_NEED_INPUT
        if input(f"Удалить {len(runs)} каталогов запусков из {config.RUNS_DIR}? [y/N] ").strip().lower() not in ("y", "д", "yes", "да"):
            return EXIT_NEED_INPUT
    for path in runs:
        RunLog.open(path).remove()
    print(f"Удалено каталогов: {len(runs)}.")
    return EXIT_OK


def _cmd_feedback(args: argparse.Namespace) -> int:
    from .llm import LlmClient
    from .runlog import RunLog
    from .selftest import ensure_selftest

    run = RunLog.open(args.run_dir)
    if _interactive():
        ensure_selftest(LlmClient(40))
    saved = _offer_feedback(run, show=True)
    if saved == "saved":
        _finish_run(run, not args.keep_run)
    return EXIT_OK if saved == "saved" else EXIT_NEED_INPUT


def _cmd_generate(args: argparse.Namespace) -> int:
    import time

    from .normalizer import load_input
    from .pipeline import generate
    from .preflight import preflight
    from .runlog import RunLog
    from .world import parse_world, read_json_object

    if (args.resume or args.from_step) and len(args.inputs) != 1:
        raise SpotgenError.of("USAGE", "--resume и --from принимают ровно один вход")
    prepared = []
    for path in args.inputs:  # бесплатные проверки всех входов до платных вызовов
        source = load_input(path, args.role)
        if source.kind == "strict":
            world = parse_world(read_json_object(path), args.role)
            pre = preflight(world)
            if pre.missing or pre.errors:
                for item in pre.missing:
                    print(f"{path}: НЕ ХВАТАЕТ {item.path}: {item.message}", file=sys.stderr)
                for issue in pre.errors:
                    print(f"{path}: {format_issue(issue)}", file=sys.stderr)
                return EXIT_NEED_INPUT if pre.missing else EXIT_ERROR
            if not _confirm_warnings(pre, args.accept_warnings):
                return EXIT_NEED_INPUT
        prepared.append((path, source.kind))
    failed, code = [], EXIT_OK
    for i, (path, kind) in enumerate(prepared):
        if i and args.pause:
            time.sleep(args.pause)
        run = RunLog.open(args.resume) if args.resume else RunLog.create("generate")
        try:
            if kind == "text":
                args.input = path
                world, stop = _normalize_to_world(args, run)
                if world is None:
                    failed.append(path)
                    code = stop
                    continue
            else:
                world = parse_world(read_json_object(path), args.role)
            result = generate(world, run, args.judge_samples, args.from_step, kind == "text")
        except UsageLimitError as err:
            _print_issues(err)
            rest = [p for p, _ in prepared[i:]]
            print(f"Лимит исчерпан. Не обработаны: {rest}. Продолжить: --resume {run.path}", file=sys.stderr)
            return EXIT_USAGE_LIMIT
        except SpotgenError as err:
            _print_issues(err)
            failed.append(path)
            code = EXIT_ERROR
            continue
        flag = " [disagreement: " + "; ".join(result.analysis.verdict.reasons) + "]" if result.analysis.verdict.disagreement else ""
        print(f"Создан: {result.path}{flag}")
        print("Черновик требует ручного просмотра перед статусом review.")
        saved = None
        if len(prepared) == 1 and not args.no_feedback:
            _print_analysis(result.analysis, run)
            print("Отзыв меняет только эталоны: созданный черновик спота останется как есть.")
            saved = _offer_feedback(run)
        _finish_run(run, not args.keep_run and saved in (None, "saved"))
    return EXIT_ERROR if failed and code == EXIT_OK else code


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="spotgen")
    sub = parser.add_subparsers(dest="command", required=True)
    selftest = sub.add_parser("selftest", help="проверить изоляцию субагентов")
    selftest.add_argument("--force", action="store_true", help="игнорировать кэш")
    selftest.set_defaults(func=_cmd_selftest)
    prep = sub.add_parser("prepare", help="построить knowledge/ из PDF")
    prep.set_defaults(func=_cmd_prepare)
    cal = sub.add_parser("calibrate", help="сравнить судью с авторскими оценками")
    cal.add_argument("spot_ids", nargs="+", metavar="SPOT_ID")
    cal.add_argument("--judge-samples", type=int, default=config.JUDGE_SAMPLES)
    cal.add_argument("--resume", metavar="RUN_DIR")
    cal.set_defaults(func=_cmd_calibrate)
    vw = sub.add_parser("views", help="показать, что знает каждая роль (без вызовов ИИ)")
    vw.add_argument("input")
    vw.add_argument("--role")
    vw.add_argument("--accept-warnings", action="store_true")
    vw.set_defaults(func=_cmd_views)
    norm = sub.add_parser("normalize", help="превратить текст в строгий JSON")
    norm.add_argument("input")
    norm.add_argument("--role")
    norm.add_argument("--normalizer-model", default=config.MODEL_NORMALIZER)
    norm.add_argument("--keep-run", action="store_true", help="не удалять логи запуска")
    norm.set_defaults(func=_cmd_normalize)
    an = sub.add_parser("analyze", help="роли и проекция (дальше — игрок и судья)")
    an.add_argument("input")
    an.add_argument("--role")
    an.add_argument("--until", choices=["roles"], default=None)
    an.add_argument("--judge-samples", type=int, default=config.JUDGE_SAMPLES)
    an.add_argument("--from", dest="from_step", choices=["player", "judge"])
    an.add_argument("--accept-warnings", action="store_true")
    an.add_argument("--normalizer-model", default=config.MODEL_NORMALIZER)
    an.add_argument("--resume", metavar="RUN_DIR")
    an.add_argument("--no-feedback", action="store_true", help="не спрашивать оценку ответа")
    an.add_argument("--keep-run", action="store_true", help="не удалять логи запуска")
    an.set_defaults(func=_cmd_analyze)
    fb = sub.add_parser("feedback", help="оценить ответ агентов из каталога запуска и сохранить эталон")
    fb.add_argument("run_dir", metavar="RUN_DIR")
    fb.add_argument("--keep-run", action="store_true", help="не удалять логи после сохранения эталона")
    fb.set_defaults(func=_cmd_feedback)
    srv = sub.add_parser("serve", help="локальная веб-страница: форма, анализ, отзыв")
    srv.add_argument("--port", type=int, default=config.SERVER_PORT)
    srv.set_defaults(func=_cmd_serve)
    cl = sub.add_parser("clean", help="удалить все логи запусков из runs/")
    cl.add_argument("--yes", action="store_true", help="без вопроса")
    cl.set_defaults(func=_cmd_clean)
    gen = sub.add_parser("generate", help="создать черновик спота")
    gen.add_argument("inputs", nargs="+", metavar="INPUT")
    gen.add_argument("--role")
    gen.add_argument("--judge-samples", type=int, default=config.JUDGE_SAMPLES)
    gen.add_argument("--accept-warnings", action="store_true")
    gen.add_argument("--normalizer-model", default=config.MODEL_NORMALIZER)
    gen.add_argument("--pause", type=int, default=0)
    gen.add_argument("--resume", metavar="RUN_DIR")
    gen.add_argument("--from", dest="from_step", choices=["player", "judge"])
    gen.add_argument("--no-feedback", action="store_true", help="не спрашивать оценку ответа")
    gen.add_argument("--keep-run", action="store_true", help="не удалять логи запуска")
    gen.set_defaults(func=_cmd_generate)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except UsageLimitError as err:
        _print_issues(err)
        return EXIT_USAGE_LIMIT
    except SpotgenError as err:
        _print_issues(err)
        return EXIT_ERROR


def _print_issues(err: SpotgenError) -> None:
    for issue in err.issues:
        print(format_issue(issue), file=sys.stderr)
