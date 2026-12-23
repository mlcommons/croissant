"""download_test module."""

import hashlib
import os
import tempfile

from etils import epath
import pytest

from mlcroissant._src.core.context import Context
from mlcroissant._src.core.context import CroissantVersion
from mlcroissant._src.operation_graph.operations.download import _get_hash_algorithm
from mlcroissant._src.operation_graph.operations.download import Download
from mlcroissant._src.operation_graph.operations.download import extract_git_info
from mlcroissant._src.operation_graph.operations.download import get_download_filepath
from mlcroissant._src.operation_graph.operations.download import insert_credentials
from mlcroissant._src.structure_graph.nodes.file_object import FileObject
from mlcroissant._src.structure_graph.nodes.metadata import Metadata
from mlcroissant._src.tests.nodes import create_test_file_object
from mlcroissant._src.tests.nodes import empty_file_object
from mlcroissant._src.tests.operations import operations


def test_str_representation():
    operation = Download(operations=operations(), node=empty_file_object)
    assert str(operation) == "Download(file_object_name)"


def test_extract_git_info():
    with pytest.raises(ValueError, match="unknown git host"):
        extract_git_info("https://thisisnotagithost.com")

    assert extract_git_info("https://github.com/mlcommons/croissant") == (
        "https://github.com/mlcommons/croissant",
        None,
    )
    assert extract_git_info("https://gitlab.com/mlcommons/croissant") == (
        "https://gitlab.com/mlcommons/croissant",
        None,
    )
    assert extract_git_info("https://huggingface.co/datasets/mnist") == (
        "https://huggingface.co/datasets/mnist",
        None,
    )
    assert extract_git_info("https://huggingface.co/datasets/mlcommons/mnist") == (
        "https://huggingface.co/datasets/mlcommons/mnist",
        None,
    )
    assert extract_git_info(
        "https://huggingface.co/datasets/mnist/tree/refs%2Fconvert%2Fparquet"
    ) == ("https://huggingface.co/datasets/mnist", "refs/convert/parquet")
    assert extract_git_info(
        "https://huggingface.co/datasets/mlcommons/mnist/tree/refs%2Fconvert%2Fparquet"
    ) == ("https://huggingface.co/datasets/mlcommons/mnist", "refs/convert/parquet")


def test_insert_credentials():
    assert (
        insert_credentials(
            "https://github.com/mlcommons/croissant", username=None, password=None
        )
        == "https://github.com/mlcommons/croissant"
    )
    assert (
        insert_credentials(
            "https://github.com/mlcommons/croissant",
            username="username@mlcommons.com",
            password="my/password",
        )
        == "https://username%40mlcommons.com:my/password@github.com/mlcommons/croissant"
    )
    with pytest.raises(ValueError, match="provide both"):
        insert_credentials(
            "https://github.com/mlcommons/croissant",
            username="username@mlcommons.com",
            password=None,
        )
    with pytest.raises(ValueError, match="provide both"):
        insert_credentials(
            "https://github.com/mlcommons/croissant",
            username=None,
            password="my/password",
        )


def test_get_hash_obj_md5():
    node = FileObject(
        id="file-object",
        md5="12345",
    )
    hash_algorithm = _get_hash_algorithm(node)

    assert isinstance(hash_algorithm, type(hashlib.md5()))


def test_get_hash_obj_sha256():
    node = FileObject(
        id="file-object",
        sha256="12345",
    )
    hash_algorithm = _get_hash_algorithm(node)

    assert isinstance(hash_algorithm, type(hashlib.sha256()))


def test_get_download_filepath():
    ctx = Context()
    # With mapping
    ctx.mapping = {"file-object": epath.Path("/bar/foo")}
    node = FileObject(
        ctx=ctx, name="foo", id="file-object", content_url="http://foo", sha256="12345"
    )
    assert get_download_filepath(node) == epath.Path("/bar/foo")

    # Without mapping
    ctx.mapping = {}
    node = FileObject(
        ctx=ctx, name="foo", id="file-object", content_url="http://foo", sha256="12345"
    )
    assert os.fspath(get_download_filepath(node)).endswith(
        "download/croissant-0343a8f6b328d44bfe5b69437797bebc36c59c67ac6527fe1f14684142074fff"
    )


def test_hashes_do_not_match():
    with tempfile.NamedTemporaryFile(delete=False) as f:
        filepath = f.name
        ctx = Context(conforms_to=CroissantVersion.V_1_0, folder=epath.Path())
        metadata = Metadata(ctx=ctx, name="bar")
        file_object = create_test_file_object(
            ctx=ctx,
            name="foo",
            id="file-object",
            content_url=os.fspath(filepath),
            # Hash won't match!
            sha256="12345",
        )
        file_object.parents = [metadata]
        download = Download(operations=operations(), node=file_object)
        with pytest.raises(ValueError, match="is not identical with the reference"):
            download()


@pytest.mark.parametrize("conforms_to", CroissantVersion)
# Test the hex and base64 hash values
@pytest.mark.parametrize(
    "hash_value",
    [
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "47DEQpj8HBSa+/TImW+5JCeuQeRkm5NMpJWZG3hSuFU=",
    ],
)
def test_sha256_hashes_do_match(conforms_to, hash_value):
    with tempfile.NamedTemporaryFile(delete=False) as f:
        filepath = f.name
        ctx = Context(conforms_to=conforms_to, folder=epath.Path())
        metadata = Metadata(ctx=ctx, name="bar")
        file_object = create_test_file_object(
            name="foo",
            id="file-object",
            content_url=os.fspath(filepath),
            # Hash won't match!
            sha256=hash_value,
        )
        file_object.parents = [metadata]
        download = Download(operations=operations(), node=file_object)
        download()


@pytest.mark.parametrize("conforms_to", CroissantVersion)
def test_uppercase_hex_hash_does_match(conforms_to):
    # SHA-256 of empty content, published in uppercase hex - hex digests are
    # case-insensitive by convention, unlike base64, so this must still match.
    uppercase_hex_hash = (
        "E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855"
    )
    with tempfile.NamedTemporaryFile(delete=False) as f:
        filepath = f.name
        ctx = Context(conforms_to=conforms_to, folder=epath.Path())
        metadata = Metadata(ctx=ctx, name="bar")
        file_object = create_test_file_object(
            name="foo",
            id="file-object",
            content_url=os.fspath(filepath),
            sha256=uppercase_hex_hash,
        )
        file_object.parents = [metadata]
        download = Download(operations=operations(), node=file_object)
        download()


@pytest.fixture()
def dummy_ctx():
    return Context(
        conforms_to=CroissantVersion.V_1_0,
        folder=epath.Path(),
        is_live_dataset=True,
    )


@pytest.mark.parametrize("is_live_dataset", [True, False])
def test_hashes_are_not_checked_without_checksum(is_live_dataset):
    with tempfile.NamedTemporaryFile(delete=False) as f:
        filepath = f.name
        ctx = Context(
            conforms_to=CroissantVersion.V_1_0,
            folder=epath.Path(),
            is_live_dataset=is_live_dataset,
        )
        metadata = Metadata(ctx=ctx, name="bar")
        file_object = create_test_file_object(
            ctx=ctx,
            name="foo",
            id="file-object",
            content_url=os.fspath(filepath),
            # No hash given, no error raised.
            sha256=None,
        )
        file_object.parents = [metadata]
        download = Download(operations=operations(), node=file_object)
        # No error is raised.
        download()


@pytest.mark.parametrize(
    "sha256,md5",
    [("12345", None), (None, "12345")],
)
def test_hashes_are_checked_for_live_datasets(dummy_ctx, sha256, md5):
    with tempfile.NamedTemporaryFile(delete=False) as f:
        filepath = f.name
        metadata = Metadata(ctx=dummy_ctx, name="bar")
        file_object = create_test_file_object(
            ctx=dummy_ctx,
            name="foo",
            content_url=os.fspath(filepath),
            # Hash won't match.
            sha256=sha256,
            md5=md5,
        )
        file_object.parents = [metadata]
        download = Download(operations=operations(), node=file_object)
        with pytest.raises(ValueError, match="is not identical with the reference"):
            download()


@pytest.mark.parametrize("conforms_to", CroissantVersion)
# Test the hex and base64 hash values
@pytest.mark.parametrize(
    "hash_value", ["d41d8cd98f00b204e9800998ecf8427e", "1B2M2Y8AsgTpgAmY7PhCfg=="]
)
def test_md5_hashes_do_match(conforms_to, hash_value):
    with tempfile.NamedTemporaryFile(delete=False) as f:
        filepath = f.name
        ctx = Context(conforms_to=conforms_to, folder=epath.Path())
        metadata = Metadata(ctx=ctx, name="bar")
        file_object = create_test_file_object(
            name="foo",
            id="file-object",
            content_url=os.fspath(filepath),
            # Hash will match!
            md5=hash_value,
        )
        file_object.parents = [metadata]
        download = Download(operations=operations(), node=file_object)
        download()
