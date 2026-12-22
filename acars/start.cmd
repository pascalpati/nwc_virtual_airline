@echo off
rem Starts NWC ACARS. Leave this window open while you fly; close it to stop.
title NWC ACARS
cd /d "%~dp0"
if not exist node_modules call npm ci --omit=dev
node recorder.js %*
pause
