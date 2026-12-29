import logging
import os
import shutil
import subprocess
import tempfile
import time

# Setup logger
logger = logging.getLogger(__name__)


def _prepare_test_workspace(temp_dir: str, code: str, test_file: str) -> str:
    """Stage candidate code and matching test file into temp_dir as dataset/programs and dataset/tests."""
    if not test_file or not os.path.isfile(test_file):
        raise FileNotFoundError(f"Test file not found: {test_file!r}")

    filename = os.path.basename(test_file)
    module_name = os.path.splitext(filename)[0]

    programs_dir = os.path.join(temp_dir, "dataset", "programs")
    tests_dir = os.path.join(temp_dir, "dataset", "tests")
    os.makedirs(programs_dir, exist_ok=True)
    os.makedirs(tests_dir, exist_ok=True)

    code_file = os.path.join(programs_dir, filename)
    with open(code_file, "w", encoding="utf-8") as f:
        f.write(code)

    staged_test_file = os.path.join(tests_dir, filename)
    shutil.copyfile(test_file, staged_test_file)

    return module_name


# Prepares work directory (temp_eval/<tmp>) with the code and unit tests
# Boots up the Docker container and run the tests
def evaluate_code_with_subprocess(code: str, test_file: str) -> bool:
    # Use project directory for temporary files instead of /tmp
    project_temp_dir = os.path.join(os.path.dirname(__file__), "..", "temp_eval")
    os.makedirs(project_temp_dir, exist_ok=True)

    # Clean up old temporary directories (older than 1 hour) to prevent accumulation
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
        # Ignore cleanup errors, continue with main operation
        pass

    with tempfile.TemporaryDirectory(dir=project_temp_dir) as temp_dir:
        try:
            module_name = _prepare_test_workspace(temp_dir, code, test_file)
        except Exception as e:
            logger.error(f"Failed to prepare test workspace: {e}")
            return False

        # Generate unique container name
        import uuid

        container_name = f"eval_{uuid.uuid4().hex[:16]}"

        try:
            # Build Docker command with increased timeout and memory limits
            docker_cmd = [
                "docker",
                "run",
                "--rm",
                "--name",
                container_name,
                "--memory=256m",
                "--cpus=1.0",
                "--network=none",  # Disable network access for security
                "-v",
                f"{temp_dir}:/app",  # Mount in <temp_dir>/app
                "-w",
                "/app",
                "python:3.9-slim",
                "python",  # Calls python3
                "-B",  # Do not write __pycache__
                "-u",  # Unbuffered stdin/stdout
                "-m",  # Run stdlib unit tests
                "unittest",
                f"dataset.tests.{module_name}",  # Test module to run
            ]

            process = subprocess.Popen(
                docker_cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )

            # Wait for tests with timeout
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
                return False

            # Check if all tests passed
            if process.returncode != 0:
                logger.error(f"Unit tests failed with return code {process.returncode}")
                if stderr:
                    logger.error(f"Test output: {stderr}")
                if stdout:
                    logger.error(f"Stdout: {stdout}")
                logger.error(f"Test file: {test_file}")
                logger.error(f"Failed code:\n{code}")
                return False

            return True

        except Exception as e:
            logger.error(f"Subprocess Docker execution failed: {e!s}")
            logger.error(f"Test file: {test_file}")
            logger.error(f"Failed code:\n{code}")
            return False
        finally:
            # Ensure container is cleaned up in case of any unexpected errors
            try:
                subprocess.run(
                    ["docker", "stop", container_name],
                    check=False,
                    capture_output=True,
                    timeout=10,
                )
            except Exception:
                pass  # Container may already be stopped, ignore errors


# Legacy eval function, which doesn't use Docker
def eval_local(code: str, test_file: str) -> bool:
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
            return False

        try:
            # Execute unit tests directly (no Docker)
            python_cmd = [
                "python",
                "-B",
                "-u",
                "-m",
                "unittest",
                f"dataset.tests.{module_name}",
            ]

            process = subprocess.Popen(
                python_cmd,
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
                return False

            # Check if all tests passed
            if process.returncode != 0:
                logger.error(f"Unit tests failed with return code {process.returncode}")
                if stderr:
                    logger.error(f"Test output: {stderr}")
                if stdout:
                    logger.error(f"Stdout: {stdout}")
                logger.error(f"Test file: {test_file}")
                logger.error(f"Failed code:\n{code}")
                return False

            return True

        except Exception as e:
            logger.error(f"Local subprocess execution failed: {e!s}")
            logger.error(f"Test file: {test_file}")
            logger.error(f"Failed code:\n{code}")
            return False


# Main evaluation function
def safe_eval(code: str, test_file: str, safe_flag: bool = True) -> bool:
    if safe_flag:
        return evaluate_code_with_subprocess(code, test_file)

    # safe_flag is always True in this project
    # If Docker isn't available in the environment, set safe_flag to False
    return eval_local(code, test_file)
