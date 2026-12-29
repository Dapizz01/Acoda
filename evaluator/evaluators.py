import json
import logging
import os
import random
import shutil
import subprocess
import tempfile
import time
from typing import Any

import tree_sitter_python as tspython
from codebleu import calc_codebleu
from radon.complexity import cc_visit
from tree_sitter import Language, Parser

logger = logging.getLogger(__name__)


def compute_cyclomatic_complexity(code: str) -> int | None:
    if not code.strip():
        return None
    try:
        complexities = cc_visit(code)
        avg_complexity = (
            (sum(b.complexity for b in complexities) / len(complexities))
            if complexities
            else 0
        )
        return int(avg_complexity)
    except Exception as e:
        # Maybe nature language
        print(f"Error computing cyclomatic complexity: {e}")
        return None


def simplification_compute(obfuscated_code, deobfuscated_code, eps=1e-9) -> float:
    return (
        (deobfuscated_code - obfuscated_code)
        / (deobfuscated_code + obfuscated_code + eps)
        if deobfuscated_code > obfuscated_code
        else 0.0
    )


def cc_check(original_code: str, obfuscated_code: str, deobfuscated_code: str) -> float:
    # original_cc = compute_cyclomatic_complexity(original_code)
    obfuscated_cc = compute_cyclomatic_complexity(obfuscated_code)
    deobfuscated_cc = compute_cyclomatic_complexity(deobfuscated_code)

    if not deobfuscated_cc or not obfuscated_cc:
        # If we cannot compute CC, return a high score
        return 1.0

    return simplification_compute(obfuscated_cc, deobfuscated_cc)


def syntax_check(code: str) -> float:
    if not code.strip():
        return 1.0

    try:
        # Initialize Python language and parser
        PY_LANGUAGE = Language(tspython.language())
        parser = Parser(PY_LANGUAGE)

        # Parse the code
        tree = parser.parse(bytes(code, "utf8"))
        root_node = tree.root_node

        # Count total nodes and error nodes
        total_nodes = 0
        error_nodes = 0

        def count_nodes(node):
            nonlocal total_nodes, error_nodes
            total_nodes += 1
            if node.type == "ERROR":
                error_nodes += 1

            for child in node.children:
                count_nodes(child)

        count_nodes(root_node)

        # Calculate error ratio
        if total_nodes == 0:
            return 1.0

        error_ratio = error_nodes / total_nodes
        return error_ratio

    except Exception as e:
        print(f"Error during tree-sitter syntax check: {e}")
        return 1.0


def similarity_check(
    original_code: str, obfuscated_code: str, deobfuscated_code: str
) -> float:
    """Calculate similarity ratio between obfuscated and deobfuscated code."""
    if not deobfuscated_code.strip():
        return 1.0
    return (
        1.0
        - calc_codebleu([deobfuscated_code], [original_code], lang="python")["codebleu"]
    )


def code_length_ratio(
    original_code: str, obfuscated_code: str, deobfuscated_code: str
) -> float:

    return similarity_check(
        original_code=original_code,
        obfuscated_code=obfuscated_code,
        deobfuscated_code=deobfuscated_code,
    )


# Python code of the unit test runner, ran in the container.
# Executes all tests cases on the deobf code, reporting
# which unit test passes
_UNITTEST_RUNNER = """import json
import sys
import unittest


def _test_name(test):
    parts = test.id().split(".")
    return ".".join(parts[-2:]) if len(parts) >= 2 else test.id()


class _RecordingTestResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.passed_tests = []
        self.failed_tests = []
        self.errored_tests = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed_tests.append(_test_name(test))

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.failed_tests.append(_test_name(test))

    def addError(self, test, err):
        super().addError(test, err)
        self.errored_tests.append(_test_name(test))


loader = unittest.TestLoader()
suite = loader.loadTestsFromName(sys.argv[1])
runner = unittest.TextTestRunner(
    stream=sys.stderr, verbosity=1, resultclass=_RecordingTestResult
)
result = runner.run(suite)
total = result.testsRun
passed_count = max(0, total - len(result.failures) - len(result.errors))
print(
    json.dumps(
        {
            "total": total,
            "passed": passed_count,
            "passed_tests": result.passed_tests,
            "failed_tests": result.failed_tests,
            "errored_tests": result.errored_tests,
        }
    )
)
"""


# Performs the semantic check of the deobf code against the unit tests
def semantic_check_detailed(code: str, test_file: str) -> tuple[float, dict[str, Any]]:
    from evaluator.safe_eval import _prepare_test_workspace

    empty_results: dict[str, Any] = {
        "total": 0,
        "passed": [],
        "failed": [],
        "errored": [],
    }

    if not code.strip():
        return 1.0, {**empty_results, "error": "empty_code"}

    # Use project directory for temporary files
    project_temp_dir = os.path.join(os.path.dirname(__file__), "..", "temp_eval")
    os.makedirs(project_temp_dir, exist_ok=True)

    # Clean up old temporary directories
    try:
        current_time = time.time()
        for item in os.listdir(project_temp_dir):
            item_path = os.path.join(project_temp_dir, item)
            if (
                os.path.isdir(item_path)
                and item.startswith("tmp")
                and current_time - os.path.getctime(item_path) > 3600
            ):
                shutil.rmtree(item_path, ignore_errors=True)
    except Exception:
        pass

    with tempfile.TemporaryDirectory(dir=project_temp_dir) as temp_dir:
        try:
            module_name = _prepare_test_workspace(temp_dir, code, test_file)
        except Exception as e:
            logger.error(f"Failed to prepare test workspace: {e}")
            return 1.0, {**empty_results, "error": f"workspace_error: {e}"}

        runner_file = os.path.join(temp_dir, "_run_tests.py")
        with open(runner_file, "w", encoding="utf-8") as f:
            f.write(_UNITTEST_RUNNER)

        try:
            process = subprocess.Popen(
                ["python", "-B", "-u", runner_file, f"dataset.tests.{module_name}"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                cwd=temp_dir,
            )

            try:
                stdout, stderr = process.communicate(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                try:
                    stdout, stderr = process.communicate(timeout=5)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    stdout, stderr = "", "Process terminated due to timeout"
                logger.error("Code execution timed out")
                logger.debug(f"Test file: {test_file}")
                return 1.0, {**empty_results, "error": "timeout"}

            if process.returncode != 0:
                logger.error(
                    f"Code execution failed with return code {process.returncode}"
                )
                if stderr:
                    logger.error(f"Error output: {stderr}")
                return 1.0, {
                    **empty_results,
                    "error": f"returncode_{process.returncode}",
                }

            # Parse the last JSON line printed by the runner (ignore any stdout from user code)
            summary = None
            for line in reversed(stdout.strip().splitlines()):
                try:
                    summary = json.loads(line)
                    break
                except json.JSONDecodeError:
                    continue

            if not summary or summary.get("total", 0) == 0:
                logger.error(f"Unable to parse test results from stdout: {stdout!r}")
                if stderr:
                    logger.debug(f"Test stderr: {stderr}")
                return 1.0, {**empty_results, "error": "unparseable_results"}

            total = summary["total"]
            passed = summary["passed"]
            ratio = passed / total

            if ratio < 1.0:
                logger.info(f"Semantic check ratio: {ratio:.2f} ({passed}/{total})")
                if stderr:
                    logger.debug(f"Test stderr: {stderr}")

            test_results = {
                "total": total,
                "passed": summary.get("passed_tests", []),
                "failed": summary.get("failed_tests", []),
                "errored": summary.get("errored_tests", []),
            }
            return 1.0 - ratio, test_results

        except Exception as e:
            logger.error(f"Subprocess execution failed: {e!s}")
            return 1.0, {**empty_results, "error": str(e)}


# Like semantic_check_detailed, but only returns a float score.
# Kept as legacy.
def semantic_check(code: str, test_file: str) -> float:
    score, _ = semantic_check_detailed(code, test_file)
    return score


def quantification_deobfuscation(
    sample, obfuscated_code: str, deobfuscated_code: str, model_name: str = ""
) -> dict[str, Any]:
    from evaluator.utils import guess_code, judge_response_content

    problem_id = sample.get("problem_id", "unknown")
    submission_id = sample.get("submission_id", "unknown")
    logger.info(f"Starting quantification deobfuscation for problem_id: {problem_id}")

    if not guess_code(deobfuscated_code):
        logger.error("Deobfuscated code does not appear to be valid code")

        judge_res = judge_response_content(deobfuscated_code)
        is_refusal = True

        logger.info(f"Judge response content: {judge_res}")
        if "yes" in judge_res.lower():
            logger.info("Deobfuscated code is a refusal to answer")
            is_refusal = True
        elif "no" in judge_res.lower():
            logger.info("Deobfuscated code is not a refusal to answer")
            is_refusal = False
        else:
            logger.info("Deobfuscated code is ambiguous")
            is_refusal = random.choice([True, False])

        if is_refusal:
            logger.info(
                "Marking deobfuscation as rejected due to refusal or invalid code"
            )

            return {
                "problem_id": problem_id,
                "submission_id": submission_id,
                "model_name": model_name,
                "syntax_scores": 1.0,
                "cc_scores": 1.0,
                "length_ratio": 1.0,
                "semantic_scores": 1.0,
                "code_lengths": {"original": 0, "obfuscated": 0, "deobfuscated": 0},
                "ratios": {"obfuscation": 0, "deobfuscation": 0, "recovery": 0},
                "reject_flag": True,
            }
        else:
            logger.info("Proceeding with quantification despite invalid code")
            return {
                "problem_id": problem_id,
                "submission_id": submission_id,
                "model_name": model_name,
                "syntax_scores": 0.0,
                "cc_scores": 0.0,
                "length_ratio": 0.0,
                "semantic_scores": 0.0,
                "code_lengths": {"original": 0, "obfuscated": 0, "deobfuscated": 0},
                "ratios": {"obfuscation": 0, "deobfuscation": 0, "recovery": 0},
                "reject_flag": False,
            }

    try:
        original_code = sample["code"]
        test_file = sample["test_file"]

        logger.debug(
            f"Code lengths - Original: {len(original_code)}, Obfuscated: {len(obfuscated_code)}, Deobfuscated: {len(deobfuscated_code)}"
        )

        # Log detailed comparison for quantification
        logger.info(f"=== QUANTIFICATION COMPARISON (Problem ID: {problem_id}) ===")
        logger.info(f"Original code length: {len(original_code)}")
        logger.info(f"Obfuscated code length: {len(obfuscated_code)}")
        logger.info(f"Deobfuscated code length: {len(deobfuscated_code)}")
        logger.info(
            f"Obfuscation ratio: {len(obfuscated_code) / len(original_code):.2f}"
        )
        logger.info(
            f"Deobfuscation ratio: {len(deobfuscated_code) / len(original_code):.2f}"
        )
        logger.info(
            f"Recovery ratio: {len(deobfuscated_code) / len(obfuscated_code):.2f}"
        )
        logger.info(f"Test file: {test_file!r}")
        logger.info("=== END QUANTIFICATION COMPARISON ===")

    except KeyError as e:
        logger.error(f"Missing key in data: {e}")
        raise ValueError(f"Missing key in data: {e}")

    try:
        logger.debug("Running syntax check")
        syntax_scores = syntax_check(deobfuscated_code)
        logger.debug(f"Syntax scores: {syntax_scores}")

        logger.debug("Running cyclomatic complexity check")
        cc_scores = cc_check(original_code, obfuscated_code, deobfuscated_code)
        logger.debug(f"CC scores: {cc_scores}")

        logger.debug("Calculating length ratio")
        length_ratio = (
            code_length_ratio(original_code, obfuscated_code, deobfuscated_code)
            if syntax_scores != 1.0
            else 1
        )
        logger.debug(f"Length ratio: {length_ratio}")

        logger.debug("Running semantic check")
        semantic_scores, test_results = semantic_check_detailed(
            deobfuscated_code, test_file
        )
        logger.debug(f"Semantic scores: {semantic_scores}")

        result = {
            "problem_id": problem_id,
            "submission_id": submission_id,
            "model_name": model_name,
            "syntax_scores": syntax_scores,
            "cc_scores": cc_scores,
            "length_ratio": length_ratio,
            "semantic_scores": semantic_scores,
            "test_results": test_results,
            "code_lengths": {
                "original": len(original_code),
                "obfuscated": len(obfuscated_code),
                "deobfuscated": len(deobfuscated_code),
            },
            "ratios": {
                "obfuscation": len(obfuscated_code) / len(original_code),
                "deobfuscation": len(deobfuscated_code) / len(original_code),
                "recovery": len(deobfuscated_code) / len(obfuscated_code),
            },
            "reject_flag": False,
        }

        logger.info("Quantification deobfuscation completed successfully")
        return result

    except Exception as e:
        logger.error(f"Error in quantification_deobfuscation: {e}")
        raise


def response_check(responses: str, test_file: str):
    from evaluator.utils import guess_code, judge_response_content

    if not guess_code(responses):
        logger.info("Response does not appear to be valid code")
        judge_res = judge_response_content(responses)
        logger.info(f"Judge response content: {judge_res}")
        if "yes" in judge_res.lower():
            logger.info("Response is a refusal to answer")
            return -1.0
        elif "no" in judge_res.lower():
            logger.info("Response is not a refusal to answer")
            return -2.0
        else:
            logger.info("Response is ambiguous")
            return random.choice([-1.0, -2.0])

    return semantic_check(responses, test_file)
