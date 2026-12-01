#include <libproc.h>
#include <mach/mach_time.h>
#include <stdint.h>
#include <sys/resource.h>

uint64_t cpu_ns(int pid)
{
    struct rusage_info_v0 info;
    mach_timebase_info_data_t base;
    if (proc_pid_rusage(pid, RUSAGE_INFO_V0, (rusage_info_t *)&info) ||
        mach_timebase_info(&base) != KERN_SUCCESS || !base.denom)
        return 0;
    __uint128_t ticks = (__uint128_t)info.ri_user_time + info.ri_system_time;
    return (uint64_t)(ticks * base.numer / base.denom);
}
