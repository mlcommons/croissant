"""fhir_validator_test module."""

import pytest

from mlcroissant._src.operation_graph.operations.fhir_validator import FhirValidator


def test_validation_disabled_returns_resource_unchanged():
    validator = FhirValidator(validate_fhir=False)
    resource = {"notAField": 1}
    assert validator.validate_resource(resource) is resource


def test_valid_resource():
    pytest.importorskip("fhir.resources")
    validator = FhirValidator(validate_fhir=True)
    resource = {"resourceType": "Patient", "id": "p1", "gender": "female"}
    assert validator.validate_resource(resource) == resource


@pytest.mark.parametrize(
    ["resource", "error"],
    [
        [{"id": "p1"}, "Missing resourceType"],
        [{"resourceType": "NotAResource"}, "Unknown FHIR resourceType"],
        [{"resourceType": "Patient", "notAField": 1}, "notAField"],
    ],
)
def test_invalid_resource(resource, error):
    pytest.importorskip("fhir.resources")
    validator = FhirValidator(validate_fhir=True)
    with pytest.raises(ValueError, match=error):
        validator.validate_resource(resource)
