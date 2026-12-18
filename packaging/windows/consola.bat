@echo off
rem Chac Mool Messenger con ventana de consola y registro (-v).
rem Útil para ver qué pasa si algo falla; la ventana se queda abierta al final.
setlocal
set "DIR=%~dp0"
set "DIR=%DIR:~0,-1%"
set "PYTHONHOME=%DIR%"
set "PYTHONPATH="
set "PYTHONDONTWRITEBYTECODE=1"
set "GI_TYPELIB_PATH=%DIR%\lib\girepository-1.0"
set "SSL_CERT_FILE=%DIR%\etc\ssl\certs\ca-bundle.crt"
set "XDG_DATA_DIRS=%DIR%\share"
set "PATH=%DIR%\bin;%PATH%"
cd /d "%DIR%\emesene"
"%DIR%\bin\python.exe" -X faulthandler emesene -v %*
echo.
pause
