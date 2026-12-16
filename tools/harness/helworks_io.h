// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <string_view>
#include <thread>

namespace helworks_io
{
/// Per-process experimental host latency floors for RPCS3 LV2 file calls.
class Profile final
{
public:
    /// Monotonic wall time is independent of the guest's deterministic clock.
    using Clock = std::chrono::steady_clock;
    /// The four channels match the order of the harness configuration and telemetry.
    enum Channel : unsigned { bd_read, bd_seek, hdd_read, hdd_write, ignored };

private:
    /// Upper-case suffixes shared by multiplier and reference-rate variables.
    static constexpr const char* names[] = {"BD_READ", "BD_SEEK", "HDD_READ", "HDD_WRITE"};
    /// JSON names used in the startup line and live MCP response.
    static constexpr const char* keys[] = {"bd_read", "bd_seek", "hdd_read", "hdd_write"};
    /// Requested factors are retained even when explicit bypass is selected.
    std::array<unsigned, 4> factors{1, 1, 1, 1};
    /// Experimental reference settings in bytes/s, except the seek time in us.
    std::array<unsigned, 4> base{9000000, 120000, 50000000, 40000000};
    /// Only paced profiles introduce waits.
    bool paced = false;
    /// Optional launcher correlation identifier, validated before JSON formatting.
    std::string run_id;
    /// Completed units observed per channel, in bytes or changed seek positions.
    std::array<std::atomic<std::uint64_t>, 4> units{};
    /// Observed time spent waiting, including scheduler overshoot and interrupted waits.
    std::array<std::atomic<std::uint64_t>, 4> waited_ns{};

    /// Fail before RPCS3 starts. The launcher and LV2 compile without C++ exceptions.
    [[noreturn]] static void invalid(const char* name)
    {
        std::fprintf(stderr, "HELWORKS_IO_ERROR %s\n", name);
        std::fflush(stderr);
        std::_Exit(64);
    }

    /// Reject signs, whitespace, zero padding and values outside the configured bounds.
    static unsigned number(const char* name, std::string_view text, unsigned low, unsigned high)
    {
        unsigned value = 0;
        if (text.empty() || text.size() > 10 || text.front() == '0')
            invalid(name);
        for (char c : text)
        {
            if (c < '0' || c > '9' || value > (high - unsigned(c - '0')) / 10)
                invalid(name);
            value = value * 10 + unsigned(c - '0');
        }
        if (value < low || value > high)
            invalid(name);
        return value;
    }

    /// Serialize fixed keys only. User-controlled data cannot supply JSON tokens.
    template<class Read>
    static std::string object(Read read)
    {
        std::string out = "{";
        for (unsigned i = 0; i < 4; ++i)
        {
            if (i) out += ',';
            out += std::string("\"") + keys[i] + "\":" + std::to_string(read(i));
        }
        return out + "}";
    }

public:
    /// Resolve the environment once. A partial factor set cannot start an experiment.
    Profile()
    {
        unsigned present = 0;
        bool custom = false;
        for (unsigned i = 0; i < 4; ++i)
        {
            const std::string key = std::string("HELWORKS_") + names[i];
            if (const auto* value = std::getenv(key.c_str()))
            {
                factors[i] = number(key.c_str(), value, 1, 16);
                ++present;
            }
            const auto ref = key + (i == bd_seek ? "_US" : "_BPS");
            if (const auto* value = std::getenv(ref.c_str()))
            {
                base[i] = number(ref.c_str(), value, i == bd_seek ? 1 : 1000000,
                                 i == bd_seek ? 1000000 : 1000000000);
                custom = true;
            }
        }
        if ((present || custom) && present != 4)
            invalid("all four HELWORKS I/O factors are required");
        paced = present == 4;
        if (const auto* mode = std::getenv("HELWORKS_IO_MODE"))
        {
            if (std::string_view(mode) == "bypass") paced = false;
            else if (std::string_view(mode) != "paced" || !paced)
                invalid("HELWORKS_IO_MODE");
        }
        if (const auto* token = std::getenv("HELWORKS_IO_RUN_ID"))
        {
            run_id = token;
            if (run_id.size() != 32 || run_id.find_first_not_of("0123456789abcdef") != std::string::npos)
                invalid("HELWORKS_IO_RUN_ID");
        }
    }

    /// Compute a ceiling in nanoseconds for a transfer in the 32-bit guest address space.
    std::uint64_t minimum_ns(Channel channel, std::uint64_t amount) const
    {
        if (channel == ignored || !amount || !paced) return 0;
        if (channel == bd_seek)
            return (std::uint64_t(base[channel]) * 1000 + factors[channel] - 1) / factors[channel];
        if (amount > (1ull << 32)) return 0;
        const auto rate = std::uint64_t(base[channel]) * factors[channel];
        return (amount * 1000000000ull + rate - 1) / rate;
    }

    /// Account actual completed bytes after unlocking the mount. Stop requests break long waits.
    template<class Stopped>
    void complete(Channel channel, std::uint64_t amount, Clock::time_point began, Stopped stopped)
    {
        if (channel == ignored || !amount) return;
        if (amount > (1ull << 32))
        {
            std::fprintf(stderr, "HELWORKS_IO_ERROR transfer outside guest address space\n");
            return;
        }
        units[channel].fetch_add(amount, std::memory_order_relaxed);
        const auto floor = minimum_ns(channel, amount);
        if (!floor) return;
        const auto deadline = began + std::chrono::nanoseconds(floor);
        const auto before = Clock::now();
        if (before >= deadline) return;
        for (auto now = before; now < deadline && !stopped(); now = Clock::now())
            std::this_thread::sleep_until(std::min(deadline, now + std::chrono::milliseconds(2)));
        const auto waited = std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-before);
        waited_ns[channel].fetch_add(static_cast<std::uint64_t>(waited.count()), std::memory_order_relaxed);
    }

    /// Expose both the effective profile and measured counters, never an inferred speedup.
    std::string report() const
    {
        std::string text = "{\"platform\":\"ps3\",\"io\":";
        text += object([this](unsigned i){ return paced ? factors[i] : 1u; });
        text += paced ? ",\"mode\":\"paced\"" : ",\"mode\":\"bypass\"";
        if (!run_id.empty()) text += ",\"run_id\":\"" + run_id + "\"";
        text += ",\"requested\":" + object([this](unsigned i){ return factors[i]; });
        text += ",\"base_bps_seek_us\":" + object([this](unsigned i){ return base[i]; });
        text += ",\"bytes_seek_count\":" + object([this](unsigned i){ return units[i].load(); });
        text += ",\"waited_ns\":" + object([this](unsigned i){ return waited_ns[i].load(); });
        return text + "}";
    }
};

/// Share one immutable configuration and atomic telemetry across the linked RPCS3 objects.
inline Profile& profile()
{
    static Profile current;
    return current;
}

/// Initialize before guest boot, reporting invalid input without entering the emulator.
inline bool startup()
{
    return std::fprintf(stderr, "HELWORKS_IO %s\n", profile().report().c_str()) > 0
        && std::fflush(stderr) == 0;
}
}
