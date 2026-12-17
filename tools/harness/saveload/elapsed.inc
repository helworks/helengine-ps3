// SPDX-License-Identifier: GPL-2.0-or-later
// Private Rpcs3Backend members. The producer service waits for the main
// thread, so Kill and the operation cannot run concurrently. Do not retain
// an RSX pointer or a guest address across calls.
ps3_elapsed::Checkpoint elapsed_;

bool access_elapsed(ps3_elapsed::Record& packet, bool writing) {
    if (content_ != "/home/helena/dev/helworks-emu/games/ps3/menu/helengine_ps3.self" ||
        !emucap_rpcs3_deterministic() || !pause_generation_ || !halted_rsx_) return false;
    auto stable = [&] {
        return !g_boot.cancelled() && Emu.IsPaused() && g_pause.is_quiescent(pause_generation_) &&
            halted_rsx_ == rsx::get_current_renderer() && halted_rsx_->external_interrupt_ack &&
            !halted_rsx_->is_stopped();
    };
    cube_probe::Event event{};
    const char* launch = std::getenv("EMUCAP_LAUNCH_ID");
    if (!stable() || !launch || !*launch || !g_cube_probe.snapshot(event)) return false;
    const auto& sample = event.sample;
    const auto address = static_cast<u32>(sample.core + 0x210);
    const auto flags = vm::get_addr_flags(address).second;
    if (!cube_probe::pointer(sample.core) || sample.core > 0xbffffde8 ||
        (flags & (vm::page_fault_notification | vm::page_executable)) ||
        !vm::check_addr(address, vm::page_readable | vm::page_writable, 8) ||
        !vm::check_addr(0x10032688, vm::page_readable, 8)) return false;
    // Require shared writable aliases of the same backing page. Never
    // bypass the access protection of a GPU-owned guest view.
    const auto base = reinterpret_cast<std::uintptr_t>(vm::g_base_addr);
    const auto mirror = reinterpret_cast<std::uintptr_t>(vm::g_sudo_addr);
    if (!base || mirror != base + (1ull << 32)) return false;
    std::ifstream maps("/proc/self/maps");
    ps3_census::Region views[2]{};
    std::string line;
    while (std::getline(maps, line)) {
        ps3_census::Region v{};
        if (std::sscanf(line.c_str(), "%llx-%llx %4s %llx %x:%x %llu",
                &v.first, &v.end, v.mode, &v.offset, &v.major_id, &v.minor_id, &v.inode) != 7)
            return false;
        for (unsigned i = 0; i < 2; ++i) {
            const auto host = (i ? mirror : base) + address;
            if (v.first <= host && v.end >= host + 8) {
                if (std::strcmp(v.mode, "rw-s") || !v.inode) return false;
                views[i] = v;
                views[i].offset += host - v.first;
            }
        }
    }
    if (!maps.eof() || maps.bad() || !views[0].inode ||
        views[0].inode != views[1].inode || views[0].major_id != views[1].major_id ||
        views[0].minor_id != views[1].minor_id || views[0].offset != views[1].offset) return false;
    const auto digest = emucap_producer::sha256_hex(
        reinterpret_cast<const uint8_t*>(launch), std::strlen(launch));
    if (digest.size() != 64) return false;
    const auto frame = g_flips.load();
    const auto ticks = emucap_rpcs3_timebase();
    ps3_elapsed::Record now{};
    std::memcpy(now.data(), digest.data(), digest.size());
    ps3_elapsed::put(now, 0, pause_generation_);
    ps3_elapsed::put(now, 1, frame);
    ps3_elapsed::put(now, 2, ticks);
    ps3_elapsed::put(now, 3, event.serial);
    ps3_elapsed::put(now, 4, address);
    ps3_elapsed::put(now, 5, sample.loaded);
    auto* word = reinterpret_cast<ps3_elapsed::Word*>(vm::g_base_addr + address);
    static_assert(__atomic_always_lock_free(sizeof(*word), nullptr));
    const auto current = __atomic_load_n(word, __ATOMIC_SEQ_CST);
    std::memcpy(now.data() + 112, &current, sizeof(current));
    auto unchanged = [&] {
        std::uint64_t core = 0;
        for (unsigned i = 0; i < 8; ++i)
            core = (core << 8) | vm::g_sudo_addr[0x10032688 + i];
        return stable() && sample.core == core && frame == g_flips.load() &&
            ticks == emucap_rpcs3_timebase() && vm::get_addr_flags(address).second == flags &&
            !std::memcmp(vm::g_sudo_addr + address, &current, sizeof(current));
    };
    if (!writing) {
        if (!elapsed_.current(now) || !unchanged()) return false;
        packet = now;
        return true;
    }
    return elapsed_.change(now, packet, unchanged, [word](auto old, auto next) {
        return __atomic_compare_exchange_n(word, &old, next, false, __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST);
    });
}

bool transfer_elapsed(uint64_t offset, uint8_t* output, const uint8_t* input, size_t length) {
    using Record = ps3_elapsed::Record;
    if (offset || length != sizeof(Record)) return false;
    auto packet = std::make_shared<Record>();
    if (input) std::memcpy(packet->data(), input, length);
    on_main_thread([this, packet, writing = input != nullptr] {
        if (!access_elapsed(*packet, writing))
            throw std::runtime_error("elapsed checkpoint preconditions failed");
    });
    if (output) std::memcpy(output, packet->data(), length);
    return true;
}
