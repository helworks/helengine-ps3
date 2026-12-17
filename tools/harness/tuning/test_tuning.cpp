#include "helworks_tuning.inc"

/// Timebase substitute for the standalone host test. No guest or renderer is initialized.
static std::uint64_t ticks = 0;

/// Permit the test to exercise rejection of a non-deterministic session.
bool emucap_rpcs3_deterministic()
{
    return std::getenv("EMUCAP_RPCS3_DETERMINISTIC") != nullptr;
}

/// Observe charges issued by the real tuning header.
void emucap_rpcs3_timebase_advance(std::uint64_t count)
{
    ticks += count;
}

/// Drive the instrumented methods and one sample boundary with explicit virtual costs.
int main()
{
    const auto main_size = helworks_tuning::budget(false, 213u << 20);
    const auto local_size = helworks_tuning::budget(true, 249u << 20);
    ticks += helworks_tuning::read_cost();
    helworks_tuning::method(0x602, 4);
    helworks_tuning::method(0x602, 0);
    helworks_tuning::draw();
    const auto rate = helworks_tuning::rate();
    helworks_tuning::flip(1, ticks, (80000000u + rate - 1) / rate);
    std::printf("%u %u %llu\n", main_size, local_size, static_cast<unsigned long long>(ticks));
}
