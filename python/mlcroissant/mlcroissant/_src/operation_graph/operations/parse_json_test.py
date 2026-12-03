"""parse_json_test module."""

import io
import json

import pandas as pd
import pytest

from mlcroissant._src.operation_graph.operations.parse_json import _compile_json_path
from mlcroissant._src.operation_graph.operations.parse_json import JsonlReader
from mlcroissant._src.operation_graph.operations.parse_json import parse_json_content
from mlcroissant._src.structure_graph.nodes.source import Extract
from mlcroissant._src.structure_graph.nodes.source import Source
from mlcroissant._src.tests.nodes import create_test_field


def test_parse_json():
    field1 = create_test_field(
        source=Source(
            field="record_set/annotation_id",
            extract=Extract(json_path="$.annotations[*].id"),
        )
    )
    field2 = create_test_field(
        source=Source(
            field="record_set/annotation_value",
            extract=Extract(json_path="$.annotations[*].value"),
        )
    )
    fields = (field1, field2)
    json = {
        "foo": "bar",
        "annotations": [
            {"id": 1, "value": 3},
            {"id": 2, "value": 4},
        ],
    }
    expected_df = pd.DataFrame(
        data={"$.annotations[*].id": [1, 2], "$.annotations[*].value": [3, 4]}
    )
    pd.testing.assert_frame_equal(parse_json_content(json, fields), expected_df)


def test_parse_json_content_keeps_jsonpath_semantics():
    # parse_json_content (used for application/json) must keep jsonpath_rw
    # semantics: bracketed keys work and list values are not unwrapped.
    field1 = create_test_field(source=Source(extract=Extract(json_path="$['a-b']")))
    field2 = create_test_field(source=Source(extract=Extract(json_path="$.x.y")))
    df = parse_json_content({"a-b": 1, "x": {"y": [2]}}, (field1, field2))
    expected = pd.DataFrame({"$['a-b']": [1], "$.x.y": [[2]]})
    pd.testing.assert_frame_equal(df, expected)


@pytest.mark.parametrize(
    ["json_path", "engine"],
    [
        ["$.resourceType", "jmespath"],
        ["$.entry[*].resource.id", "jmespath"],
        ["$.code.coding[0].code", "jmespath"],
        ["$..id", "jsonpath"],
        ["$.a..b", "jsonpath"],
        ["$['a-b']", "jsonpath"],
        ["$[0]", "jsonpath"],
        ["$.items[1:2]", "jsonpath"],
        ["$", "jsonpath"],
    ],
)
def test_compile_json_path_engine(json_path, engine):
    assert _compile_json_path(json_path)[0] == engine


def test_jsonlreader_raw():
    # JsonlReader.raw should read JSON Lines into a DataFrame
    lines = [{"a": 1}, {"a": 2}]
    raw_text = "\n".join(json.dumps(rec) for rec in lines)
    fh = io.StringIO(raw_text)
    reader = JsonlReader(fields=())
    df = reader.raw(fh)
    expected = pd.DataFrame(lines)
    pd.testing.assert_frame_equal(df, expected)


def test_jsonlreader_parse():
    # JsonlReader.parse should extract values across lines
    field = create_test_field(source=Source(extract=Extract(json_path="$.x")))
    fields = (field,)
    lines = [{"x": 5}, {"x": 6}]
    raw_text = "\n".join(json.dumps(rec) for rec in lines)
    fh = io.StringIO(raw_text)
    reader = JsonlReader(fields=fields)
    df = reader.parse(fh)
    expected = pd.DataFrame({"$.x": [5, 6]})
    pd.testing.assert_frame_equal(df, expected)


def test_jsonlreader_deeper_path():
    # JsonlReader.parse should handle nested deeper JSONPath
    field = create_test_field(
        source=Source(extract=Extract(json_path="$.meta.detail[*].info"))
    )
    fields = (field,)
    records = [
        {"meta": {"detail": [{"info": "a"}, {"info": "b"}]}},
        {"meta": {"detail": [{"info": "c"}]}},
    ]
    raw_text = "\n".join(json.dumps(rec) for rec in records)
    fh = io.StringIO(raw_text)
    reader = JsonlReader(fields=fields)
    df = reader.parse(fh)
    expected = pd.DataFrame({"$.meta.detail[*].info": [["a", "b"], "c"]})
    pd.testing.assert_frame_equal(df, expected)


def test_jsonlreader_recursive_descent_fallback():
    # Paths with `..` are evaluated with jsonpath_rw.
    field = create_test_field(source=Source(extract=Extract(json_path="$..code")))
    records = [
        {"coding": [{"code": "a"}, {"code": "b"}]},
        {"nested": {"coding": [{"code": "c"}]}},
    ]
    fh = io.StringIO("\n".join(json.dumps(rec) for rec in records))
    df = JsonlReader(fields=(field,)).parse(fh)
    expected = pd.DataFrame({"$..code": [["a", "b"], "c"]})
    pd.testing.assert_frame_equal(df, expected)
