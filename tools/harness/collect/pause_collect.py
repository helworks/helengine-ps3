"""One RPCS3 generation. The private launcher owns the MCP process and recorder."""
import os
import re

from free_pause import (FILES, PHASES, check, digest as file_digest, emit, mirror, p,
                        partial, refusal, same, state, threading, transport, v, vm)

# Each sealed archive covers the whole transport, including the final stop.
VIDEO = ("master.mkv", "capture.json", "capture.log", "capture-progress.txt")
BACKING = tuple(f"vm-video/{phase}-{i}.bin" for phase in PHASES for i in range(8))
FULL = FILES + VIDEO + BACKING + ("marks.json", "coverage.json", "runtime.json")
METADATA = ("owner.json", "route.jsonl", "clock.log", "guest.tty", "census.json", "runtime.json")


def entry(call, owner, folder, digest):
    """Bind the launcher's pinned binary and generation to the pre-instruction stop."""
    check(re.fullmatch(r"ps3vm-[0-9a-f]{12}@rpcs3-2d103407f871", owner[2])
          and re.fullmatch(r"[0-9a-f]{64}", digest)
          and digest == os.environ["PS3_PROBE_SHA256"], "wrong R6 executable")
    v.write(folder/"owner.json", dict(owner=owner, executable=digest, content=p.SELF))
    initial = call("status", {})
    check(state(initial, owner) == (0, "frozen") and initial["boundary"] == "pre_first_instruction"
          and initial["guest_time"]["ticks80MHz"] == 0 and not initial.get("ppu_phase_r4")
          and not initial.get("ppu_observation"), "entry")
    return initial


def navigate(call, owner, phase, frame, target):
    """Reach each title landmark exactly. Never skip an overshot landmark."""
    if phase == "scene":
        for _ in range(2):
            call("tap", dict(buttons=["cross"], press_frames=4, after_frames=30))
            frame += 34
            check(state(call("status", {}), owner) == (frame, "frozen"), "Cross progression")
    check(frame < target, "navigation overshoot")
    ack = call("step", dict(count=target-frame))
    check(ack["status"] == "completed" and ack["state"] == "frozen" and ack["unit"] == "frames"
          and ack["was_running"] is False and
          same([ack["frame_before"], ack["completed"], ack["frame"]], [frame, target-frame, target]),
          "navigation")


def census(call, owner, folder, digest, hold, now):
    """Inspect page metadata twice at each landmark. Never issue a memory read."""
    from census import verify
    initial = entry(call, owner, folder, digest)
    pairs = []
    frame = 0
    for phase, target in zip(("entry", *PHASES), (0, 1, 125, 260), strict=True):
        if target:
            navigate(call, owner, phase, frame, target)
        before = call("status", {}) if target else initial
        after = call("status", {})
        check(state(before, owner) == state(after, owner) == (target, "frozen"), "census boundary")
        pairs.append((phase, target, before, after))
        frame = target
    # Preserve the four pairs in route.jsonl even when the proposed read plan is unsafe.
    # RPCS3 has no acquired PPU pause epoch at the pre-instruction launch barrier.
    # Keep the identity sample but never count it as a memory observation.
    scans = [dict(phase=phase, frame=target, coverage=verify(before, after) if target else None)
             for phase, target, before, after in pairs]
    v.write(folder/"census.json", scans)


def session(call, owner, take, wait, now):
    """Preserve R4 journal order and leave a moving interval between the two resumes."""
    def transition(name, before):
        """Validate each pause and resume acknowledgement against the preceding frame."""
        ack = call(name, {})
        frame = ack["frame"]
        check(ack["status"] == "completed" and ack["state"] == ("running" if name=="resume" else "frozen")
              and type(frame) is int and frame >= before, "bad "+name+" acknowledgement")
        return frame

    def running(before, *, moving=False):
        """Count distinct guest advances and bound the host wait for a moving image."""
        frame = transition("resume", before)
        start = now()
        count = 0
        while True:
            wait(0.02)
            new, mode = state(call("status", {}), owner)
            check(mode == "running" and new >= frame, "running status")
            count += new > frame
            frame = new
            elapsed = now()-start
            check(0 <= elapsed <= 45_000_000_000, "host progress deadline")
            if moving:
                if count >= 15 and elapsed >= 2_500_000_000:
                    return frame
            elif count >= 3:
                return frame

    frame = 0
    # Two real-time runs and 68 input frames precede the last navigation command.
    for phase, target in zip(PHASES, (1, 125, 420), strict=True):
        navigate(call, owner, phase, frame, target)
        take(phase, 0, target)
        frozen = transition("pause", running(target))
        for i in range(1, 6):
            if i > 1:
                wait(1)
            take(phase, i, frozen)
        check(transition("pause", frozen) == frozen, "pause drift")
        take(phase, 6, frozen)
        after = running(frozen, moving=True)
        end = transition("pause", running(after))
        take(phase, 7, end)
        before = running(end)
        error = call("step", {"count": 1}, rejection=True)
        frame, mode = state(call("status", {}), owner)
        refusal(error)
        check(frame >= before and mode == "running", "refused step disturbed guest")
        frame = transition("pause", frame)
        check(state(call("status", {}), owner) == (frame, "frozen"), "recovery pause")


def sweep(call, owner, folder, phase, index, frame, verify):
    """Reject unsafe pages before get_state or any guest read, using the same status as capture."""
    from video import arm, verify as verify_video
    label = f"{phase}-{index}"
    statuses = []

    def guarded(name, args):
        """Request the readable video backing on precisely the closing status of this sweep."""
        if name == "status" and statuses:
            check(len(statuses) == 1, "unexpected status during sweep")
            arm(folder, label, statuses[0])
        reply = call(name, args)
        if name == "status":
            check(reply.get("connected") is True and not reply.get("error"),
                  "status unavailable during sweep: " + str(reply.get("error_kind")))
            check(state(reply, owner) == (frame, "frozen"), "sweep boundary")
            if not statuses:
                check("vm_video" not in reply, "unsolicited video export")
                verify(reply, reply)
            statuses.append(reply)
        return reply

    with (folder/(label+".bin")).open("xb") as stream:
        record = vm.capture(guarded, owner, stream, scene=phase=="scene")
    check(len(statuses)==2 and "vm_video" in record["last"], "missing video export")
    coverage = verify_video(folder, label, record["first"], record["last"])
    check(coverage["plannedBytes"] == (folder/(label+".bin")).stat().st_size,
          "census and actual VM byte counts differ")
    v.write(folder/(label+".json"), record)
    return coverage


def collect(call, owner, folder, digest, hold, now, rec):
    """Associate each RAM interval with the launcher's continuous monotonic video clock."""
    from census import verify
    entry(call, owner, folder, digest)
    marks, scans = [], []

    def take(phase, index, frame):
        """Keep the existing sample marker in the journal and times in a separate file."""
        if phase == "boot" and index == 0:
            check(frame == 1, "first game surface boundary")
            rec.bind(owner[1])
        identity = dict(phase=phase, index=index, frame=frame)
        start = rec.mark()
        coverage = sweep(call, owner, folder, phase, index, frame, verify)
        end = rec.mark()
        check(start < end and (not marks or marks[-1]["endNs"] < start), "video clock")
        emit(folder, "sample", **identity)
        marks.append(dict(**identity, startNs=start, endNs=end))
        scans.append(dict(**identity, coverage=coverage))

    session(call, owner, take, hold, now)
    hold(1)
    v.write(folder/"marks.json", marks)
    v.write(folder/"coverage.json", scans)


def seal(folder, *, census=False):
    """Hash complete private evidence after the terminal reply and video trailer."""
    names = METADATA if census else FULL
    check(all((folder/name).is_file() and not (folder/name).is_symlink() for name in names),
          "missing or linked evidence")
    v.write(folder/"hashes.json", {name:file_digest(folder/name) for name in names})
