#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

// Steam's client library as the helper sees it, answering from the files in $HOME/fake
namespace
{
const int PIPE = 3;
const int USER = 7;

std::string file(const char* name)
{
    return std::string(getenv("HOME")) + "/fake/" + name;
}

int number(const char* name)
{
    int value = 0;
    if (FILE* stream = fopen(file(name).c_str(), "r"))
    {
        if (fscanf(stream, "%d", &value) != 1)
            value = 0;
        fclose(stream);
    }
    return value;
}

void note(const char* what)
{
    FILE* stream = fopen(file("calls").c_str(), "a");
    fprintf(stream, "%s\n", what);
    fclose(stream);
}

[[noreturn]] void wrong(const char* what)
{
    note(what);
    abort();
}

struct Table
{
    void* places[100];
};

struct Interface
{
    Table* table;
};

void wrongPlace()
{
    wrong("wrong place");
}

int createPipe(void*)
{
    note("pipe");
    return number("ready") > 0 ? PIPE : 0;
}

int connectToUser(void*, int pipe)
{
    if (pipe != PIPE)
        wrong("wrong pipe");
    return number("ready") > 1 ? USER : 0;
}

int unreadChats(void*)
{
    if (number("crash"))
        wrong("crash");
    return number("unread");
}

Table clientTable;
Table friendsTable;
Interface client{&clientTable};
Interface friends{&friendsTable};

void* getFriends(void*, int user, int pipe, const char* version)
{
    if (user != USER || pipe != PIPE)
        wrong("wrong user");
    return strcmp(version, "SteamFriends017") || number("old") == 2 ? nullptr : &friends;
}

int taken = 0;
} // namespace

extern "C" {
void* CreateInterface(const char* version, int*)
{
    note("loaded");
    for (Table* table : {&clientTable, &friendsTable})
        for (void*& place : table->places)
            place = reinterpret_cast<void*>(wrongPlace);
    clientTable.places[0] = reinterpret_cast<void*>(createPipe);
    clientTable.places[2] = reinterpret_cast<void*>(connectToUser);
    clientTable.places[8] = reinterpret_cast<void*>(getFriends);
    friendsTable.places[72] = reinterpret_cast<void*>(unreadChats);
    return strcmp(version, "SteamClient020") || number("old") == 1 ? nullptr : &client;
}

bool Steam_BGetCallback(int pipe, void* message)
{
    if (pipe != PIPE)
        wrong("wrong pipe");
    if (taken >= number("messages"))
        return false;
    memset(message, 0xff, 24);
    return true;
}

void Steam_FreeLastCallback(int)
{
    taken++;
    note("took message");
}
}
