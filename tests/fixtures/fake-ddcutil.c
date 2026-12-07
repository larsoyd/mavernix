#include <ddcutil_c_api.h>
#include <ddcutil_status_codes.h>
#include <errno.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

typedef struct
{
    int bus;
} Fake_Ref;

static Fake_Ref refs[16];

static void path_of(char* out, size_t size, const char* name)
{
    const char* root = getenv("FAKE_DDCUTIL_ROOT");
    snprintf(out, size, "%s/%s", root ? root : ".", name);
}

static void text_of(const char* name, char* out, size_t size)
{
    char path[4096];
    path_of(path, sizeof path, name);
    out[0] = 0;
    FILE* file = fopen(path, "r");
    if (!file)
        return;
    size_t got = fread(out, 1, size - 1, file);
    out[got] = 0;
    fclose(file);
    while (got > 0 && (out[got - 1] == '\n' || out[got - 1] == ' '))
        out[--got] = 0;
}

static int mode_is(const char* mode)
{
    char text[64];
    text_of("mode", text, sizeof text);
    return strcmp(text, mode) == 0;
}

static void note(const char* format, ...)
{
    char path[4096];
    path_of(path, sizeof path, "calls");
    FILE* file = fopen(path, "a");
    if (!file)
        return;
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    va_list values;
    va_start(values, format);
    vfprintf(file, format, values);
    va_end(values);
    fprintf(file, " @%lld\n", (long long)now.tv_sec * 1000 + now.tv_nsec / 1000000);
    fclose(file);
}

static void pause_for(int ms)
{
    struct timespec wait = {ms / 1000, (ms % 1000) * 1000000L};
    nanosleep(&wait, NULL);
}

DDCA_Status ddca_init2(const char* libopts, DDCA_Syslog_Level level, DDCA_Init_Options opts, char*** messages)
{
    (void)libopts;
    (void)level;
    (void)opts;
    if (messages)
        *messages = NULL;
    note("init");
    return DDCRC_OK;
}

bool ddca_enable_verify(bool onoff)
{
    note("verify %d", onoff);
    return false;
}

DDCA_Status ddca_redetect_displays(void)
{
    note("redetect");
    return DDCRC_OK;
}

DDCA_Status ddca_get_display_info_list2(bool include_invalid, DDCA_Display_Info_List** list)
{
    note("list %d", include_invalid);
    char path[4096];
    path_of(path, sizeof path, "detection");
    DDCA_Display_Info_List* found = calloc(1, sizeof *found + 16 * sizeof(DDCA_Display_Info));
    FILE* file = fopen(path, "r");
    char line[1024];
    while (file && found->ct < 16 && fgets(line, sizeof line, file))
    {
        int bus, dispno;
        char connector[64], edid[257];
        if (sscanf(line, "%d %d %63s %256s", &bus, &dispno, connector, edid) != 4)
            continue;
        DDCA_Display_Info* info = &found->info[found->ct];
        memcpy(info->marker, DDCA_DISPLAY_INFO_MARKER, 4);
        info->dispno = dispno;
        info->path.io_mode = DDCA_IO_I2C;
        info->path.path.i2c_busno = bus;
        for (int i = 0; i < 128 && edid[2 * i] && edid[2 * i + 1]; ++i)
            sscanf(edid + 2 * i, "%2hhx", &info->edid_bytes[i]);
        refs[found->ct].bus = bus;
        info->dref = &refs[found->ct];
        ++found->ct;
    }
    if (file)
        fclose(file);
    *list = found;
    return DDCRC_OK;
}

void ddca_free_display_info_list(DDCA_Display_Info_List* list)
{
    free(list);
}

DDCA_Status ddca_get_display_info2(DDCA_Display_Ref ref, DDCA_Display_Info2** out)
{
    const int bus = ((Fake_Ref*)ref)->bus;
    char path[4096];
    path_of(path, sizeof path, "detection");
    FILE* file = fopen(path, "r");
    char line[1024];
    DDCA_Display_Info2* info = calloc(1, sizeof *info);
    while (file && fgets(line, sizeof line, file))
    {
        int found_bus, dispno;
        char connector[DDCA_DRM_CONNECTOR_FIELD_SIZE];
        if (sscanf(line, "%d %d %31s", &found_bus, &dispno, connector) == 3 && found_bus == bus)
            snprintf(info->drm_card_connector, sizeof info->drm_card_connector, "%s",
                strcmp(connector, "-") == 0 ? "" : connector);
    }
    if (file)
        fclose(file);
    *out = info;
    return DDCRC_OK;
}

void ddca_free_display_info2(DDCA_Display_Info2* info)
{
    free(info);
}

DDCA_Status ddca_open_display2(DDCA_Display_Ref ref, bool wait, DDCA_Display_Handle* handle)
{
    (void)wait;
    if (mode_is("permission"))
        return -EACCES;
    *handle = ref;
    return DDCRC_OK;
}

DDCA_Status ddca_close_display(DDCA_Display_Handle handle)
{
    (void)handle;
    return DDCRC_OK;
}

DDCA_Status ddca_get_non_table_vcp_value(DDCA_Display_Handle handle, DDCA_Vcp_Feature_Code code,
    DDCA_Non_Table_Vcp_Value* value)
{
    const int bus = ((Fake_Ref*)handle)->bus;
    note("get %d %d", bus, code);
    if (mode_is("timeout"))
        pause_for(800);
    if (mode_is("unsupported"))
        return DDCRC_REPORTED_UNSUPPORTED;
    char name[32], text[32];
    snprintf(name, sizeof name, "value-%d", bus);
    text_of(name, text, sizeof text);
    const int current = mode_is("malformed") ? 800 : atoi(text);
    const int largest = mode_is("malformed") ? 100 : 200;
    value->mh = largest >> 8;
    value->ml = largest & 0xff;
    value->sh = current >> 8;
    value->sl = current & 0xff;
    return DDCRC_OK;
}

DDCA_Status ddca_set_non_table_vcp_value(DDCA_Display_Handle handle, DDCA_Vcp_Feature_Code code, uint8_t hi,
    uint8_t lo)
{
    const int bus = ((Fake_Ref*)handle)->bus;
    const int value = hi << 8 | lo;
    note("set %d %d", bus, value);
    if (code != 0x10)
        return DDCRC_ARG;
    if (mode_is("slow"))
        pause_for(150);
    if (mode_is("write-error"))
        return DDCRC_DDC_DATA;
    if (mode_is("ignored"))
        return DDCRC_OK;
    char path[4096], name[32];
    snprintf(name, sizeof name, "value-%d", bus);
    path_of(path, sizeof path, name);
    FILE* file = fopen(path, "w");
    if (!file)
        return -EIO;
    fprintf(file, "%d", value);
    fclose(file);
    return DDCRC_OK;
}
