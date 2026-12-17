@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Установка зависимостей...
python -m pip install -q -r requirements.txt
echo Запуск сайта на http://127.0.0.1:8000
start "" cmd /c "timeout /t 3 >nul && start http://127.0.0.1:8000"
python main.py
pause
