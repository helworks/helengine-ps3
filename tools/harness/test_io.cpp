// SPDX-License-Identifier: GPL-2.0-or-later
#include "helworks_io.h"
#include <iostream>

/// Exercise the host-only timing code. No console SDK or emulated media are used.
int main()
{
    if (!helworks_io::startup()) return 64;
    using Profile = helworks_io::Profile;
    auto& profile = helworks_io::profile();
    const auto started = Profile::Clock::now();
    const auto previous = started - std::chrono::seconds(10);
    const auto running = [] { return false; };
    profile.complete(Profile::bd_read, 9000, previous, running);
    profile.complete(Profile::hdd_read, 50000, previous, running);
    profile.complete(Profile::hdd_write, 40000, previous, running);
    profile.complete(Profile::hdd_write, 0, started, running);
    profile.complete(Profile::ignored, 99, started, running);
    profile.complete(Profile::bd_seek, 1, Profile::Clock::now(), running);
    const auto end = Profile::Clock::now();
    std::cout << profile.report() << '\n'
              << profile.minimum_ns(Profile::bd_read, 9000) << ' '
              << profile.minimum_ns(Profile::bd_seek, 1) << ' '
              << profile.minimum_ns(Profile::hdd_read, 50000) << ' '
              << profile.minimum_ns(Profile::hdd_write, 40000) << ' '
              << std::chrono::duration_cast<std::chrono::nanoseconds>(end - started).count() << '\n';
    // An outstanding multi-second floor must be cancellable without waiting for its deadline.
    profile.complete(Profile::hdd_write, 1ull << 32, Profile::Clock::now(), [] { return true; });
}
