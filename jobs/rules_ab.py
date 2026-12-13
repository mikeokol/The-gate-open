"""Rules a and b, checked by reading the files. Nothing in a submitted file is executed here."""
import ast


def check_rules(job_id, files):
    fails = []
    for name, text in sorted(files.items()):
        if text.split("\n", 1)[0] != f"# job: {job_id}":
            fails.append(f"{name}: line 1 must be exactly '# job: {job_id}' (rule a)")
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                doc = ast.get_docstring(node) or ""
                if not any(line.strip().startswith("Assumptions:") for line in doc.splitlines()):
                    fails.append(f"{name}: function {node.name} has no docstring line starting 'Assumptions:' (rule b)")
    return fails
