# Как вносить изменения

## Ветки и merge request

1. Обновите базовую ветку через `git pull --ff-only`.
2. Создайте ветку `feature/<короткое-название>` или `fix/<короткое-название>`.
3. Делайте небольшие тематические commits.
4. Запустите проверки из README.
5. Отправьте ветку и создайте merge request.

Если меняется API, создайте связанный MR во frontend и обновите `frontend/docs/api-contract.md`.

## Definition of done

- код отформатирован Ruff;
- существующие и новые тесты проходят;
- для изменения БД добавлена новая Alembic migration;
- `.env.example` обновлён без реальных секретов;
- README/docs обновлены, если изменились запуск или границы модулей;
- discovery-адаптер не пишет напрямую в хранилища;
- в проект не попали `.env`, логи, dumps или model cache.

## Commit messages

Используйте понятный imperative/Conventional Commit формат:

```text
feat: add persistent read state
fix: reject expired refresh tokens
docs: explain discovery provider contract
```
