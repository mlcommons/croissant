"""Parse JSON operation."""

import json
import re
from typing import Any, TextIO

import jsonpath_rw
import pandas as pd

from mlcroissant._src.core.optional import deps
from mlcroissant._src.core.types import Json
from mlcroissant._src.structure_graph.nodes.field import Field


def parse_json_content(json: Json, fields: tuple[Field, ...]) -> pd.DataFrame:
    """Parsed all JSONs defined in the fields of RecordSet and outputs a pd.DF."""
    series = {}
    for field in fields:
        json_path = field.source.extract.json_path
        if json_path is None:
            continue
        jsonpath_expression = jsonpath_rw.parse(json_path)
        values = [match.value for match in jsonpath_expression.find(json)]
        series[json_path] = values
    return pd.DataFrame(series)


def _unwrap_single_item(value: Any) -> Any:
    """Unwraps a single-item list to its value, or returns the value as is."""
    if isinstance(value, list) and len(value) == 1:
        return value[0]
    return value


# A JSONPath made only of `$` followed by `.identifier` steps, each optionally
# followed by `[*]` or `[<index>]`, e.g. `$.entry[*].resource.id`. These paths mean
# the same thing in JSONPath and JMESPath (once the leading `$.` is removed), so
# they can safely be evaluated with the faster JMESPath engine. Everything else
# (recursive descent `..`, bracketed keys, filters, slices, root arrays...) is
# evaluated with jsonpath_rw.
_SIMPLE_JSON_PATH = re.compile(r"^\$(\.[A-Za-z_][A-Za-z0-9_]*(\[(\*|\d+)\])*)+$")


def _compile_json_path(json_path: str) -> tuple[str, Any]:
    """Compiles a JSONPath, using JMESPath when the path is simple enough.

    Returns:
        A tuple (engine, compiled_expression) where engine is "jmespath" or
        "jsonpath".
    """
    if _SIMPLE_JSON_PATH.match(json_path):
        return "jmespath", deps.jmespath.compile(json_path.removeprefix("$."))
    return "jsonpath", jsonpath_rw.parse(json_path)


class JsonlReader:
    """Reads newline-delimited JSON (e.g., FHIR NDJSON) and extracts JSONPaths."""

    def __init__(self, fields: tuple[Field, ...], validate_fhir: bool = False):
        """Initializes the reader.

        Args:
            fields: The fields to extract. Fields without a JSONPath are skipped.
            validate_fhir: Whether to validate each line as a FHIR resource (requires
                `pip install mlcroissant[fhir]`).
        """
        self.exprs: list[tuple[str, str, Any]] = []
        for field in fields:
            json_path = field.source.extract.json_path
            if not json_path:
                continue
            engine, expr = _compile_json_path(json_path)
            self.exprs.append((json_path, engine, expr))
        self.fields = fields

        self.fhir_validator: Any = None
        if validate_fhir:
            from mlcroissant._src.operation_graph.operations import fhir_validator

            self.fhir_validator = fhir_validator.FhirValidator(validate_fhir=True)

    def parse(self, fh) -> pd.DataFrame:
        """Parses a file-like object with one JSON object per line.

        Returns:
            A DataFrame with one row per line and one column per JSONPath. Single-item
            lists are unwrapped to their value.
        """
        rows = []
        for line in fh:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if self.fhir_validator:
                rec = self.fhir_validator.validate_resource(rec)
            row: dict[str, object] = {}
            for json_path, engine, expr in self.exprs:
                if engine == "jmespath":
                    out = expr.search(rec)
                else:
                    out = [m.value for m in expr.find(rec)]
                row[json_path] = _unwrap_single_item(out)
            rows.append(row)
        return pd.DataFrame(rows)

    def raw(self, fh: TextIO) -> pd.DataFrame:
        """Reads a JSON Lines file-like object and returns a DataFrame."""
        fh.seek(0)
        return pd.read_json(fh, lines=True)
