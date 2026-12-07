# MediClose — Inicializador rápido (Windows PowerShell)
# Roda o backend FastAPI servindo a API + build do frontend em http://127.0.0.1:8000
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "==> Iniciando MediClose (Medipreço — O Fechamento do Mês)..." -ForegroundColor Cyan
Set-Location (Join-Path $Root "backend")

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Criando ambiente virtual Python e instalando dependências..." -ForegroundColor Yellow
    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
}

Write-Host "Servidor disponível em: http://127.0.0.1:8000 (API Docs em /docs)" -ForegroundColor Green
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
