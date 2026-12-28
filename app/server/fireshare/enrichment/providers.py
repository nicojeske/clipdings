"""Provider interface: one Adapter per vendor per step."""
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class StepInput:
    video_id: str
    media_path: Path                                   # the served file; times are source seconds
    prerequisites: dict = field(default_factory=dict)  # step name -> normalised output
    prompt_version: str = None  # set by an adapter's run when it used another than its `prompt_version`


class Adapter:
    provider = ''
    model = ''
    prompt_version = '1'

    @property
    def current_versions(self):
        """The prompt versions a done step may have without being stale."""
        return (self.prompt_version,)

    def run(self, inp):
        """Return (raw_response, output). raw is str/bytes/JSON-able; output is JSON-able."""
        raise NotImplementedError
