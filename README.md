# YanhoAssistant_HA

Панель для Home Assistant OS. Управляет списком профилей, показывает наследование общих параметров, открывает локальные панели и воспроизводит образец сигнала в браузере. На привязанных устройствах управляет аккаунтом ChatGPT и параметрами Bridge.

[Установка и настройка](yanho_assistant/README.md)

Проверка из корня репозитория с Python 3.11 или новее

```sh
python -m unittest discover -s yanho_assistant -v
```

## Установка из магазина Home Assistant

[Добавить репозиторий в Home Assistant](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FMYXOMOPX%2FYanhoAssistant_HA), затем откройте YanhoAssistant в магазине приложений, установите и запустите. Панель доступна через Ingress. Для обнаружения устройств приложение получает административный доступ к API Home Assistant и читает состояния. Код не отправляет их во внешние сервисы.
