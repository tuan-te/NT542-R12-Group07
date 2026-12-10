@echo off
setlocal enabledelayedexpansion

set "SCRIPT_DIR=%~dp0"
set "LOCAL_REPORT_DIR=%SCRIPT_DIR%3-cis-pg-scan\reports"
if not exist "%LOCAL_REPORT_DIR%" mkdir "%LOCAL_REPORT_DIR%"

REM 1. Tim khoa SSH cis_pg_key
set "SSH_KEY="
if exist "%SCRIPT_DIR%1-infrastructure\cis_pg_key" set "SSH_KEY=%SCRIPT_DIR%1-infrastructure\cis_pg_key"
if not defined SSH_KEY if exist "%SCRIPT_DIR%..\cis_pg_key" set "SSH_KEY=%SCRIPT_DIR%..\cis_pg_key"
if not defined SSH_KEY if exist "%SCRIPT_DIR%..\..\cis_pg_key" set "SSH_KEY=%SCRIPT_DIR%..\..\cis_pg_key"
if not defined SSH_KEY if exist "%USERPROFILE%\.ssh\cis_pg_key" set "SSH_KEY=%USERPROFILE%\.ssh\cis_pg_key"

if not defined SSH_KEY (
    echo [ERROR] Khong tim thay file khoa SSH cis_pg_key!
    pause
    exit /b 1
)

REM 2. Lay IP Scanner tu tham so hoac nhap tay
set "SCANNER_IP=%~1"
if "%SCANNER_IP%"=="" (
    set /p "SCANNER_IP=Nhap Public IP cua may Scanner (vd: 52.207.228.202): "
)
if "%SCANNER_IP%"=="" (
    echo [ERROR] Chua nhap Public IP!
    pause
    exit /b 1
)

echo [INFO] Dang tai file bao cao CSV tu ubuntu@%SCANNER_IP% ...
scp -i "%SSH_KEY%" -o StrictHostKeyChecking=no "ubuntu@%SCANNER_IP%:~/NT542-Group7-Project/3-cis-pg-scan/reports/*.csv" "%LOCAL_REPORT_DIR%"
if errorlevel 1 (
    echo [WARN] Thu lai voi duong dan ~/3-cis-pg-scan/reports/ ...
    scp -i "%SSH_KEY%" -o StrictHostKeyChecking=no "ubuntu@%SCANNER_IP%:~/3-cis-pg-scan/reports/*.csv" "%LOCAL_REPORT_DIR%"
)

REM 3. Tim va mo file CSV moi nhat bang Excel / ung dung mac dinh
set "LATEST_CSV="
for /f "delims=" %%F in ('dir /b /o-d "%LOCAL_REPORT_DIR%\*.csv" 2^>nul') do (
    if not defined LATEST_CSV set "LATEST_CSV=%LOCAL_REPORT_DIR%\%%F"
)

if defined LATEST_CSV (
    echo [INFO] Dang mo file moi nhat: %LATEST_CSV%
    start "" "%LATEST_CSV%"
) else (
    echo [WARN] Khong tim thay file CSV nao trong %LOCAL_REPORT_DIR%
)

endlocal
