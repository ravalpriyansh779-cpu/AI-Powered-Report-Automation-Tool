@echo off
pip install -r requirements.txt
pyinstaller --onefile --noconsole --name ReportAutomationTool app.py
echo Done. Find ReportAutomationTool.exe in the dist folder.
