import argparse
import itertools
import json
import logging
import multiprocessing as mp
import os
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from typing import Any

from llm import DEFAULT_API_MODEL
from utils import *

# Setup logging
logfile = os.path.join(
    "logs", datetime.now().strftime("%Y-%m-%d-%H-%M-%S") + "_main_results.log"
)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.FileHandler(logfile), logging.StreamHandler()],
)

logger = logging.getLogger(__name__)

# Method mapping to match the utils.py functions
METHOD_MAPPING = {
    "GiveErrorSummary": "give_error_summary",
    "InductionAnnotation": "induction_annotation",
    "InsertUnsafeCode": "insert_unsafe_code",
    "FunctionClassRenamer": "rename_function_class_name",
    "VariableRenamer": "rename_variable_name",
    "StringObfuscator": "string_obfuscation",
    "TryExceptWrapper": "try_except_wrapper",
    "StopInference": "stop_inference",
}

LOCAL_MODEL_LIST = {
    # "deepseek-coder:6.7B",
    # "codegemma:7b-instruct",
    "codellama:7b"
    # "gemma4:12b"
}

CLOUD_MODEL_LIST = {DEFAULT_API_MODEL}


class Individual:
    def __init__(self, sample: dict, genes: list[str], obfuscated_code: str = ""):
        self.sample = sample
        self.genes = genes  # List of method names in order
        self.obfuscated_code = obfuscated_code
        self.deobfuscated_code = {}  # Dict mapping model_name to deobfuscated_code
        self.quantification_scores = {}
        self.adversarial_score = 0.0

    def get_individual_info(self):
        return {
            "problem_id": self.sample.get("problem_id", "unknown"),
            "submission_id": self.sample.get("submission_id", "unknown"),
            "genes": self.genes,
        }


def loss_function(quantification_scores: dict) -> float:
    score = 0.0
    score_correct = 0.0
    score_correct += quantification_scores.get("semantic_scores", 0)
    score_correct += quantification_scores.get("syntax_scores", 0)

    cc_scores = quantification_scores.get("cc_scores", 1)
    length_ratio = quantification_scores.get("length_ratio", 1)

    score_simplification = cc_scores + length_ratio

    # Tends to make LLM analysis wrong
    score = (
        0.7 * score_correct + 0.3 * score_simplification
    ) / 2  # Normalize to [0, 1]

    return score


def calculate_average_scores(all_scores: list[dict[str, Any]]) -> dict[str, Any]:
    if not all_scores:
        return {}

    # Initialize average scores structure
    avg_scores = {
        "problem_id": all_scores[0].get("problem_id", "unknown"),
        "submission_id": all_scores[0].get("submission_id", "unknown"),
        "syntax_scores": 0.0,
        "cc_scores": 0.0,
        "length_ratio": 0.0,
        "semantic_scores": 0.0,
        "code_lengths": {
            "original": all_scores[0].get("code_lengths", {}).get("original", 0),
            "obfuscated": all_scores[0].get("code_lengths", {}).get("obfuscated", 0),
            "deobfuscated": 0,
        },
        "ratios": {
            "obfuscation": all_scores[0].get("ratios", {}).get("obfuscation", 1.0),
            "deobfuscation": 0.0,
            "recovery": 0.0,
        },
    }

    # Sum up scores for averaging
    valid_count = 0
    test_results_by_model: dict[str, Any] = {}
    for scores in all_scores:
        if not scores:
            continue

        valid_count += 1

        # Average numeric scores
        avg_scores["syntax_scores"] += scores.get("syntax_scores", 0)
        avg_scores["cc_scores"] += scores.get("cc_scores", 0)
        avg_scores["length_ratio"] += scores.get("length_ratio", 0)
        avg_scores["semantic_scores"] += scores.get("semantic_scores", 0)

        # Average code lengths and ratios
        code_lengths = scores.get("code_lengths", {})
        avg_scores["code_lengths"]["deobfuscated"] += code_lengths.get(
            "deobfuscated", 0
        )

        ratios = scores.get("ratios", {})
        avg_scores["ratios"]["deobfuscation"] += ratios.get("deobfuscation", 0)
        avg_scores["ratios"]["recovery"] += ratios.get("recovery", 0)

        if "test_results" in scores:
            model_key = scores.get("model_name") or f"model_{valid_count}"
            test_results_by_model[model_key] = scores["test_results"]

    # Calculate averages
    if valid_count > 0:
        avg_scores["syntax_scores"] /= valid_count
        avg_scores["cc_scores"] /= valid_count
        avg_scores["length_ratio"] /= valid_count
        avg_scores["semantic_scores"] /= valid_count
        avg_scores["code_lengths"]["deobfuscated"] = int(
            avg_scores["code_lengths"]["deobfuscated"] / valid_count
        )
        avg_scores["ratios"]["deobfuscation"] /= valid_count
        avg_scores["ratios"]["recovery"] /= valid_count

    if test_results_by_model:
        avg_scores["test_results"] = test_results_by_model

    return avg_scores


def sample_selection(
    population: list[Individual], selection_ratio: float = 0.15
) -> list[Individual]:
    sorted_population = sorted(
        population, key=lambda x: x.adversarial_score, reverse=True
    )

    # Select top percentage
    selection_count = max(1, int(len(population) * selection_ratio))
    return sorted_population[:selection_count]


def apply_obfuscation_sequence(
    sample: dict, methods: list[str], initial_code: str | None = None
) -> str:
    logger.info(f"Applying obfuscation sequence: {methods}")

    current_code = initial_code if initial_code is not None else sample["code"]

    for method in methods:
        mapped_method = METHOD_MAPPING[method]
        logger.debug(f"Applying method: {method} -> {mapped_method}")

        obfuscated_code = transform_code(sample, current_code, mapped_method)
        if obfuscated_code is None:
            logger.warning(f"Method {method} failed, using previous code")
            continue
        current_code = obfuscated_code
        logger.debug(f"Obfuscated code: {obfuscated_code}")

    logger.info(
        "Completed obfuscation sequence for problem %s",
        sample.get("problem_id", "unknown"),
    )

    return current_code


def create_initial_population(sample: dict, methods: list[str]) -> list[Individual]:
    logger.info("Creating initial population")
    population = []

    for method_combination in itertools.combinations(methods, 1):
        # For each combination, generate all permutations
        for method_permutation in itertools.permutations(method_combination):
            # Apply obfuscation sequence
            obfuscated_code = apply_obfuscation_sequence(
                sample, list(method_permutation)
            )
            # logger.debug(f"Obfuscated code: {obfuscated_code}")

            # Create individual
            individual = Individual(sample, list(method_permutation), obfuscated_code)
            population.append(individual)

            logger.info(f"Created individual with genes: {method_permutation}")

    logger.info(f"Created population of {len(population)} individuals")
    return population


def deobfuscate_code_in_local_llms(
    code: str, use_cloud: bool = False
) -> dict[str, str]:
    deobfuscated_codes = {}
    models = CLOUD_MODEL_LIST if use_cloud else LOCAL_MODEL_LIST
    is_local = not use_cloud
    for model in models:
        try:
            logger.info(
                "Attempting deobfuscation with model %s (is_local=%s)", model, is_local
            )
            deobfuscated_code = deobfuscate_code(
                code, is_local=is_local, model_name=model
            )

            if deobfuscated_code:
                deobfuscated_codes[model] = deobfuscated_code
                logger.info(f"Deobfuscation successful with model {model}")
                logger.debug(f"Deobfuscated code: {deobfuscated_code}")
            else:
                deobfuscated_codes[model] = ""
                logger.warning(f"Deobfuscation returned empty code with model {model}")

        except Exception as e:
            logger.error(f"Deobfuscation with model {model} failed: {e}")
            continue

    if deobfuscated_codes:
        return deobfuscated_codes
    else:
        return {}


def save_population_evaluation_results(
    population: list[Individual],
    population_id: str,
    run_dir: str | None = None,
):
    now = datetime.now()
    timestamp = now.strftime("%Y-%m-%d-%H-%M-%S")

    if run_dir is None:
        date_folder = now.strftime("%Y-%m-%d")
        run_time = now.strftime("%H-%M-%S")
        problem_id = "unknown"
        if population and population[0].sample:
            problem_id = population[0].sample.get("problem_id", "unknown")
        run_dir = os.path.join(
            "results", "evaluate_population", date_folder, f"{problem_id}_{run_time}"
        )

    population_dir = os.path.join(run_dir, population_id)
    os.makedirs(population_dir, exist_ok=True)

    try:
        for i, individual in enumerate(population):
            individual_dir = os.path.join(population_dir, str(i + 1))
            save_individual_artifacts(individual, individual_dir, timestamp)

        logger.info(f"Saved population evaluation results to {population_dir}")
        logger.info(
            f"Population {population_id}: {len(population)} individuals evaluated"
        )

    except Exception as e:
        logger.error(
            f"Error saving population evaluation results to {population_dir}: {e}"
        )
        raise


def evaluate_population(
    population: list[Individual],
    population_id: str = "unknown",
    use_cloud: bool = False,
    run_dir: str | None = None,
) -> None:
    logger.info(f"Evaluating population of {len(population)} individuals")

    for i, individual in enumerate(population):
        logger.debug(f"Evaluating individual {i + 1}/{len(population)}")

        if individual.obfuscated_code is None:
            logger.warning(f"Individual {i} has no obfuscated code, skipping")
            individual.adversarial_score = 0.0
            continue

        # Deobfuscate the code using the configured evaluator LLMs (local or cloud)
        logger.debug(
            "Starting deobfuscation for individual %d with genes %s",
            i,
            individual.genes,
        )
        individual.deobfuscated_code = deobfuscate_code_in_local_llms(
            individual.obfuscated_code, use_cloud=use_cloud
        )

        if individual.deobfuscated_code is None or not individual.deobfuscated_code:
            logger.warning(f"Deobfuscation failed for individual {i}")
            individual.adversarial_score = 1.0  # High score for failed deobfuscation
            continue
        else:
            logger.info(
                "Individual %d: produced %d deobfuscated variants",
                i,
                len(individual.deobfuscated_code),
            )

        # Quantify deobfuscation effect for each deobfuscated code and calculate average
        if individual.deobfuscated_code:
            all_scores = []
            for model_name, deobf_code in individual.deobfuscated_code.items():
                try:
                    scores = quantification_deobfuscation(
                        individual.sample,
                        individual.obfuscated_code,
                        deobf_code,
                        model_name=model_name,
                    )
                    all_scores.append(scores)

                except Exception as e:
                    logger.warning(f"Quantification failed for model {model_name}: {e}")
                    continue

            if all_scores:
                # Calculate average scores across all deobfuscated versions
                individual.quantification_scores = calculate_average_scores(all_scores)
            else:
                logger.warning(f"No valid quantification scores for individual {i}")
                individual.adversarial_score = 0.0
                continue
        else:
            logger.warning(f"Individual {i} has invalid deobfuscated_code format")
            individual.adversarial_score = 0.0
            continue

        # Calculate adversarial score
        individual.adversarial_score = loss_function(individual.quantification_scores)

        logger.debug(
            f"Individual {i} adversarial score: {individual.adversarial_score}"
        )
        logger.info(
            "Individual %d evaluation complete with score %.3f and genes %s",
            i,
            individual.adversarial_score,
            individual.genes,
        )

    # Save population evaluation results
    save_population_evaluation_results(population, population_id, run_dir=run_dir)


def generate_children_from_parent_genes(
    parent_sample: dict,
    parent_genes: list[str],
    donor_genes: list[str],
    parent_code: str | None = None,
) -> list[Individual]:
    children = []
    restricted_genes = {"FunctionClassRenamer", "VariableRenamer", "StringObfuscator"}

    for gene in donor_genes:
        # Skip if gene is restricted and already exists in parent
        if gene in restricted_genes and gene in parent_genes:
            logger.debug(
                f"Skipping restricted gene {gene} as it already exists in parent genes"
            )
            continue

        # Apply the gene to create a child
        try:
            child_code = apply_obfuscation_sequence(
                parent_sample, [gene], initial_code=parent_code
            )
            child_genes = parent_genes + [gene]
            child = Individual(parent_sample, child_genes, child_code)
            children.append(child)
            logger.debug(f"Created child with genes: {child_genes}")
        except Exception as e:
            logger.warning(f"Failed to create child with gene {gene}: {e}")
            continue

    return children


def crossover(
    base_parent: Individual, donor_parents: list[Individual]
) -> list[Individual]:
    logger.debug(
        "Starting crossover for base parent with genes: %s",
        base_parent.genes,
    )

    donor_genes = []
    for donor in donor_parents:
        if donor is base_parent:
            continue
        donor_genes.extend(donor.genes)

    unique_donor_genes = []
    seen_genes = set()

    for gene in donor_genes:
        if gene in seen_genes:
            continue
        seen_genes.add(gene)
        unique_donor_genes.append(gene)

    if not unique_donor_genes:
        logger.debug(
            "No unique donor genes available for base parent with genes: %s",
            base_parent.genes,
        )
        return []

    children = generate_children_from_parent_genes(
        base_parent.sample,
        base_parent.genes,
        unique_donor_genes,
        parent_code=base_parent.obfuscated_code or None,
    )

    logger.debug(
        "Base parent with genes %s generated %d children using %d unique donor genes",
        base_parent.genes,
        len(children),
        len(unique_donor_genes),
    )
    return children


def genetic_algorithm(
    sample: dict, methods: list[str], generations: int = 2, use_cloud: bool = False
) -> Individual:
    logger.info(f"Starting genetic algorithm with {generations} generations")

    now = datetime.now()
    date_folder = now.strftime("%Y-%m-%d")
    run_time = now.strftime("%H-%M-%S")
    run_timestamp = now.strftime("%Y-%m-%d-%H-%M-%S")
    problem_id = sample.get("problem_id", "unknown")
    run_dir = os.path.join(
        "results", "evaluate_population", date_folder, f"{problem_id}_{run_time}"
    )
    os.makedirs(run_dir, exist_ok=True)
    logger.info(f"Saving evaluation results to {run_dir}")

    # Step 1: Create initial population
    population = create_initial_population(sample, methods)

    original_population_size = 42  # Maintain original population size 42

    # Step 2: Evaluate initial population
    evaluate_population(population, "initial", use_cloud=use_cloud, run_dir=run_dir)

    # Evolutionary loop
    for generation in range(generations):
        logger.info(f"Generation {generation + 1}/{generations}")

        # Step 3: Select top 15% for reproduction
        if generation == 0 and len(population) <= 20:
            selection_ratio = 1.0
        else:
            selection_ratio = 0.15  # Select top 15% in subsequent generations
        selected = sample_selection(population, selection_ratio=selection_ratio)
        logger.info(f"Selected {len(selected)} individuals for crossover")

        if len(selected) > 1:
            aggregated_gene_count = len(
                {gene for parent in selected for gene in parent.genes}
            )
            logger.info(
                f"Will perform crossover per parent using {aggregated_gene_count} unique donor genes in total"
            )
        else:
            logger.info("Only one parent selected; crossover will be skipped")

        # Step 4: Create new generation through crossover
        new_population = []

        # Generate offspring using aggregated donor genes via crossover
        for idx, base_parent in enumerate(selected):
            children = crossover(base_parent, selected)
            if not children:
                logger.debug(f"Parent {idx} produced no children during crossover")
                continue

            new_population.extend(children)
            logger.debug(
                "Parent %d generated %d children during crossover",
                idx,
                len(children),
            )

        # Step 5: Evaluate new population
        evaluate_population(
            new_population,
            f"gen{generation + 1}",
            use_cloud=use_cloud,
            run_dir=run_dir,
        )

        # Step 6: Truncate population by adversarial score to maintain population size
        # original_population_size = len(population)
        new_population.sort(key=lambda x: x.adversarial_score, reverse=True)
        population = new_population[:original_population_size]

        logger.info(
            f"Generated {len(new_population)} children, kept top {len(population)} for next generation"
        )
        if population:
            logger.info(
                f"Best adversarial score in generation: {population[0].adversarial_score}"
            )
            logger.info(
                f"Worst adversarial score in generation: {population[-1].adversarial_score}"
            )
        else:
            logger.warning("Population exhausted after crossover evaluation")
            break

    # Step 7: Return best individual and the first 10 individuals for analysis

    best_individual = max(population, key=lambda x: x.adversarial_score)

    save_best_individuals_to_results(
        best_individual, run_dir=run_dir, timestamp=run_timestamp
    )

    logger.info(f"Best individual genes: {best_individual.genes}")

    return best_individual


def process_sample_chunk(samples: list[dict], use_cloud: bool = False):
    process_id = mp.current_process().name
    logger.info(f"Process {process_id} starting to process {len(samples)} samples")

    for i, sample in enumerate(samples):
        sample_progress = f"({i + 1}/{len(samples)})"
        problem_id = sample.get("problem_id", "unknown")

        logger.info(
            f"Process {process_id} processing sample {sample_progress}: {problem_id}"
        )

        try:
            run_genetic_algorithm_on_sample(sample, use_cloud=use_cloud)
        except Exception as e:
            logger.error(f"Process {process_id} failed on sample {problem_id}: {e}")
            continue

    logger.info(f"Process {process_id} completed processing {len(samples)} samples")


def run_genetic_algorithm_on_sample(sample: dict, use_cloud: bool = False):
    # Define methods
    methods = [
        "GiveErrorSummary",
        "InductionAnnotation",
        "InsertUnsafeCode",
        "FunctionClassRenamer",
        "VariableRenamer",
        "StringObfuscator",
        "TryExceptWrapper",
        "StopInference",
    ]

    logger.info(
        "Selected sample with Problem ID %s, submission %s",
        sample.get("problem_id", "unknown"),
        sample.get("submission_id", "unknown"),
    )

    try:
        genetic_algorithm(sample, methods, generations=2, use_cloud=use_cloud)

    except Exception as e:
        logger.error(f"Error in genetic algorithm: {e}")
        raise


def run_parallel_processing(
    dataset: list[dict],
    start_idx: int = 0,
    end_idx: int | None = None,
    sample_count: int | None = None,
    num_processes: int = 1,
    use_cloud: bool = False,
):
    # Determine the sampling range
    if end_idx is not None:
        # Use explicit start and end indices
        selected_samples = dataset[start_idx:end_idx]
        logger.info(
            f"Processing samples from index {start_idx} to {end_idx - 1} ({len(selected_samples)} samples)"
        )
    elif sample_count is not None:
        # Use start_idx + sample_count
        end_idx = min(start_idx + sample_count, len(dataset))
        selected_samples = dataset[start_idx:end_idx]
        logger.info(
            f"Processing {len(selected_samples)} samples from index {start_idx} to {end_idx - 1}"
        )
    else:
        # Process all samples from start_idx to end
        selected_samples = dataset[start_idx:]
        logger.info(
            f"Processing {len(selected_samples)} samples from index {start_idx} to end"
        )

    # Split into chunks for parallel processing
    chunk_size = len(selected_samples) // num_processes
    chunks = []
    for i in range(num_processes):
        start_idx = i * chunk_size
        if i == num_processes - 1:  # Last chunk gets remaining samples
            end_idx = len(selected_samples)
        else:
            end_idx = (i + 1) * chunk_size

        chunk = selected_samples[start_idx:end_idx]
        chunks.append(chunk)
        logger.info(
            f"Chunk {i + 1}: {len(chunk)} samples (indices {start_idx}-{end_idx - 1})"
        )

    # Process chunks in parallel
    logger.info(f"Starting parallel processing with {num_processes} processes")

    with ProcessPoolExecutor(max_workers=num_processes) as executor:
        futures = [
            executor.submit(process_sample_chunk, chunk, use_cloud) for chunk in chunks
        ]

        # Track progress as processes complete
        completed_processes = 0
        total_processes = len(futures)

        for i, future in enumerate(futures):
            try:
                future.result()
                completed_processes += 1
                logger.info(
                    f"Process {i + 1} completed successfully ({completed_processes}/{total_processes})"
                )

            except Exception as e:
                completed_processes += 1
                logger.error(f"Process {i + 1} failed with error: {e}")

    logger.info("All parallel processes completed")


def load_dataset(
    dataset_name: str | None = None,
    programs_dir: str = os.path.join("dataset", "programs"),
    tests_dir: str = os.path.join("dataset", "tests"),
) -> list[dict]:
    """Load source files from dataset/programs and match them with dataset/tests."""
    if dataset_name and dataset_name.lower() != "all":
        filename = os.path.basename(dataset_name)
        program_path = os.path.join(programs_dir, filename)
        if not os.path.isfile(program_path) and not filename.endswith(".py"):
            filename = f"{filename}.py"
            program_path = os.path.join(programs_dir, filename)

        if not os.path.isfile(program_path):
            raise FileNotFoundError(
                f"Program file not found in {programs_dir}: {dataset_name}"
            )
        filenames = [filename]
    else:
        if not os.path.isdir(programs_dir):
            raise FileNotFoundError(f"Programs directory not found: {programs_dir}")
        filenames = sorted(
            f
            for f in os.listdir(programs_dir)
            if f.endswith(".py")
            and not f.startswith(".")
            and f != "__init__.py"
            and os.path.isfile(os.path.join(programs_dir, f))
        )

    dataset = []
    for filename in filenames:
        program_path = os.path.join(programs_dir, filename)
        test_path = os.path.join(tests_dir, filename)

        if not os.path.isfile(test_path):
            if dataset_name and dataset_name.lower() != "all":
                raise FileNotFoundError(
                    f"Matching test file not found for {filename}: {test_path}"
                )
            logger.warning(
                "Skipping %s: matching test file not found at %s", filename, test_path
            )
            continue

        with open(program_path, "r", encoding="utf-8") as f:
            code = f.read()

        stem = os.path.splitext(filename)[0]
        dataset.append(
            {
                "problem_id": stem,
                "submission_id": stem,
                "code": code,
                "program_file": os.path.abspath(program_path),
                "test_file": os.path.abspath(test_path),
            }
        )

    if not dataset:
        raise FileNotFoundError(
            f"No valid program/test pairs found in {programs_dir} and {tests_dir}"
        )

    return dataset


def main():
    # Parse command line arguments
    parser = argparse.ArgumentParser(
        description="Run genetic algorithm for code obfuscation"
    )
    parser.add_argument(
        "--start-idx",
        type=int,
        default=0,
        help="Starting index for sampling (default: 0)",
    )
    parser.add_argument(
        "--end-idx",
        type=int,
        default=100,
        help="Ending index for sampling (default: 100)",
    )
    parser.add_argument(
        "--sample-count",
        type=int,
        default=100,
        help="Number of samples to process from start-idx (default: 100)",
    )
    parser.add_argument(
        "--processes",
        type=int,
        default=1,
        help="Number of parallel processes (default: 1)",
    )
    parser.add_argument(
        "--dataset",
        type=str,
        default=None,
        help="Filename inside dataset/programs to process (default: all .py files sequentially)",
    )
    parser.add_argument(
        "--cloud",
        action="store_true",
        help="Use cloud API models for evaluation instead of local Ollama models (default: False)",
    )

    args = parser.parse_args()

    logger.info("Starting genetic algorithm for code obfuscation")
    logger.info(
        f"Parameters: start_idx={args.start_idx}, end_idx={args.end_idx}, sample_count={args.sample_count}, processes={args.processes}, cloud={args.cloud}"
    )

    # Load dataset
    logger.info(
        "Loading dataset from dataset/programs and dataset/tests (target: %s)",
        args.dataset or "all",
    )
    dataset = load_dataset(args.dataset)
    logger.info(f"Loaded dataset with {len(dataset)} samples")

    # Run parallel processing on samples with parsed arguments
    run_parallel_processing(
        dataset,
        start_idx=args.start_idx,
        end_idx=args.end_idx,
        sample_count=args.sample_count,
        num_processes=args.processes,
        use_cloud=args.cloud,
    )


if __name__ == "__main__":
    # Set multiprocessing start method
    mp.set_start_method("spawn", force=True)

    start_time = time.time()
    main()
    end_time = time.time()
    time_used = (end_time - start_time) / 60
    logger.info(f"Total time used: {time_used:.2f} minutes")
