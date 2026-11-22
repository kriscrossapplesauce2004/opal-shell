// A stand-in for a game in tests: SDL3, relative mouse, fullscreen. Writes what it receives to the file in FAKEGAME_LOG.
// Keys: R toggles relative mouse, F11 toggles fullscreen. Each line: event and values.
#include <SDL3/SDL.h>
#include <SDL3/SDL_main.h>
#include <stdio.h>
#include <stdlib.h>
int main(int argc, char** argv) {
    FILE* log = fopen(getenv("FAKEGAME_LOG") ? getenv("FAKEGAME_LOG") : "/dev/null", "a");
    setvbuf(log, NULL, _IOLBF, 0);
    if (!SDL_Init(SDL_INIT_VIDEO)) return 1;
    bool fullscreen = false, relative = false;
    for (int i = 1; i < argc; ++i) {
        if (!SDL_strcmp(argv[i], "--fullscreen")) fullscreen = true;
        if (!SDL_strcmp(argv[i], "--relative")) relative = true;
    }
    SDL_Window* win = SDL_CreateWindow("fakegame", 960, 540, SDL_WINDOW_RESIZABLE | (fullscreen ? SDL_WINDOW_FULLSCREEN : 0));
    SDL_Renderer* ren = SDL_CreateRenderer(win, NULL);
    SDL_SetRenderVSync(ren, 1);
    SDL_SetWindowRelativeMouseMode(win, relative);
    double ax = 0, ay = 0;
    fprintf(log, "start driver=%s\n", SDL_GetCurrentVideoDriver());
    for (bool run = true; run;) {
        SDL_Event e;
        while (SDL_PollEvent(&e)) {
            switch (e.type) {
                case SDL_EVENT_QUIT: run = false; break;
                case SDL_EVENT_MOUSE_MOTION:
                    ax += e.motion.xrel; ay += e.motion.yrel;
                    fprintf(log, "motion rel=%d xrel=%.1f yrel=%.1f total=%.1f,%.1f at=%.0f,%.0f\n", SDL_GetWindowRelativeMouseMode(win), e.motion.xrel, e.motion.yrel, ax, ay, e.motion.x, e.motion.y);
                    break;
                case SDL_EVENT_MOUSE_BUTTON_DOWN: fprintf(log, "button %d at=%.0f,%.0f\n", e.button.button, e.button.x, e.button.y); break;
                case SDL_EVENT_MOUSE_WHEEL: fprintf(log, "wheel %.1f\n", e.wheel.y); break;
                case SDL_EVENT_KEY_DOWN:
                    if (e.key.repeat) break;
                    fprintf(log, "key %s\n", SDL_GetKeyName(e.key.key));
                    if (e.key.key == SDLK_R) { relative = !relative; SDL_SetWindowRelativeMouseMode(win, relative); fprintf(log, "relative %d\n", relative); }
                    if (e.key.key == SDLK_F11) { fullscreen = !fullscreen; SDL_SetWindowFullscreen(win, fullscreen); }
                    break;
                case SDL_EVENT_WINDOW_RESIZED: fprintf(log, "size %d %d\n", e.window.data1, e.window.data2); break;
                case SDL_EVENT_WINDOW_ENTER_FULLSCREEN: fprintf(log, "fullscreen 1\n"); break;
                case SDL_EVENT_WINDOW_LEAVE_FULLSCREEN: fprintf(log, "fullscreen 0\n"); break;
                case SDL_EVENT_WINDOW_FOCUS_GAINED: fprintf(log, "focus 1\n"); break;
                case SDL_EVENT_WINDOW_FOCUS_LOST: fprintf(log, "focus 0\n"); break;
                case SDL_EVENT_WINDOW_MOUSE_ENTER: fprintf(log, "enter\n"); break;
                case SDL_EVENT_WINDOW_MOUSE_LEAVE: fprintf(log, "leave\n"); break;
                default: break;
            }
        }
        // The picture follows the mouse, so a screenshot shows whether motion arrives.
        SDL_SetRenderDrawColor(ren, 20 + ((int)ax & 63), 30, 60 + ((int)ay & 63), 255);
        SDL_RenderClear(ren);
        int w = 0, h = 0;
        SDL_GetCurrentRenderOutputSize(ren, &w, &h);
        SDL_FRect mark = {w * 0.5f + (float)ax - 20, h * 0.5f + (float)ay - 20, 40, 40};
        SDL_SetRenderDrawColor(ren, 240, 200, 60, 255);
        SDL_RenderFillRect(ren, &mark);
        SDL_RenderPresent(ren);
    }
    SDL_Quit();
    return 0;
}
