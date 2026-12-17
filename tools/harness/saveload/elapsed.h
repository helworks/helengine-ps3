// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <array>
#include <cstdint>
#include <cstring>

namespace ps3_elapsed {
// The private register contains the launch digest and seven BE64 words.
// Only the last bit is editable. All preceding bytes are compare conditions.
using Word = std::uint64_t;
using Record = std::array<std::uint8_t, 120>;

inline void put(Record& record, unsigned index, Word value) {
    for (unsigned i = 0; i < 8; ++i)
        record[64 + 8 * index + i] = static_cast<std::uint8_t>(value >> (56 - i * 8));
}

class Checkpoint {
    Record saved_{};
    bool dirty_ = false;
public:
    bool dirty() const { return dirty_; }

    // Only accept the observation itself or the single outstanding edit.
    bool current(Record record) const {
        if (dirty_) {
            record.back() ^= 1;
            return record == saved_;
        }
        return !std::memcmp(record.data() + 104, record.data() + 112, 8);
    }

    // Compare before both transitions. Never overwrite a concurrent change.
    template<class Stable, class Exchange>
    bool change(const Record& before, Record request, Stable stable, Exchange exchange) {
        request.back() ^= 1;
        if (before != request || !current(before)) return false;
        Word old{}, next{};
        std::memcpy(&old, before.data() + 112, sizeof(old));
        request.back() ^= 1;
        std::memcpy(&next, request.data() + 112, sizeof(next));
        if (!stable() || !exchange(old, next)) return false;
        saved_ = dirty_ ? Record{} : before;
        dirty_ = !dirty_;
        return true;
    }
};
}
