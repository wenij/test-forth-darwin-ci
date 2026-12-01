#define _POSIX_C_SOURCE 200809L
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef uint64_t Cell;
typedef struct { Cell pc, addr, a, b; } Event;
typedef int Work(Cell *ctx, void *array, size_t bound, Event *trace, unsigned mask);
typedef struct {
    const char *word;
    const char *config;
    int trace;
    Work *run;
    const unsigned char *loop, *end;
} Item;
#include "table.h"

static _Alignas(4096) Cell ctx[64], cells[5000];
static _Alignas(4096) unsigned char flags[8190], oracle[8190];
static Event events[400000];

static uint64_t ns(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) exit(2);
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}

static void reference_flags(void) {
    memset(oracle,1,sizeof oracle);
    for (size_t i=0; i<sizeof oracle; i++) {
        if (oracle[i]) for (size_t j=2*i+3; j<sizeof oracle; j+=2*i+3) oracle[j]=0;
    }
}

static int mode(const char *level) {
    if (!strcmp(level,"full")) return 0;
    if (!strcmp(level,"four") || !strcmp(level,"data") || !strcmp(level,"linear")) return 1;
    if (!strcmp(level,"moves") || !strcmp(level,"scoped") || !strcmp(level,"cfg")) return 3;
    if (!strcmp(level,"minimum") || !strcmp(level,"repeat") || !strcmp(level,"owned")) return 7;
    return -1;
}

static void set_cells(int n, const char *fixture) {
    for (int i=0; i<n; i++) {
        if (!strcmp(fixture,"ordered")) cells[i]=i+1;
        else if (!strcmp(fixture,"equal")) cells[i]=7;
        else if (!strcmp(fixture,"mixed")) cells[i]=(i*17+7)%9;
        else cells[i]=n-i;
    }
}

static const Item *lookup(const char *level, const char *layout, const char *word, int trace) {
    char config[40];
    if (!strcmp(layout,"same")) strcpy(config,"common");
    else if (!strcmp(layout,"compact") || !strcmp(layout,"nop")) snprintf(config,sizeof config,"%s_%s",level,layout);
    else return NULL;
    for (size_t i=0; i<sizeof items/sizeof items[0]; i++) {
        const Item *a=&items[i];
        if (a->trace==trace && !strcmp(a->config,config) && !strcmp(a->word,word)) return a;
    }
    return NULL;
}

static int execute(const char *level, const char *layout, const char *word, const char *fixture, int trace) {
    int mask=mode(level);
    const Item *a=lookup(level,layout,word,trace);
    if (!a || mask<0) return 3;
    int bubble=!strcmp(word,"bubble"), n=trace?11:5000;
    int mutate=!strcmp(fixture,"changed"), passes=trace?1:3001;
    uint32_t hash=2166136261u;
    memset(ctx,0,sizeof ctx);
    ctx[60]=mutate;
    void *array=bubble?(void*)cells:(void*)flags;
    Event *e=trace?events:NULL;
    uint64_t t=ns();
    if (bubble) {
        set_cells(n,fixture);
        if (a->run(ctx,array,n-1,e,(unsigned)mask)) return 4;
    } else {
        for (int pass=0; pass<passes; pass++) {
            memset(flags,1,sizeof flags);
            if (a->run(ctx,array,sizeof flags,e,(unsigned)mask) || ctx[16]!=1839) return 5;
        }
    }
    t=ns()-t;
    if (bubble) {
        for (int i=0; i<n; i++) {
            if (!mutate && i && cells[i-1]>cells[i]) return 6;
            if (!trace && cells[i]!=(Cell)(i+1)) return 7;
            hash=(hash^(uint32_t)cells[i])*16777619u;
        }
    } else {
        if (memcmp(flags,oracle,sizeof flags)) return 8;
        for (size_t i=0; i<sizeof flags; i++) hash=(hash^flags[i])*16777619u;
        if (hash!=2058782908u) return 9;
    }
    size_t count=0;
    if (trace) {
        count=(Event*)(uintptr_t)ctx[61]-events;
        if (count>sizeof events/sizeof events[0] || fwrite(events,sizeof(Event),count,stderr)!=count) return 10;
    }
    printf("{\"ns\":%" PRIu64 ",\"word\":\"%s\",\"config\":\"%s\",\"hash\":%u,\"count\":%zu,"
           "\"entry\":%" PRIuPTR ",\"loop_entry\":%" PRIuPTR ",\"ctx\":%" PRIuPTR ",\"array\":%" PRIuPTR "}\n",
           t,word,a->config,hash,count,(uintptr_t)a->run,(uintptr_t)a->loop,(uintptr_t)ctx,(uintptr_t)array);
    return 0;
}

static void ready(void) {
    printf("{\"models\":[");
    unsigned n=0;
    for (size_t i=0; i<sizeof items/sizeof items[0]; i++) {
        const Item *a=&items[i];
        if (a->trace) continue;
        const unsigned char *start=(const unsigned char*)(uintptr_t)a->run;
        printf("%s{\"word\":\"%s\",\"config\":\"%s\",\"entry\":%" PRIuPTR ",\"loop_entry\":%" PRIuPTR ",\"code\":\"",
               n++?",":"",a->word,a->config,(uintptr_t)start,(uintptr_t)a->loop);
        for (const unsigned char *p=start;p<a->end;p++) printf("%02x",(unsigned)*p);
        printf("\"}");
    }
    puts("]}");
}

int main(int argc, char **argv) {
    reference_flags();
    setvbuf(stdout,NULL,_IOLBF,0);
    if (argc==6 && !strcmp(argv[1],"trace")) return execute(argv[2],argv[3],argv[4],argv[5],1);
    if (argc!=1) return 11;
    char line[160],op[16],level[20],layout[20],word[20];
    while (fgets(line,sizeof line,stdin)) {
        if (!strcmp(line,"READY\n")) ready();
        else if (!strcmp(line,"QUIT\n")) { puts("{\"status\":\"BYE\"}"); return 0; }
        else if (sscanf(line,"%15s %19s %19s %19s",op,level,layout,word)==4 && !strcmp(op,"TIME")) {
            int rc=execute(level,layout,word,"desc",0);
            if (rc) { printf("{\"error\":%d}\n",rc); return rc; }
        } else { puts("{\"error\":\"unknown command\"}"); return 12; }
    }
    return 0;
}
