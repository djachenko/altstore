# AltStore

Источник приложений для AltStore Classic и SideStore. Первое приложение — [Photochem](https://github.com/djachenko/photochem).

[Страница установки](https://djachenko.github.io/altstore/) показывает доступные приложения. Кнопки добавления источника появятся после публикации первого `Photochem.ipa` в GitHub Releases. Для ручного добавления используется [source.json](https://raw.githubusercontent.com/djachenko/altstore/master/source.json).

## Обновление каталога

Настройки приложений хранятся в `apps.json`. После публикации IPA репозиторий приложения отправляет событие `app-release` с именем репозитория и тегом. GitHub Actions проверяет IPA указанного релиза и обновляет `source.json` в `master`.

Чтобы заново проверить последние стабильные релизы всех приложений, запустите **Actions → AltStore source → Run workflow**.

Локальные проверки и предварительный просмотр страницы:

```sh
python3 -B -m unittest discover -s scripts/tests
python3 -B scripts/gen_pages.py
```

Для локальной синхронизации нужен `curl` с доступом к публичному GitHub API.

```sh
python3 -B scripts/sync_feed.py
python3 -B scripts/gen_pages.py
```

GitHub Pages публикует `docs/` из workflow **AltStore source**.
