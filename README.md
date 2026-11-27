# AdminTool — мониторинг и аудит Ubuntu 24.04

Учебный проект для практической работы «Комплексный проект: мониторинг, безопасность и Bash/Python-автоматизация».

## Состав
- `bin/health.sh` — мониторинг CPU, памяти, диска и потерь пакетов.
- `py/logwatch.py` — парсинг журналов, топ ошибок/IP, JSON.
- `py/secaudit.py` — аудит пользователей, SUID, прав файлов и портов.
- `bin/respond.sh` — рекомендации и реагирование через firewalld (**dry-run по умолчанию**).
- `py/report.py` — JSON/HTML и топ-5 процессов.
- `bin/admintool.sh` — запуск всей цепочки.
- `systemd/` — три пары service/timer.
- `generate_lekciya.py` — генерация Word из `lekciya.txt`. Исходный текст лекции на 4500–6000 слов в задании отсутствует, его нужно добавить отдельно.

## Первое выполнение на Ubuntu

```bash
sudo apt update
sudo apt install -y git jq iputils-ping iproute2 procps python3 python3-venv
git clone https://github.com/SlavaOgnev/admintool.git
cd admintool
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r py/requirements.txt
python -m pytest -q py/tests
bash bin/admintool.sh --health
bash bin/admintool.sh --all
```

На ВМ `ping 8.8.8.8` может не проходить из-за фильтрации ICMP, поэтому CRIT по сети не обязательно означает отсутствие доступа к интернету. Запуск `--all` **не меняет firewall**.

Для полного аудита /etc/shadow и журналов может требоваться `sudo`; запущенные от root программы создадут файлы логов с правами root — учитывайте это при следующих обычных запусках.

## Применение firewall (не обязательно для первого теста)

Сначала создайте снапшот ВМ и проверьте настройки SSH и firewalld. Только после проверки:
```bash
sudo apt install -y firewalld
sudo firewall-cmd --state
sudo bash bin/respond.sh --apply
sudo bash bin/respond.sh --unblock-all
```
Не включайте несколько межсетевых экранов одновременно; проверьте, не используется ли UFW. Режим `--unblock-all` удаляет лишь правила, которые были записаны самим инструментом.

## Автоматизация systemd

Выполнять **только после** успешной ручной проверки. Каталог с исполняемыми файлами, запускаемыми root, не должен быть доступен для записи обычным пользователям.
```bash
sudo install -d -m 755 /opt/admintool
sudo cp -a bin py conf systemd /opt/admintool/
sudo install -d -m 750 /opt/admintool/logs /var/log/admintool
sudo chown -R root:root /opt/admintool
sudo chmod -R go-w /opt/admintool
sudo cp systemd/*.service systemd/*.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now admintool-health.timer admintool-logs.timer admintool-report.timer
systemctl list-timers --all | grep admintool
sudo journalctl -u admintool-health.service --no-pager
```

## Коды завершения

- health.sh: 0 OK, 1 WARN, 2 CRIT, 3 ошибка.
- logwatch.py: 0 OK, 1 порог входов превышен, 2 ошибка чтения/записи.
- secaudit.py: 0 норма, 2 критичные находки, 3 ошибка запуска.
- report.py: 0 отчёт, 2 нет данных, 3 ошибка записи.

Результаты аудита `logs/`, `.venv/`, `lekciya.txt`, `lekciya.docx` и чувствительные данные не добавляются в Git.

## Генератор лекции

Поместите оригинальный текст в `lekciya.txt` в UTF-8 в каталоге запуска и выполните `python3 generate_lekciya.py`. Документ `lekciya.docx` будет создан в **текущем каталоге**, а не по пути к скрипту.
