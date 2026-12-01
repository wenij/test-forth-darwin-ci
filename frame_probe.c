#define _GNU_SOURCE
#include <assert.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/mman.h>
#include <unistd.h>

extern uint64_t *frame_pair_probe(uint64_t *outer, uint64_t continuation, uint64_t parent);

int main(void)
{
    long page = sysconf(_SC_PAGESIZE);
    assert(page >= 4096);
    uint64_t *slots = mmap(NULL, (size_t)page, PROT_READ | PROT_WRITE,
                           MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    assert(slots != MAP_FAILED);
    uint64_t caller = UINT64_C(0x100000079a0);
    uint64_t parent = UINT64_C(0x7ffffb1e33c0);
    for (unsigned int mask = 0; mask < 4; ++mask) {
        slots[8] = caller ^ ((mask & 1) ? UINT64_C(0x100000000) : 0);
        slots[9] = parent ^ ((mask & 2) ? UINT64_C(0x8000000000000001) : 0);
        slots[7] = 17;
        slots[10] = 19;
        slots[11] = 23;
        /* With equal live operands, even a read-only test page must suffice. */
        if (!mask)
            assert(mprotect(slots, (size_t)page, PROT_READ) == 0);
        uint64_t *active = frame_pair_probe(slots + 12, caller, parent);
        assert(active == slots + 8 && slots[8] == caller && slots[9] == parent);
        assert(slots[7] == 17 && slots[10] == 19 && slots[11] == 23);
        printf("%u %u %#" PRIx64 " %#" PRIx64 "\n", mask, !mask, slots[8], slots[9]);
        if (!mask)
            assert(mprotect(slots, (size_t)page, PROT_READ | PROT_WRITE) == 0);
    }
    return 0;
}
