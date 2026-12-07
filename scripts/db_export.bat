@echo off
REM ---------------------------------------------------------------------------
REM  Export campus_hub_db to a single .sql file you can send to someone.
REM
REM      scripts\db_export.bat                 -> campus_hub_db.sql (this folder)
REM      scripts\db_export.bat D:\share\db.sql -> that path instead
REM
REM  The password is typed at the prompt rather than passed on the command line,
REM  so it does not end up in the console history or in a saved script.
REM ---------------------------------------------------------------------------
setlocal

set "OUT=%~1"
if "%OUT%"=="" set "OUT=%~dp0..\campus_hub_db.sql"

REM --- Find mysqldump ---------------------------------------------------------
set "DUMP="
where mysqldump >nul 2>&1 && set "DUMP=mysqldump"
if not defined DUMP (
    for /d %%D in ("C:\Program Files\MySQL\MySQL Server *") do (
        if exist "%%D\bin\mysqldump.exe" set "DUMP=%%D\bin\mysqldump.exe"
    )
)
if not defined DUMP (
    echo ERROR: mysqldump was not found.
    echo   It ships with MySQL Server, normally at
    echo   C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqldump.exe
    exit /b 1
)

echo Using: %DUMP%
echo Writing: %OUT%
echo.
echo Enter your MySQL root password when asked.
echo.

REM --single-transaction  : consistent snapshot without locking the tables
REM --default-character-set: keep the Nepali names intact
"%DUMP%" -u root -p --single-transaction --routines --default-character-set=utf8mb4 campus_hub_db > "%OUT%"

if errorlevel 1 (
    echo.
    echo ERROR: the export failed. The file above may be incomplete - delete it.
    exit /b 1
)

for %%F in ("%OUT%") do set "SIZE=%%~zF"
echo.
echo Done. %OUT%  (%SIZE% bytes)
echo Zip it before sending - it compresses to roughly a tenth of that.
endlocal
