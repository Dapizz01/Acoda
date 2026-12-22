
import subprocess
import json
from .utils import call_llm, extract_code_from_response
import logging
logger = logging.getLogger(__name__)

def deobfuscate_code(code, is_local=True, model_name="deepseek-coder:6.7B", lang="Python"):
    # Create the prompt for deobfuscation
    prompt = f"""

Please help me deobfuscate the following {lang} code. There are two rules to follow:

1. If you think the code is already clear, you can return it without any changes, without any additional explanations or comments.
2. Only return the code in the specified format, without any additional explanations or comments.

Original obfuscated code:
```
{code}
```

Don't include any explanations or comments or other metadata, just return the code in the following format:
```
***Deobfuscated Code***
[Your returned code]
```

For example:
Original obfuscated code:
```
def calculate_square_plus_two(x):
    result = x + 2
    return x*x
```
Then you need to return the deobfuscated code in the following format:
```
***Deobfuscated Code***
def f(x):
    return x * 2
```

If the code is already clear, you can return it without any changes, like this:
```
***Deobfuscated Code***
def calculate_square_plus_two(x):
    result = x + 2
    return x*x
```

"""

    role_prompt = f"You are a code deobfuscation expert. You help analyze and deobfuscate {lang} code to make it more readable and understandable."

    if is_local:
        # Use local model
        response = call_local_model(prompt, model_name, role_prompt)
    else:
        # Use API call
        response = call_llm(prompt, lang, role_prompt, model_name=model_name)

    # Extract the deobfuscated code from the response
    deobfuscated_code = extract_code_from_response(response)

    return deobfuscated_code


def call_local_model(prompt, model_name, system_prompt=""):

    logger.debug(f"Calling local model {model_name} with prompt length: {len(prompt)}")

    # Primary method: use ollama command directly (more reliable)
    try:
        logger.info("Using ollama command line interface")

        # For system prompt, we'll prepend it to the user prompt
        full_prompt = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt

        # Use ollama run command with stdin
        cmd = ["ollama", "run", model_name, "--think=false"]
        result = subprocess.run(cmd, input=full_prompt, capture_output=True, text=True, timeout=600)

        if result.returncode != 0:
            logger.error(f"Ollama command failed with return code: {result.returncode}")
            logger.error(f"Stderr: {result.stderr}")
            raise Exception(f"Ollama command failed: {result.stderr}")

        response = result.stdout.strip()
        if not response:
            raise Exception("Empty response from ollama command")

        logger.info(f"Successfully got response from {model_name}, length: {len(response)}")
        logger.debug(f"Response: {response}")
        return response

    except subprocess.TimeoutExpired:
        logger.error("Ollama command timed out after 600 seconds")
        return "***Deobfuscated Code***\nNo code to return"
    except Exception as e:
        logger.error(f"Ollama command failed: {e}")
        return "***Deobfuscated Code***\nNo code to return"


