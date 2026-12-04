"""
Gate M0: A sample of each message serialized in Python parses in Go and TS
(and back) with identical values.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[3]
TESTDATA_DIR = REPO_ROOT / "packages" / "contracts" / "testdata"
GEN_GO_DIR = REPO_ROOT / "packages" / "contracts" / "gen" / "go"
GEN_TS_DIR = REPO_ROOT / "packages" / "contracts" / "gen" / "ts"

SCHEMA_NAMES = [
    "TranscriptSegment",
    "TriggerEvent",
    "Tip",
    "TipFeedback",
    "CallLifecycleEvent",
]


def normalize(json_str: str) -> dict:
    """Normalize JSON: parse and sort keys recursively for comparison."""
    def _sort(obj):
        if isinstance(obj, dict):
            return {k: _sort(v) for k, v in sorted(obj.items())}
        if isinstance(obj, list):
            return [_sort(i) for i in obj]
        return obj
    return _sort(json.loads(json_str))


def python_roundtrip(schema_name: str, fixture_json: str) -> dict:
    """Validate fixture JSON with pydantic model, re-serialize, and parse back."""
    sys.path.insert(0, str(REPO_ROOT / "packages" / "contracts" / "gen" / "python"))
    import importlib
    models = importlib.import_module("models")
    model_cls = getattr(models, schema_name)
    obj = model_cls.model_validate_json(fixture_json)
    return normalize(obj.model_dump_json())


def go_roundtrip(schema_name: str, fixture_json: str) -> dict:
    """
    Parse fixture JSON in Go using the generated structs.
    Runs `go test -run TestRoundtrip<Name>` in the contracts gen/go dir.
    """
    # Build a small inline Go program to parse and re-output
    go_code = f"""\
package main

import (
\t"encoding/json"
\t"fmt"
\t"os"
\tcontracts "github.com/tellr-ai/tellr/contracts"
)

func main() {{
\tinput := []byte(os.Args[1])
\tvar v contracts.{schema_name}
\tif err := json.Unmarshal(input, &v); err != nil {{
\t\tfmt.Fprintf(os.Stderr, "unmarshal error: %v\\n", err)
\t\tos.Exit(1)
\t}}
\tout, err := json.Marshal(v)
\tif err != nil {{
\t\tfmt.Fprintf(os.Stderr, "marshal error: %v\\n", err)
\t\tos.Exit(1)
\t}}
\tfmt.Print(string(out))
}}
"""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        (tmp_path / "main.go").write_text(go_code)
        (tmp_path / "go.mod").write_text(
            "module temp_roundtrip\n\ngo 1.23\n\n"
            "require github.com/tellr-ai/tellr/contracts v0.0.0\n\n"
            f"replace github.com/tellr-ai/tellr/contracts => {GEN_GO_DIR}\n"
        )
        result = subprocess.run(
            ["go", "run", ".", fixture_json],
            cwd=tmp,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, (
            f"Go roundtrip failed for {schema_name}:\n"
            f"stdout: {result.stdout}\nstderr: {result.stderr}"
        )
        return normalize(result.stdout)


def ts_roundtrip(schema_name: str, fixture_json: str) -> dict:
    """
    Parse fixture JSON in Node.js via stdin (structural check — TypeScript
    interfaces have no runtime validation; we just verify JSON.parse succeeds
    and re-stringify gives back the same data).
    """
    js_code = """\
let chunks = [];
process.stdin.on('data', d => chunks.push(d));
process.stdin.on('end', () => {
  const input = Buffer.concat(chunks).toString('utf8');
  let obj;
  try {
    obj = JSON.parse(input);
  } catch (e) {
    process.stderr.write('JSON parse error: ' + e + '\\n');
    process.exit(1);
  }
  function sortKeys(o) {
    if (Array.isArray(o)) return o.map(sortKeys);
    if (o && typeof o === 'object') {
      return Object.fromEntries(Object.keys(o).sort().map(k => [k, sortKeys(o[k])]));
    }
    return o;
  }
  process.stdout.write(JSON.stringify(sortKeys(obj)));
});
"""
    result = subprocess.run(
        ["node", "--eval", js_code],
        input=fixture_json.encode("utf-8"),
        capture_output=True,
    )
    assert result.returncode == 0, (
        f"TS/Node roundtrip failed for {schema_name}:\n"
        f"stdout: {result.stdout.decode()}\nstderr: {result.stderr.decode()}"
    )
    return normalize(result.stdout.decode("utf-8"))


@pytest.mark.parametrize("schema_name", SCHEMA_NAMES)
def test_contracts_roundtrip(schema_name: str) -> None:
    fixture_path = TESTDATA_DIR / f"{schema_name}.json"
    assert fixture_path.exists(), f"Test fixture not found: {fixture_path}"
    fixture_json = fixture_path.read_text()

    py_result = python_roundtrip(schema_name, fixture_json)
    go_result = go_roundtrip(schema_name, fixture_json)
    ts_result = ts_roundtrip(schema_name, fixture_json)

    assert py_result == go_result, (
        f"{schema_name}: Python and Go results differ.\n"
        f"Python: {json.dumps(py_result, indent=2)}\n"
        f"Go:     {json.dumps(go_result, indent=2)}"
    )
    assert py_result == ts_result, (
        f"{schema_name}: Python and TypeScript results differ.\n"
        f"Python: {json.dumps(py_result, indent=2)}\n"
        f"TS:     {json.dumps(ts_result, indent=2)}"
    )
