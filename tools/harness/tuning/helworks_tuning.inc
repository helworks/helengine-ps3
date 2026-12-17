#pragma once
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include "Emu/emucap/emucap_rpcs3_time.h"

/// Host-only experimental instrumentation. These records never qualify a proof.
namespace helworks_tuning
{
    /// Bound the private text stream even if guest flips cease.
    inline constexpr unsigned limit = 4000000;
    /// Serialize records and the counters used by each frame footer.
    inline std::mutex lock;
    /// Total records written since the header.
    inline unsigned records = 0;
    /// Number of non-UI flips observed.
    inline unsigned flips = 0;
    /// Display buffer selected by the current RSX thread at the emulated flip.
    inline thread_local unsigned display_buffer = 0;
    /// Register decodes since the last flip.
    inline unsigned commands = 0;
    /// RSX draw completions since the last flip.
    inline unsigned draws = 0;
    /// Number of virtual clock reads across guest threads.
    inline std::atomic<unsigned long long> reads{0};

    /// Stop the isolated trial on invalid configuration or incomplete evidence.
    [[noreturn]] inline void fail(const char* field)
    {
        std::fprintf(stderr, "HELWORKS_TUNING_ERROR %s\n", field);
        std::_Exit(64);
    }

    /// Parse one mandatory, canonical unsigned decimal control before emulation.
    inline unsigned setting(const char* name, unsigned low, unsigned high)
    {
        const char* p = std::getenv(name);
        if (!p || !*p || (*p == '0' && p[1])) fail(name);
        unsigned value = 0;
        while (*p)
        {
            if (*p < '0' || *p > '9') fail(name);
            value = value * 10 + static_cast<unsigned>(*p++ - '0');
            if (value > high) fail(name);
        }
        if (value < low) fail(name);
        return value;
    }

    /// Experimental guest clock quantum in 80 MHz ticks per time read.
    inline unsigned cpu_ticks = 0;
    /// Synthetic virtual time cost per FIFO register decode.
    inline unsigned rsx_ticks = 0;
    /// Number of deterministic flip boundaries per virtual second.
    inline unsigned hz = 0;
    /// Reduction of the SDK-derived LV2 user container, in MiB.
    inline unsigned ram = 0;
    /// Reduction of the HLE GCM local allocation, in MiB.
    inline unsigned vram = 0;

    /// Require explicit settings and a fresh private output file for each run.
    inline std::FILE* open_trace()
    {
        if (!emucap_rpcs3_deterministic()) fail("determinism required");
        cpu_ticks = setting("HELWORKS_CPU_READ_TICKS", 40, 320);
        rsx_ticks = setting("HELWORKS_RSX_METHOD_TICKS", 0, 800);
        hz = setting("HELWORKS_FLIP_HZ", 30, 120);
        ram = setting("HELWORKS_RAM_CUT_MIB", 0, 64);
        vram = setting("HELWORKS_VRAM_CUT_MIB", 0, 64);
        const char* path = std::getenv("HELWORKS_RSX_TRACE");
        if (!path || *path != '/') fail("absolute trace path required");
        auto* out = std::fopen(path, "wbx");
        if (!out || std::fprintf(out, "H 1 %u %u %u %u %u\n", cpu_ticks, rsx_ticks, hz, ram, vram) < 0
            || std::fflush(out)) fail("trace creation");
        return out;
    }

    /// Share the stream across the five translation units.
    inline std::FILE* trace()
    {
        static std::FILE* const out = open_trace();
        return out;
    }

    /// Write one complete record under the trace mutex.
    inline void check(int result)
    {
        if (result < 0 || ++records > limit) fail("trace write or record limit");
    }

    /// Reduce the actual initial allocation rather than editing the guest's query response.
    inline unsigned budget(bool local, unsigned bytes)
    {
        const std::lock_guard guard(lock);
        auto* out = trace();
        const unsigned cut = (local ? vram : ram) << 20;
        if (bytes <= cut) fail("memory budget");
        check(std::fprintf(out, "%c %u %u\n", local ? 'V' : 'R', bytes, bytes-cut));
        if (std::fflush(out)) fail("memory record");
        return bytes-cut;
    }

    /// Charge one actual guest clock read. Sleep intervals retain their original units.
    inline unsigned read_cost()
    {
        trace();
        reads.fetch_add(1, std::memory_order_relaxed);
        return cpu_ticks;
    }

    /// Record the post-flattening RSX register byte offset and full 32-bit value.
    inline void method(unsigned reg, unsigned value)
    {
        const std::lock_guard guard(lock);
        auto* out = trace();
        if (rsx_ticks) emucap_rpcs3_timebase_advance(rsx_ticks);
        check(std::fprintf(out, "C %u %u\n", reg * 4, value));
        ++commands;
    }

    /// Match the emulator's draw statistic independently of method batching.
    inline void draw()
    {
        const std::lock_guard guard(lock);
        check(std::fputs("D\n", trace()));
        ++draws;
    }

    /// Read the experimental frame grid after validating the complete profile.
    inline unsigned rate()
    {
        trace();
        return hz;
    }

    /// Commit before the EmuCap callback may freeze or terminate the host.
    inline void flip(unsigned buffer, unsigned long long before, unsigned long long after)
    {
        const std::lock_guard guard(lock);
        auto* out = trace();
        check(std::fprintf(out, "F %u %u %u %u %llu %llu %llu\n", ++flips, buffer, commands, draws,
                           reads.load(std::memory_order_relaxed), before, after));
        if (std::fflush(out)) fail("flip flush");
        commands = draws = 0;
    }
}
