@echo off
rem Chac Mool TL con ventana de consola y registro (-v).
rem Útil para ver qué pasa si algo falla; la ventana se queda abierta al final.
setlocal
set "DIR=%~dp0"
set "DIR=%DIR:~0,-1%"
set "PYTHONHOME="
set "PYTHONPATH="
set "QT_PLUGIN_PATH="
set "PYTHONDONTWRITEBYTECODE=1"
set "PATH=%DIR%\bin;%PATH%"
cd /d "%DIR%\chacmooltl"
"%DIR%\bin\python.exe" -X faulthandler chacmooltl -v %*
echo.
pause
