@echo off
cd /d "%~dp0"
if "%~2"=="" (
 echo Uso: iniciar_robo.bat WIN CONTRATO [demo]
 exit /b 1
)
if /i "%~3"=="demo" (
 python executor_mt5.py --ativo "%~1" --simbolo "%~2" --demo
) else (
 python executor_mt5.py --ativo "%~1" --simbolo "%~2" --dry-run
)
