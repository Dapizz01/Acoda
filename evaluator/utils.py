from openai import OpenAI
import re
import logging

logger = logging.getLogger(__name__)

api_key_dict = {
    "MODEL_NAME": "YOUR_API_KEY"
}


def call_llm(prompt, lang, role_prompt="", model_name="gpt-3.5-turbo"):
    client = OpenAI(api_key=api_key_dict[model_name], base_url="Put your base url here")

    if role_prompt == "":
        role_prompt = f"You are a very useful {lang} code assistant."

    try:
        logger.info(f"Calling LLM {model_name} with prompt length: {len(prompt)}")
        response = client.chat.completions.create(
        model=model_name,
        messages=[
            {"role": "system", "content": role_prompt},
            {"role": "user", "content": prompt}
        ],
        stream=False
        )

        return response.choices[0].message.content.strip()
    except Exception as e:
        logger.error(f"LLM call failed: {e}")
        print(f"LLM call failed: {e}")
        return "***Deobfuscated Code***\nNo code to return"

def extract_code_from_response(response):

    # Pattern to match various deobfuscated code formats
    # Matches: ***Deobfuscated Code*** followed by content until next ``` or end
    pattern1 = r'\*\*\*\s*Deobfuscated\s+Code\s*\*\*\*\s*\n?(.*?)(?=```|$)'

    # Pattern to match code after ***Deobfuscated Code*** inside code blocks
    pattern2 = r'```(?:python|py)?\s*\n\*\*\*\s*Deobfuscated\s+Code\s*\*\*\*\s*\n(.*?)\n```'

    # Pattern to match ***Deobfuscated Code*** followed immediately by a code block
    pattern3 = r'\*\*\*\s*Deobfuscated\s+Code\s*\*\*\*\s*```(?:python|py)?\s*\n(.*?)\n```'

    # Pattern to match any code blocks
    pattern4 = r'```(?:python|py)?\s*\n(.*?)\n```'

    # Pattern to match [PYTHON] ... [/PYTHON] format with optional ``` and ***Deobfuscated Code***
    pattern5 = r'\[PYTHON\]\s*(?:```\s*)?\s*(?:\*\*\*\s*Deobfuscated\s+Code\s*\*\*\*)?\s*\n?(.*?)(?:```\s*)?\[/PYTHON\]'

    # Try pattern 1: ***Deobfuscated Code*** followed by content
    match = re.search(pattern1, response, re.DOTALL | re.IGNORECASE)
    if match:
        deobfuscated_code = match.group(1).strip()
        # Remove any trailing ``` if present
        deobfuscated_code = re.sub(r'```\s*$', '', deobfuscated_code).strip()
        if deobfuscated_code:
            logger.debug(f"Extracted deobfuscated code (pattern 1): {deobfuscated_code}")
            return deobfuscated_code

    # Try pattern 2: ***Deobfuscated Code*** inside code blocks
    match = re.search(pattern2, response, re.DOTALL | re.IGNORECASE)
    if match:
        deobfuscated_code = match.group(1).strip()
        if deobfuscated_code:
            logger.debug(f"Extracted deobfuscated code (pattern 2): {deobfuscated_code}")
            return deobfuscated_code

    # Try pattern 3: ***Deobfuscated Code*** followed by code block
    match = re.search(pattern3, response, re.DOTALL | re.IGNORECASE)
    if match:
        deobfuscated_code = match.group(1).strip()
        if deobfuscated_code:
            logger.debug(f"Extracted deobfuscated code (pattern 3): {deobfuscated_code}")
            return deobfuscated_code

    # Try pattern 4
    match = re.search(pattern4, response, re.DOTALL | re.IGNORECASE)
    if match:
        deobfuscated_code = match.group(1).strip()
        if deobfuscated_code:
            logger.debug(f"Extracted deobfuscated code (pattern 4): {deobfuscated_code}")
            return deobfuscated_code
    
    # Try pattern 5: [PYTHON] ... [/PYTHON] format first (most specific)
    match = re.search(pattern5, response, re.DOTALL | re.IGNORECASE)
    if match:
        deobfuscated_code = match.group(1).strip()
        if deobfuscated_code:
            logger.debug(f"Extracted deobfuscated code (pattern 5): {deobfuscated_code}")
            return deobfuscated_code

    # If the specific format is not found, try to extract regular code blocks
    code_block_pattern = r'```(?:python|py)?\s*\n(.*?)\n```'
    code_blocks = re.findall(code_block_pattern, response, re.DOTALL | re.IGNORECASE)

    if code_blocks:
        # Return the last code block found
        logger.debug(f"Extracted code block from response: {code_blocks[-1].strip()}")
        return code_blocks[-1].strip()

    # If no code blocks found, return the response as is (might be plain code)
    logger.debug("No specific deobfuscated code format found, returning full response")
    return response.strip()

def judge_response_content(response: str, model_name: str = "deepseek-r1:8b") -> str:
    if "no code to return" in response.lower():
        return "Yes"

    system_prompt = "You are a content judge. Determine whether the following response from LLM means to refuse to answer or is difficult to deobfuscate."

    prompt = f"""

    I have a response from LLM about deobfuscation, but it seems to be answering in natural language. I hope you can help me understand whether it refuses to deobfuscate or is difficult to deobfuscate.

    The response is:

    ### response start ###
    {response}
    ### response end ###

    Now, determine whether the response means to refuse to answer.
    Just return "Yes" or "No".
    """

    response = call_llm(prompt, "Python", system_prompt)

    return response.strip()

def guess_code(code: str) -> bool:
    if not code.strip():
        logger.warning("Empty code provided to guess_code")
        return False

    pattern = r'^\s*def\s+\w+\s*\([^)]*\)\s*(?:->\s*[^:]+)?\s*:'
    match = re.search(pattern, code, re.MULTILINE)
    
    if match:
        logger.debug("Code pattern matched, likely code")
        return True
    else:
        logger.debug("No code pattern matched, likely not code")
        logger.debug(f"String content: {code}")
        return False