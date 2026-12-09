"""Packaged acquisition control schemas, separate from normalized table schemas."""
from functools import lru_cache
from importlib.resources import files
import json
from jsonschema import Draft202012Validator, FormatChecker
from drift_data.storage.store import StorageError

@lru_cache(maxsize=2)
def validator(name):
    schemas=json.loads(files("drift_data").joinpath("contracts/acquisition.schema.json").read_text())
    schema=schemas[name]
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema,format_checker=FormatChecker())

def validate(name,value):
    if not validator(name).is_valid(value):
        raise StorageError("Acquisition control schema failure")
