@echo off
title NEXUS IDE - arranque
rem %~dp0 is this script's folder (with a trailing backslash), so the
rem launcher works wherever the repository is cloned or moved.
set RAIZ=%~dp0
set IDE=%RAIZ%nexus-ide

echo ==========================================================
echo   NEXUS IDE - arranque
echo ==========================================================
echo.

echo [1/6] Verificar estado do Git (sem manutencao automatica)...
cd /d "%RAIZ%"
rem Nao apagar locks, podar worktrees/branches ou correr git gc no arranque.
for /f %%b in ('git rev-parse --abbrev-ref HEAD') do echo       branch: %%b
echo.

echo [2/6] Verificar ambiente sem limpar ficheiros locais...
cd /d "%IDE%\backend"
rem Preservar caches e ficheiros locais; o arranque nao faz limpeza recursiva.
cd /d "%IDE%"
if not exist "%IDE%\.venv\Scripts\python.exe" goto sem_venv
if not exist "%IDE%\frontend\node_modules" goto sem_node
if not exist "%IDE%\.env" goto sem_env
echo       .venv OK / node_modules OK / .env OK
echo.

echo [3/6] Verificar portas 8000 e 3000...
netstat -ano | findstr /R /C:":8000 .*LISTENING" >nul
if not errorlevel 1 goto porta_ocupada
netstat -ano | findstr /R /C:":3000 .*LISTENING" >nul
if not errorlevel 1 goto porta_ocupada
echo       portas livres
echo.

echo [4/6] Arrancar o backend (127.0.0.1:8000)...
start "NEXUS Backend" cmd /k "cd /d %IDE% && set BACKEND_HOST=127.0.0.1&& .venv\Scripts\python.exe -m uvicorn backend.orchestrator.main:app --host 127.0.0.1 --port 8000"
echo       a aguardar que o backend responda...
set /a tent=0
:esperar
set /a tent+=1
timeout /t 3 /nobreak >nul
curl -sf -o nul -w "" http://127.0.0.1:8000/health >nul 2>&1
if not errorlevel 1 goto backend_ok
if %tent% GEQ 20 goto backend_lento
goto esperar
:backend_ok
echo       backend a responder em http://127.0.0.1:8000/health
goto seguir
:backend_lento
echo       ERRO: backend nao respondeu; ve a janela "NEXUS Backend".
echo       O frontend nao sera iniciado enquanto o backend estiver em baixo.
pause
exit /b 1
:seguir
echo.

echo [5/6] Arrancar o frontend (127.0.0.1:3000)...
start "NEXUS Frontend" /D "%IDE%\frontend" cmd /k "set NEXT_PUBLIC_API_URL=http://127.0.0.1:8000&& node.exe node_modules/next/dist/bin/next dev --turbopack --hostname 127.0.0.1 --port 3000"
timeout /t 15 /nobreak >nul
echo       ok
echo.

echo [6/6] Abrir o browser...
start "" "http://127.0.0.1:3000"
echo.
echo ==========================================================
echo   NEXUS a correr.
echo     backend  -> http://127.0.0.1:8000  (janela "NEXUS Backend")
echo     frontend -> http://127.0.0.1:3000  (janela "NEXUS Frontend")
echo   Para parar: fecha as duas janelas.
echo ==========================================================
pause
exit /b 0

:sem_venv
echo   ERRO: falta %IDE%\.venv
echo   Corre:  cd /d %IDE% ^&^& python -m venv .venv ^&^& .venv\Scripts\python.exe -m pip install -e .
pause
exit /b 1

:sem_node
echo   ERRO: falta %IDE%\frontend\node_modules
echo   Corre:  cd /d %IDE%\frontend ^&^& pnpm install
pause
exit /b 1

:sem_env
echo   ERRO: falta %IDE%\.env  (copia de .env.example e poe as chaves)
pause
exit /b 1

:porta_ocupada
echo   ERRO: a porta 8000 ou 3000 ja esta ocupada.
echo   O launcher nao termina processos existentes; verifica-os manualmente e tenta de novo.
pause
exit /b 1
