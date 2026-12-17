"""Frames collector. The launcher owns process isolation and the continuous recorder."""
from census import verify
from pause_collect import PHASES, check, emit, entry, file_digest, refusal, same, state, sweep, v

MODES = ("A1", "B1", "B2", "A2")
FILES = ("owner.json", "route.jsonl", "clock.log", "guest.tty", "runtime.json",
         "marks.json", "coverage.json")
INVALID = {0: "step count must be at least 1", -1: "invalid value: integer `-1`, expected u64",
           10**9: "count 1000000000 exceeds the synchronous limit 5000"}


def invalid(count, reply):
    """Only accept the contract's count errors, never an unrelated RPC failure."""
    detail = reply.get("error", reply) if isinstance(reply, dict) else reply
    if count == 0:
        check(isinstance(detail, dict) and detail.get("code") == "bad_params", "zero count error")
    message = detail.get("message") if isinstance(detail, dict) else detail
    check(isinstance(message, str) and INVALID[count] in message, "unexpected count rejection")


def route(call, owner, mode, take, bind, hold, now):
    """Drive one branch and, on A2, all three landmarks without any extra presentation step."""
    check(mode in MODES, "unknown branch")
    frame = 0

    def frozen():
        """Require the same stopped frame, generation, PID and build."""
        check(state(call("status", {}), owner) == (frame, "frozen"), "unexpected frozen frame")

    def step(n):
        """Bracket each request by status and check every count reported by RPCS3."""
        nonlocal frame
        frozen()
        rejected = n in INVALID
        reply = call("step", {"count":n}, rejection=rejected)
        if rejected:
            frozen()
            invalid(n, reply)
            return
        expected = dict(status="completed", unit="frames", state="frozen", was_running=False,
                        frame_before=frame, requested=n, count=n, completed=n, frame=frame+n)
        check(n > 0 and all(same(reply[k], value) for k,value in expected.items()), "step mismatch")
        frame += n
        frozen()

    def sample(phase, count):
        """Separate complete reads on the same frame by at least one host second."""
        for i in range(count):
            if i:
                hold(1)
            take(phase, frame)

    def running(phase):
        """Require free progress and a rejected step that leaves the guest running."""
        nonlocal frame
        resumed = call("resume", {})
        check(resumed["status"] == "completed" and resumed["state"] == "running"
              and type(resumed["frame"]) is int and resumed["frame"] >= frame, "resume")
        frame = resumed["frame"]
        deadline = now()+45_000_000_000
        advances = 0
        while advances < 3:
            hold(0.02)
            current, status = state(call("status", {}), owner)
            check(status=="running" and current >= frame and now()<=deadline, "running progress")
            advances += current > frame
            frame = current
        error = call("step", {"count":1}, rejection=True)
        current, status = state(call("status", {}), owner)
        refusal(error)
        check(status=="running" and current>=frame, "rejection disturbed running guest")
        paused = call("pause", {})
        check(paused["status"]=="completed" and paused["state"]=="frozen"
              and type(paused["frame"]) is int and paused["frame"]>=current, "pause")
        frame = paused["frame"]
        sample(phase, 2)

    step(1)
    bind(owner[1])
    sample("boot", 1)
    for n in ([1]*10 if mode.startswith("A") else [10]):
        step(n)
    sample("boot", 1)
    if mode != "A2":
        return
    for phase, target in zip(PHASES, (11,125,300), strict=True):
        if phase=="scene":
            for _ in range(2):
                frozen()
                call("tap", dict(buttons=["cross"], press_frames=4, after_frames=30))
                frame += 34
                frozen()
        if phase!="boot":
            check(frame<target, "navigation overshoot")
            step(target-frame)
            sample(phase, 1)
        for n in (1,2,10,60):
            step(n)
            sample(phase, 3 if n==1 else 2)
        if phase=="scene":
            step(600)
            sample(phase, 2)
            for n in INVALID:
                hold(1)
                step(n)
                sample(phase, 1)
        running(phase)
    hold(1)
    for _ in range(12):
        step(1)
        hold(0.55)
    step(30)
    sample("scene", 1)
    hold(1)


def collect(call, owner, folder, digest, hold, now, rec, mode):
    """Archive each verified R6 transaction before reusing its constrained wire label."""
    entry(call, owner, folder, digest)
    marks, scans = [], []
    prior = None

    def take(phase, frame):
        """Preserve CPU, non-video VM and readable local video backing at one halt."""
        nonlocal prior
        dest = folder/f"s{len(marks):02d}"
        dest.mkdir(mode=0o700)
        (dest/"vm-video").mkdir(mode=0o700)
        identity = dict(phase=phase, index=0, frame=frame)
        start = rec.mark()
        facts = sweep(call, owner, folder, phase, 0, frame, verify)
        end = rec.mark()
        check(start<end and (not marks or start>marks[-1]["endNs"]), "capture timing")
        emit(folder, "sample", **identity)
        for name in filenames(phase):
            (folder/name).rename(dest/name)
        record = v.read(dest/f"{phase}-0.json")
        current = dict(frame=frame, cpu=record["before"], vm=record["sha256"],
                       video=facts["videoSha256"], guest=record["first"]["guest_time"])
        if prior and prior["frame"]==frame:
            check(same(prior, current), "guest changed while frozen")
        prior = current
        marks.append(dict(**identity, startNs=start, endNs=end))
        scans.append(dict(**identity, coverage=facts))

    route(call, owner, mode, take, rec.bind, hold, now)
    v.write(folder/"marks.json", marks)
    v.write(folder/"coverage.json", scans)


def filenames(phase):
    """Use a fresh sample directory for each fixed R6 video label."""
    check(phase in PHASES, "phase")
    return (f"{phase}-0.json", f"{phase}-0.bin", f"vm-video/{phase}-0.bin")


def seal(folder, mode):
    """Bind all per-generation files after the terminal MCP acknowledgement."""
    marks = v.read(folder/"marks.json")
    check(mode in MODES and len(marks)==(43 if mode=="A2" else 2), "incomplete branch")
    names = list(FILES)
    for i,mark in enumerate(marks):
        names.extend(f"s{i:02d}/{name}" for name in filenames(mark["phase"]))
    check(all((folder/name).is_file() and not (folder/name).is_symlink() for name in names),
          "missing evidence")
    v.write(folder/"hashes.json", {name:file_digest(folder/name) for name in names})
