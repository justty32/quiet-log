# layer.py: loads plat, platfile, platpath and platproc of the layer (lib/base/plat) for the tools of aos_tool: `from aos_tool.layer import platproc`.
import os
import sys

_HERE = os.path.dirname(os.path.realpath(__file__))
# installed: lib/aos_tool beside lib/base; in the repo: tool/lib/aos_tool. Only the layer's own folder, and last: nothing is shadowed.
for _d in (os.path.join(_HERE, "..", "base", "plat"), os.path.join(_HERE, "..", "..", "..", "lib", "base", "plat")):
    if os.path.isfile(os.path.join(_d, "platpath.py")):
        sys.path.append(os.path.normpath(_d))
        break
import plat  # noqa: E402,F401
import platfile  # noqa: E402,F401
import platpath  # noqa: E402,F401
import platproc  # noqa: E402,F401
