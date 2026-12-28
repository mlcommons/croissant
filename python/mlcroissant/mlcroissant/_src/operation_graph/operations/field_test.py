"""field_test module."""

import io
import tempfile
from unittest import mock

from etils import epath
import numpy as np
import pandas as pd
from PIL import Image
import pytest

from mlcroissant._src.core.constants import DataType
from mlcroissant._src.core.context import Context
from mlcroissant._src.core.context import CroissantVersion
from mlcroissant._src.operation_graph.base_operation import Operations
from mlcroissant._src.operation_graph.operations import field
from mlcroissant._src.operation_graph.operations import ReadFields
from mlcroissant._src.structure_graph.nodes.field import Field
from mlcroissant._src.structure_graph.nodes.file_object import FileObject
from mlcroissant._src.structure_graph.nodes.metadata import Metadata
from mlcroissant._src.structure_graph.nodes.record_set import RecordSet
from mlcroissant._src.structure_graph.nodes.source import Extract
from mlcroissant._src.structure_graph.nodes.source import FileProperty
from mlcroissant._src.structure_graph.nodes.source import Source
from mlcroissant._src.structure_graph.nodes.source import Transform
from mlcroissant._src.tests.nodes import empty_record_set
from mlcroissant._src.tests.operations import operations
from mlcroissant._src.tests.versions import parametrize_conforms_to


def test_str_representation():
    operation = field.ReadFields(operations=operations(), node=empty_record_set)
    assert str(operation) == "ReadFields(record_set_name)"


@parametrize_conforms_to()
@pytest.mark.parametrize(
    ["value", "data_type", "expected"],
    [
        [b"iambytes", bytes, b"iambytes"],
        ["iamstring", bytes, b"iamstring"],
        [8, bytes, b"8"],
        [1, float, 1.0],
        ["1", float, 1.0],
        [1.0, float, 1.0],
        ["2024-12-10", pd.Timestamp, pd.Timestamp("2024-12-10")],
    ],
)
def test_cast_value(conforms_to, value, data_type, expected):
    ctx = Context(conforms_to=conforms_to)
    assert field._cast_value(ctx, value, data_type) == expected


@parametrize_conforms_to()
@pytest.mark.parametrize(
    ["value", "data_type"],
    [
        [np.nan, bool],
        [np.nan, bytes],
        [np.nan, pd.Timestamp],
        [np.nan, float],
        [np.nan, int],
    ],
)
def test_cast_value_nan(conforms_to, value, data_type):
    ctx = Context(conforms_to=conforms_to)
    assert np.isnan(field._cast_value(ctx, value, data_type))


@parametrize_conforms_to()
@mock.patch.object(Image, "open", return_value="opened_image")
def test_cast_value_image(open_mock, conforms_to):
    ctx = Context(conforms_to=conforms_to)
    expected = field._cast_value(ctx, b"PNG...Some image...", DataType.IMAGE_OBJECT)
    open_mock.assert_called_once()
    assert expected == "opened_image"


def test_readfield_with_subfields():
    with tempfile.TemporaryDirectory() as tempdir:
        csv_file = epath.Path(tempdir, "dummy_csv.csv")
        with csv_file.open("w") as f:
            f.write("latitude,longitude,names,surnames\n")
            f.write("1,1,Anna-Maria,Rossi-Bianchi\n")
            f.write("2,2,Giulia,Ferrari\n")
            f.write("1,3,,\n")
        # Nodes to define metadata.
        distribution = [
            FileObject(
                name="file",
                id="file_id",
                content_url=csv_file,
                sha256="None",
                encoding_formats=["text/csv"],
            )
        ]
        fields = [
            # One field with subfields.
            Field(
                name="coordinates",
                id="main/coordinates",
                data_types=[DataType.TEXT],
                sub_fields=[
                    Field(
                        name="latitude",
                        id="main/coordinates/latitude",
                        data_types=[DataType.INTEGER],
                        source=Source(
                            file_object="file_id",
                            extract=Extract(column="latitude"),
                        ),
                    ),
                    Field(
                        name="longitude",
                        id="main/coordinates/longitude",
                        data_types=[DataType.INTEGER],
                        source=Source(
                            file_object="file_id",
                            extract=Extract(column="longitude"),
                        ),
                    ),
                ],
            ),
            # One field with repeated subfields.
            Field(
                name="checked_users",
                id="main/checked_users",
                data_types=[DataType.TEXT],
                repeated=True,
                sub_fields=[
                    Field(
                        name="name",
                        id="main/checked_users/name",
                        data_types=[DataType.TEXT],
                        source=Source(
                            file_object="file_id",
                            extract=Extract(column="names"),
                            transforms=[Transform(separator="-")],
                        ),
                    ),
                    Field(
                        name="surname",
                        id="main/checked_users/surname",
                        data_types=[DataType.TEXT],
                        source=Source(
                            file_object="file_id",
                            extract=Extract(column="surnames"),
                            transforms=[Transform(separator="-")],
                        ),
                    ),
                ],
            ),
        ]
        with mock.patch.object(RecordSet, "check_joins_in_fields") as mock_check_joins:
            mock_check_joins.return_value = True
            record_set = RecordSet(name="main", id="main", fields=fields)
            record_sets = [record_set]
            ctx = Context(conforms_to=CroissantVersion.V_1_0)
            Metadata(
                ctx=ctx,
                name="metadata",
                url="url.com",
                distribution=distribution,
                record_sets=record_sets,
            )
            read_field = ReadFields(operations=Operations(), node=record_sets[0])
            df = pd.read_csv(
                csv_file
            )  # pd.DataFrame({FileProperty.filepath: [csv_file]})
            expected = [
                {
                    "main/coordinates": {
                        "main/coordinates/latitude": 1,
                        "main/coordinates/longitude": 1,
                    },
                    "main/checked_users": [
                        {
                            "main/checked_users/name": b"Anna",
                            "main/checked_users/surname": b"Rossi",
                        },
                        {
                            "main/checked_users/name": b"Maria",
                            "main/checked_users/surname": b"Bianchi",
                        },
                    ],
                },
                {
                    "main/coordinates": {
                        "main/coordinates/latitude": 2,
                        "main/coordinates/longitude": 2,
                    },
                    "main/checked_users": [
                        {
                            "main/checked_users/name": b"Giulia",
                            "main/checked_users/surname": b"Ferrari",
                        },
                    ],
                },
                {
                    "main/coordinates": {
                        "main/coordinates/latitude": 1,
                        "main/coordinates/longitude": 3,
                    },
                    "main/checked_users": [
                        {
                            "main/checked_users/name": None,
                            "main/checked_users/surname": None,
                        },
                    ],
                },
            ]
            result = list(read_field.call(df))
            assert result == expected


@pytest.mark.parametrize(
    "separator",
    [
        b"\n",
        b"\r",
        b"\r\n",
    ],
)
def test_extract_lines(separator):
    with tempfile.TemporaryDirectory() as tempdir:
        # Create the underlying file.
        content = (
            b"bon jour  "
            + separator
            + separator
            + b" h\xc3\xa9llo "
            + separator
            + b"hallo "
            + separator
        )
        path = tempdir + "/file.txt"
        with open(path, "wb") as f:
            f.write(content)

        # Create all needed nodes.
        distribution = [
            FileObject(
                name="file",
                id="file_id",
                content_url=path,
                sha256="None",
                encoding_formats=["text/plain"],
            )
        ]
        fields = []
        fields.append(
            Field(
                name="line",
                id="main/line",
                data_types=[DataType.TEXT],
                source=Source(
                    file_object="file_id",
                    extract=Extract(file_property=FileProperty.lines),
                ),
            )
        )
        fields.append(
            Field(
                name="line_number",
                id="main/line_number",
                data_types=[DataType.INTEGER],
                source=Source(
                    file_object="file_id",
                    extract=Extract(file_property=FileProperty.lineNumbers),
                ),
            )
        )
        fields.append(
            Field(
                name="filename",
                id="main/filename",
                data_types=[DataType.TEXT],
                source=Source(
                    file_object="file_id",
                    extract=Extract(file_property=FileProperty.filepath),
                    transforms=[Transform(regex=".*\\/(\\w*)\\.txt")],
                ),
            )
        )
        with mock.patch.object(RecordSet, "check_joins_in_fields") as mock_check_joins:
            mock_check_joins.return_value = True
            record_set = RecordSet(name="main", id="main", fields=fields)
            record_sets = [record_set]
            ctx = Context(conforms_to=CroissantVersion.V_1_0)
            Metadata(
                ctx=ctx,
                name="metadata",
                url="url.com",
                distribution=distribution,
                record_sets=record_sets,
            )
            read_field = ReadFields(operations=Operations(), node=record_sets[0])
            df = pd.DataFrame({FileProperty.filepath: [path]})
            expected = [
                {
                    "main/line_number": 0,
                    "main/line": b"bon jour  ",
                    "main/filename": b"file",
                },
                {"main/line_number": 1, "main/line": b"", "main/filename": b"file"},
                {
                    "main/line_number": 2,
                    "main/line": b" h\xc3\xa9llo ",
                    "main/filename": b"file",
                },
                {
                    "main/line_number": 3,
                    "main/line": b"hallo ",
                    "main/filename": b"file",
                },
            ]
            result = list(read_field.call(df))
            assert result == expected


def test_extract_lines_from_an_empty_table():
    # A manifest line whose file the FileSet filters out, eg. a .csv in a FileSet of
    # .txt files, leaves an empty table.
    f = Field(
        id="test",
        name="test",
        data_types=DataType.TEXT,
        source=Source(
            file_object="file_id", extract=Extract(file_property=FileProperty.lines)
        ),
    )
    df = pd.DataFrame({FileProperty.filepath: []})
    assert field._extract_value(df, f).empty


@pytest.mark.parametrize(
    ["value", "source", "data_type", "expected_value", "repeated"],
    [
        # Capturing group
        [
            "train1234",
            Source(transforms=[Transform(regex="(train|val)\\d\\d\\d\\d")]),
            DataType.TEXT,
            "train",
            False,
        ],
        [
            ["train1234", "train5678", "val1111"],
            Source(transforms=[Transform(regex="(train|val)\\d\\d\\d\\d")]),
            DataType.TEXT,
            ["train", "train", "val"],
            True,
        ],
        [
            epath.Path("path/to/train1234"),
            Source(transforms=[Transform(regex=".*/(train|val)\\d\\d\\d\\d")]),
            DataType.TEXT,
            "train",
            False,
        ],
        # Non working capturing group
        [
            "foo1234",
            Source(transforms=[Transform(regex="(train|val)\\d\\d\\d\\d")]),
            DataType.TEXT,
            "foo1234",
            False,
        ],
        [
            {"one": {"two": "expected_value"}, "three": "non_expected_value"},
            Source(transforms=[Transform(json_path="one.two")]),
            DataType.TEXT,
            "expected_value",
            False,
        ],
        [
            pd.Timestamp("2024-12-10 12:00:00"),
            Source(transforms=[Transform(format="%Y-%m-%d")]),
            DataType.DATE,
            "2024-12-10",
            False,
        ],
        [
            "2024-12-10 12:00:00",
            Source(transforms=[Transform(format="%Y-%m-%d")]),
            DataType.DATE,
            "2024-12-10",
            False,
        ],
        # Lines and file contents, which are read as bytes, decoded for the transforms
        # that consume text. A line a regex doesn't match comes back as text, as a
        # path does.
        [
            b"train1234",
            Source(transforms=[Transform(regex="(train|val)\\d\\d\\d\\d")]),
            DataType.TEXT,
            "train",
            False,
        ],
        [
            b"foo1234",
            Source(transforms=[Transform(regex="(train|val)\\d\\d\\d\\d")]),
            DataType.TEXT,
            "foo1234",
            False,
        ],
        [
            b"train 1234",
            Source(transforms=[Transform(separator=" ")]),
            DataType.TEXT,
            ["train", "1234"],
            True,
        ],
    ],
)
def test_apply_transforms_fn(value, source, data_type, expected_value, repeated):
    f = Field(
        id="test", name="test", data_types=data_type, source=source, repeated=repeated
    )
    assert field.apply_transforms_fn(value, f) == expected_value


def test_apply_format_to_bytes():
    # `format` consumes text, as the regex and separator transforms do. In the spec,
    # it's the pattern a value is read with, such as a date's, and a property of the
    # source rather than a transform. A date read as bytes, such as from a file's
    # lines, gives what the same date as text gives.
    f = Field(
        id="test",
        name="test",
        data_types=DataType.DATE,
        source=Source(transforms=[Transform(format="%Y-%m-%d")]),
    )
    assert field.apply_transforms_fn("2024-12-10 12:00:00", f) == "2024-12-10"
    assert field.apply_transforms_fn(b"2024-12-10 12:00:00", f) == "2024-12-10"


def test_apply_multiple_transforms_fn():
    source = Source(
        transforms=[
            Transform(json_path="repeated_content"),
            Transform(json_path="content"),
        ]
    )
    parent_field = Field(
        id="parent", name="parent", repeated=True, data_types=DataType.TEXT
    )
    f = Field(
        id="test",
        name="test",
        data_types=DataType.TEXT,
        source=source,
        parents=[parent_field],
    )
    value = [
        {"repeated_content": {"content": "hello_1"}},
        {"repeated_content": {"content": "hello_2"}},
    ]
    expected_value = ["hello_1", "hello_2"]
    field.apply_transforms_fn(value, f)
    assert field.apply_transforms_fn(value, f) == expected_value


def test_readfields_constant_value():
    ctx = Context(conforms_to=CroissantVersion.V_1_1)
    constant_field = Field(
        ctx=ctx,
        name="constant",
        id="record_set/constant",
        data_types=[DataType.TEXT],
        value="static",
    )
    record_set = RecordSet(
        ctx=ctx,
        name="record_set",
        id="record_set",
        fields=[constant_field],
    )
    read_fields = ReadFields(operations=Operations(), node=record_set)
    df = pd.DataFrame({"unused": [0, 1]})
    assert list(read_fields.call(df)) == [
        {"record_set/constant": b"static"},
        {"record_set/constant": b"static"},
    ]


def test_readfields_sets_none_when_source_value_is_nan():
    ctx = Context(conforms_to=CroissantVersion.V_1_1)
    name_field = Field(
        ctx=ctx,
        name="name",
        id="record_set/name",
        data_types=[DataType.TEXT],
        source=Source(
            ctx=ctx,
            file_object="file",
            extract=Extract(column="name"),
        ),
        value="unknown",
    )
    record_set = RecordSet(
        ctx=ctx,
        name="record_set",
        id="record_set",
        fields=[name_field],
    )
    read_fields = ReadFields(operations=Operations(), node=record_set)
    df = pd.DataFrame({"name": ["alice", np.nan]})
    assert list(read_fields.call(df)) == [
        {"record_set/name": b"alice"},
        {"record_set/name": None},
    ]


def _make_png_bytes(color: tuple[int, int, int]) -> bytes:
    """Creates minimal valid PNG bytes of a 2x2 solid-color image."""
    buf = io.BytesIO()
    Image.new("RGB", (2, 2), color=color).save(buf, format="PNG")
    return buf.getvalue()


@parametrize_conforms_to()
def test_cast_value_image_sequence(conforms_to):
    ctx = Context(conforms_to=conforms_to)
    red = _make_png_bytes((255, 0, 0))
    blue = _make_png_bytes((0, 0, 255))

    # 1D Python list of image bytes.
    cast_list = field._cast_value(ctx, [red, blue], DataType.IMAGE_OBJECT)
    assert len(cast_list) == 2
    assert all(isinstance(img, Image.Image) for img in cast_list)
    assert cast_list[0].getpixel((0, 0)) == (255, 0, 0)
    assert cast_list[1].getpixel((0, 0)) == (0, 0, 255)

    # 1D numpy object array of image bytes (as produced by PyArrow/Pandas Parquet).
    arr = np.empty(2, dtype=object)
    arr[0] = red
    arr[1] = blue
    cast_arr = field._cast_value(ctx, arr, DataType.IMAGE_OBJECT)
    assert len(cast_arr) == 2
    assert all(isinstance(img, Image.Image) for img in cast_arr)
    assert cast_arr[1].getpixel((0, 0)) == (0, 0, 255)

    # Nested 2D sequence of image bytes.
    cast_nested = field._cast_value(ctx, [[red], [blue]], DataType.IMAGE_OBJECT)
    assert len(cast_nested) == 2
    assert cast_nested[0][0].getpixel((0, 0)) == (255, 0, 0)
    assert cast_nested[1][0].getpixel((0, 0)) == (0, 0, 255)

    # Sequence containing an already-decoded Image and a None entry.
    existing = Image.new("RGB", (2, 2), color=(0, 255, 0))
    cast_mixed = field._cast_value(ctx, [existing, None], DataType.IMAGE_OBJECT)
    assert cast_mixed[0] is existing
    assert cast_mixed[1] is None

    # Invalid element type inside a sequence still raises ValueError.
    with pytest.raises(ValueError, match="not accepted for an image"):
        field._cast_value(ctx, [123], DataType.IMAGE_OBJECT)


def test_readfields_image_sequence_is_array():
    """Tests reading a Parquet-style sequence of images marked with isArray=True."""
    ctx = Context(conforms_to=CroissantVersion.V_1_1)
    red = _make_png_bytes((255, 0, 0))
    green = _make_png_bytes((0, 255, 0))
    blue = _make_png_bytes((0, 0, 255))

    image_seq_field = Field(
        ctx=ctx,
        name="sensor_image",
        id="default/sensor_image",
        data_types=[DataType.IMAGE_OBJECT],
        is_array=True,
        array_shape="-1",
        source=Source(
            ctx=ctx,
            file_set="parquet_files",
            extract=Extract(column="sensor_image"),
            transforms=[Transform(json_path="bytes")],
        ),
    )
    record_set = RecordSet(
        ctx=ctx,
        name="default",
        id="default",
        fields=[image_seq_field],
    )
    read_fields = ReadFields(operations=Operations(), node=record_set)

    # Row 0 uses a Python list of image dicts; Row 1 uses a numpy array of dicts.
    arr_row = np.empty(1, dtype=object)
    arr_row[0] = {"bytes": blue, "path": "2.png"}
    df = pd.DataFrame(
        {
            "sensor_image": [
                [{"bytes": red, "path": "0.png"}, {"bytes": green, "path": "1.png"}],
                arr_row,
            ]
        }
    )
    records = list(read_fields.call(df))
    assert len(records) == 2
    assert len(records[0]["default/sensor_image"]) == 2
    assert records[0]["default/sensor_image"][0].getpixel((0, 0)) == (255, 0, 0)
    assert records[0]["default/sensor_image"][1].getpixel((0, 0)) == (0, 255, 0)
    assert len(records[1]["default/sensor_image"]) == 1
    assert records[1]["default/sensor_image"][0].getpixel((0, 0)) == (0, 0, 255)


def test_readfields_nested_image_array_with_json_path():
    """Tests 2D nested arrays of image dicts with jsonPath transform."""
    ctx = Context(conforms_to=CroissantVersion.V_1_1)
    red = _make_png_bytes((255, 0, 0))
    blue = _make_png_bytes((0, 0, 255))

    image_grid_field = Field(
        ctx=ctx,
        name="image_grid",
        id="default/image_grid",
        data_types=[DataType.IMAGE_OBJECT],
        is_array=True,
        array_shape="1,2",
        source=Source(
            ctx=ctx,
            file_set="parquet_files",
            extract=Extract(column="image_grid"),
            transforms=[Transform(json_path="bytes")],
        ),
    )
    record_set = RecordSet(
        ctx=ctx,
        name="default",
        id="default",
        fields=[image_grid_field],
    )
    read_fields = ReadFields(operations=Operations(), node=record_set)
    df = pd.DataFrame(
        {
            "image_grid": [
                [[{"bytes": red, "path": "r.png"}, {"bytes": blue, "path": "b.png"}]]
            ]
        }
    )
    records = list(read_fields.call(df))
    assert len(records) == 1
    grid = records[0]["default/image_grid"]
    assert len(grid) == 1 and len(grid[0]) == 2
    assert grid[0][0].getpixel((0, 0)) == (255, 0, 0)
    assert grid[0][1].getpixel((0, 0)) == (0, 0, 255)
