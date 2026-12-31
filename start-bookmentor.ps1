# Starts BookMentor AI Backend (port 8000) and Frontend (port 5173)
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\backend'; .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\frontend'; npm.cmd run dev"
Write-Host "BookMentor AI starting -> Frontend: http://localhost:5173 | API: http://127.0.0.1:8000/docs" -ForegroundColor Yellow
