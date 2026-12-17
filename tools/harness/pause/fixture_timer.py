import test_free_review as old


class Recorder(old.Timer):
    """/// Advance only a synthetic monotonic clock, including a slow simulated RPCS3 poll."""

    def bind(self,pid):
        """/// Check the owner before the first observation."""
        assert pid==old.OWNER[1]

    def mark(self):
        """/// Return a time in the same domain as begin/ack pairs."""
        return self.now()

    def wait(self,seconds):
        """/// Keep every measured motion window above the declared two and a half seconds."""
        super().wait(.17 if seconds==.02 else seconds)
