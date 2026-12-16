/* Minimal declarations for the repository's GNU x64 cross-build and unit tests.
   When building with Windows headers, launcher.c uses windows.h directly. */
typedef unsigned short WCHAR;
typedef unsigned int DWORD;
typedef void *HKEY;
typedef struct { DWORD cb; unsigned char remaining[100]; } STARTUPINFOW;
typedef struct { void *hProcess, *hThread; DWORD pid, tid; } PROCESS_INFORMATION;
_Static_assert(sizeof(STARTUPINFOW) == 104, "Win64 startup data");
_Static_assert(sizeof(PROCESS_INFORMATION) == 24, "Win64 process data");
#define NULL ((void*)0)
#define FALSE 0
#define INVALID_FILE_ATTRIBUTES 0xffffffffu
#define FILE_ATTRIBUTE_DIRECTORY 16
#define CREATE_NO_WINDOW 0x08000000
#define INFINITE 0xffffffffu
#define HKEY_CURRENT_USER ((HKEY)(long long)(int)0x80000001u)
#define HKEY_LOCAL_MACHINE ((HKEY)(long long)(int)0x80000002u)
#define RRF_RT_REG_SZ 2
#define RRF_SUBKEY_WOW6464KEY 0x10000
#define MB_ICONERROR 16
#define MB_ICONINFORMATION 64
#define MB_YESNO 4
#define IDYES 6
#define SW_SHOWNORMAL 1
DWORD GetModuleFileNameW(void*,WCHAR*,DWORD);
DWORD GetFileAttributesW(const WCHAR*);
int SetCurrentDirectoryW(const WCHAR*);
int lstrlenW(const WCHAR*);
WCHAR *lstrcpyW(WCHAR*,const WCHAR*);
WCHAR *lstrcatW(WCHAR*,const WCHAR*);
int CreateProcessW(const WCHAR*,WCHAR*,void*,void*,int,DWORD,void*,const WCHAR*,STARTUPINFOW*,PROCESS_INFORMATION*);
DWORD WaitForSingleObject(void*,DWORD);
int GetExitCodeProcess(void*,DWORD*);
int CloseHandle(void*);
DWORD SearchPathW(const WCHAR*,const WCHAR*,const WCHAR*,DWORD,WCHAR*,WCHAR**);
void ExitProcess(DWORD);
int RegGetValueW(HKEY,const WCHAR*,const WCHAR*,DWORD,DWORD*,void*,DWORD*);
int MessageBoxW(void*,const WCHAR*,const WCHAR*,DWORD);
void *ShellExecuteW(void*,const WCHAR*,const WCHAR*,const WCHAR*,const WCHAR*,int);
