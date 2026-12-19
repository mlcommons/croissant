"""Regression tests for optional TaskProblem document version pinning."""

import hashlib
import json

import pytest

from tasks.validator import validate_data


PROBLEM_ID = "https://example.org/benchmark#problem"
CONTEXT = {
    "cr": "http://mlcommons.org/croissant/",
    "schema": "https://schema.org/",
}


@pytest.fixture
def documents(tmp_path):
  problem = {
      "@context": CONTEXT,
      "@id": PROBLEM_ID,
      "@type": "cr:TaskProblem",
      "cr:output": {"@id": "#output", "@type": "cr:OutputSpec"},
      "cr:evaluation": {
          "@type": "cr:EvaluationSpec",
          "cr:expectedMetric": "accuracy",
      },
  }
  problem_path = tmp_path / "problem.jsonld"
  problem_path.write_text(json.dumps(problem), encoding="utf-8")
  solution = {
      "@context": CONTEXT,
      "@id": "https://example.org/solution",
      "@type": "cr:TaskSolution",
      "schema:isBasedOn": {"@id": PROBLEM_ID},
      "cr:implementation": {"@type": "schema:SoftwareSourceCode"},
  }
  solution_path = tmp_path / "solution.jsonld"

  def write_solution(**updates):
    solution.update(updates)
    solution_path.write_text(json.dumps(solution), encoding="utf-8")
    return solution_path

  digest = hashlib.sha256(problem_path.read_bytes()).hexdigest()
  return problem, problem_path, write_solution, digest


def test_legacy_solution_remains_valid(documents):
  _, _, write_solution, _ = documents
  assert validate_data(write_solution())[0]


@pytest.mark.parametrize(
    "digest", ["abc", "g" * 64, "A" * 64, "a" * 64 + "\n",
               7, ["a" * 64, "b" * 64]]
)
def test_invalid_digest_rejected(documents, digest):
  _, _, write_solution, _ = documents
  assert not validate_data(write_solution(**{"cr:problemSha256": digest}))[0]


def test_pin_requires_one_problem_reference(documents):
  _, _, write_solution, digest = documents
  solution = write_solution(**{
      "cr:problemSha256": digest,
      "schema:isBasedOn": [
          {"@id": PROBLEM_ID}, {"@id": "https://example.org/other"}
      ],
  })
  assert not validate_data(solution)[0]


def test_unpinned_link_does_not_detect_problem_revision(documents):
  problem, problem_path, write_solution, _ = documents
  solution = write_solution()
  assert validate_data(problem_path)[0]
  assert validate_data(solution)[0]
  problem["cr:evaluation"]["cr:expectedMetric"] = "f1"
  problem_path.write_text(json.dumps(problem), encoding="utf-8")
  assert validate_data(problem_path)[0]
  assert validate_data(solution)[0]


def test_missing_problem_file(documents):
  _, problem_path, write_solution, digest = documents
  solution = write_solution(**{"cr:problemSha256": digest})
  problem_path.unlink()
  conforms, message = validate_data(solution, problem_path=problem_path)
  assert not conforms
  assert "Cannot read TaskProblem" in message


def test_matching_problem_digest(documents):
  _, problem_path, write_solution, digest = documents
  solution = write_solution(**{"cr:problemSha256": digest})
  assert validate_data(solution, problem_path=problem_path)[0]


def test_changed_metric_detected(documents):
  problem, problem_path, write_solution, digest = documents
  solution = write_solution(**{"cr:problemSha256": digest})
  problem["cr:evaluation"]["cr:expectedMetric"] = "f1"
  problem_path.write_text(json.dumps(problem), encoding="utf-8")
  assert validate_data(problem_path)[0]
  assert validate_data(solution)[0]  # Shape-only validation is unchanged.
  conforms, message = validate_data(solution, problem_path=problem_path)
  assert not conforms
  assert "digest mismatch" in message


def test_whitespace_changes_exact_file_digest(documents):
  problem, problem_path, write_solution, digest = documents
  solution = write_solution(**{"cr:problemSha256": digest})
  problem_path.write_text(json.dumps(problem, indent=2), encoding="utf-8")
  assert not validate_data(solution, problem_path=problem_path)[0]


def test_wrong_problem_identity_rejected(documents):
  _, problem_path, write_solution, digest = documents
  solution = write_solution(**{
      "cr:problemSha256": digest,
      "schema:isBasedOn": {"@id": "https://example.org/other"},
  })
  conforms, message = validate_data(solution, problem_path=problem_path)
  assert not conforms
  assert "does not identify" in message


def test_verification_requires_pin(documents):
  _, problem_path, write_solution, _ = documents
  assert not validate_data(
      write_solution(), problem_path=problem_path
  )[0]


def test_invalid_problem_rejected_even_with_matching_digest(documents):
  problem, problem_path, write_solution, _ = documents
  del problem["cr:output"]
  problem_path.write_text(json.dumps(problem), encoding="utf-8")
  digest = hashlib.sha256(problem_path.read_bytes()).hexdigest()
  solution = write_solution(**{"cr:problemSha256": digest})
  assert not validate_data(solution, problem_path=problem_path)[0]
