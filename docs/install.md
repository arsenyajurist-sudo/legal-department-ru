# Установка

Нужен Python 3.10+ и Git. Внешних Python-зависимостей нет.

## Claude Code

```bash
git clone https://github.com/arsenyajurist-sudo/legal-department-ru.git \
  ~/.claude/skills/legal-department-ru
```

Перезапустите Claude Code. Проверьте, что скилл виден, и напишите:

> «Прогони дело через юридический отдел: [задача]. Используй SKILL.md из legal-department-ru.»

Обновление:

```bash
cd ~/.claude/skills/legal-department-ru && git pull
```

## DeepSeek Harness (DSH)

```bash
git clone https://github.com/arsenyajurist-sudo/legal-department-ru.git \
  ~/.dsh/skills/legal-department-ru
```

В диалоге:

> «Загрузи скилл `legal-department-ru` и разбери [задача].»

Если ваша версия DSH использует другой каталог скиллов, положите репозиторий туда, где DSH ищет `SKILL.md`.

## Codex / Cursor / другой агент

Склонируйте репозиторий в проект:

```bash
git clone https://github.com/arsenyajurist-sudo/legal-department-ru.git
```

Добавьте в инструкции агенту (или в `AGENTS.md` вашего проекта):

```text
Прочитай legal-department-ru/SKILL.md и работай по нему.
Дела складывай в cases/<ГГГГ-ММ-ДД>_<слаг>/.
Перед финальным ответом: python3 tools/department.py check <дело> --complete.
Ничего не выдумывай; непроверенное помечай [НЕ ПРОВЕРЕНО].
```

## Ручной режим

Можно использовать репозиторий без установки как скилла:

1. Откройте `SKILL.md`.
2. Работайте по стадиям.
3. Создавайте папку дела вручную по `templates/case/` или через CLI.

## Проверка

```bash
cd legal-department-ru
python3 -m unittest discover -s tests -v
```

Если тесты прошли — репозиторий цел.

## Windows

CLI написан на Python и работает в Windows. Команды в документации даны для bash; в PowerShell используйте `python` вместо `python3`.

## Зависимости (необязательно)

Для генерации `.docx` можно установить `python-docx`, но публичный MVP работает с Markdown и не требует его. Если вы добавите экспорт в DOCX, проверьте его отдельно.

## Обновление и совместимость

- Репозиторий следует SemVer: до 1.0 возможны изменения структуры.
- `CHANGELOG.md` — что изменилось.
- Свои изменения лучше держать в отдельной ветке/форке; чужие дела в `cases/` не коммитятся.

## Удаление

Удалите папку скилла. Ваши дела в `cases/` (если они были внутри репозитория) сохраните отдельно — `.gitignore` их не отслеживает.
