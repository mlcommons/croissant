# How to support a new data format

Croissant describes files in many formats, but `mlcroissant` can only load the records of the formats it knows. This guide explains how to add one: agree on a name for the format, choose how fields are extracted from it, and teach `mlcroissant` to read it.

[PR #942](https://github.com/mlcommons/croissant/pull/942), which added DICOM images, is a complete example of a format that uses an existing extraction property.

## 1. Name the format

The name goes in the `encodingFormat` of a `FileObject` or `FileSet`. Use the [registered media type](https://www.iana.org/assignments/media-types/media-types.xhtml) if there is one, for example `application/vnd.apache.arrow.file` for Arrow files.

If there is none, propose a name in an [issue](https://github.com/mlcommons/croissant/issues) and agree on it before you write code. The URL of the format's documentation is a good candidate: ARFF files use `https://ml.cms.waikato.ac.nz/weka/arff.html`.

## 2. Choose how fields are extracted

A field says which part of the file it needs in [`extract`](../croissant-spec-1.1.md#extract). Use an existing property if you can:

- `column`, if the file is a table.
- `fileProperty` with the value `content`, if each file is one value, such as an image or a recording.
- `jsonPath`, if the content is JSON.

A new property, such as an `xPath` for XML, changes the Croissant vocabulary, so discuss it in an issue first. Section 4 lists what it involves.

## 3. Read the format in `mlcroissant`

The paths below are relative to `python/mlcroissant/mlcroissant/_src`.

1. Add the name to `EncodingFormat` in `core/constants.py`:

   ```python
   ARROW = "application/vnd.apache.arrow.file"
   ```

2. Read the file in `Read._read_file_content`, in `operation_graph/operations/read.py`. It returns a pandas `DataFrame`. For a table, the columns must have the names that the fields use in `column`:

   ```python
   elif encoding_format == EncodingFormat.ARROW:
       return pd.read_feather(read_file)
   ```

   For a format read with `fileProperty`, return one row with the content: `pd.DataFrame({FileProperty.content: [content]})`.

3. If you need a new library, keep it optional. Import it in `core/optional.py`, add an extra to `python/mlcroissant/pyproject.toml` (and to the `dev` extra, so that the tests can use it), and raise an error that says what to install when it is missing. See `_read_dicom_file` for an example.

4. Add a small dataset in `datasets/1.1/<name>`, with its `metadata.json` and a few records of data, and generate the expected output from `python/mlcroissant`:

   ```bash
   NAME=my-dataset
   RECORD_SET=my-record-set
   mlcroissant load --jsonld ../../datasets/1.1/$NAME/metadata.json \
       --record_set $RECORD_SET --num_records -1 --update_output
   ```

   Check the generated file in `output/` and commit it with the dataset. Then add the dataset to `test_hermetic_loading_1_1` in `datasets_test.py` and run `pytest mlcroissant/_src/datasets_test.py -k hermetic_loading_1_1`. If you wrote a function to read the file, test it in `read_test.py`, including the error for the missing library.

## 4. Add a new extraction property

Take `jsonPath` as the model. For an `xPath` property:

1. In `core/constants.py`, add `ML_COMMONS_X_PATH`.
2. In `structure_graph/nodes/source.py`, add an `x_path` field to `Extract` with `url=constants.ML_COMMONS_X_PATH`, which ties it to `xPath` in the JSON-LD. Add it to `exclusive_with` of `column`, to `__eq__` and to `__hash__`. Return it from `Source.get_column`: this is the name of the column that the reader must produce.
3. In `operation_graph/operations/read.py`, add a value to `ReadingMethod` and return it from `_reading_method`, so that fields which need different ways of reading the same file are refused. Then read the file into a `DataFrame` with one column for each expression in `self.fields`. Each row is a record, so the expressions must return the same number of values, in the same order.
4. In `core/rdf.py`, add `"xPath": "cr:xPath"` to `make_context`, and to the expected context in `test_make_context` (`core/json_ld_test.py`). Datasets that use the property need the same line in their `@context`; without it the property is dropped, and a field that only has an `xPath` in its `extract` fails validation. Once the key is in `make_context`, existing datasets that lack it print a warning about a non-standard `@context`.
5. Document the property in the table of the [`Extract` section](../croissant-spec-1.1.md#extract), in the `@context` of the specification and in [`croissant.ttl`](../croissant.ttl).
