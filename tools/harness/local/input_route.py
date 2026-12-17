"""Non-destructive editing of frame-aligned input routes for the PS3 development player."""
from bisect import bisect_left
from dataclasses import dataclass, replace

BUTTONS = ('cross', 'circle', 'square', 'triangle', 'l1', 'r1', 'l2', 'r2',
           'select', 'start', 'l3', 'r3', 'up', 'right', 'down', 'left')


def require(test, message):
    """Reject invalid requests before sending them to the frozen player."""
    if not test:
        raise ValueError(message)


@dataclass(frozen=True)
class Move:
    """Hold a chord at the beginning of a segment, then advance with the pad released."""

    count: int
    chord: tuple = ()
    hold: int = 0
    phase: str = ''
    set_tick: int | None = None

    def __post_init__(self):
        """Keep each move expressible in one synchronous tap or step."""
        require(type(self.count) is int and 1 <= self.count <= 5000, 'expected 1..5000 frames')
        require(type(self.hold) is int and 0 <= self.hold <= self.count, 'invalid press duration')
        require(type(self.chord) is tuple and bool(self.chord) == bool(self.hold)
                and len(self.chord) == len(set(self.chord)) <= 16
                and all(key in BUTTONS for key in self.chord), 'unknown or duplicate PS3 button')
        require(self.phase in ('', 'menu', 'scene'), 'unknown binding')
        if self.set_tick is not None:
            require(type(self.set_tick) is int and 0 <= self.set_tick <= 0xffffffff
                    and self.count == 1 and not self.hold and self.phase == 'scene',
                    'Tick edit requires a single idle Code update and uint32')

    def slice(self, start, end):
        """Cut through a press without moving the original release into the wrong frame."""
        require(0 <= start < end <= self.count, 'empty or invalid slice')
        held = max(0, min(self.hold, end) - start)
        return Move(end - start, self.chord if held else (), held,
                    self.phase if end == self.count else '', self.set_tick)


@dataclass(frozen=True)
class Point:
    """Associate a segment with a frozen observation at its right edge."""

    frame: int
    move: Move
    evidence: dict


@dataclass(frozen=True)
class Route:
    """An immutable branch retains its future when the user moves the cursor."""

    variant: str
    points: tuple = ()

    @property
    def end(self):
        """Return the last recorded flip, or zero before first execution."""
        return self.points[-1].frame if self.points else 0

    def interval(self, start, end):
        """Yield sliced moves and expected observations, including partial taps."""
        require(0 <= start <= end <= self.end, 'seek outside branch')
        if start == end:
            return
        for point in self.points:
            left = point.frame - point.move.count
            if point.frame <= start:
                continue
            if left >= end:
                break
            move = point.move.slice(max(0, start-left), min(end, point.frame)-left)
            yield move, point.evidence if point.frame <= end else None

    def observation(self, frame):
        """Read only recorded evidence, never interpolate a missing frame."""
        index = bisect_left(self.points, frame, key=lambda point: point.frame)
        require(index < len(self.points) and self.points[index].frame == frame
                and self.points[index].evidence is not None, 'frame not sampled on this branch')
        return self.points[index].evidence

    def branch(self, frame, move, evidence):
        """Preserve a partial press when forking at a previously unobserved flip."""
        if frame == self.end:
            return replace(self, points=self.points + (Point(frame + move.count, move, evidence),))
        history = []
        for part, expected in self.interval(0, frame):
            edge = (history[-1].frame if history else 0) + part.count
            history.append(Point(edge, part, expected))
        return replace(self, points=tuple(history) + (Point(frame + move.count, move, evidence),))
