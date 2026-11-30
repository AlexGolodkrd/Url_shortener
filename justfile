# Показать список всех доступных команд (выполняется при вводе просто `just`)
default:
    @just --list

# Установить все зависимости и создать виртуальное окружение через uv
install:
    uv sync

# Запустить сервер в режиме разработки с автоперезагрузкой
dev:
    uv run uvicorn main:app --reload --host 127.0.0.1 --port 8000

# Проверить код линтером Ruff и автоматически исправить мелкие ошибки
lint:
    uv run ruff check --fix .

# Отформатировать весь код по единому стандарту
fmt:
    uv run ruff format .

# Полная проверка качества кода перед коммитом в Git
check: lint fmt

# Удалить локальную базу данных и кэш Python
clean:
    rm -f links.db
    rm -rf __pycache__ .ruff_cache
