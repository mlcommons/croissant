"""read_test module."""

import gzip
import io
import json
import pathlib
import pickle
import tempfile
from unittest import mock

from etils import epath
import numpy as np
import pandas as pd
import pandas.testing as pd_testing
import pytest

from mlcroissant._src.core.constants import EncodingFormat
from mlcroissant._src.core.path import Path
from mlcroissant._src.operation_graph.operations.read import _get_sampling_rate
from mlcroissant._src.operation_graph.operations.read import _read_arff_file
from mlcroissant._src.operation_graph.operations.read import _reading_method
from mlcroissant._src.operation_graph.operations.read import Read
from mlcroissant._src.operation_graph.operations.read import ReadingMethod
from mlcroissant._src.structure_graph.nodes.source import Extract
from mlcroissant._src.structure_graph.nodes.source import FileProperty
from mlcroissant._src.structure_graph.nodes.source import Source
from mlcroissant._src.tests.nodes import create_test_field
from mlcroissant._src.tests.nodes import create_test_file_object
from mlcroissant._src.tests.nodes import empty_file_object
from mlcroissant._src.tests.operations import operations

# Example taken from: https://docs.scipy.org/doc/scipy-1.13.0/reference/generated/scipy.io.arff.loadarff.html
ARFF_CONTENT = """@relation foo
@attribute width  numeric
@attribute height numeric
@attribute color  {red,green,blue,yellow,black}
@data
5.0,3.25,blue
4.5,3.75,green
3.0,4.00,red
"""


def test_str_representation():
    operation = Read(
        operations=operations(),
        node=empty_file_object,
        folder=epath.Path(),
        fields=(),
    )
    assert str(operation) == "Read(file_object_name)"


def test_get_sampling_rate():
    node = create_test_file_object()
    audio_field = create_test_field(
        source=Source(field="record_set/audio", sampling_rate=3000)
    )
    assert _get_sampling_rate(node=node, fields=(audio_field,)) == 3000


def test_get_sampling_rate_with_value_error():
    node = create_test_file_object()
    audio_field_1 = create_test_field(
        source=Source(field="record_set/audio1", sampling_rate=2000)
    )
    audio_field_2 = create_test_field(
        source=Source(field="record_set/audio2", sampling_rate=3000)
    )
    with pytest.raises(
        ValueError,
        match=(
            r'Cannot read node=FileObject\(uuid="file_object_name"\). The fields use'
            " several sampling rates: {2000, 3000}"
        ),
    ):
        _get_sampling_rate(node=node, fields=(audio_field_1, audio_field_2))


def test_reading_arff():
    filepath = io.StringIO(ARFF_CONTENT)
    actual_df = _read_arff_file(filepath)
    data = [(5.0, 3.25, b"blue"), (4.5, 3.75, b"green"), (3.0, 4.0, b"red")]
    expected_df = pd.DataFrame(data, columns=["width", "height", "color"])
    pd_testing.assert_frame_equal(actual_df, expected_df)


def test_explicit_message_when_pyarrow_is_not_installed():
    with mock.patch.object(pd, "read_parquet", side_effect=ImportError):
        with tempfile.TemporaryDirectory() as folder:
            content_url = "file.parquet"
            folder = epath.Path(folder)
            # Create filepath = `folder/file.parquet`.
            filepath = folder / content_url
            file = Path(filepath=filepath, fullpath=pathlib.PurePath())
            filepath.touch()
            read = Read(
                operations=operations(),
                node=create_test_file_object(
                    encoding_formats=["application/x-parquet"], content_url=content_url
                ),
                folder=folder,
                fields=(),
            )
            with pytest.raises(
                ImportError, match=".*pip install mlcroissant\\[parquet\\].*"
            ):
                read.call([file])


def test_reading_method():
    json_field = create_test_field(
        source=Source(field="record_set/json", extract=Extract(json_path="path"))
    )
    column_field = create_test_field(
        source=Source(field="record_set/column", extract=Extract(column="column"))
    )
    content_field = create_test_field(
        source=Source(
            field="record_set/content",
            extract=Extract(file_property=FileProperty.content),
        )
    )
    lines_field = create_test_field(
        source=Source(
            field="record_set/lines",
            extract=Extract(file_property=FileProperty.lines),
        )
    )
    filename = create_test_field(
        source=Source(
            field="record_set/filename",
            extract=Extract(file_property=FileProperty.filename),
        )
    )
    assert (
        _reading_method(empty_file_object, (json_field, filename)) == ReadingMethod.JSON
    )
    assert (
        _reading_method(empty_file_object, (column_field, filename))
        == ReadingMethod.CONTENT
    )
    assert (
        _reading_method(empty_file_object, (content_field, filename))
        == ReadingMethod.CONTENT
    )
    assert (
        _reading_method(empty_file_object, (lines_field, filename))
        == ReadingMethod.LINES
    )
    assert _reading_method(empty_file_object, (filename,)) == ReadingMethod.NONE
    with pytest.raises(ValueError):
        _reading_method(empty_file_object, (content_field, lines_field))


def test_pickable():
    operation = Read(
        operations=operations(),
        node=empty_file_object,
        folder=epath.Path("/foo/bar"),
        fields=(),
    )
    operation = pickle.loads(pickle.dumps(operation))
    assert operation.folder == epath.Path("/foo/bar")


def test_read_dicom_success(tmpdir):
    pydicom = pytest.importorskip("pydicom")
    tmpdir = epath.Path(tmpdir)
    filepath = tmpdir / "file.dcm"

    # Minimal DICOM (2x2, 8-bit mono)
    pixel_array = np.array([[1, 2], [3, 4]], dtype=np.uint8)
    file_meta = pydicom.dataset.FileMetaDataset()
    file_meta.MediaStorageSOPClassUID = pydicom.uid.ExplicitVRLittleEndian
    file_meta.MediaStorageSOPInstanceUID = pydicom.uid.generate_uid()
    file_meta.TransferSyntaxUID = pydicom.uid.ExplicitVRLittleEndian

    ds = pydicom.dataset.FileDataset(
        filepath,
        {},
        file_meta=file_meta,
        preamble=b"\0" * 128,
    )
    ds.add_new(0x00280002, "US", 1)  # Samples per Pixel
    ds.add_new(0x00280004, "CS", "MONOCHROME2")  # Photometric Interpretation
    ds.add_new(0x00280010, "US", 2)  # Rows
    ds.add_new(0x00280011, "US", 2)  # Columns
    ds.add_new(0x00280100, "US", 8)  # Bits Allocated
    ds.add_new(0x00280101, "US", 8)  # Bits Stored
    ds.add_new(0x00280102, "US", 7)  # High Bit
    ds.add_new(0x00280103, "US", 0)  # Pixel Representation
    ds.PixelData = pixel_array.tobytes()
    ds.save_as(filepath)

    file_obj = create_test_file_object(encoding_formats=[EncodingFormat.DICOM])
    operation = Read(
        operations=operations(),
        node=file_obj,
        folder=tmpdir,
        fields=(),
    )
    df = operation.call(Path(filepath=filepath, fullpath=pathlib.PurePath()))
    assert len(df) == 1
    val = df.iloc[0][FileProperty.content]
    assert isinstance(val, (bytes, np.ndarray))


def test_read_dicom_missing_dependency(tmpdir, monkeypatch):
    import mlcroissant._src.operation_graph.operations.read as read_mod

    class _DummyDeps:
        @property
        def pydicom(self):  # pragma: no cover
            raise ImportError("simulated missing pydicom")

    monkeypatch.setattr(read_mod, "deps", _DummyDeps())

    with pytest.raises(ImportError, match="Missing dependency to read DICOM files"):
        read_mod._read_dicom_file(tmpdir / "does_not_matter.dcm")


@pytest.mark.parametrize("filename", ["file.csv.gz", "file"])
def test_read_gzipped_csv(tmpdir, filename):
    tmpdir = epath.Path(tmpdir)
    filepath = tmpdir / filename
    with gzip.open(filepath, "wt") as f:
        f.write("a,b\n1,2\n")
    operation = Read(
        operations=operations(),
        node=create_test_file_object(encoding_formats=[EncodingFormat.CSV]),
        folder=tmpdir,
        fields=(),
    )
    df = operation.call(Path(filepath=filepath, fullpath=pathlib.PurePath()))
    assert df["a"].tolist() == [1]
    assert df["b"].tolist() == [2]


def _write_ndjson(filepath: epath.Path, records: list[dict], gzipped: bool = False):
    content = "\n".join(json.dumps(record) for record in records) + "\n"
    if gzipped:
        with gzip.open(filepath, "wt") as f:
            f.write(content)
    else:
        filepath.write_text(content)


def _read_with_json_paths(
    folder: epath.Path, filepath: epath.Path, encoding_format, json_paths
) -> pd.DataFrame:
    fields = tuple(
        create_test_field(source=Source(extract=Extract(json_path=json_path)))
        for json_path in json_paths
    )
    operation = Read(
        operations=operations(),
        node=create_test_file_object(encoding_formats=[encoding_format]),
        folder=folder,
        fields=fields,
    )
    df = operation.call(Path(filepath=filepath, fullpath=pathlib.PurePath()))
    return df[list(json_paths)]


@pytest.mark.parametrize("gzipped", [False, True])
def test_read_fhir_ndjson(tmpdir, gzipped):
    tmpdir = epath.Path(tmpdir)
    filepath = tmpdir / "patient.ndjson"
    _write_ndjson(
        filepath,
        [
            {"resourceType": "Patient", "id": "p1", "name": [{"family": "A"}]},
            {"resourceType": "Patient", "id": "p2", "name": [{"family": "B"}]},
        ],
        gzipped=gzipped,
    )
    df = _read_with_json_paths(
        tmpdir,
        filepath,
        EncodingFormat.FHIR,
        ["$.id", "$.name[*].family", "$..family"],
    )
    assert df.to_dict("list") == {
        "$.id": ["p1", "p2"],
        "$.name[*].family": ["A", "B"],
        "$..family": ["A", "B"],
    }


def test_read_fhir_validation_with_env_var(tmpdir, monkeypatch):
    pytest.importorskip("fhir.resources")
    tmpdir = epath.Path(tmpdir)
    filepath = tmpdir / "patient.ndjson"
    _write_ndjson(filepath, [{"resourceType": "Patient", "notAField": 1}])

    # Without the env var, resources are not validated.
    monkeypatch.delenv("CROISSANT_VALIDATE_FHIR", raising=False)
    df = _read_with_json_paths(tmpdir, filepath, EncodingFormat.FHIR, ["$.notAField"])
    assert df["$.notAField"].tolist() == [1]

    # With the env var, invalid resources raise.
    monkeypatch.setenv("CROISSANT_VALIDATE_FHIR", "1")
    with pytest.raises(ValueError, match="notAField"):
        _read_with_json_paths(tmpdir, filepath, EncodingFormat.FHIR, ["$.notAField"])


def test_read_json_still_uses_jsonpath_rw(tmpdir):
    # application/json keeps parse_json_content (jsonpath_rw) semantics.
    tmpdir = epath.Path(tmpdir)
    filepath = tmpdir / "file.json"
    filepath.write_text(json.dumps({"a-b": 1, "x": {"y": [3]}}))
    df = _read_with_json_paths(
        tmpdir, filepath, EncodingFormat.JSON, ["$['a-b']", "$.x.y"]
    )
    # Unlike the FHIR reader, single-item lists are not unwrapped.
    assert df.to_dict("list") == {"$['a-b']": [1], "$.x.y": [[3]]}
