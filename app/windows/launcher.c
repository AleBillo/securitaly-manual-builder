/*
 * SECURITALY Manual Builder - Windows x64 launcher.
 * Standard Windows build with MinGW-w64 and windres, see README.md.
 * Only starts the bundled bootstrap with an installed Python interpreter.
 */
#if defined(_WIN32)
#define UNICODE
#define _UNICODE
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shellapi.h>
#else
#include "winapi.h"
#endif

#define CAP 4096
#define TITLE L"SECURITALY  |  Manual Builder"
#define PYTHON_URL L"https://www.python.org/downloads/release/python-31317/"
#define PY13 L"Software\\Python\\PythonCore\\3.13\\InstallPath"
#define PY12 L"Software\\Python\\PythonCore\\3.12\\InstallPath"

static WCHAR base[CAP], path[CAP], command[CAP+128];

static int exists(const WCHAR *name) {
    DWORD a = GetFileAttributesW(name);
    return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
}

static int launch(const WCHAR *version) {
    STARTUPINFOW startup = {0};
    PROCESS_INFORMATION process = {0};
    DWORD status = 1;
    if (!exists(path)) return 0;
    startup.cb = sizeof(startup);
    lstrcpyW(command, L"\"");
    lstrcatW(command, path);
    lstrcatW(command, L"\" ");
    lstrcatW(command, version);
    lstrcatW(command, L" -I -B \"app\\avvio.pyw\"");
    if (!CreateProcessW(path, command, NULL, NULL, FALSE, CREATE_NO_WINDOW,
                        NULL, base, &startup, &process)) return 0;
    CloseHandle(process.hThread);
    WaitForSingleObject(process.hProcess, INFINITE);
    GetExitCodeProcess(process.hProcess, &status);
    CloseHandle(process.hProcess);
    return status == 0;
}

static int registered(HKEY hive, const WCHAR *key) {
    DWORD n = sizeof(path) - 48;
    if (RegGetValueW(hive, key, NULL, RRF_RT_REG_SZ | RRF_SUBKEY_WOW6464KEY,
                     NULL, path, &n) || !path[0]) return 0;
    if (path[lstrlenW(path)-1] != L'\\') lstrcatW(path, L"\\");
    lstrcatW(path, L"pythonw.exe");
    return launch(L"");
}

static int on_path(const WCHAR *file, const WCHAR *version) {
    DWORD n = SearchPathW(NULL, file, NULL, CAP, path, NULL);
    return n && n < CAP && launch(version);
}

static int run(void) {
    DWORD n = GetModuleFileNameW(NULL, base, CAP);
    if (!n || n >= CAP) return 1;
    while (n && base[n-1] != L'\\') --n;
    base[n] = 0;
    if (!n || !SetCurrentDirectoryW(base) || !exists(L"app\\avvio.pyw") ||
        !exists(L"app\\src\\securitaly_manual_builder\\__main__.py")) {
        MessageBoxW(NULL, L"Non trovo la cartella app. Estrai tutto lo ZIP e apri il programma dalla cartella estratta. Per il desktop crea un collegamento.", TITLE, MB_ICONERROR);
        return 1;
    }
    if (registered(HKEY_CURRENT_USER, PY13) || registered(HKEY_LOCAL_MACHINE, PY13) ||
        registered(HKEY_CURRENT_USER, PY12) || registered(HKEY_LOCAL_MACHINE, PY12) ||
        on_path(L"pyw.exe", L"-3.13") || on_path(L"pyw.exe", L"-3.12") ||
        on_path(L"pythonw.exe", L"")) return 0;
    if (MessageBoxW(NULL, L"Serve Python 3.13 o 3.12 a 64 bit con Tcl/Tk.\n\nVuoi aprire la pagina ufficiale di Python? Scegli Windows installer (64-bit), completa l'installazione e riapri Manual Builder.", TITLE, MB_YESNO | MB_ICONINFORMATION) == IDYES)
        ShellExecuteW(NULL, L"open", PYTHON_URL, NULL, NULL, SW_SHOWNORMAL);
    return 1;
}

#if defined(_WIN32)
int WINAPI WinMain(HINSTANCE current, HINSTANCE previous, LPSTR args, int show) {
    (void)current; (void)previous; (void)args; (void)show;
    return run();
}
#elif !defined(MOCK_TEST)
void Start(void) { ExitProcess(run()); }
#endif
