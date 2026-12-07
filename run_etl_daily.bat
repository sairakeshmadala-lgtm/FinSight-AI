@echo off
cd /d "C:\Users\DELL\OneDrive\FinSight-AI"
"C:\Users\DELL\OneDrive\FinSight-AI\.venv\Scripts\python.exe" "C:\Users\DELL\OneDrive\FinSight-AI\database_files\db_loader.py" >> "C:\Users\DELL\OneDrive\FinSight-AI\logs\scheduler.log" 2>&1
exit /b %ERRORLEVEL%
