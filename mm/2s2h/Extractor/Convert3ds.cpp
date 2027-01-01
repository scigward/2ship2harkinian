#include "Convert3ds.h"

#include "portable-file-dialogs.h"
#ifdef _WIN32
#include <windows.h>
#endif
#include <cstdio>
#include <cstring>
#include <filesystem>

std::string Pick3dsRom() {
    auto files = pfd::open_file("Open the 3DS game", "", { "3DS games", "*.3ds *.cci *.cia" }).result();
    return files.empty() ? "" : files[0];
}

std::string PickTextureFolder() {
    return pfd::select_folder("Open the folder of the texture pack").result();
}

static void ReadLine(const std::string& line, std::string& error, std::atomic<size_t>& done,
                     std::atomic<size_t>& total) {
    size_t now, all;
    if (line.starts_with("error: ")) {
        error = line.substr(7, line.find('\r') - 7);
    } else if (sscanf(line.c_str(), "%zu/%zu", &now, &all) == 2) {
        total = all;
        done = now;
    }
}

#ifdef _WIN32
static std::wstring Wide(const std::string& text) {
    std::wstring wide(MultiByteToWideChar(CP_UTF8, 0, text.data(), (int)text.size(), nullptr, 0), 0);
    MultiByteToWideChar(CP_UTF8, 0, text.data(), (int)text.size(), wide.data(), (int)wide.size());
    return wide;
}

std::string RunConverter(const std::string& installPath, const std::string& dataPath,
                         const std::vector<std::string>& args, std::atomic<size_t>& done, std::atomic<size_t>& total) {
    std::filesystem::path home = std::filesystem::path(installPath) / "mm3d";
    std::wstring command = L"\"" + (home / "python/python.exe").wstring() + L"\" \"" +
                           (home / "tools/make_mod.py").wstring() + L"\"";
    for (const std::string& arg : args) {
        command += L" \"" + Wide(arg) + (arg.ends_with('\\') ? L"\\\"" : L"\""); // K:\ needs a second backslash
    }

    SECURITY_ATTRIBUTES inherit = { sizeof(inherit), nullptr, TRUE };
    HANDLE read, write;
    if (!CreatePipe(&read, &write, &inherit, 0)) {
        return "The converter did not start.";
    }
    SetHandleInformation(read, HANDLE_FLAG_INHERIT, 0);

    // The converter has many processes of its own. The job ends all of them together with the game.
    HANDLE job = CreateJobObjectW(nullptr, nullptr);
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limit = {};
    limit.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    SetInformationJobObject(job, JobObjectExtendedLimitInformation, &limit, sizeof(limit));

    STARTUPINFOW start = { sizeof(start) };
    start.dwFlags = STARTF_USESTDHANDLES;
    start.hStdOutput = write;
    start.hStdError = write;
    PROCESS_INFORMATION process = {};
    BOOL started =
        CreateProcessW(nullptr, command.data(), nullptr, nullptr, TRUE,
                       CREATE_NO_WINDOW | CREATE_SUSPENDED | BELOW_NORMAL_PRIORITY_CLASS, nullptr, nullptr, &start, &process);
    CloseHandle(write);
    if (!started) {
        CloseHandle(read);
        CloseHandle(job);
        return "The converter did not start. Unpack the whole download again.";
    }
    AssignProcessToJobObject(job, process.hProcess);
    ResumeThread(process.hThread);

    std::string error, line;
    char buffer[256];
    DWORD size;
    while (ReadFile(read, buffer, sizeof(buffer), &size, nullptr) && size > 0) {
        for (DWORD i = 0; i < size; i++) {
            if (buffer[i] != '\n') {
                line += buffer[i];
                continue;
            }
            ReadLine(line, error, done, total);
            line.clear();
        }
    }
    WaitForSingleObject(process.hProcess, INFINITE);
    DWORD code = 1;
    GetExitCodeProcess(process.hProcess, &code);
    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    CloseHandle(read);
    CloseHandle(job);
    return code != 0 && error.empty() ? "The converter stopped. Look into the folder mm3d/work." : error;
}
#else
#if defined(__aarch64__)
#define PYTHON "python-arm64"
#else
#define PYTHON "python-x86_64"
#endif

std::string RunConverter(const std::string& installPath, const std::string& dataPath,
                         const std::vector<std::string>& args, std::atomic<size_t>& done, std::atomic<size_t>& total) {
    const std::filesystem::path from = std::filesystem::path(installPath) / "mm3d";
    const std::filesystem::path home = std::filesystem::path(dataPath) / "mm3d";
    std::error_code error;
    if (!std::filesystem::equivalent(from, home, error)) {
        std::filesystem::create_directories(home, error);
        for (const char* folder : { "tools", "recipe", "2ship-src" }) {
            std::filesystem::copy(from / folder, home / folder,
                                  std::filesystem::copy_options::recursive |
                                      std::filesystem::copy_options::overwrite_existing,
                                  error);
            if (error) {
                return "The converter cannot write to " + home.string() + ".";
            }
        }
    }
    auto quoted = [](const std::string& text) {
        std::string result = "'";
        for (char c : text) {
            result += c == '\'' ? "'\\''" : std::string(1, c);
        }
        return result + "'";
    };
    std::string command =
        "exec " + quoted((from / PYTHON "/bin/python3").string()) + " " + quoted((home / "tools/make_mod.py").string());
    for (const std::string& arg : args) {
        command += " " + quoted(arg);
    }
    FILE* out = popen((command + " 2>&1").c_str(), "r");
    if (out == nullptr) {
        return "The converter did not start.";
    }
    std::string reason;
    char line[1024];
    while (fgets(line, sizeof(line), out) != nullptr) {
        ReadLine(std::string(line, strcspn(line, "\n")), reason, done, total);
    }
    return pclose(out) != 0 && reason.empty() ? "The converter stopped. Look into " + home.string() + "/work." : reason;
}
#endif
