#if !defined(STORE_LEVEL) || STORE_LEVEL < 0 || STORE_LEVEL > 2
#error "Specify a diagnostic store level from 0 through 2"
#endif
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

/* Diagnostic arrays belong to this process. No Forth program is rewritten. */
_Alignas(4096) static uint64_t data[32], frame[32], loops[32], array[5000];
static int marked[8190];

static void bubble(void)
{
    for (int n = 4999; n != 0; --n) {
        for (int i = 0; i < n; ++i) {
            uint8_t *cursor = (uint8_t *)(array + i);
            uint64_t value = (uint64_t)i;
            __asm__ volatile (""
    "stp %x[val], %x[val], [%[ret], #-32]\n\t"
    "stp %x[val], xzr, [%[ret], #-16]\n\t"
#if STORE_LEVEL <= 1
    "stur %x[val], [%[data], #-8]\n\t"
#endif
#if STORE_LEVEL <= 1
    "stur %x[val], [%[data], #-8]\n\t"
#endif
    "stur xzr, [%[ret], #-8]\n\t"
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-8]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-16]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-24]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-24]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-32]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-32]\n\t"
#endif
#if STORE_LEVEL <= 1
    "stur %x[val], [%[data], #-24]\n\t"
#endif
    "stp %x[val], %x[val], [%[ret], #-32]\n\t"
    "stp %x[val], xzr, [%[ret], #-16]\n\t"
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-32]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-24]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-32]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-32]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-24]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-32]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-32]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-24]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-16]\n\t"
#endif
    "str %x[val], [%[array], #8]\n\t"
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-16]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-8]\n\t"
#endif
    "str %x[val], [%[array], #0]\n\t"
    :: [data]"r"(data+16), [ret]"r"(frame+16), [loop]"r"(loops+16),
       [array]"r"(cursor), [val]"r"(value) : "memory");
            __asm__ volatile (""
    "stp %x[val], %x[val], [%[loop], #0]\n\t"
    :: [data]"r"(data+16), [ret]"r"(frame+16), [loop]"r"(loops+16),
       [array]"r"(cursor), [val]"r"(value) : "memory");
            if (i+1 == n) {
                __asm__ volatile (""
#if STORE_LEVEL <= 1
    "stur xzr, [%[data], #-8]\n\t"
#endif
#if STORE_LEVEL <= 1
    "stur %x[val], [%[data], #-8]\n\t"
#endif
    :: [data]"r"(data+16), [ret]"r"(frame+16), [loop]"r"(loops+16),
       [array]"r"(cursor), [val]"r"(value) : "memory");
            } else {
                __asm__ volatile (""
#if STORE_LEVEL <= 1
    "stur %x[val], [%[data], #-8]\n\t"
#endif
#if STORE_LEVEL <= 1
    "stur xzr, [%[data], #-8]\n\t"
#endif
    :: [data]"r"(data+16), [ret]"r"(frame+16), [loop]"r"(loops+16),
       [array]"r"(cursor), [val]"r"(value) : "memory");
            }
        }
    }
}

static int prepare(void)
{
    unsigned char flags[8190];
    memset(flags,1,sizeof flags);
    int found = 0;
    for (int i=0; i<8190; ++i) {
        if (!flags[i]) {
            marked[i] = -1;
            continue;
        }
        ++found;
        int step = 2*i+3;
        for (int pos=step; pos<8190; pos+=step) {
            flags[pos]=0;
            ++marked[i];
        }
    }
    memset(array,1,sizeof array);
    return found==1839;
}

static void sieve(void)
{
    for (int pass=0; pass<3001; ++pass) {
        for (int i=0; i<8190; ++i) {
            uint8_t *cursor = (uint8_t *)array;
            uint64_t value = (uint64_t)i;
            __asm__ volatile (""
    "stp %x[val], %x[val], [%[ret], #-32]\n\t"
    "stp %x[val], xzr, [%[ret], #-16]\n\t"
#if STORE_LEVEL <= 1
    "stur %x[val], [%[data], #-8]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-16]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-8]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-8]\n\t"
#endif
    :: [data]"r"(data+16), [ret]"r"(frame+16), [loop]"r"(loops+16),
       [array]"r"(cursor), [val]"r"(value) : "memory");
            if (marked[i]>=0) {
                __asm__ volatile (""
#if STORE_LEVEL <= 1
    "stur %x[val], [%[data], #-16]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-8]\n\t"
#endif
    :: [data]"r"(data+16), [ret]"r"(frame+16), [loop]"r"(loops+16),
       [array]"r"(cursor), [val]"r"(value) : "memory");
                for (int j=0; ; ++j) {
                    __asm__ volatile (""
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-16]\n\t"
#endif
    "stp %x[val], %x[val], [%[ret], #-32]\n\t"
    "stp %x[val], xzr, [%[ret], #-16]\n\t"
#if STORE_LEVEL <= 1
    "stur %x[val], [%[data], #-24]\n\t"
#endif
#if STORE_LEVEL <= 1
    "stur %x[val], [%[data], #-16]\n\t"
#endif
    :: [data]"r"(data+16), [ret]"r"(frame+16), [loop]"r"(loops+16),
       [array]"r"(cursor), [val]"r"(value) : "memory");
                    if (j==marked[i]) break;
                    cursor = (uint8_t *)array + (j+1)*(2*i+3);
                    __asm__ volatile (""
#if STORE_LEVEL <= 1
    "stur xzr, [%[data], #-16]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-24]\n\t"
#endif
    "stp %x[val], %x[val], [%[ret], #-32]\n\t"
    "stp %x[val], xzr, [%[ret], #-16]\n\t"
#if STORE_LEVEL <= 1
    "stur %x[val], [%[data], #-32]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-24]\n\t"
#endif
    "strb wzr, [%[array], #0]\n\t"
#if STORE_LEVEL <= 1
    "stur %x[val], [%[data], #-24]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-16]\n\t"
#endif
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #-8]\n\t"
#endif
    :: [data]"r"(data+16), [ret]"r"(frame+16), [loop]"r"(loops+16),
       [array]"r"(cursor), [val]"r"(value) : "memory");
                }
                __asm__ volatile (""
#if STORE_LEVEL <= 0
    "stur %x[val], [%[data], #0]\n\t"
#endif
    :: [data]"r"(data+16), [ret]"r"(frame+16), [loop]"r"(loops+16),
       [array]"r"(cursor), [val]"r"(value) : "memory");
            }
            __asm__ volatile (""
    "stp %x[val], %x[val], [%[loop], #0]\n\t"
    :: [data]"r"(data+16), [ret]"r"(frame+16), [loop]"r"(loops+16),
       [array]"r"(cursor), [val]"r"(value) : "memory");
            if (i==8189) {
                __asm__ volatile (""
#if STORE_LEVEL <= 1
    "stur xzr, [%[data], #-8]\n\t"
#endif
#if STORE_LEVEL <= 1
    "stur %x[val], [%[data], #-8]\n\t"
#endif
    :: [data]"r"(data+16), [ret]"r"(frame+16), [loop]"r"(loops+16),
       [array]"r"(cursor), [val]"r"(value) : "memory");
            } else {
                __asm__ volatile (""
#if STORE_LEVEL <= 1
    "stur %x[val], [%[data], #-8]\n\t"
#endif
#if STORE_LEVEL <= 1
    "stur xzr, [%[data], #-8]\n\t"
#endif
    :: [data]"r"(data+16), [ret]"r"(frame+16), [loop]"r"(loops+16),
       [array]"r"(cursor), [val]"r"(value) : "memory");
            }
        }
    }
}

int main(int argc, char **argv)
{
    if (argc!=2 || !prepare()) return 1;
    int is_bubble=!strcmp(argv[1],"bubble");
    if (!is_bubble && strcmp(argv[1],"sieve-heap")) return 2;
    struct timespec begin,end;
    if (clock_gettime(CLOCK_MONOTONIC,&begin)) return 3;
    if (is_bubble) bubble(); else sieve();
    if (clock_gettime(CLOCK_MONOTONIC,&end)) return 4;
    if (!is_bubble) {
        uint32_t hash=2166136261u;
        for (int i=0; i<8190; ++i)
            hash=(hash^((uint8_t *)array)[i])*16777619u;
        if (hash!=2058782908u) return 5;
    }
    printf("%lld\n", (long long)(end.tv_sec-begin.tv_sec)*1000000000LL
                       +end.tv_nsec-begin.tv_nsec);
    return 0;
}
