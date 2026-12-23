@echo off
rem Starts NWC: opens the dispatch board and runs ACARS. Leave this window
rem open while you use the board or fly; close it to stop.
title NWC board and ACARS
cd /d "%~dp0"
if not exist node_modules call npm ci --omit=dev
node start.js %*
if errorlevel 1 pause
