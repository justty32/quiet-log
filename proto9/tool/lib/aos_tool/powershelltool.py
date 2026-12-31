"""powershelltool: the body of the tool powershell -- run one PowerShell command in the cwd the tool was started in and give back its output and exit code (Windows).

It is the tool shell for a machine without sh, and answers like it: same arguments, same last line, same cut. What differs:
- PowerShell 7 when it is installed as a program, else Windows PowerShell 5.1. Never the Store's pwsh (an alias in a WindowsApps
  folder): what a packaged app starts is not in the job of the one that started it, so nothing here could end it.
- The command is one argument of -Command. Not -EncodedCommand: 5.1 then writes errors as CLIXML. Not "-Command -": that reads
  stdin by the console's code page, line by line.
- FIRST makes PowerShell and what it starts write UTF-8, and turns progress bars and colours off; so the lines PowerShell counts
  in an error start at 2. It also sets $AOS_HOME, $AOS_AGENT_SELF, $AOS_KERNEL and $AOS_USER_KERNEL (these four, no other), as sh has
  them: the handbook writes them so, and PowerShell gives an unknown variable as nothing, without a word. LAST gives a program's own exit code when the last statement failed.
- A line of output that is no UTF-8 (a parse error, written before FIRST ran) is read by the console's code page; "\\r\\n" is "\\n".
- When PowerShell has ended, all it started is ended too, also what holds no output; so it is when the agent ends. What is to stay is
  started through a kernel.
- No box of its own inside the agent's: a command can reach the agent's own instance (the capability box-nested is not here)."""
import codecs
import os
import subprocess
import sys
import time

from aos_tool import shelltool, toolio
from aos_tool.layer import platproc

DEFAULT, MAX, GRACE = shelltool.DEFAULT, shelltool.MAX, shelltool.GRACE
LINE_MAX = 32000      # characters of the whole command line (Windows takes 32767)
KEEP = ("SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "PATH", "PATHEXT", "COMSPEC", "TEMP", "TMP", "USERPROFILE", "HOMEDRIVE", "HOMEPATH",
        "USERNAME", "USERDOMAIN", "COMPUTERNAME", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "ALLUSERSPROFILE", "PUBLIC", "PROGRAMFILES",
        "PROGRAMFILES(X86)", "PROGRAMW6432", "COMMONPROGRAMFILES", "COMMONPROGRAMFILES(X86)", "COMMONPROGRAMW6432", "PSMODULEPATH",
        "PROCESSOR_ARCHITECTURE", "PROCESSOR_IDENTIFIER", "NUMBER_OF_PROCESSORS", "OS", "DRIVERDATA", "PYTHONUTF8") + shelltool.KEEP
FIRST = ("$ProgressPreference='SilentlyContinue';try{[Console]::OutputEncoding=$OutputEncoding=[Text.UTF8Encoding]::new()}"
         "catch{};if($PSStyle){$PSStyle.OutputRendering='PlainText'};"
         "foreach($n in 'AOS_HOME','AOS_AGENT_SELF','AOS_KERNEL','AOS_USER_KERNEL'){Set-Variable $n ([Environment]::GetEnvironmentVariable($n))}\n")
LAST = "\nif(-not $?){if($LASTEXITCODE){exit $LASTEXITCODE};exit 1}\n"
try:
    OEM = codecs.lookup("oem").name
except LookupError:
    OEM = "utf-8"


def clean_env(src, more=()):
    """The command's environment: only KEEP, LC_* and the names in more from src, in any case; nothing else."""
    more = [n.upper() for n in more]
    return {k: v for k, v in src.items() if k.upper() in KEEP or k.upper() in more or k.upper().startswith(shelltool.KEEP_PREFIX)}


def program(env):
    env = {k.upper(): v for k, v in env.items()}
    for folder in (env.get("PROGRAMFILES"), env.get("PROGRAMW6432")):
        p = os.path.join(folder or "", "PowerShell", "7", "pwsh.exe")
        if folder and os.path.isfile(p):
            return p
    return os.path.join(env.get("SYSTEMROOT") or r"C:\Windows", "System32", "WindowsPowerShell", "v1.0", "powershell.exe")


def _line(b, cut):
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("utf-8" if cut else OEM, "replace")


def decode(b, cut_start=False, cut_end=False):
    lines = b.replace(b"\r\n", b"\n").split(b"\n")
    last = len(lines) - 1
    return "\n".join(_line(x, cut_start and i == 0 or cut_end and i == last) for i, x in enumerate(lines))


class Output(shelltool.Output):
    def text(self):
        out = self.total - len(self.head) - len(self.tail)
        if out <= 0:
            return decode(bytes(self.head + self.tail))
        head = decode(bytes(self.head), cut_end=True)
        return "%s%s[... %d bytes left out of %d ...]\n%s" % (head, "" if head.endswith("\n") else "\n", out, self.total,
                                                              decode(bytes(self.tail), cut_start=True))


def run(command, timeout, env):
    """-> (the text for the model, the command's exit code or None on a timeout)."""
    argv = [program(env), "-NoProfile", "-NonInteractive", "-Command", FIRST + command + LAST]
    if len(subprocess.list2cmdline(argv)) > LINE_MAX:
        toolio.die("ArgumentsBad", "command is too long for a Windows command line (%d characters, at most about %d): write it into "
                   "a .ps1 file and run that, or run it in parts; nothing was run" % (len(command), LINE_MAX - 400))
    try:
        p = platproc.start(platproc.Launch(argv, env), None, None, "pipe", "stdout")
    except OSError as e:
        toolio.die("CallFailed", "cannot run %s: %s" % (argv[0], e.strerror or e))
    try:
        out, end = Output(p.stdout), time.monotonic() + timeout
        try:
            p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            platproc.end(p)
            p.wait()
            out.thread.join(GRACE)
            return out.text(), None
        out.thread.join(max(0.0, min(GRACE, end - time.monotonic())))
        held = out.thread.is_alive()
    finally:
        platproc.end(p, tree=False)      # also what it left behind without holding the output
    out.thread.join(GRACE)
    text = out.text()
    if held:
        text += "%s[note] the command ended, but programs it started kept the output open: they were ended\n" % (
            "\n" if text and not text.endswith("\n") else "")
    return text, p.returncode


def main(here):
    """powershell's .exec: {command, timeout?} -> the output and the last line; exit 0 when the command exited 0, else 1."""
    toolio.start("powershell")
    a = toolio.arguments(here)
    command, timeout = a["command"], a.get("timeout", DEFAULT)
    if not command.strip():
        toolio.die("ArgumentsBad", "command is empty: give a PowerShell command")
    if "\0" in command:
        toolio.die("ArgumentsBad", "command holds a NUL character, which a command line cannot take")
    if timeout > MAX:
        toolio.die("ArgumentsBad", "timeout must be at most %d (seconds); nothing was run" % MAX)
    if not os.path.isfile(program(os.environ)):
        toolio.die("NotHere", "this computer has no Windows PowerShell (%s); nothing was run" % program(os.environ))
    text, rc = run(command, timeout, clean_env(os.environ, shelltool.more_names(sys.argv[1:])))
    if text and not text.endswith("\n"):
        text += "\n"
    if rc is None:
        last = "timeout after %d s: the command and everything it started were ended" % timeout
    else:
        last = "exit: %d" % (rc - (1 << 32) if rc >= 1 << 31 else rc)      # an NTSTATUS (0xC0000005 ...) as Windows shows it
    sys.stdout.buffer.write((text + last + "\n").encode("utf-8", "replace"))
    sys.stdout.flush()
    sys.exit(0 if rc == 0 else 1)
