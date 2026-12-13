@echo off
setlocal
cd /d "%~dp0"
python -m unittest -v test_library_loan_system.py
pause
if errorlevel 1 pause
