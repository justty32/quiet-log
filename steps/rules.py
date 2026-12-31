"""rules.py: the writer's rules: a small Python function, let in by an allowlist over its syntax tree, run without builtins."""
import ast, re

METHODS = {"lower", "upper", "casefold", "strip", "startswith", "endswith", "count", "find", "replace", "isdigit"}
NODES = (ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.If, ast.Return, ast.Compare, ast.BoolOp, ast.UnaryOp, ast.Name, ast.Constant,
         ast.Call, ast.Attribute, ast.Load, ast.And, ast.Or, ast.Not, ast.In, ast.NotIn, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Is, ast.IsNot)
ARGS = ["who", "first", "last"]

def strip(text):
    """The function out of an answer, with or without a ``` fence."""
    m = re.search(r"```(?:python)?\s*\n(.*?)```", text, re.S); text = m.group(1) if m else text
    i = text.find("def "); return text[i:].strip() if i >= 0 else ""

def check(code):
    """-> why it is refused, or None. Only what is listed here may be in a rule."""
    if not code: return "there is no function"
    if len(code) > 2000: return "longer than 2000 characters"
    try: tree = ast.parse(code)
    except (SyntaxError, ValueError) as x: return f"not Python: {getattr(x, 'msg', x)}"
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef): return "it must be one function and nothing else"
    f = tree.body[0]; a = f.args
    if f.name != "rule" or [x.arg for x in a.args] != ARGS or a.vararg or a.kwarg or a.kwonlyargs or a.posonlyargs or a.defaults or f.decorator_list or f.returns:
        return "it must be def rule(who, first, last): with nothing added"
    if isinstance(f.body[0], ast.Expr) and isinstance(f.body[0].value, ast.Constant) and len(f.body) > 1: f.body.pop(0)     # a docstring does nothing
    for n in ast.walk(tree):
        if not isinstance(n, NODES): return f"{type(n).__name__} is not allowed"
        if isinstance(n, ast.arg) and n.annotation: return "annotations are not allowed"
        if isinstance(n, ast.Attribute) and n.attr not in METHODS: return f"the method {n.attr} is not allowed"
        if isinstance(n, ast.Name) and n.id not in ARGS + ["later", "ask"]: return f"the name {n.id} is not known"
        if isinstance(n, ast.Call):
            if n.keywords: return "no named arguments"
            if isinstance(n.func, ast.Attribute): continue
            v = [x.value if isinstance(x, ast.Constant) else None for x in n.args]
            if not isinstance(n.func, ast.Name) or n.func.id not in ("later", "ask"): return "only later(...), ask(...) and string methods may be called"
            if n.func.id == "later" and not (len(v) == 2 and type(v[0]) in (int, float) and 0 < v[0] <= 8760 and isinstance(v[1], str)): return 'later needs hours (up to 8760) and words: later(48, "words")'
            if n.func.id == "ask" and not (len(v) == 2 and all(isinstance(x, str) and x.strip() for x in v)): return 'ask needs two strings: ask("agent", "question")'
        if isinstance(n, ast.Return):
            v = n.value
            if not (v is None or (isinstance(v, ast.Constant) and v.value in ("CALL", "SKIP", None)) or (isinstance(v, ast.Call) and isinstance(v.func, ast.Name))):
                return 'return only "CALL", "SKIP", None, later(...) or ask(...)'
    return None

def make(code):
    """Checked code -> f(event) -> "CALL" | "SKIP" | None | ("later", hours, words) | ("ask", agent, question)."""
    env = {"__builtins__": {}, "later": lambda h, w: ("later", h, w), "ask": lambda a, q: ("ask", re.sub(r"[^a-z0-9-]+", "-", a.lower()).strip("-")[:24] or "helper", q)}
    exec(compile(code, "<rule>", "exec"), env)
    def run(e):
        try: return env["rule"](e["who"], e["first"], e["last"])
        except Exception: return None
    return run

def worse(words, e):
    """Does the line hold one of the words that end a "not for now" early?"""
    return any(w.strip().lower() in (e["first"] + " " + e["last"]).lower() for w in words.split(",") if w.strip())
