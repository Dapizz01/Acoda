import ast
import io
import json
import re
import sys
import tokenize
from pathlib import Path

INPUT_FILE = Path(sys.argv[1])
OUTPUT_FILE = Path(sys.argv[2])


def unescape_single_pass(text: str) -> str:
    """Decodifica \\n, \\t, \\\" e \\\\ in un solo passaggio senza corrompere \\\\n."""
    mapping = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}
    return re.sub(r'\\([ntr"\\])', lambda m: mapping[m.group(1)], text)


def extract_code(raw: str) -> str:
    text = raw.strip()
    if not text:
        raise ValueError(f"Il file {INPUT_FILE} è vuoto.")

    # Caso 1: oggetto JSON/JSONL con campo "obfuscated_code"
    if text.startswith("{"):
        try:
            data = json.loads(text)
            if "obfuscated_code" in data:
                return data["obfuscated_code"]
        except json.JSONDecodeError:
            pass

    # Caso 2: stringa JSON completa racchiusa tra virgolette "..."
    if text.startswith('"') and text.endswith('"'):
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

    # Caso 3: testo copiato dal JSON senza virgolette esterne (con \n letterali)
    if "\n" not in text and "\\n" in text:
        try:
            return json.loads(f'"{text}"')
        except json.JSONDecodeError:
            return unescape_single_pass(text)

    # Caso 4: codice Python già su più righe
    return raw


def format_python_code(code: str, indent_size: int = 4) -> str:
    """Normalizza l'indentazione preservando commenti, righe vuote e stringhe multilinea."""
    lines = code.splitlines()
    if not lines:
        return ""

    # Validazione sintattica preliminare (non esegue né modifica il codice)
    try:
        ast.parse(code)
    except SyntaxError as e:
        print(f"Attenzione: errore di sintassi ({e}). Salvo il codice senza riformattarlo.")
        return code

    indent_unit = " " * indent_size
    new_lines: list[str] = list(lines)

    # Stack delle colonne di indentazione originali (indice = livello)
    col_stack = [0]
    pending_comments: list[tuple[int, int, list[int]]] = []
    at_logical_start = True
    current_delta = 0
    seen_token_on_line: set[int] = set()

    def pick_level(orig_col: int, prev_stack: list[int], next_stack: list[int]) -> int:
        if next_stack and orig_col == next_stack[-1]:
            return len(next_stack) - 1
        if orig_col in prev_stack:
            return prev_stack.index(orig_col)
        if orig_col in next_stack:
            return next_stack.index(orig_col)
        level = 0
        for i, col in enumerate(next_stack):
            if col <= orig_col:
                level = i
        return level

    def flush_comments(next_stack: list[int]) -> None:
        nonlocal pending_comments
        for c_idx, orig_col, prev_stack in pending_comments:
            level = pick_level(orig_col, prev_stack, next_stack)
            new_lines[c_idx] = (indent_unit * level) + lines[c_idx].lstrip()
        pending_comments = []

    for tok in tokenize.generate_tokens(io.StringIO(code).readline):
        tok_type = tok.type
        start_row, start_col = tok.start
        idx = start_row - 1

        if tok_type == tokenize.ENCODING:
            continue

        if tok_type == tokenize.INDENT:
            col_stack.append(tok.end[1])
            continue

        if tok_type == tokenize.DEDENT:
            if len(col_stack) > 1:
                col_stack.pop()
            continue

        if tok_type == tokenize.ENDMARKER:
            for c_idx, orig_col, prev_stack in pending_comments:
                level = pick_level(orig_col, prev_stack, prev_stack)
                new_lines[c_idx] = (indent_unit * level) + lines[c_idx].lstrip()
            pending_comments.clear()
            break

        if tok_type == tokenize.NL:
            if idx not in seen_token_on_line and 0 <= idx < len(new_lines):
                if not lines[idx].strip():
                    new_lines[idx] = ""
            continue

        if tok_type == tokenize.NEWLINE:
            at_logical_start = True
            continue

        if tok_type == tokenize.COMMENT:
            if idx not in seen_token_on_line:
                seen_token_on_line.add(idx)
                if at_logical_start:
                    pending_comments.append((idx, start_col, col_stack.copy()))
                else:
                    # Commento dentro una continuazione multilinea ((), [], {})
                    shifted_col = max(0, start_col + current_delta)
                    new_lines[idx] = (" " * shifted_col) + lines[idx].lstrip()
            continue

        if pending_comments:
            flush_comments(col_stack)

        if idx not in seen_token_on_line:
            seen_token_on_line.add(idx)
            if at_logical_start:
                target_col = (len(col_stack) - 1) * indent_size
                current_delta = target_col - start_col
                new_lines[idx] = (" " * target_col) + lines[idx].lstrip()
                at_logical_start = False
            else:
                shifted_col = max(0, start_col + current_delta)
                new_lines[idx] = (" " * shifted_col) + lines[idx].lstrip()

    return "\n".join(new_lines) + "\n"


def main() -> None:
    raw = INPUT_FILE.read_text(encoding="utf-8")
    code = extract_code(raw)
    formatted = format_python_code(code)
    OUTPUT_FILE.write_text(formatted, encoding="utf-8")
    print(f"Codice formattato (con commenti) salvato in: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()