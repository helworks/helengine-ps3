// SPDX-License-Identifier: GPL-2.0-or-later
#include "elapsed.h"
#include <cassert>

int main() {
    using namespace ps3_elapsed;
    Checkpoint checkpoint;
    Record saved{};
    put(saved, 0, 4);
    put(saved, 1, 260);
    put(saved, 2, 346666667);
    put(saved, 3, 7);
    put(saved, 4, 0x10040008);
    put(saved, 5, 0x3f91111111111111);
    put(saved, 6, 0x3f91111111111111);
    assert(saved[72 + 6] == 1 && saved[72 + 7] == 4);
    Record edited = saved;
    edited.back() ^= 1;
    Word guest{};
    std::memcpy(&guest, saved.data() + 112, sizeof(guest));
    const Word initial = guest;
    unsigned attempts = 0;
    auto exchange = [&](Word old, Word next) {
        ++attempts;
        if (guest != old) return false;
        guest = next;
        return true;
    };
    auto stable = [] { return true; };
    auto cancelled = [] { return false; };
    assert(checkpoint.current(saved) && !checkpoint.current(edited));
    assert(!checkpoint.change(saved, edited, cancelled, exchange));
    for (unsigned i = 0; i < 120; ++i) {
        Record wrong = edited;
        wrong[i] ^= 2;
        assert(!checkpoint.change(saved, wrong, stable, exchange));
    }
    assert(!attempts && !checkpoint.dirty() && guest == initial);
    for (unsigned i = 0; i < 2; ++i) {
        assert(checkpoint.change(saved, edited, stable, exchange));
        assert(checkpoint.dirty() && guest != initial);
        assert(checkpoint.current(edited) && !checkpoint.current(saved));
        assert(!checkpoint.change(edited, edited, stable, exchange));
        assert(!checkpoint.change(edited, saved, cancelled, exchange));
        Record stale = edited;
        stale[71]++;
        assert(!checkpoint.current(stale));
        const auto changed = guest;
        guest = 0;
        assert(!checkpoint.change(edited, saved, stable, exchange));
        assert(checkpoint.dirty() && !guest);
        guest = changed;
        assert(checkpoint.change(edited, saved, stable, exchange));
        assert(!checkpoint.dirty() && guest == initial);
    }
    assert(attempts == 6);
}
