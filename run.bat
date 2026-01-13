@echo off
cd /d "%~dp0"

echo ========================================
echo A-Share Quantitative Analysis Tool
echo ========================================
echo.

echo [1/3] Checking dependencies...
python -m pip install -r requirements_app.txt --quiet --disable-pip-version-check
if %errorlevel% neq 0 (
    echo Failed to install dependencies
    pause
    exit /b 1
)

echo [2/3] Installing optional packages...
python -m pip install pytdx --quiet --disable-pip-version-check 2>nul

echo [3/3] Starting Streamlit app...
echo.
echo New Feature: Smart Stock Recommendations
echo - Select "Smart Recommendations" in sidebar to use
echo - Based on MACD/KDJ/RSI technical indicators
echo - Only recommends main board stocks (excludes ChiNext/STAR)
echo.
echo Browser will open at http://localhost:8501
echo Press Ctrl+C to stop
echo.

python -m streamlit run app.py

pause

