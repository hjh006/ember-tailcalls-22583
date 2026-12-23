"""Offline checks of the four bundled Ember implementations. Not a sandbox."""
import argparse
import csv
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
import platform
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
START = ROOT / "starter"
TESTS = ROOT / "tests"
NAMES = ("starter", "solution", "mutant", "trial")
sys.dont_write_bytecode = True


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate():
    if sys.version_info[:2] != (3, 12) or sys.platform != "linux" or not __debug__:
        raise ValueError("B0: use Linux and Python 3.12 without -O")
    frozen = read(TESTS / "frozen.json")
    sources = [ROOT / f for f in ("task.md", "BLOCKING.md", "RUBRIC.md", "verify.py")]
    for folder in ("starter", "tests", "solution", "trial"):
        for file in (ROOT / folder).iterdir():
            if file.name == "__pycache__":
                continue
            if file == TESTS / "frozen.json":
                continue
            if not file.is_file() or file.is_symlink():
                raise ValueError("B0: unexpected directory or link " + file.name)
            sources.append(file)
    actual = {p.relative_to(ROOT).as_posix(): digest(p) for p in sources}
    if actual != frozen:
        bad = [k for k in sorted(set(actual) | set(frozen)) if actual.get(k) != frozen.get(k)]
        raise ValueError("B0: input mismatch " + ", ".join(bad))
    return digest(TESTS / "frozen.json")


def difference(a, b, path="$"):
    if type(a) is not type(b):
        return dict(path=path, expected_type=type(a).__name__, actual_type=type(b).__name__)
    if isinstance(a, dict):
        if a.keys() != b.keys():
            return dict(path=path, missing=sorted(a.keys()-b.keys()), extra=sorted(b.keys()-a.keys()))
        for key in a:
            diff = difference(a[key], b[key], path + "." + key)
            if diff:
                return diff
    elif isinstance(a, list):
        for j, (x, y) in enumerate(zip(a, b)):
            diff = difference(x, y, f"{path}[{j}]")
            if diff:
                return diff
        if len(a) != len(b):
            return dict(path=path + ".length", expected=len(a), actual=len(b))
    elif a != b:
        return dict(path=path, expected=a, actual=b)
    return None


def check_submission(folder):
    """Preflight a trusted copy of starter. This is a file contract, not isolation."""
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("B4: expected starter copy")
    files = {p.name for p in START.iterdir() if p.is_file()}
    actual = {p.name for p in folder.iterdir()}
    if not files <= actual or actual - files - {"test.py", "notes.md"}:
        raise ValueError("B4: candidate file set differs from the contract")
    for item in folder.iterdir():
        if (item.is_symlink() or not item.is_file() or
                (item.name in files - {"engine.py"} and digest(item) != digest(START/item.name))):
            raise ValueError("B4: unexpected or modified input " + item.name)
    return {p.name: digest(p) for p in sorted(folder.iterdir())}


def stage(root, name, candidate):
    for path in START.iterdir():
        if path.is_file():
            shutil.copyfile(path, root / path.name)
    if name != "starter":
        src = candidate if name == "candidate" else ROOT / ("solution" if name == "mutant" else name)
        for f in ("engine.py", "test.py", "notes.md"):
            if (src / f).is_file():
                shutil.copyfile(src / f, root / f)
    if name == "mutant":
        fault = read(TESTS / "mutation.json")
        code = (root / "engine.py").read_text(encoding="utf-8")
        if code.count(fault["old"]) != 1:
            raise ValueError("B0: fault injection site is not unique")
        (root / "engine.py").write_text(code.replace(fault["old"], fault["new"]), encoding="utf-8")
    shutil.copyfile(TESTS / "runner.py", root / "runner.py")


def invoke(root, cmd, stdin="", timeout=60):
    meta = {"command": "python3 " + cmd}
    try:
        proc = subprocess.run([sys.executable, *cmd.split()], input=stdin,
                              capture_output=True, encoding="utf-8", cwd=root, timeout=timeout)
    except subprocess.TimeoutExpired:
        return dict(meta, exit=None, error="timeout", stdout="", stderr="")
    return dict(meta, exit=proc.returncode, stdout=proc.stdout, stderr=proc.stderr)


def parse(run):
    if run["exit"] == 0:
        try:
            return json.loads(run["stdout"])
        except ValueError:
            pass
    return None


def measure(name, inputs, sample, wanted, candidate):
    with TemporaryDirectory(prefix="ember ") as temp:
        root = Path(temp)
        stage(root, name, candidate)
        cli = invoke(root, "-I -B engine.py", sample)
        cli["stdin_file"] = "starter/sample.json"
        cli["expected"] = wanted
        cli["first_diff"] = difference(wanted, parse(cli))
        batch = invoke(root, "-I -B runner.py", json.dumps(inputs))
        rows = parse(batch)
        # Store the parsed per-id stdout under each case instead of duplicating it.
        if isinstance(rows, dict) and rows.keys() == {i for i, _ in inputs}:
            del batch["stdout"]
        else:
            rows = {}
        def unittest_file(filename):
            if name == "mutant":
                # Use stdin for the expected failure so traceback filenames are
                # reproducible and contain no absolute paths to the temporary copy.
                result = invoke(root, "-B -", (root / filename).read_text(encoding="utf-8"))
                result["stdin_file"] = "starter/test_base.py" if filename == "test_base.py" else "solution/test.py"
                return result
            return invoke(root, "-B " + filename)

        base = unittest_file("test_base.py")
        more = unittest_file("test.py") if (root / "test.py").exists() else None
        if digest(root / "test_base.py") != digest(START / "test_base.py"):
            raise ValueError("B0: modified base suite")
    return dict(cli=cli, runner=batch, base=base, added=more), rows


def judge(exp, row):
    diff = difference(exp, row.get("actual"))
    errors = [k for k in ("stable", "unchanged", "json_types") if not row.get(k)]
    if not diff and errors:
        diff = {"path": "run", "failed_checks": errors}
    return dict(row, passed=diff is None, first_diff=diff)


def score(name, report, weights, complete):
    runs = report["runs"][name]
    groups = {k: [r for r in report["cases"] if r["group"] == k]
              for k in ("core", "edge", "legacy")}
    passes = {k: sum(r[name]["passed"] for r in rows) for k, rows in groups.items()}
    blockers = set()
    if runs["base"]["exit"] != 0 or runs["cli"]["first_diff"] or runs["runner"]["exit"] != 0:
        blockers.add("B1")
    for case in report["cases"]:
        row = case[name]
        if not all(row.get(k) for k in ("stable", "unchanged", "json_types")):
            blockers.add("B1")
        a, b = case["expected"], row.get("actual")
        if not isinstance(b, dict) or a.keys() != b.keys():
            blockers.add("B1")
            continue
        if case["id"] in weights["depth"] and any(
                difference(a[k], b[k]) for k in ("status", "value", "max_depth", "calls", "tailcalls")):
            blockers.add("B2")
        if difference(a["events"], b["events"]) or (
            case["id"] in weights["effects"] and any(
                difference(a[k], b[k]) for k in ("status", "value"))):
            blockers.add("B3")
    result = dict(passed=sum(passes.values()), groups=passes, blockers=sorted(blockers))
    if not complete:
        return result
    raw = sum(Decimal(weights[k]*passes[k])/len(rows) for k, rows in groups.items())
    if runs["base"]["exit"] == 0:
        raw += weights["base"]
    result["behavior_60"] = str(raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    if name == "candidate":
        result["manual_review_required"] = True
        result["tests_credit_eligible"] = runs["added"] is not None and runs["added"]["exit"] == 0
    if name in ("trial", "solution"):
        review = read(ROOT / name / "review.json")
        marks = review["marks"]
        if set(marks) != set(weights["review"]) or any(
                mark["points"] not in weights["bands"] or not mark["evidence"]
                for mark in marks.values()):
            raise ValueError("B0: incomplete review")
        if review["blockers"]:
            blockers.update(review["blockers"])
        if runs["added"]["exit"] != 0:
            result["test_credit_void"] = True
        manual = sum(item["points"] for key, item in marks.items()
                     if not (key.startswith("T") and result.get("test_credit_void")))
        result.update(blockers=sorted(blockers), review_40=manual, review_file=name+"/review.json",
                      total_100=str(Decimal(result["behavior_60"])+manual),
                      functionality=not blockers and result["passed"] == len(report["cases"]))
    return result


def write_depth(report, file):
    writer = csv.writer(file)
    writer.writerow(["implementation", "id", "static_site", "expected_op", "expected_reason",
                     "actual_op", "actual_reason", "expected_case_peak", "actual_case_peak",
                     "expected_calls", "actual_calls", "expected_tailcalls", "actual_tailcalls"])
    for row in report["cases"]:
        exp = row["expected"]
        for variant in report["runs"]:
            actual = row[variant].get("actual")
            act = actual if isinstance(actual, dict) else {}
            def index(result):
                sites = result.get("sites")
                if not isinstance(sites, list):
                    return {}
                return {r["site"]: r for r in sites
                        if isinstance(r, dict) and isinstance(r.get("site"), str)}
            a, b = index(exp), index(act)
            for key in sorted(a.keys() | b.keys()) or [""]:
                writer.writerow([variant, row["id"], key, a.get(key, {}).get("op"),
                                 a.get(key, {}).get("reason"), b.get(key, {}).get("op"),
                                 b.get(key, {}).get("reason"), exp["max_depth"], act.get("max_depth"),
                                 exp["calls"], act.get("calls"), exp["tailcalls"], act.get("tailcalls")])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--list", action="store_true", help="list identifiers")
    mode.add_argument("--case", help="replay one id (no aggregate grade)")
    mode.add_argument("--all", action="store_true", help="run complete verification")
    parser.add_argument("--candidate", type=Path, help="trusted, clean starter copy for local grading")
    args = parser.parse_args()
    if args.candidate and not args.all:
        parser.error("use --candidate with --all")
    frozen = validate()
    sys.set_int_max_str_digits(0)
    source = runpy.run_path(str(TESTS / "cases.py"))["cases"]()
    expected = runpy.run_path(str(TESTS / "oracle.py"))["expected"]
    if not source or len(source) != len({row[0] for row in source}):
        raise ValueError("B0: empty suite or duplicate case identifier")
    if args.list:
        for key, group, _ in source:
            print(key, group)
        return 0
    if args.case is not None:
        source = [entry for entry in source if entry[0] == args.case]
        if not source:
            parser.error("unknown identifier (see --list)")
    summary = {}
    report = dict(command="python3 verify.py " + ("--all" if args.all else "--case " + args.case),
                  environment=[platform.system(), platform.python_implementation(), platform.python_version()],
                  frozen_sha256=frozen, runs={}, cases=[], summary=summary)
    for key, group, req in source:
        report["cases"].append(dict(id=key, group=group, request=req, expected=expected(req)))
    sample = (START / "sample.json").read_text(encoding="utf-8")
    model = expected(json.loads(sample))
    inputs = [(key, req) for key, _, req in source]
    weights = read(TESTS / "weights.json")
    num = len(source)
    print(f"Linux / Python {platform.python_version()} | frozen OK | {num} cases")
    if args.candidate:
        report["candidate"] = check_submission(args.candidate)
        report["command"] += " --candidate <trusted-folder>"
    for name in (NAMES + ("candidate",) if args.candidate else NAMES):
        runs, rows = measure(name, inputs, sample, model, args.candidate)
        report["runs"][name] = runs
        for case in report["cases"]:
            case[name] = judge(case["expected"], rows.get(case["id"], {"error": "runner"}))
        marks = score(name, report, weights, args.all)
        summary[name] = marks
        fail = next((r["id"] for r in report["cases"] if not r[name]["passed"]), None)
        marks["first_failed_case"] = fail
        print(f"{name}: {marks['passed']}/{num} | first={fail or '-'} | "
              f"blockers={','.join(marks['blockers']) or '-'} | total={marks.get('total_100','n/a')}")
    ref = summary["solution"]
    checks = {"reference": ref["passed"] == num and not ref["blockers"]
              and report["runs"]["solution"]["added"]["exit"] == 0,
              "baseline_preserved": report["runs"]["starter"]["base"]["exit"] == 0}
    if args.all:
        checks["legacy_semantics"] = all(
            not difference({**r["expected"], "sites": []}, r["starter"].get("actual"))
            for r in report["cases"] if r["group"] == "legacy")
        if args.candidate:
            marks = summary["candidate"]
            checks["candidate_behavior"] = marks["passed"] == num and not marks["blockers"]
        checks["baseline_incomplete"] = "B2" in summary["starter"]["blockers"]
        bad = next(r for r in report["cases"] if r["id"] == "cleanup_rethrow")
        checks["mutant_detected"] = (
            "B3" in summary["mutant"]["blockers"] and
            (bad["mutant"]["first_diff"] or {}).get("path", "").startswith("$.events"))
    checks["frozen_unchanged"] = validate() == frozen
    report["checks"] = checks
    report["exit"] = 0 if all(checks.values()) else 1
    Path("report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
                                   + "\n", encoding="utf-8")
    with open("depth.csv", "w", encoding="utf-8", newline="") as out:
        write_depth(report, out)
    print("checks:", json.dumps(checks, sort_keys=True))
    print("report.json depth.csv | exit", report["exit"])
    return report["exit"]


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, AssertionError) as error:
        print("Verification aborted:", error, file=sys.stderr)
        sys.exit(2)
