@echo off
REM Card Expense engine — processes any pending statement uploads once, then exits.
REM Schedule this every few minutes via Windows Task Scheduler (see README).
cd /d "%~dp0"
python sync.py --once
