#include <gio/gio.h>
#include <glib-unix.h>

#include <dlfcn.h>
#include <signal.h>
#include <sys/pidfd.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <unistd.h>

#include <cerrno>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <string>

namespace
{
const char* const DOCK_NAME = "com.canonical.Unity";
const unsigned LOOK_SECONDS = 2;
const unsigned ASK_SECONDS = 1;
const int MOST_FAILURES = 3;

// Steam's public interfaces, where each call keeps its place for as long as the version is offered
const char* const CLIENT_VERSION = "SteamClient020";
const char* const FRIENDS_VERSION = "SteamFriends017";

enum ClientCall
{
    CREATE_PIPE = 0,
    CONNECT_TO_USER = 2,
    GET_FRIENDS = 8,
};

enum FriendsCall
{
    CHATS_WITH_UNREAD = 72,
};

struct alignas(8) SteamMessage
{
    char bytes[64];
};

GDBusConnection* bus = nullptr;
GMainLoop* loop = nullptr;
void* client = nullptr;
void* friends = nullptr;
bool (*nextMessage)(int, SteamMessage*) = nullptr;
void (*dropMessage)(int) = nullptr;
int steamPipe = 0;
int steamUser = 0;
int chats = -1;
int result = 0;

void say(const char* format, ...) G_GNUC_PRINTF(1, 2);
void say(const char* format, ...)
{
    va_list arguments;
    va_start(arguments, format);
    fputs("[steam-unread] ", stderr);
    vfprintf(stderr, format, arguments);
    fputc('\n', stderr);
    va_end(arguments);
}

template <typename Result, typename... Arguments> Result call(void* interface, int place, Arguments... arguments)
{
    void** table = *static_cast<void***>(interface);
    return reinterpret_cast<Result (*)(void*, Arguments...)>(table[place])(interface, arguments...);
}

std::string steamFolder()
{
    return std::string(g_get_home_dir()) + "/.steam";
}

pid_t runningSteam()
{
    pid_t steam = 0;
    std::ifstream(steamFolder() + "/steam.pid") >> steam;
    std::string name;
    std::ifstream("/proc/" + std::to_string(steam) + "/comm") >> name;
    return name == "steam" ? steam : 0;
}

pid_t desktopSession()
{
    const char* session = getenv("DESKTOP_SESSION_PID");
    return session ? atoi(session) : 0;
}

void tellDock()
{
    GVariantBuilder properties;
    g_variant_builder_init(&properties, G_VARIANT_TYPE_VARDICT);
    g_variant_builder_add(&properties, "{sv}", "count", g_variant_new_int64(chats));
    g_variant_builder_add(&properties, "{sv}", "count-visible", g_variant_new_boolean(chats > 0));
    g_dbus_connection_emit_signal(bus, nullptr, "/com/canonical/unity/launcherentry/steam",
        "com.canonical.Unity.LauncherEntry", "Update",
        g_variant_new("(sa{sv})", "application://steam.desktop", &properties), nullptr);
}

void dockAppeared(GDBusConnection*, const char*, const char*, void*)
{
    if (chats >= 0)
        tellDock();
}

gboolean stop(int, GIOCondition, void*)
{
    g_main_loop_quit(loop);
    return G_SOURCE_REMOVE;
}

bool stopsWith(pid_t process)
{
    const int handle = pidfd_open(process, 0);
    return handle >= 0 && g_unix_fd_add(handle, G_IO_IN, stop, nullptr);
}

bool loadClient()
{
    void* library = dlopen((steamFolder() + "/sdk64/steamclient.so").c_str(), RTLD_NOW | RTLD_LOCAL);
    if (!library)
        return say("refused: no client library error=%s", dlerror()), false;
    auto* create = reinterpret_cast<void* (*)(const char*, int*)>(dlsym(library, "CreateInterface"));
    nextMessage = reinterpret_cast<decltype(nextMessage)>(dlsym(library, "Steam_BGetCallback"));
    dropMessage = reinterpret_cast<decltype(dropMessage)>(dlsym(library, "Steam_FreeLastCallback"));
    client = create && nextMessage && dropMessage ? create(CLIENT_VERSION, nullptr) : nullptr;
    if (!client)
        say("refused: no %s in the client library", CLIENT_VERSION);
    return client;
}

// Steam has a pipe once it is up and a user once someone is logged in
bool join()
{
    if (!steamPipe)
        steamPipe = call<int>(client, CREATE_PIPE);
    if (steamPipe)
        steamUser = call<int>(client, CONNECT_TO_USER, steamPipe);
    if (!steamUser)
        return false;
    friends = call<void*>(client, GET_FRIENDS, steamUser, steamPipe, FRIENDS_VERSION);
    if (!friends)
    {
        say("refused: no %s in the client library", FRIENDS_VERSION);
        result = 1;
        g_main_loop_quit(loop);
        return false;
    }
    say("result=connected");
    return true;
}

gboolean ask(void*)
{
    if (!friends && !join())
        return G_SOURCE_CONTINUE;
    // Steam keeps what it tells every program until it is taken
    SteamMessage message;
    while (nextMessage(steamPipe, &message))
        dropMessage(steamPipe);
    const int now = call<int>(friends, CHATS_WITH_UNREAD);
    if (now != chats)
    {
        chats = now;
        say("chats=%d", chats);
        tellDock();
    }
    return G_SOURCE_CONTINUE;
}

int serve(pid_t steam)
{
    prctl(PR_SET_PDEATHSIG, SIGTERM);
    loop = g_main_loop_new(nullptr, FALSE);
    const pid_t session = desktopSession();
    if (!stopsWith(steam) || (session && !stopsWith(session)))
        return 0;
    GError* error = nullptr;
    bus = g_bus_get_sync(G_BUS_TYPE_SESSION, nullptr, &error);
    if (!bus)
        return say("refused: no session bus error=%s", error->message), 1;
    if (!loadClient())
        return 1;
    g_bus_watch_name_on_connection(
        bus, DOCK_NAME, G_BUS_NAME_WATCHER_FLAGS_NONE, dockAppeared, nullptr, nullptr, nullptr);
    g_timeout_add_seconds(ASK_SECONDS, ask, nullptr);
    g_main_loop_run(loop);
    return result;
}
} // namespace

int main()
{
    const pid_t session = desktopSession();
    pid_t last = 0;
    int failures = 0;
    for (; !session || kill(session, 0) == 0 || errno != ESRCH; sleep(LOOK_SECONDS))
    {
        const pid_t steam = runningSteam();
        if (steam != last)
        {
            last = steam;
            failures = 0;
        }
        if (!steam || failures == MOST_FAILURES)
            continue;
        // Steam's library stays in a process of its own, which takes a crash and an old version with it
        const pid_t child = fork();
        if (child == 0)
            _exit(serve(steam));
        int status = 0;
        if (child < 0 || waitpid(child, &status, 0) < 0 || status != 0)
        {
            failures++;
            say("result=failed steam=%d status=%#x tries=%d of %d", steam, status, failures, MOST_FAILURES);
        }
    }
    say("result=session_over");
    return 0;
}
