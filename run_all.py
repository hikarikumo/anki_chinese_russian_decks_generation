"""Один запуск на текст недели: chinese_text.txt -> чанки -> anki_hanyu -> anki_recall_hanyu.

Перед запуском текст разбирается на слова из 1-3 иероглифов (text_words.py), новые добавляются
в chinese_words.txt. Перевод и пример для карточек берутся из самого текста.
Уже пройденные (есть в input_words_archive) пропускаются.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from text_words import analyze

# Текущая колода для слов. Меняется здесь или ответом «no» перед запуском.
DECK_PARENT = "Chinese decks::Chilling Chinese"
DECK_TITLE = "我的三只猫 hsk2"

ROOT = Path(__file__).resolve().parent
TEXT_FILE = ROOT / "chinese_text.txt"
WORDS_FILE = ROOT / "chinese_words.txt"
CONTEXT_FILE = ROOT / "chinese_text_words.json"
ARCHIVE_DIR = ROOT / "input_words_archive"
HANZI = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
LINE = "═" * 60

SCRIPTS = {
    "chunks": ROOT / "chinese_anki_v2" / "build_chunk_decks.py",
    "hanyu": ROOT / "anki_hanyu.py",
    "recall": ROOT / "anki_recall_hanyu.py",
}
CARDS_PER_WORD = {"hanyu": 1, "recall": 1}


def read_lines(path):
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    return [w for w in (line.strip().replace("\u200b", "") for line in lines) if w]


def known_words(step):
    """Что уже обработал этот скрипт, по архивам всех его колод."""
    known = set()
    for path in ARCHIVE_DIR.rglob("*.txt"):
        is_recall = "_recall_" in path.parent.name
        if is_recall == (step == "recall"):
            known.update(read_lines(path))
    return known


def slug(text):
    return re.sub(r"\W+", "_", text).strip("_")


def deck_settings(step, title):
    """Название колоды, файл .apkg и папка архива для словарного скрипта."""
    recall = step == "recall"
    source = slug(DECK_PARENT.split("::")[-1]).lower()
    return {
        "ANKI_DECK_NAME": f"{DECK_PARENT}::{'recall ' if recall else ''}{title}",
        "ANKI_OUTPUT_DECK": f"{'recall_' if recall else ''}{slug(title)}.apkg",
        "ANKI_WORDS_ARCHIVE": f"input_words_archive/input_words_archive_{'recall_' if recall else ''}{source}_{slug(title)}",
    }


def save_title(title):
    """Запоминает новое название: обновляет строку DECK_TITLE в этом файле."""
    path = Path(__file__).resolve()
    line = f"DECK_TITLE = {json.dumps(title, ensure_ascii=False)}"
    source, count = re.subn(r"^DECK_TITLE = .*$", lambda _: line, path.read_text(encoding="utf-8"), count=1, flags=re.M)
    if count:
        path.write_text(source, encoding="utf-8")


def show_decks(steps, title):
    print("\nКолоды для слов:")
    for step in steps:
        settings = deck_settings(step, title)
        print(f"  {step:<7} {settings['ANKI_DECK_NAME']}  ->  {settings['ANKI_OUTPUT_DECK']}")


def confirm(steps, title):
    """Спрашивает yes/no. При «no» можно ввести новое название; возвращает итоговое или None."""
    while True:
        answer = input("\nЗапустить генерацию? (yes/no): ").strip().lower()
        if answer in ("yes", "y", "да", "д"):
            return title
        if answer not in ("no", "n", "нет", "н"):
            print("Ответь yes или no.")
            continue
        if not steps:
            return None
        new = " ".join(input(f"Новое название вместо «{title}» (Enter — выйти): ").split())
        if not new:
            return None
        if not slug(new) or "::" in new:
            print("Название должно содержать буквы или иероглифы и не содержать «::».")
            continue
        title = new
        show_decks(steps, title)


def plan_words(steps, text_words, own_words, limit):
    """Общий список для всех словарных скриптов: слова из файла + новые слова из текста."""
    known = {step: known_words(step) for step in steps}
    all_known = set().union(*known.values())
    # Слова, оставшиеся в файле после прерванного запуска, входят в лимит.
    pending = [w for w in text_words if w in own_words]
    fresh = [w for w in text_words if w not in all_known and w not in own_words]
    take = fresh if limit is None else fresh[:max(0, limit - len(pending))]
    words = list(dict.fromkeys(own_words + take))
    return {"fresh": len(fresh), "pending": len(pending), "words": words,
            "todo": {step: [w for w in words if w not in known[step]] for step in steps}}


def write_words(words):
    WORDS_FILE.write_text("".join(f"{w}\n" for w in words), encoding="utf-8")


def parse_steps(value):
    steps = list(dict.fromkeys(s.strip() for s in value.split(",")))
    unknown = [s for s in steps if s not in SCRIPTS]
    if unknown:
        raise argparse.ArgumentTypeError(f"неизвестный шаг {unknown[0]!r}, доступны: {', '.join(SCRIPTS)}")
    return steps


def parse_limit(value):
    if value == "max":
        return None
    if value.isascii() and value.isdigit() and int(value) > 0:
        return int(value)
    raise argparse.ArgumentTypeError(f"нужно целое число больше 0 или max, получено {value!r}")


def main():
    parser = argparse.ArgumentParser(description="Чанки и карточки по словам из chinese_text.txt")
    parser.add_argument("--steps", type=parse_steps, default="chunks,hanyu,recall",
                        help="что и в каком порядке запускать: по умолчанию chunks,hanyu,recall")
    parser.add_argument("--max-words", "--max-hanzi", type=parse_limit, default="max", metavar="N|max",
                        help="сколько новых слов взять из текста (по умолчанию max, все)")
    parser.add_argument("--max-chunks", metavar="N|max", help="передаётся в генератор чанков")
    parser.add_argument("--yes", "-y", action="store_true", help="не спрашивать подтверждение")
    parser.add_argument("--dry-run", action="store_true", help="только показать план, ничего не менять")
    args = parser.parse_args()
    if args.max_chunks:
        try:
            parse_limit(args.max_chunks)
        except argparse.ArgumentTypeError as e:
            parser.error(f"--max-chunks: {e}")

    text = TEXT_FILE.read_text(encoding="utf-8-sig") if TEXT_FILE.exists() else ""
    if not HANZI.search(text):
        raise SystemExit(f"Нет китайского текста. Вставь его в {TEXT_FILE}")

    own_words = read_lines(WORDS_FILE)
    word_steps = [s for s in args.steps if s != "chunks"]
    context = {}
    if word_steps:
        try:
            context = {item["word"]: item for item in analyze(text, CONTEXT_FILE)}
        except KeyboardInterrupt:
            raise SystemExit("\nОтменено, ничего не изменено.")
        except Exception as e:
            raise SystemExit(f"Не удалось разобрать текст на слова: {e}")
    plan = plan_words(word_steps, list(context), own_words, args.max_words)

    print(f"{LINE}\nПорядок запуска: {' -> '.join(args.steps)}")
    if word_steps:
        print(f"Слов в тексте: {len(context)}")
        print(f"  новых: {plan['fresh']}, уже в chinese_words.txt: {plan['pending']}, "
              f"пройдено: {len(context) - plan['fresh'] - plan['pending']}")
    for step, todo in plan["todo"].items():
        print(f"  {step}: пойдёт в работу {len(todo)}, карточек до {len(todo) * CARDS_PER_WORD[step]}")
    todo_words = [w for w in plan["words"] if any(w in todo for todo in plan["todo"].values())]
    if todo_words:
        print("\nСлова для карточек:")
        for word in todo_words:
            item = context.get(word)
            note = f"{item['pinyin']} — {item['meaning_ru']}" if item else "(из chinese_words.txt, без привязки к тексту)"
            print(f"  {word}  {note}")
        print(f"Поправить перевод или убрать слово: {CONTEXT_FILE.name}, затем запустить снова")
    if word_steps:
        print(f"\nЛимит слов: {args.max_words or 'max (все новые)'}. Изменить: --max-words 10")
    print(f"Лимит чанков: {args.max_chunks or 'по умолчанию'}. Изменить: --max-chunks 15")
    if word_steps:
        show_decks(word_steps, DECK_TITLE)
    print(LINE, flush=True)
    if args.dry_run:
        return

    title = DECK_TITLE
    if not args.yes:
        try:
            title = confirm(word_steps, title)
        except (EOFError, KeyboardInterrupt):
            title = None
        if title is None:
            raise SystemExit("\nОтменено, ничего не изменено.")
        if title != DECK_TITLE:
            save_title(title)

    # Пополняем список сразу при старте, до генерации чанков.
    if word_steps:
        write_words(plan["words"])

    for n, step in enumerate(args.steps, 1):
        print(f"\n[{n}/{len(args.steps)}] {step}: {SCRIPTS[step].name}\n{LINE}", flush=True)
        command = [sys.executable, str(SCRIPTS[step])]
        env = dict(os.environ)
        if step == "chunks":
            command.append("build")
            if args.max_chunks:
                command += ["--max-chunks", args.max_chunks]
        else:
            if not plan["todo"][step]:
                print("Новых слов нет, шаг пропущен.")
                continue
            # Предыдущий скрипт очищает chinese_words.txt, поэтому список записываем заново.
            write_words(plan["todo"][step])
            env.update(deck_settings(step, title), ANKI_WORDS_CONTEXT=str(CONTEXT_FILE))
        try:
            code = subprocess.run(command, cwd=ROOT, env=env).returncode
        except KeyboardInterrupt:
            code = "прерван"
        if code:
            if word_steps:
                write_words(plan["words"])  # полный список, чтобы продолжить с того же места
            # Готовые словарные шаги пропустятся сами, а список слов останется тем же.
            rest = ",".join(args.steps if step == "chunks" else word_steps)
            problem = "прерван" if code == "прерван" else "завершился с ошибкой"
            raise SystemExit(f"\nШаг {step} {problem}. Продолжить: та же команда с --steps {rest}")

    print(f"\n{LINE}\nГотово. Колоды: {', '.join(args.steps)}")
    print("Чанки: chinese_anki_v2/output/, слова: .apkg в корне репозитория")


if __name__ == "__main__":
    main()
