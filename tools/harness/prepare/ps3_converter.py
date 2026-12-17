"""Configure the shared persistent C# compiler for the PS3 target."""
from importlib.util import module_from_spec, spec_from_file_location
import subprocess
import threading

from stage import REPO

HOT = REPO.parent/'helengine-ps1/tools/harness/ps1-code/iteration/hot_codegen/client.py'
spec = spec_from_file_location('shared_hot_codegen', HOT)
client = module_from_spec(spec)
spec.loader.exec_module(client)


class PS3Converter(client.HotConverter):
    """Start the published converter using the PS3 profile and big-endian code generation."""

    def _start(self):
        """Keep diagnostic output separate from the line-based request stream."""
        args = ['dotnet', self.dll, self.tool, '--gameplay-runtime', self.templates,
                '--cpp', '--project', self.project, '--feature-catalog', self.catalog,
                '--platform', 'ps3', '--language', 'cpp', '--endianness', 'big']
        for option in self.options:
            args.extend(['--set', option])
        with self.log.open('wb') as log:
            self.process = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=log, env=self.env, cwd=self.project.parent)
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()
