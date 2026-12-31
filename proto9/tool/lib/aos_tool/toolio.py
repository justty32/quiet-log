"""toolio: how every tool here starts: reads its arguments (JSON) from stdin, checks them against its own tooldef.json, and prints error lines.

- Arguments come only on stdin: no flags, no --help.
- Error lines go to stdout only: stdout is the result the model sees, and an agent does not pass stderr on to it. An exception
  nobody caught also prints one error line to stdout (the excepthook that start() sets); its traceback goes to stderr.
- A relative path counts from the cwd, which is the agent's when an agent calls the tool.
- A path argument (path, index) that starts with `$AOS_HOME`, `$AOS_AGENT_SELF` or `$AOS_KERNEL` (or the `${...}` form) gets
  that prefix replaced by the variable's value from the env, so an agent with no shell can be told paths like
  `$AOS_HOME/spec/...`. Only that leading prefix; any other `$` stays literal (no general env expansion).
"""
import json
import os
import signal
import sys
from aos_tool.layer import platpath

NAME = "tool"
PATH_KEYS = ("path", "index")       # argument keys that are paths: a leading $AOS_HOME is expanded
PATH_VARS = ("AOS_HOME", "AOS_AGENT_SELF", "AOS_KERNEL")   # the env vars a path may start with
_TYPES = {"string": str, "boolean": bool, "array": list, "object": dict, "null": type(None)}


def start(name):
    """Keep the name; on Ctrl-C exit 130, and when the reader closes stdout die of SIGPIPE as Unix programs do (141), without a traceback."""
    global NAME
    NAME = name
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(newline="\n")      # on Windows too a printed line ends in LF alone
    signal.signal(signal.SIGINT, lambda signum, frame: sys.exit(130))
    if hasattr(signal, 'SIGPIPE'):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    sys.excepthook = _crashed


def _crashed(kind, value, tb):
    """An exception nobody caught: one error line on stdout (all the model sees), the traceback on stderr, exit 1."""
    try:
        print(error_line("Crashed", "%s: %s" % (kind.__name__, value)), flush=True)
    except Exception:
        pass
    sys.__excepthook__(kind, value, tb)


def error_line(code, reason):
    return "%s: error: %s %s" % (NAME, code, str(reason).replace("\n", " "))


def die(code, reason):
    """Print the error line "<name>: error: <code> <reason>" to stdout and exit 1."""
    print(error_line(code, reason), flush=True)
    sys.exit(1)


def _matches(value, t):
    if t == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if t == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, _TYPES.get(t, object))


def arguments(here):
    """The JSON object on stdin (nothing = {}), its top level checked against inputSchema in here/tooldef.json: unknown keys, missing
    ones, types, enum. An agent has already checked this before the call; it is done here for whoever calls the tool directly."""
    try:
        with open(os.path.join(here, "tooldef.json"), encoding="utf-8") as f:
            schema = json.load(f)["inputSchema"]
    except (OSError, ValueError, KeyError) as e:
        die("ToolBad", "cannot read my own tooldef.json: %s" % e)
    try:
        raw = "" if sys.stdin is None or sys.stdin.isatty() else sys.stdin.read()
        args = json.loads(raw) if raw.strip() else {}
    except ValueError:
        die("ArgumentsBad", "stdin is not JSON")
    if not isinstance(args, dict):
        die("ArgumentsBad", "the arguments must be a JSON object")
    props = schema.get("properties", {})
    extra = sorted(k for k in args if k not in props)
    if extra:
        die("ArgumentsBad", "unknown key %s (known: %s)" % (", ".join(extra), ", ".join(props) or "none"))
    for k in schema.get("required", []):
        if k not in args:
            die("ArgumentsBad", "missing %s (required)" % k)
    for k, v in args.items():
        p = props[k]
        if "type" in p and not _matches(v, p["type"]):
            die("ArgumentsBad", "%s must be %s" % (k, "an " + p["type"] if p["type"][0] in "aeiou" else "a " + p["type"]))
        if "enum" in p and v not in p["enum"]:
            die("ArgumentsBad", "%s must be one of %s" % (k, ", ".join(map(str, p["enum"]))))
        if "minimum" in p and v < p["minimum"]:
            die("ArgumentsBad", "%s must be at least %s" % (k, p["minimum"]))
    for k in PATH_KEYS:
        if isinstance(args.get(k), str):
            args[k] = expand_vars(args[k], k)
            _not_elsewhere(args[k])
    return args


def _not_elsewhere(v):
    """A path naming a host's share or a device (Windows only) is refused unless it is under the cwd or a folder given to the tool."""
    if not platpath.elsewhere(v):      # asked first: elsewhere never on unix, so no getcwd there
        return
    if ".." not in platpath.parts(v) and any(platpath.under(v, d) for d in [os.getcwd()] + [a for a in sys.argv[1:] if platpath.is_abs(a)]):
        return
    die("PathBad", "%s names a share of another host or a device, and this tool does not go there; give a path under the cwd or on a "
        "drive of this machine" % v)


def expand_vars(value, key="path"):
    """value starting with $NAME or ${NAME} for a NAME in PATH_VARS (followed by "/", "#" or nothing) -> that prefix
    replaced by the env value; anything else is returned as it is. That variable unset or empty: prints the error line
    and exits 1."""
    for name in PATH_VARS:
        for word in ("${%s}" % name, "$" + name):
            if not value.startswith(word):
                continue
            rest = value[len(word):]
            if rest and rest[0] not in platpath.SEPS + "#":
                return value                    # $AOS_HOMEX/...: another name, kept literal
            got = os.environ.get(name, "")
            if not got:
                die("VarUnset", "%s starts with %s, but %s is not set for this tool; give the path without it "
                    "(absolute, or relative to the cwd)" % (key, word, name))
            if rest.startswith(tuple(platpath.SEPS)):
                return got.rstrip(platpath.SEPS) + rest
            return got + rest
    return value
