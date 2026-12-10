# AltStore

Источник приложений для AltStore Classic и SideStore. Первое приложение — [Photochem](https://github.com/djachenko/photochem).

[Страница установки](https://djachenko.github.io/altstore/) показывает доступные приложения. Кнопки добавления источника появятся после публикации первого `Photochem.ipa` в GitHub Releases. Для ручного добавления используется [source.json](https://raw.githubusercontent.com/djachenko/altstore/master/source.json).

## Обновление каталога

Настройки приложений хранятся в `apps.json`. После публикации приложение отправляет событие `app-release` с репозиторием и точным тегом. Фид читает данные IPA и вложение `altstore.json` из указанного GitHub Release, обновляет `source.json` в `master` и публикует страницу. Содержимое IPA проверяется при сборке приложения.

Локальные проверки:

```sh
python3 -B -m unittest discover -s scripts/tests
```

GitHub Pages публикует статическую страницу вместе с копией `source.json` из workflow **AltStore source**.
