"""Simple Croissant Tasks validator."""

import argparse
import hashlib
from pathlib import Path

from pyshacl import validate
from rdflib import Graph, Namespace, RDF


CR = Namespace("http://mlcommons.org/croissant/")
SCHEMA = Namespace("https://schema.org/")


def validate_data(
    data_path,
    shapes_path="croissant-tasks-shapes.ttl",
    ont_path="croissant-tasks.ttl",
    *,
    problem_path=None,
):
  """Validate shape conformance and optionally verify a local problem file.

  Without problem_path, digest syntax is checked but content is not verified.
  With problem_path, all pinned solutions must match the supplied problem.
  """
  data_graph = Graph()
  data_graph.parse(data_path, format="json-ld")

  shapes_graph = Graph()
  shapes_graph.parse(shapes_path, format="turtle")

  ont_graph = Graph()
  ont_graph.parse(ont_path, format="turtle")

  conforms, _, results_text = validate(
      data_graph,
      shacl_graph=shapes_graph,
      ont_graph=ont_graph,
      inference="rdfs",
      serialize_report_graph=True,
  )
  if not conforms or problem_path is None:
    return conforms, results_text

  pinned = set(data_graph.subjects(CR.problemSha256, None))
  if not pinned:
    return False, "No TaskSolution problemSha256 pin was supplied."

  path = Path(problem_path).resolve()
  # Read the bytes once so the digest and parsed problem refer to the same file.
  try:
    problem_bytes = path.read_bytes()
  except OSError as error:
    return False, f"Cannot read TaskProblem document: {error}"
  digest = hashlib.sha256(problem_bytes).hexdigest()
  problem_graph = Graph()
  problem_graph.parse(
      data=problem_bytes, format="json-ld", publicID=path.as_uri()
  )
  problem_conforms, _, problem_report = validate(
      problem_graph,
      shacl_graph=shapes_graph,
      ont_graph=ont_graph,
      inference="rdfs",
      serialize_report_graph=True,
  )
  if not problem_conforms:
    return False, problem_report

  for solution in pinned:
    problem = data_graph.value(solution, SCHEMA.isBasedOn)
    if (problem, RDF.type, CR.TaskProblem) not in problem_graph:
      return (
          False,
          f"{solution} isBasedOn does not identify a TaskProblem in the "
          "supplied document.",
      )
    expected = str(data_graph.value(solution, CR.problemSha256))
    if expected != digest:
      return (
          False,
          f"TaskProblem digest mismatch for {solution}: expected {expected}, "
          f"got {digest}.",
      )

  return (
      True,
      results_text + "\nTaskProblem digest verified for all pinned solutions.",
  )


if __name__ == "__main__":
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("data", help="JSON-LD data to validate")
  parser.add_argument(
      "--problem",
      help="Local TaskProblem JSON-LD file for exact-byte digest verification",
  )
  args = parser.parse_args()
  conforms, results_text = validate_data(
      args.data, problem_path=args.problem
  )
  if conforms:
    print("✅ Valid! Inheritance recognized.")
    if args.problem:
      print("TaskProblem digest verified for all pinned solutions.")
    else:
      print("SHACL validation only; problem content digest not verified.")
  else:
    print("❌ Invalid data.")
    print(results_text)
    raise SystemExit(1)
