# Script de inicializacao do ModaFiscal ERP
param(
    [int]$Port = 8010
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
python -m uvicorn app.main:app --host 127.0.0.1 --port $Port --reload
