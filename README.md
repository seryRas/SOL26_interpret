# SOL26 Interpreter & Integration Tester

An interpreter for **SOL26** (a Smalltalk-inspired, pure object-oriented language) written in Python 3.14, paired with an end-to-end integration test runner in TypeScript / Node.js and a multi-stage `Containerfile`.

Detailed design notes and the UML class diagram are available in [docs/architecture.pdf](docs/architecture.pdf).

## Attribution

Developed as a university project for **IPP (Principles of Programming Languages)** at **FIT VUT Brno** (2025/2026), based on the course-provided project template and SOL2XML converter by Ondřej Ondryáš (FIT VUT):

- **Course-provided scaffolding & tools (marked in `.gitattributes`):**
  - `int/src/solint.py` — CLI entry point
  - `int/src/interpreter/{error_codes.py, exceptions.py, input_model.py}` — exit codes, base exception, and `pydantic-xml` AST models
  - `tester/src/models.ts` — test case and JSON report models
  - CLI argument parsing and `pino` logger setup in `tester/src/tester.ts`
  - `tester/sol_to_xml.py` — SOL26-to-SOL-XML parser (`lark` + `lxml`)
- **My implementation:**
  - `int/src/interpreter/interpreter.py` — static checks, class table construction, message dispatch, `super` resolution, and expression/block evaluation
  - `int/src/interpreter/types.py` — runtime value hierarchy, built-in message handlers, class descriptors, and lexical environments
  - `tester/src/parser.ts` and test discovery, filtering, execution, diffing, and reporting in `tester/src/tester.ts`
  - `Containerfile` and [docs/architecture.pdf](docs/architecture.pdf)

## Repository Structure

```text
.
├── int/                     # Python 3.14 SOL26 interpreter
│   ├── pyproject.toml       # Project metadata, mypy (strict), and ruff config
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   └── src/
│       ├── solint.py
│       └── interpreter/
│           ├── error_codes.py
│           ├── exceptions.py
│           ├── input_model.py
│           ├── interpreter.py
│           └── types.py
├── tester/                  # TypeScript / Node.js integration test runner
│   ├── package.json
│   ├── tsconfig.json
│   ├── sol_to_xml.py        # Course-provided SOL26 -> SOL-XML converter
│   └── src/
│       ├── models.ts
│       ├── parser.ts
│       └── tester.ts
├── docs/
│   └── architecture.pdf     # Implementation overview & UML class diagram
├── Containerfile            # Multi-stage Podman/Docker build (check, build, runtime, test)
└── LICENSE.md
```

## How It Works

### Interpreter (`int/`)

1. **XML AST loading & static checks (`load_program`)**: Parses SOL-XML with `lxml` and validates it into `pydantic-xml` models (sorting parameters, arguments, and assignments by their `order` attribute). Walks all method blocks to reject duplicate parameter names (`SEM_ERROR`).
2. **Class table setup (`_build_classes`)**: Registers the seven built-in classes (`Object`, `Integer`, `String`, `Block`, `Nil`, `True`, `False`) and all user-defined classes, rejecting class/method redefinitions and selector-vs-block arity mismatches (`SEM_ARITY`).
3. **Execution (`execute`)**: Looks up `Main` and its `run` method (`SEM_MAIN` if missing), creates an `InstanceValue`, and dispatches `run`.
4. **Runtime model (`types.py`)**:
   - Every value inherits from `Value`, with built-in subclasses `IntegerValue`, `StringValue`, `BooleanValue` (`TrueValue`, `FalseValue`), `NilValue`, `BlockValue`, `ClassReferenceValue`, and `InstanceValue`. `NIL`, `TRUE`, and `FALSE` are singletons.
   - `Environment` implements lexical scoping as a parent-linked chain of frames, tracking block parameters separately so assigning to a parameter raises `SEM_COLLISION`.
   - `BlockValue` captures the defining `Environment` at evaluation time to provide closure semantics.
5. **Dispatch & dynamic attributes**:
   - **Class messages**: `new`, `from:` (copying internal value/fields onto a subclass instance), and `String read`.
   - **Instance messages**: Walks the class ancestry chain for user methods, falls back to built-in `Value.send()` handlers, and finally handles dynamic instance attribute getters (`attr`) and setters (`attr:`) while preventing collisions with zero-argument user or built-in methods (`INT_INST_ATTR`).
   - **`super` dispatch**: Records the defining class of the active method in the frame (`__super_start_class`) and starts lookup from its parent with attribute fallback disabled.

**Implemented built-in messages:**

| Class | Messages |
| --- | --- |
| `Object` (`Value`) | `identicalTo:`, `equalTo:`, `asString`, `isNumber`, `isString`, `isBlock`, `isNil`, `isBoolean` |
| `Integer` | `equalTo:`, `greaterThan:`, `plus:`, `minus:`, `multiplyBy:`, `divBy:`, `asString`, `asInteger`, `timesRepeat:`, `isNumber` |
| `String` | `print`, `asString`, `asInteger`, `length`, `concatenateWith:`, `equalTo:`, `startsWith:endsBefore:`, `isString` (class: `read`) |
| `True` / `False` | `not`, `and:`, `or:`, `ifTrue:ifFalse:`, `asString`, `isBoolean` |
| `Nil` | `asString`, `isNil` |
| `Block` | `value` / `value:`… (matching arity), `whileTrue:`, `isBlock` |

### Integration Tester (`tester/`)

- Discovers `.test` files in a target directory (optionally recursively via `-r`).
- Parses SOLtest metadata headers (`***` description, `+++` category, `!C!` expected parser exit codes, `!I!` expected interpreter exit codes, `>>>` points) and detects companion `.in` (stdin) and `.out` (expected stdout) files.
- Classifies each case as `PARSE_ONLY`, `EXECUTE_ONLY` (when the source starts with `<?xml` or `<program`), or `COMBINED`.
- Filters by test name or category (`-i`, `-ic`, `-it`, `-e`, `-ec`, `-et`, plus `-g` for regex matching) and supports `--dry-run`.
- Runs `sol_to_xml.py` and `solint.py`, compares stdout against `.out` with `diff`, and emits a structured JSON `TestReport` to stdout or `-o <path>`.

## Prerequisites

- **Python** `>= 3.14` (interpreter dependencies: `pydantic`, `pydantic-xml[lxml]`; plus `lark` if running `tester/sol_to_xml.py`)
- **Node.js** `>= 24.12` and `npm` (for building and running `tester/`)
- **GNU `diff`** (used by `tester` when comparing expected `.out` files)
- **Podman** or **Docker** (optional, for container builds via `Containerfile`)

## Setup & Build

### Local setup

```bash
# 1. Python virtual environment for the interpreter (and sol_to_xml.py)
python3 -m venv .venv
.venv/bin/pip install -r int/requirements.txt -r int/requirements-dev.txt lark

# 2. Build the TypeScript integration tester
cd tester
npm ci
npm run build
cd ..
```

### Container build (`Containerfile`)

```bash
# Interpreter runtime image
podman build --target runtime -t sol26-int -f Containerfile .

# End-to-end tester image (includes runtime + sol2xml + compiled tester)
podman build --target test -t sol26-tester -f Containerfile .
```

## Usage

### Running the interpreter directly

Convert a SOL26 source file to SOL-XML and execute it:

```bash
cat << 'EOF' > /tmp/hello.sol
class Main : Object {
    run [ |
        x := 21 multiplyBy: 2.
        _ := ('Answer: ' concatenateWith: (x asString)) print.
        _ := '\n' print.
    ]
}
EOF

.venv/bin/python tester/sol_to_xml.py /tmp/hello.sol > /tmp/hello.xml
.venv/bin/python int/src/solint.py -s /tmp/hello.xml
# Output: Answer: 42
```

Interpreter CLI options:

```text
solint.py -s <source.xml> [-i <stdin.txt>] [-v | -vv]
```

Or with the container image:

```bash
podman run --rm -v /tmp:/work:ro sol26-int -s /work/hello.xml
```

### Running the integration tester

Create a directory with `.test` files (and optional `.in` / `.out` files):

```text
*** Basic output check
+++ basic
!I! 0
>>> 1

class Main : Object {
    run [ |
        _ := 'Hello\n' print.
    ]
}
```

Run the tester (point `PYTHON_CMD` to your virtual environment Python when running outside the container):

```bash
PYTHON_CMD="$PWD/.venv/bin/python" node tester/dist/tester.js -r -v /path/to/tests
```

Key tester CLI options:

- `-r, --recursive` — search subdirectories for `.test` files
- `-o, --output <path>` — write JSON report to a file instead of stdout
- `--dry-run` — discover and filter test cases without executing them
- `-i / -ic / -it <val>` and `-e / -ec / -et <val>` — include/exclude filters (name/category, category only, test name only)
- `-g` — treat include/exclude filters as regular expressions
- `-v / -vv` — INFO / DEBUG logging to stderr

Tester environment variables (all optional): `PYTHON_CMD` (default `python3`), `REPO_ROOT`, `PARSE_SCRIPT`, `INT_SCRIPT`.

## Verification & Checks

```bash
# Python static typing (strict) and linting
.venv/bin/ruff check int/src
(cd int && ../.venv/bin/mypy src)

# TypeScript typechecking and build
(cd tester && npm run typecheck && npm run build)
```

## Design Decisions & Limitations

- **External test suites**: No `.test` suite is committed in this repository; pass any directory of SOLtest cases to `tester`.
- **Optional XSD validation in `sol_to_xml.py`**: The course-provided converter checks for `parser_output_schema.xsd` next to `tester/sol_to_xml.py`. Because that schema is not bundled, it prints `Schema not found, will not validate` to stderr and still emits the XML on stdout.
- **Static vs. runtime checks**: Static checks validate XML structure, duplicate block parameters, duplicate class/method definitions, and selector arity. Variable/class lookup and inheritance chain resolution happen dynamically at runtime.
- **Integer division**: `divBy:` truncates toward zero (`int(a / b)`) and raises `INT_INVALID_ARG` (exit code `53`) on division by zero.
- **Tester lint status**: `tester/` passes strict `tsc --noEmit`, while `npm run lint` reports ESLint rule violations (primarily cyclomatic complexity and `no-explicit-any` / `restrict-template-expressions` in `tester/src/tester.ts` and `tester/src/parser.ts`).

## License

The user-authored code in this repository is licensed under the [GNU General Public License v3.0](LICENSE.md). Course-provided template files and `sol_to_xml.py` retain their original FIT VUT attribution.
