@echo off
rem rffilmlab.bat - double-click launcher (Windows).
rem Processes everything in the configured input folders once.
rffilmlab run
if errorlevel 1 echo Es gab ein Problem - siehe oben.
pause
