@echo off
chcp 65001 >nul
echo ========================================
echo A股量化分析工具 - 启动脚本
echo ========================================
echo.

cd /d "%~dp0"

echo [1/2] 检查并安装依赖...
python -m pip install -r requirements_app.txt --quiet --disable-pip-version-check
python -m pip install pytdx --quiet --disable-pip-version-check 2>nul
if %errorlevel% neq 0 (
    echo 依赖安装失败，请检查网络连接
    pause
    exit /b 1
)

echo [2/2] 启动 Streamlit 应用...
echo.
echo 浏览器将自动打开 http://localhost:8501
echo 按 Ctrl+C 停止服务
echo.
python -m streamlit run app.py

pause
