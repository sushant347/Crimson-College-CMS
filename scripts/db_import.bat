@echo off
REM ---------------------------------------------------------------------------
REM  Load a campus_hub_db.sql export into the local MySQL. Run this on the
REM  machine that RECEIVED the file.
REM
REM      scripts\db_import.bat                 <- reads campus_hub_db.sql
REM      scripts\db_import.bat D:\share\db.sql <- reads that file instead
REM
REM  Creates the database if it does not exist. If it does exist, its current
REM  contents are replaced by the file - you are asked before that happens.
REM ---------------------------------------------------------------------------
setlocal

set "IN=%~1"
if "%IN%"=="" set "IN=%~dp0..\campus_hub_db.sql"

if not exist "%IN%" (
    echo ERROR: "%IN%" does not exist.
    echo   Pass the path to the .sql file, e.g.
    echo     scripts\db_import.bat C:\Users\You\Downloads\campus_hub_db.sql
    exit /b 1
)

REM --- Find the mysql client --------------------------------------------------
set "MYSQL="
where mysql >nul 2>&1 && set "MYSQL=mysql"
if not defined MYSQL (
    for /d %%D in ("C:\Program Files\MySQL\MySQL Server *") do (
        if exist "%%D\bin\mysql.exe" set "MYSQL=%%D\bin\mysql.exe"
    )
)
if not defined MYSQL (
    echo ERROR: the mysql client was not found.
    echo   It ships with MySQL Server, normally at
    echo   C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe
    exit /b 1
)

echo Using:    %MYSQL%
echo Loading:  %IN%
echo Into:     campus_hub_db  (on localhost:3306)
echo.
echo This REPLACES whatever is currently in campus_hub_db.
set /p CONFIRM=Type YES to continue:
if /I not "%CONFIRM%"=="YES" (
    echo Cancelled. Nothing was changed.
    exit /b 1
)

echo.
echo Enter your MySQL root password when asked ^(twice^).
echo.

"%MYSQL%" -u root -p -e "CREATE DATABASE IF NOT EXISTS campus_hub_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
if errorlevel 1 (
    echo ERROR: could not create the database. Is MySQL running, and the password right?
    exit /b 1
)

"%MYSQL%" -u root -p --default-character-set=utf8mb4 campus_hub_db < "%IN%"
if errorlevel 1 (
    echo ERROR: the import failed partway. campus_hub_db is now in an unknown state -
    echo   drop it and run this again, or use start.bat --fresh to rebuild from the seeder.
    exit /b 1
)

echo.
echo Done. Now set DB_PASSWORD in backend\.env to YOUR MySQL password,
echo then run start.bat from the project folder.
endlocal
