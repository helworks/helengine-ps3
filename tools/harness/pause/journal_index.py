import free_review as original
from free_review import check


class Journal(original.Journal):
    """/// Keep command coordinates and sample brackets while consuming the full raw transport."""

    def __init__(self, stream):
        """/// Preserve offsets of commands without duplicating the VM payload in memory."""
        super().__init__(stream)
        self.calls = []
        self.samples = []
        self.phase = None

    def call(self, name, args=None, *, failed=False):
        """/// Revalidate RPC pairs and record the host boundaries of each operation."""
        start = self.peek()['ns']
        reply = super().call(name,args,failed=failed)
        row = dict(name=name, phase=self.phase, begin=start, end=self.ns, failed=failed)
        if name not in ('get_state','read_memory'):
            row.update(frame=reply.get('frame'), state=reply.get('state'))
            if name=='step':
                row['count'] = args['count']
            self.calls.append(row)
        if name=='stop':
            check(reply['processes']['emulator']['after']=='exited','RPCS3 not stopped')
        return reply

    def pop(self, kind):
        """/// Match each marker to its first status and the response closing its sweep."""
        previous = self.ns
        row = super().pop(kind)
        if kind=='sample':
            first = self.calls[-2]
            check(first['name']==self.calls[-1]['name']=='status','unbracketed sweep')
            self.samples.append(dict(prior=self.calls[-3]['end'],start=first['begin'],end=previous,note=self.ns))
        return row
