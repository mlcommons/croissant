import pytest
from rdflib import URIRef

from mlcroissant._src.core import constants
from mlcroissant._src.core.context import Context
from mlcroissant._src.core.context import CroissantVersion
from mlcroissant._src.structure_graph.nodes.field import Field


@pytest.mark.parametrize(
    "property_uri",
    [
        constants.SCHEMA_ORG_VALUE,
        URIRef("http://mlcommons.org/croissant/value"),
    ],
    ids=["schema-value", "croissant-value"],
)
@pytest.mark.parametrize(
    "expected",
    [
        42.51,
        0,
        -15,
        True,
        False,
        "constant",
        "",
    ],
)
def test_field_value_preserved(property_uri, expected):
    ctx = Context(conforms_to=CroissantVersion.V_1_1)

    document = {
        "@type": constants.ML_COMMONS_FIELD_TYPE(ctx),
        "@id": "test_field",
        constants.SCHEMA_ORG_NAME: "test_field",
        property_uri: expected,
    }

    field = Field.from_jsonld(ctx, document)

    assert field.value == expected
    assert type(field.value) is type(expected)


def test_conflicting_value_properties():
    ctx = Context(conforms_to=CroissantVersion.V_1_1)

    document = {
        "@type": constants.ML_COMMONS_FIELD_TYPE(ctx),
        "@id": "test_field",
        constants.SCHEMA_ORG_NAME: "test_field",
        constants.SCHEMA_ORG_VALUE: 10,
        URIRef("http://mlcommons.org/croissant/value"): 20,
    }

    original = dict(document)
    Field.from_jsonld(ctx, document)

    assert any("conflicting" in str(error) for error in ctx.issues.errors)
    assert document == original


@pytest.mark.parametrize("value_iri", ["sc:value", "cr:value"])
def test_annotation_metadata_roundtrip(value_iri):
    import mlcroissant as mlc

    context = {
        "@language": "en",
        "@vocab": "https://schema.org/",
        "sc": "https://schema.org/",
        "cr": "http://mlcommons.org/croissant/",
        "dct": "http://purl.org/dc/terms/",
        "conformsTo": "dct:conformsTo",
        "citeAs": "cr:citeAs",
        "recordSet": "cr:recordSet",
        "field": "cr:field",
        "annotation": "cr:annotation",
        "value": value_iri,
        "fileObject": "cr:fileObject",
        "source": "cr:source",
        "extract": "cr:extract",
        "column": "cr:column",
        "dataType": {
            "@id": "cr:dataType",
            "@type": "@vocab",
        },
    }

    document = {
        "@context": context,
        "@type": "sc:Dataset",
        "name": "test_dataset",
        "description": "Synthetic regression dataset",
        "conformsTo": "http://mlcommons.org/croissant/1.1",
        "url": "https://example.org/dataset",
        "license": "https://creativecommons.org/licenses/by/4.0/",
        "datePublished": "2026-01-01",
        "version": "1.0.0",
        "creator": {
            "@type": "sc:Person",
            "name": "Test Author",
        },
        "distribution": [
            {
                "@type": "cr:FileObject",
                "@id": "source",
                "name": "source",
                "contentUrl": "https://example.org/data.csv",
                "encodingFormat": "text/csv",
                "sha256": "0" * 64,
            }
        ],
        "recordSet": [
            {
                "@type": "cr:RecordSet",
                "@id": "records",
                "name": "records",
                "field": [
                    {
                        "@type": "cr:Field",
                        "@id": "records/age",
                        "name": "age",
                        "dataType": "sc:Integer",
                        "source": {
                            "fileObject": {"@id": "source"},
                            "extract": {"column": "age"},
                        },
                        "annotation": [
                            {
                                "@type": "cr:Field",
                                "@id": "records/age/mean",
                                "name": "mean",
                                "dataType": "sc:Float",
                                "value": 42.51,
                            }
                        ],
                    }
                ],
            }
        ],
    }

    metadata = mlc.Metadata.from_json(mlc.Context(), document)
    annotation = metadata.record_sets[0].fields[0].annotations[0]

    assert annotation.value == 42.51

    restored = mlc.Metadata.from_json(mlc.Context(), metadata.to_json())

    assert restored.record_sets[0].fields[0].annotations[0].value == 42.51
