/*
 * Chac Mool Messenger - lanzador para la versión portable de Windows.
 *
 * Arranca bin\pythonw.exe con el programa (carpeta emesene) sin ventana de
 * consola, y prepara las variables de entorno para que Python, GTK y las
 * bibliotecas se busquen dentro de la carpeta portable y no en el sistema.
 * Los argumentos que reciba se pasan al programa (p. ej. -v).
 *
 * Se compila en GitHub Actions (MSYS2 UCRT64) con:
 *   windres launcher.rc -O coff -o launcher.res
 *   gcc -O2 -municode -mwindows launcher.c launcher.res -o "Chac Mool.exe"
 */

#include <windows.h>
#include <stdio.h>
#include <wchar.h>

#define BIG (MAX_PATH * 4)

static void set_env(const wchar_t *name, const wchar_t *fmt, const wchar_t *dir)
{
    wchar_t value[BIG];
    _snwprintf(value, BIG, fmt, dir);
    value[BIG - 1] = 0;
    SetEnvironmentVariableW(name, value);
}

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
    _snwprintf(appdir, BIG, L"%ls\\emesene", dir);
    python[BIG - 1] = appdir[BIG - 1] = 0;

    /* todo se busca dentro de la carpeta portable */
    set_env(L"PYTHONHOME", L"%ls", dir);
    set_env(L"GI_TYPELIB_PATH", L"%ls\\lib\\girepository-1.0", dir);
    set_env(L"SSL_CERT_FILE", L"%ls\\etc\\ssl\\certs\\ca-bundle.crt", dir);
    set_env(L"XDG_DATA_DIRS", L"%ls\\share", dir);
    SetEnvironmentVariableW(L"PYTHONPATH", NULL);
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

    _snwprintf(command, BIG * 2, L"\"%ls\" emesene %ls", python,
               args != NULL ? args : L"");
    command[BIG * 2 - 1] = 0;

    ZeroMemory(&startup, sizeof(startup));
    startup.cb = sizeof(startup);
    ZeroMemory(&process, sizeof(process));

    if (!CreateProcessW(python, command, NULL, NULL, FALSE, 0, NULL, appdir,
                        &startup, &process)) {
        wchar_t message[BIG * 2];
        _snwprintf(message, BIG * 2,
                   L"No se pudo iniciar Chac Mool Messenger.\n\n%ls\n\n"
                   L"Error de Windows %lu.", python, GetLastError());
        message[BIG * 2 - 1] = 0;
        MessageBoxW(NULL, message, L"Chac Mool Messenger",
                    MB_OK | MB_ICONERROR);
        return 1;
    }

    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    return 0;
}
