#!/usr/bin/env python3
"""Install and checksum a worker runtime from this exact committed analysis tree."""

import argparse
import hashlib
import io
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile


def run(project, *args, **kwargs):
    return subprocess.run(args, cwd=project, check=True, **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--library", type=Path, action="append", default=[])
    args = parser.parse_args()
    project = Path(__file__).resolve().parent.parent
    output = args.output.resolve()
    if output.exists() or not output.parent.is_dir():
        raise ValueError("Runtime destination must be a fresh directory under an existing parent")
    if run(project, "git", "status", "--short", capture_output=True, text=True).stdout:
        raise ValueError("Commit analysis sources before sealing a worker runtime")
    revision = run(project, "git", "rev-parse", "HEAD", capture_output=True, text=True).stdout.strip()
    build = args.build.resolve(strict=True)
    run(project, "cmake", "--build", str(build), "--parallel", "1")
    with tempfile.TemporaryDirectory(prefix=f".{output.name}-", dir=output.parent) as temporary:
        runtime = Path(temporary) / "runtime"
        run(project, "cmake", "--install", str(build), "--prefix", str(runtime))
        (runtime / "lib").mkdir()
        copied = set()
        for library in args.library:
            if library.name in copied:
                raise ValueError(f"Ambiguous worker library filename {library.name}")
            copied.add(library.name)
            shutil.copy2(library, runtime / "lib" / library.name, follow_symlinks=True)
        config_files = run(project, "git", "archive", revision, "config", "scripts", capture_output=True).stdout
        with tarfile.open(fileobj=io.BytesIO(config_files)) as archive:
            archive.extractall(runtime / "project", filter="data")
        (runtime / "analysis-revision.txt").write_text(revision + "\n")
        sha_entries = []
        for path in sorted(runtime.rglob("*")):
            if path.is_file():
                with path.open("rb") as artifact:
                    checksum = hashlib.file_digest(artifact, "sha256").hexdigest()
                sha_entries.append(f"{checksum}  {path.relative_to(runtime).as_posix()}\n")
        (runtime / "manifest.sha256").write_text("".join(sha_entries))
        runtime.rename(output)


if __name__ == "__main__":
    main()
