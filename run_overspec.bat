@echo off
rem ------------------------------------------------------------------
rem run_overspec.bat - convert a .z80 snapshot to .nex and run it in OverSpec
rem
rem Usage:
rem   run_overspec.bat game.z80      convert, then run the new .nex
rem   run_overspec.bat game.nex      run an existing .nex
rem   or drag a .z80 / .nex file onto this batch file
rem
rem Keep this file in the nexclash folder (next to nexclash.py). The .z80 is converted with
rem `nexclash.py convert` (plain .nex, no sprites); for the sprite build run
rem `python nexclash.py patch game.z80` first and drag the _sprites.nex here.
rem ------------------------------------------------------------------
setlocal

rem ==== Settings - edit these to match your PC ====================
set "OVERSPEC=%NEXCLASH_OVERSPEC%"
if not defined OVERSPEC set "OVERSPEC=C:\OverSpec\bin\overspec.exe"
set "PYTHON=python"
set "CONVERTER=%~dp0nexclash.py"

rem =================================================================

if "%~1"=="" (
    echo Usage: %~nx0 game.z80  ^|  %~nx0 game.nex
    echo Or drag a .z80 or .nex file onto this batch file.
    goto :fail
)
if not exist "%~1" (
    echo File not found: %~1
    goto :fail
)
if not exist "%OVERSPEC%" (
    echo OverSpec not found at: %OVERSPEC%
    echo Set NEXCLASH_OVERSPEC, or edit the OVERSPEC line at the top of this batch file.
    goto :fail
)

set "NEXFILE=%~1"
if /i "%~x1"==".z80" (
    if not exist "%CONVERTER%" (
        echo nexclash.py not found at: %CONVERTER%
        goto :fail
    )
    set "NEXFILE=%~dpn1.nex"
    "%PYTHON%" "%CONVERTER%" convert "%~1" -o "%~dpn1.nex"
    if errorlevel 1 (
        echo Conversion failed.
        goto :fail
    )
    echo.
) else if /i not "%~x1"==".nex" (
    echo Expected a .z80 or .nex file, got: %~nx1
    goto :fail
)

echo Starting OverSpec with %NEXFILE%
start "" "%OVERSPEC%" "%NEXFILE%"
goto :eof

:fail
pause
exit /b 1
