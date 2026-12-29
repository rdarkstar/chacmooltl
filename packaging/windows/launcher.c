/*
 * Chac Mool TL - lanzador para la versión portable de Windows.
 *
 * Arranca bin\pythonw.exe con el programa (carpeta chacmooltl) sin ventana de
 * consola. Python (el «embeddable» oficial) busca sus módulos solo dentro de
 * la carpeta portable (bin\python3XX._pth); bin\ va primero en PATH para
 * que se use el ffmpeg.exe de la carpeta.
 * Los argumentos que reciba se pasan al programa (p. ej. -v).
 *
 * Se compila en GitHub Actions (MSYS2 UCRT64) con:
 *   windres launcher.rc -O coff -o launcher.res
 *   gcc -O2 -municode -mwindows -static launcher.c launcher.res -o "Chac Mool TL.exe"
 */

#include <windows.h>
#include <stdio.h>
#include <wchar.h>

#define BIG (MAX_PATH * 4)

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR args, int show)
{
    wchar_t dir[BIG], python[BIG], appdir[BIG], command[BIG * 2], path[BIG * 8];
    wchar_t *slash;
    STARTUPINFOW startup;
    PROCESS_INFORMATION process;
    DWORD length;

    (void)instance; (void)previous; (void)show;

    /* carpeta donde está este .exe */
    length = GetModuleFileNameW(NULL, dir, BIG);
    if (length == 0 || length >= BIG) {
        return 1;
    }
    slash = wcsrchr(dir, L'\\');
    if (slash != NULL) {
        *slash = 0;
    }

    _snwprintf(python, BIG, L"%ls\\bin\\pythonw.exe", dir);
    _snwprintf(appdir, BIG, L"%ls\\chacmooltl", dir);
    python[BIG - 1] = appdir[BIG - 1] = 0;

    /* nada de Python ni Qt instalados en el sistema */
    SetEnvironmentVariableW(L"PYTHONHOME", NULL);
    SetEnvironmentVariableW(L"PYTHONPATH", NULL);
    SetEnvironmentVariableW(L"QT_PLUGIN_PATH", NULL);
    SetEnvironmentVariableW(L"PYTHONDONTWRITEBYTECODE", L"1");

    /* bin\ primero en PATH, para que se usen nuestras DLL */
    length = GetEnvironmentVariableW(L"PATH", path, BIG * 8);
    {
        wchar_t newpath[BIG * 9];
        if (length > 0 && length < BIG * 8) {
            _snwprintf(newpath, BIG * 9, L"%ls\\bin;%ls", dir, path);
        } else {
            _snwprintf(newpath, BIG * 9, L"%ls\\bin", dir);
        }
        newpath[BIG * 9 - 1] = 0;
        SetEnvironmentVariableW(L"PATH", newpath);
    }

    _snwprintf(command, BIG * 2, L"\"%ls\" chacmooltl %ls", python,
               args != NULL ? args : L"");
    command[BIG * 2 - 1] = 0;

    ZeroMemory(&startup, sizeof(startup));
    startup.cb = sizeof(startup);
    ZeroMemory(&process, sizeof(process));

    if (!CreateProcessW(python, command, NULL, NULL, FALSE, 0, NULL, appdir,
                        &startup, &process)) {
        wchar_t message[BIG * 2];
        _snwprintf(message, BIG * 2,
                   L"No se pudo iniciar Chac Mool TL.\n\n%ls\n\n"
                   L"Error de Windows %lu.", python, GetLastError());
        message[BIG * 2 - 1] = 0;
        MessageBoxW(NULL, message, L"Chac Mool TL",
                    MB_OK | MB_ICONERROR);
        return 1;
    }

    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    return 0;
}
