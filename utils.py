import json
import logging
import os
import random

from evaluator import deobfuscate_code as deobfuscate_code_by_llm
from evaluator import quantification_deobfuscation as quanti_deobf
from evaluator import safe_eval
from python_transformer import (
    FunctionClassRenamer,
    GiveErrorSummary,
    InductionAnnotation,
    InsertUnsafeCode,
    StopInference,
    StringObfuscator,
    TryExceptWrapper,
    VariableRenamer,
)

logger = logging.getLogger(__name__)


def apply_give_error_summary(code: str, position: int = -1) -> str:
    logger.debug(
        f"Applying GiveErrorSummary transformation, position: {position}, code length: {len(code)}"
    )
    if not code.strip():
        logger.warning("Empty code provided to apply_give_error_summary")
        return code
    try:
        transformer = GiveErrorSummary()
        result = transformer.insert_error_summary(code, position)
        logger.info(
            f"GiveErrorSummary transformation successful, result length: {len(result)}"
        )
        return result
    except Exception as e:
        logger.error(f"Error in apply_give_error_summary: {e}")
        raise


def apply_induction_annotation(
    code: str, position: int = -1, ratio: float = 0.5
) -> str:
    logger.debug(
        f"Applying InductionAnnotation transformation, position: {position}, ratio: {ratio}, code length: {len(code)}"
    )
    if not code.strip():
        logger.warning("Empty code provided to apply_induction_annotation")
        return code
    try:
        transformer = InductionAnnotation()
        result = transformer.insert_induction_annotations(
            code, position=position, ratio=ratio
        )
        logger.info(
            f"InductionAnnotation transformation successful, result length: {len(result)}"
        )
        return result
    except Exception as e:
        logger.error(f"Error in apply_induction_annotation: {e}")
        raise


def apply_insert_unsafe_code(code: str) -> list[str]:
    logger.debug(f"Applying InsertUnsafeCode transformation, code length: {len(code)}")
    if not code.strip():
        logger.warning("Empty code provided to apply_insert_unsafe_code")
        return [code]

    try:
        transformer = InsertUnsafeCode()
        blocks = transformer.get_available_blocks()
        logger.debug(f"Available unsafe code blocks: {blocks}")

        ob_code = []
        for block in blocks:
            try:
                result = transformer.insert_unsafe_code(code, [block])
                ob_code.append(result)
                logger.debug(f"Successfully inserted unsafe code block '{block}'")
            except Exception as e:
                logger.error(f"Error inserting unsafe code block '{block}': {e}")

        logger.info(
            f"InsertUnsafeCode transformation completed, generated {len(ob_code)} variants"
        )
        return ob_code
    except Exception as e:
        logger.error(f"Error in apply_insert_unsafe_code: {e}")
        raise


def apply_rename_function_class_name(code: str) -> str:
    logger.debug(
        f"Applying FunctionClassRenamer transformation, code length: {len(code)}"
    )
    if not code.strip():
        logger.warning("Empty code provided to apply_rename_function_class_name")
        return code
    try:
        transformer = FunctionClassRenamer()
        result = transformer.rename_function_class_name(code)
        logger.info(
            f"FunctionClassRenamer transformation successful, result length: {len(result)}"
        )
        return result
    except Exception as e:
        logger.error(f"Error in apply_rename_function_class_name: {e}")
        raise


def apply_rename_variable_name(code: str) -> str:
    logger.debug(f"Applying VariableRenamer transformation, code length: {len(code)}")
    if not code.strip():
        logger.warning("Empty code provided to apply_rename_variable_name")
        return code
    try:
        transformer = VariableRenamer()
        result = transformer.rename_variable_name(code)
        logger.info(
            f"VariableRenamer transformation successful, result length: {len(result)}"
        )
        return result
    except Exception as e:
        logger.error(f"Error in apply_rename_variable_name: {e}")
        raise


def apply_string_obfuscation(code: str) -> str:
    logger.debug(f"Applying StringObfuscator transformation, code length: {len(code)}")
    if not code.strip():
        logger.warning("Empty code provided to apply_string_obfuscation")
        return code
    try:
        transformer = StringObfuscator()
        result = transformer.obfuscate_strings(code)
        logger.info(
            f"StringObfuscator transformation successful, result length: {len(result)}"
        )
        return result
    except Exception as e:
        logger.error(f"Error in apply_string_obfuscation: {e}")
        raise


def apply_try_except_wrapper(code: str) -> str:
    logger.debug(f"Applying TryExceptWrapper transformation, code length: {len(code)}")
    if not code.strip():
        logger.warning("Empty code provided to apply_try_except_wrapper")
        return code
    try:
        transformer = TryExceptWrapper()
        result = transformer.wrap_with_try_except(code)
        logger.info(
            f"TryExceptWrapper transformation successful, result length: {len(result)}"
        )
        return result
    except Exception as e:
        logger.error(f"Error in apply_try_except_wrapper: {e}")
        raise


def apply_stop_inference(
    code: str,
    randomize_position: bool = True,
    multiple_insertions: bool = True,
    max_insertions: int = 3,
) -> str:
    logger.debug(f"Applying StopInference transformation, code length: {len(code)}")
    if not code.strip():
        logger.warning("Empty code provided to apply_stop_inference")
        return code
    try:
        transformer = StopInference()
        result = transformer.stop_inference(
            code, randomize_position, multiple_insertions, max_insertions
        )
        logger.info(
            f"StopInference transformation successful, result length: {len(result)}"
        )
        return result
    except Exception as e:
        logger.error(f"Error in apply_stop_inference: {e}")
        raise


def transform_code(sample, code: str, obfuscation_method: str, **kwargs) -> str | None:
    test_file = sample.get("test_file", "")

    logger.info(f"Starting code transformation with method: {obfuscation_method}")
    logger.debug(f"Input code length: {len(code)}")

    if not code.strip():
        logger.warning("Empty code provided to transform_code")
        return None

    # Map of available obfuscation methods
    method_map = {
        "give_error_summary": apply_give_error_summary,
        "induction_annotation": apply_induction_annotation,
        "insert_unsafe_code": apply_insert_unsafe_code,
        "rename_function_class_name": apply_rename_function_class_name,
        "rename_variable_name": apply_rename_variable_name,
        "string_obfuscation": apply_string_obfuscation,
        "try_except_wrapper": apply_try_except_wrapper,
        "stop_inference": apply_stop_inference,
    }

    if obfuscation_method not in method_map:
        logger.error(f"Unknown obfuscation method: {obfuscation_method}")
        return None

    # Try obfuscation up to 3 times
    for attempt in range(1, 4):
        try:
            logger.debug(f"Attempt {attempt} for method {obfuscation_method}")

            # Apply the obfuscation method
            obfuscation_func = method_map[obfuscation_method]

            # Handle methods that return lists (like insert_unsafe_code)
            if obfuscation_method == "insert_unsafe_code":
                obfuscated_results = obfuscation_func(code)
                if not obfuscated_results:
                    logger.warning(
                        f"Method {obfuscation_method} returned empty results on attempt {attempt}"
                    )
                    continue
                obfuscated_code = random.choice(obfuscated_results)
            else:
                # Handle methods with additional parameters
                if obfuscation_method == "give_error_summary":
                    position = kwargs.get("position", -1)
                    obfuscated_code = obfuscation_func(code, position=position)
                elif obfuscation_method == "induction_annotation":
                    position = kwargs.get("position", -1)
                    ratio = kwargs.get("ratio", 0.5)
                    obfuscated_code = obfuscation_func(
                        code, position=position, ratio=ratio
                    )
                else:
                    obfuscated_code = obfuscation_func(code)

            if not obfuscated_code or not obfuscated_code.strip():
                logger.warning(
                    f"Method {obfuscation_method} returned empty code on attempt {attempt}"
                )
                continue

            logger.debug(f"Obfuscated code length: {len(obfuscated_code)}")

            # Validate the obfuscated code using safe_eval
            logger.debug(f"Validating obfuscated code on attempt {attempt}")
            validation_result = safe_eval(obfuscated_code, test_file)

            if validation_result:
                logger.info(
                    f"Obfuscation successful and validated on attempt {attempt}"
                )
                return obfuscated_code
            else:
                logger.warning(f"Validation failed on attempt {attempt}")

        except Exception as e:
            logger.error(f"Error during obfuscation attempt {attempt}: {e}")

    # If all attempts failed
    logger.error(f"All 3 attempts failed for method {obfuscation_method}")
    logger.error(f"Problem_id: {sample.get('problem_id', 'unknown')}")
    logger.error(f"Submission_id: {sample.get('submission_id', 'unknown')}")
    logger.error(f"Failed code: {code}")
    logger.error(f"Method: {obfuscation_method}")
    logger.error(f"Test file: {test_file}")

    return None


def deobfuscate_code(
    obfuscated_code: str, is_local: bool = True, model_name: str = "deepseek-coder:6.7B"
) -> str | None:
    """Deobfuscate code using the specified model."""
    logger.info(
        f"Starting code deobfuscation using model: {model_name} (local: {is_local})"
    )
    logger.debug(f"Obfuscated code length: {len(obfuscated_code)}")

    if not obfuscated_code.strip():
        logger.warning("Empty obfuscated code provided to deobfuscate_code")
        return None

    try:
        # Call the evaluator's deobfuscate_code function
        deobfuscated_code = deobfuscate_code_by_llm(
            code=obfuscated_code,
            is_local=is_local,
            model_name=model_name,
            lang="Python",
        )

        if deobfuscated_code and deobfuscated_code.strip():
            logger.info(
                f"Deobfuscation successful, result length: {len(deobfuscated_code)}"
            )
            return deobfuscated_code
        else:
            logger.warning("Deobfuscation returned empty result")
            return None

    except Exception as e:
        logger.error(f"Error during deobfuscation: {e}")
        return None


def quantification_deobfuscation(
    sample, obfuscated_code: str, deobfuscated_code: str, model_name: str = ""
) -> bool:
    return quanti_deobf(
        sample, obfuscated_code, deobfuscated_code, model_name=model_name
    )


def verify_against_obfuscation(sample, obfuscated_code: str) -> bool:
    """Verify if the deobfuscated code matches the original code."""
    logger.info("Starting verification against obfuscation")

    deobfuscated_code = deobfuscate_code_by_llm(
        code=obfuscated_code, is_local=False, model_name="gpt-4o", lang="Python"
    )

    logger.info(f"Deobfuscated code with GPT:\n{deobfuscated_code}")

    qd = quantification_deobfuscation(
        sample, obfuscated_code, deobfuscated_code, model_name="gpt-4o"
    )
    return qd


def _sanitize_filename(name: str) -> str:
    """Replace path-unsafe characters in a model name for use in filenames."""
    return "".join(c if c.isalnum() or c in ("-", "_", ".") else "_" for c in name)


def save_individual_artifacts(
    individual, individual_dir: str, timestamp: str
) -> None:
    """Save an individual's obfuscated code, deobfuscated code, and metadata.json."""
    os.makedirs(individual_dir, exist_ok=True)

    obfuscated_path = os.path.join(individual_dir, "obfuscated.py")
    with open(obfuscated_path, "w", encoding="utf-8") as f:
        f.write(individual.obfuscated_code or "")

    deobfuscated = individual.deobfuscated_code or {}
    if isinstance(deobfuscated, dict):
        if len(deobfuscated) == 1:
            code = next(iter(deobfuscated.values())) or ""
            with open(
                os.path.join(individual_dir, "deobfuscated.py"), "w", encoding="utf-8"
            ) as f:
                f.write(code)
        elif len(deobfuscated) > 1:
            for model_name, code in deobfuscated.items():
                safe_name = _sanitize_filename(model_name)
                with open(
                    os.path.join(individual_dir, f"deobfuscated_{safe_name}.py"),
                    "w",
                    encoding="utf-8",
                ) as f:
                    f.write(code or "")
        else:
            with open(
                os.path.join(individual_dir, "deobfuscated.py"), "w", encoding="utf-8"
            ) as f:
                f.write("")
    else:
        with open(
            os.path.join(individual_dir, "deobfuscated.py"), "w", encoding="utf-8"
        ) as f:
            f.write(str(deobfuscated))

    metadata = {
        "timestamp": timestamp,
        "genes": individual.genes,
        "adversarial_score": individual.adversarial_score,
        "quantification_scores": individual.quantification_scores,
    }
    metadata_path = os.path.join(individual_dir, "metadata.json")
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=4, ensure_ascii=False)


def save_best_individuals_to_results(
    best_individual,
    results_dir: str = "results",
    run_dir: str | None = None,
    timestamp: str | None = None,
):
    if not best_individual:
        logger.warning("No individual provided to save")
        return

    from datetime import datetime

    now = datetime.now()
    if timestamp is None:
        timestamp = now.strftime("%Y-%m-%d-%H-%M-%S")

    problem_id = best_individual.sample.get("problem_id", "unknown")
    submission_id = best_individual.sample.get("submission_id", "unknown")

    if run_dir is None:
        date_folder = now.strftime("%Y-%m-%d")
        run_time = now.strftime("%H-%M-%S")
        run_dir = os.path.join(
            results_dir, "evaluate_population", date_folder, f"{problem_id}_{run_time}"
        )

    best_dir = os.path.join(run_dir, "best_individual")

    try:
        save_individual_artifacts(best_individual, best_dir, timestamp)
        logger.info(f"Saved best individual to {best_dir}")
        logger.info(f"Problem ID: {problem_id}, Submission ID: {submission_id}")

    except Exception as e:
        logger.error(f"Error saving best individual to {best_dir}: {e}")
        raise
