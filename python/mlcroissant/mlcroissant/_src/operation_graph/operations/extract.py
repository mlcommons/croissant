"""Extract operation module."""

import dataclasses
import gzip
import logging
import os
import shutil
import tarfile
import tempfile
import zipfile

from etils import epath

from mlcroissant._src.core.constants import EncodingFormat
from mlcroissant._src.core.constants import EXTRACT_PATH
from mlcroissant._src.core.path import get_fullpath
from mlcroissant._src.core.path import Path
from mlcroissant._src.operation_graph.base_operation import Operation
from mlcroissant._src.operation_graph.operations.download import get_hash
from mlcroissant._src.structure_graph.nodes.file_object import FileObject


def should_extract(encoding_formats: list[str] | None) -> bool:
    """Whether the encoding format should be extracted (zip or tar)."""
    if not encoding_formats:
        return False
    return (
        EncodingFormat.TAR in encoding_formats or EncodingFormat.ZIP in encoding_formats
    )


def is_gzip(file: epath.Path) -> bool:
    """Whether the given file is GZIP compressed by examining its magic number."""
    with file.open("rb") as f:
        return f.read(2) == b"\x1f\x8b"


def _extract_file(source: epath.Path, target: epath.Path) -> None:
    """Extracts the `source` file to `target`."""
    if zipfile.is_zipfile(source):
        with zipfile.ZipFile(source) as zip:
            zip.extractall(target)
    elif tarfile.is_tarfile(source):
        with tarfile.open(source) as tar:
            if hasattr(tarfile, "data_filter"):
                tar.extractall(target, filter="data")
            else:
                target_dir = target.resolve()
                for member in tar.getmembers():
                    member_path = (target_dir / member.name).resolve()
                    if not member_path.is_relative_to(target_dir):
                        raise ValueError(
                            f"Attempted path traversal in tar file: {member.name}"
                        )
                    if member.issym() or member.islnk():
                        raise ValueError(
                            "Links are not supported in tar files without data filter:"
                            f" {member.name}"
                        )
                tar.extractall(target)
    elif is_gzip(source):
        target.mkdir(parents=True, exist_ok=True)
        with gzip.open(source, "rb") as f_in:
            with open(target / source.stem, "wb") as f_out:
                shutil.copyfileobj(f_in, f_out)
    else:
        raise ValueError(f"Unsupported compression method for file: {source}")


def _extract_atomically(source: epath.Path, target: epath.Path) -> None:
    """Extracts `source` so that `target` only exists once extraction succeeded."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=os.fspath(target.parent)) as tmp:
        staging = epath.Path(tmp) / target.name
        staging.mkdir()
        _extract_file(source, staging)
        try:
            os.replace(staging, target)
        except OSError:
            if not target.exists():
                raise


@dataclasses.dataclass(frozen=True, repr=False)
class Extract(Operation):
    """Extracts tar/zip and yields the extract Path."""

    node: FileObject

    def call(self, archive_file: Path) -> Path:
        """See class' docstring."""
        url = self.node.content_url
        assert url, "Content of URL for this node is None"
        hashed_url = get_hash(url)
        extract_dir = EXTRACT_PATH / hashed_url
        if not extract_dir.exists():
            _extract_atomically(archive_file.filepath, extract_dir)
        logging.info(
            "Found directory where data is extracted: %s", os.fspath(extract_dir)
        )
        return Path(
            filepath=extract_dir,
            fullpath=get_fullpath(extract_dir, EXTRACT_PATH),
        )
