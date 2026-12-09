# Сборка установщика AutoInsurer CRM

Установщик собирается локально на Windows; готовый EXE лежит в `dist\` и не коммитится.

## Что нужно на машине сборки

- Windows 10/11 x64;
- Python 3.14 (тот же, что у проекта) — `%LOCALAPPDATA%\Programs\Python\Python314`;
- PostgreSQL 18 — `C:\Program Files\PostgreSQL\18`;
- Inno Setup 6 — `%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe`.

## Сборка

```powershell
cd D:\AutoInsurer\auto-insurer-zcode
.\packaging\build-installer.ps1
```

Скрипт:

1. собирает portable-папку `build\portable\AutoInsurer` (Python + зависимости + PostgreSQL + OCR + `launcher.py`);
2. компилирует `dist\AutoInsurer-0.1.2-Setup.exe`;
3. пишет `dist\SHA256SUMS.txt`.

Отдельно portable-папку можно собрать так:

```powershell
.\packaging\build-portable.ps1 -OutputDir D:\AutoInsurer\test-launcher\AutoInsurer
```

## Что делает установщик

- русский мастер, установка для текущего пользователя **без администратора**;
- выбор папки программы и **папки данных** (по умолчанию `%LOCALAPPDATA%\AutoInsurer\data`);
- проверка свободного места (не меньше 2 ГБ);
- копирует Python, PostgreSQL, OCR-модели и приложение;
- создаёт ярлык на рабочем столе и в меню «Пуск»;
- при первом запуске `launcher.py` инициализирует PostgreSQL на порту **5433**, создаёт базу, применяет миграции;
- ярлык запускает `pythonw.exe launcher.py` — **без окна консоли**;
- при выходе приложение и PostgreSQL корректно останавливаются;
- при удалении программы папка данных **не удаляется**.

Служебные параметры установщика: `/DIR=...` — папка программы, `/DATA=...` — папка данных
(используются для тихой установки `/VERYSILENT`).

## Ограничения первой версии

- установщик **не подписан**: Windows SmartScreen и антивирусы могут показать предупреждение;
- n8n в комплект не входит — устанавливается отдельно по желанию;
- проверка обновлений встроена: раз в 14 дней CRM смотрит GitHub Releases;
- страницы Wiki подготовлены в `docs/wiki`; GitHub создаёт wiki-репозиторий только после первой страницы
  через веб-интерфейс, затем их публикует `packaging/publish-wiki.ps1`.
- полный размер portable-папки ~774 МБ, установщик ~203 МБ (LZMA).
