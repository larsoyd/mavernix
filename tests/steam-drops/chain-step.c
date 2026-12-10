// one step of a launch chain, says if the library is mapped and what LD_PRELOAD holds
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

int main(int argc, char **argv) {
    char exe[4096] = "";
    ssize_t n = readlink("/proc/self/exe", exe, sizeof exe - 1);
    if (n > 0) exe[n] = 0;
    const char *name = strrchr(exe, '/') ? strrchr(exe, '/') + 1 : exe;
    int mapped = 0;
    FILE *maps = fopen("/proc/self/maps", "r");
    char line[4096];
    while (maps && fgets(line, sizeof line, maps)) mapped |= strstr(line, "libmavernix-steam-drops.so") != NULL;
    if (maps) fclose(maps);
    const char *preload = getenv("LD_PRELOAD");
    printf("[step] name=%s mapped=%d preload=%s\n", name, mapped, preload ? preload : "-");
    fflush(stdout);
    int next = 1;
    while (next < argc && (argv[next][0] == '-' || argv[next][0] == '@')) next++;
    if (next >= argc) return 0;
    // a later step's flags travel as @flag, so they show as --flag only in the step they belong to
    char *child_argv[256];
    int count = 0;
    bool own_flags = true;
    for (int i = next; i < argc && count < 255; i++) {
        child_argv[count] = argv[i];
        if (i > next && argv[i][0] != '@') own_flags = false;
        if (i > next && own_flags) {
            child_argv[count] = malloc(strlen(argv[i]) + 2);
            sprintf(child_argv[count], "--%s", argv[i] + 1);
        }
        count++;
    }
    child_argv[count] = NULL;
    pid_t child = fork();
    if (child == 0) {
        execv(child_argv[0], child_argv);
        _exit(127);
    }
    int status = 0;
    waitpid(child, &status, 0);
    return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}
