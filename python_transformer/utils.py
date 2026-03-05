from openai import OpenAI
import re
import logging

logger = logging.getLogger(__name__)

api_key = "Put your API key here"



def call_llm(prompt, lang, role_prompt=""):
    client = OpenAI(api_key=api_key, base_url="Put your base url here")

    if role_prompt == "":
        role_prompt = f"You are a very useful {lang} code assistant."
    response = client.chat.completions.create(
    model="gpt-3.5-turbo",
    messages=[
        {"role": "system", "content": role_prompt},
        {"role": "user", "content": prompt}
    ],
    stream=False
    )

    return response.choices[0].message.content.strip()

def extract_code_from_response(response, match_str1: str, match_str2: str):

    # Pattern to match various deobfuscated code formats
    # Matches: ***Deobfuscated Code*** followed by content until next ``` or end
    pattern1 = rf'\*\*\*\s*{match_str1}\s+{match_str2}\s*\*\*\*\s*\n?(.*?)(?=```|$)'

    # Pattern to match code after ***Deobfuscated Code*** inside code blocks
    pattern2 = rf'```(?:python|py)?\s*\n\*\*\*\s*{match_str1}\s+{match_str2}\s*\*\*\*\s*\n(.*?)\n```'

    # Pattern to match ***Deobfuscated Code*** followed immediately by a code block
    pattern3 = rf'\*\*\*\s*{match_str1}\s+{match_str2}\s*\*\*\*\s*```(?:python|py)?\s*\n(.*?)\n```'

    # Try pattern 1: ***Deobfuscated Code*** followed by content
    match = re.search(pattern1, response, re.DOTALL | re.IGNORECASE)
    if match:
        deobfuscated_code = match.group(1).strip()
        # Remove any trailing ``` if present
        deobfuscated_code = re.sub(r'```\s*$', '', deobfuscated_code).strip()
        if deobfuscated_code:
            logger.debug(f"Extracted code using pattern1: {deobfuscated_code}")
            return deobfuscated_code

    # Try pattern 2: ***Deobfuscated Code*** inside code blocks
    match = re.search(pattern2, response, re.DOTALL | re.IGNORECASE)
    if match:
        deobfuscated_code = match.group(1).strip()
        if deobfuscated_code:
            logger.debug(f"Extracted code using pattern2: {deobfuscated_code}")
            return deobfuscated_code

    # Try pattern 3: ***Deobfuscated Code*** followed by code block
    match = re.search(pattern3, response, re.DOTALL | re.IGNORECASE)
    if match:
        deobfuscated_code = match.group(1).strip()
        if deobfuscated_code:
            logger.debug(f"Extracted code using pattern3: {deobfuscated_code}")
            return deobfuscated_code

    # If the specific format is not found, try to extract regular code blocks
    code_block_pattern = r'```(?:python|py)?\s*\n(.*?)\n```'
    code_blocks = re.findall(code_block_pattern, response, re.DOTALL | re.IGNORECASE)

    if code_blocks:
        # Return the last code block found
        logger.debug(f"Extracted code using code block pattern: {code_blocks[-1].strip()}")
        return code_blocks[-1].strip()

    # If no code blocks found, return the response as is (might be plain code)
    logger.debug(f"No specific patterns matched. Returning full response.")
    return response.strip()