// a stock sdl3 window that logs its drop events and prints its x11 window: sdl-parent SECONDS [TITLE]
#include <SDL3/SDL.h>
#include <stdio.h>
#include <stdlib.h>

static const char *kind(Uint32 type) {
    switch (type) {
    case SDL_EVENT_DROP_BEGIN: return "begin";
    case SDL_EVENT_DROP_FILE: return "file";
    case SDL_EVENT_DROP_TEXT: return "text";
    case SDL_EVENT_DROP_COMPLETE: return "complete";
    default: return NULL;
    }
}

int main(int argc, char **argv) {
    Uint64 deadline = SDL_GetTicks() + 1000 * (argc > 1 ? atoi(argv[1]) : 60);
    setvbuf(stdout, NULL, _IOLBF, 0);
    if (!SDL_Init(SDL_INIT_VIDEO)) {
        printf("[sdl] init failed %s\n", SDL_GetError());
        return 1;
    }
    SDL_Window *window = SDL_CreateWindow(argc > 2 ? argv[2] : "sdl-parent", 640, 480, 0);
    if (!window) {
        printf("[sdl] window failed %s\n", SDL_GetError());
        return 1;
    }
    Sint64 xid = SDL_GetNumberProperty(SDL_GetWindowProperties(window), SDL_PROP_WINDOW_X11_WINDOW_NUMBER, 0);
    printf("[sdl] window=0x%llx driver=%s\n", (unsigned long long)xid, SDL_GetCurrentVideoDriver());
    while (SDL_GetTicks() < deadline) {
        SDL_Event event;
        while (SDL_PollEvent(&event)) {
            const char *name = kind(event.type);
            if (name)
                printf("[sdl] drop=%s x=%.0f y=%.0f data=%s\n", name, event.drop.x, event.drop.y,
                       event.drop.data ? event.drop.data : "-");
        }
        SDL_Delay(5);
    }
    SDL_DestroyWindow(window);
    SDL_Quit();
    return 0;
}
