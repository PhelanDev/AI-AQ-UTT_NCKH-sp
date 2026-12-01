"""Stage model bundles beside their targets and publish only after validation."""

import os
import tempfile
from pathlib import Path


class StagedArtifacts:
    def __init__(self, targets):
        self.targets = {name: Path(path) for name, path in targets.items()}
        self.paths = {}
        for name, target in self.targets.items():
            target.parent.mkdir(parents=True, exist_ok=True)
            descriptor, path = tempfile.mkstemp(
                prefix=f".{target.stem}.candidate-", suffix=target.suffix,
                dir=target.parent,
            )
            os.close(descriptor)
            self.paths[name] = Path(path)

    def publish_after(self, validate):
        validate()
        missing = [str(path) for path in self.paths.values() if not path.is_file()]
        if missing:
            raise FileNotFoundError(f"Staged artifact(s) missing: {missing}")
        for name, target in self.targets.items():
            os.replace(self.paths[name], target)

    def cleanup(self):
        for path in self.paths.values():
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.cleanup()
