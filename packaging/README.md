# Сборка установщика AutoInsurer CRM

Установщик собирается локально на Windows; готовый EXE лежит в `dist\` и не коммитится.

## Что нужно на машине сборки

- Windows 10/11 x64;
- Python 3.14 (тот же, что у проекта) — `%LOCALAPPDATA%\Programs\Python\Python314`;
- Inno Setup 6 — `%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe`.

## Сборка

```powershell
cd D:\AutoInsurer\auto-insurer-zcode
.\packaging\build-installer.ps1
```

Скрипт:

1. собирает portable-папку `build\portable\AutoInsurer` (Python + зависимости + OCR + `launcher.py`);
2. компилирует `dist\AutoInsurer-0.3.6-Setup.exe`;
3. пишет `dist\SHA256SUMS.txt`.

Отдельно portable-папку можно собрать так:

```powershell
.\packaging\build-portable.ps1 -OutputDir D:\AutoInsurer\test-launcher\AutoInsurer
```

## Что делает установщик

- русский мастер, установка для текущего пользователя **без администратора**;
- выбор папки программы и **папки данных** (по умолчанию `%LOCALAPPDATA%\AutoInsurer\data`);
- проверка свободного места (не меньше 2 ГБ);
- копирует Python, OCR-модели и приложение;
- кладёт рядом `LICENSE` и `THIRD-PARTY-LICENSES.txt` (список сторонних компонент и их лицензий);
- создаёт ярлык на рабочем столе и в меню «Пуск»;
- при первом запуске `launcher.py` создаёт локальную базу SQLite (WAL) в папке данных и применяет схему;
- папка данных передаётся приложению через `AUTO_INSURER_DATA_DIR`; импорт, сканы, резервные копии и кэш
  обновлений пишутся туда напрямую, без junction в папке программы;
- ярлык запускает `pythonw.exe launcher.py` — **без окна консоли**;
- при выходе приложение корректно останавливается;
- при удалении программы папка данных **не удаляется**.

Служебные параметры установщика: `/DIR=...` — папка программы, `/DATA=...` — папка данных
(используются для тихой установки `/VERYSILENT`).

## Ограничения первой версии

- установщик **не подписан**: Windows SmartScreen и антивирусы могут показать предупреждение;
- n8n в комплект не входит — устанавливается отдельно по желанию;
- проверка обновлений встроена: раз в 14 дней CRM смотрит GitHub Releases;
- страницы Wiki подготовлены в `docs/wiki`; GitHub создаёт wiki-репозиторий только после первой страницы
  через веб-интерфейс, затем их публикует `packaging/publish-wiki.ps1`.
- размер portable-папки и установщика зависит от сборки.

## Лицензии

- `LICENSE` (MIT) и `THIRD-PARTY-LICENSES.txt` лежат в корне репозитория и копируются в portable-папку и
  установщик.
- Перед сборкой список сторонних компонент можно обновить командой:
  `pip install pip-licenses` и `pip-licenses -i auto-insurer-crm --with-authors --with-urls`.
