# kerngone.py: what removed procs spent, K/kernel/use.json ("What removed procs spent" in aos-spec/proc/kernel/costs/use/record): stage, delete, merge.
# One Gone per Kernel, got by of(k). "rm --kill" and "rm --mv" stage a proc's last lines, remove its instance, then merge. With the
# registry off nothing is read or written: kept in memory only. No call raises on the disk: a warning goes to the kernel's log.
import errno
import io
import json
import os
import threading

import aos_file
import aos_json
import aos_use as U
import aos_usefold
import aos_userec
import platfile
import platpath

STAGES = 'stages'      # beside U.R_LINES, the merged lines
ID, INO = 'id', 'ino'      # of a stage, with its U.R_LINES: the name of its instance in K/kernel/procs, and which folder it was
BAD_SUFFIX = '.bad'      # a malformed file is set aside under this name (.bad.1, ... when taken)
ATTR = 'gone_store'      # where of() keeps the Gone on its kernel
KEPT = (U.WHAT, U.UNIT, U.SPENT, U.LACKS)      # the fields of a line that is kept


def of(k):
    """The Gone of kernel k, made on the first use."""
    return k.__dict__.get(ATTR) or k.__dict__.setdefault(ATTR, Gone(k))


def _last(root):
    """The lines with spent of every record of the proc at root (own, below and gone: its whole subtree). A keeper's total
    (sum) is never added to another, so it is not kept."""
    return [{f: v[f] for f in (*KEPT, U.STATE) if f in v}      # state: fold counts a line with a hole's state in lacks
            for doc in aos_userec.read(root).values() for v in doc[U.R_LINES] if U.SPENT in v and U.SUM not in v]


def _parse(data):
    """The bytes of the file -> (merged lines, {id: stage}); ValueError when it is not such a file."""
    doc = aos_json.loads(data.decode('utf-8'))

    def lines(x):
        if not isinstance(x, list) or any(aos_userec._line_why(v, True) for v in x):
            raise ValueError(f'"{U.R_LINES}" is not a list of record lines')
        return x
    if not isinstance(doc, dict) or set(doc) != {U.R_LINES, STAGES} or not isinstance(doc[STAGES], list):
        raise ValueError(f'not an object with "{U.R_LINES}" and "{STAGES}"')
    stages = {}
    for s in doc[STAGES]:
        if not (isinstance(s, dict) and set(s) == {ID, INO, U.R_LINES} and isinstance(s[ID], str)
                and platpath.is_name(s[ID]) and '\0' not in s[ID]
                and type(s[INO]) is int):
            raise ValueError('a stage is not one')
        stages[s[ID]] = {INO: s[INO], U.R_LINES: lines(s[U.R_LINES])}
    return lines(doc[U.R_LINES]), stages


class Gone:
    def __init__(self, k):
        self.k = k
        self.path = os.path.join(k.dir, U.GONE_FILE)
        self.disk = getattr(k, 'registry_on', True)      # the switch of aos-spec/proc/kernel/registry
        self.lock = threading.Lock()
        self.lines, self.stages = [], {}      # merged; id -> stage
        self.loaded = not self.disk
        self.said = ''      # the last warning about reading, so that each question does not repeat it
        self.seq, self.merged_at = 0, {}      # how many merges so far; id -> which one was its last

    # ----- the file -----
    def _cannot(self, why):
        if why != self.said:
            self.said = why
            self.k.log('warning: ' + why)
        return why

    def _load(self):
        """-> '' when memory holds what is kept, else why not: then nothing is written over the file."""
        if self.loaded:
            return ''
        try:
            try:
                f = platfile.open_plain(self.path)
            except OSError as e:
                if e.errno not in platfile.NOT_PLAIN:
                    raise
                raise ValueError('not a plain file') from None
            with io.BufferedReader(f) as fh:
                data = fh.read()
            self.lines, self.stages = _parse(data)
        except FileNotFoundError:
            pass
        except (OSError, ValueError, RecursionError) as e:
            if isinstance(e, OSError) and e.errno != errno.ELOOP:      # not read is not malformed: tried again later
                return self._cannot(f'{self.path} cannot be read ({e.strerror or e}): what removed procs spent is not '
                                    'told, and nothing is written over it')
            aside, n = self.path + BAD_SUFFIX, 0
            while os.path.lexists(aside):
                n += 1
                aside = f'{self.path}{BAD_SUFFIX}.{n}'
            try:
                os.rename(self.path, aside)
            except OSError as x:
                return self._cannot(f'{self.path} is malformed ({e}) and cannot be set aside ({x}): nothing is written over it')
            self.k.log(f'warning: {self.path} is malformed ({e}): set aside as {aside}; what removed procs spent starts '
                       'from nothing')
        self.loaded = True
        return ''

    def _write(self, lines, stages):
        """-> '' or why the file is not written."""
        if not self.disk:
            return ''
        doc = {U.R_LINES: lines, STAGES: [{ID: i, **s} for i, s in stages.items()]}
        try:
            aos_file.write_file(self.path, json.dumps(doc, ensure_ascii=False, allow_nan=False) + '\n')
        except (OSError, ValueError) as e:
            return str(e)
        return ''

    # ----- lines and instances -----
    def _add(self, *lists):
        """The lines of all lists folded to one for each what and unit."""
        me = self.k.K
        lines = [{U.S_AT: None, U.S_EPOCH: None, U.S_VALUE: {**v, U.KERNEL: me, U.WHO: me}} for x in lists for v in x]
        return [{f: x[U.S_VALUE][f] for f in KEPT if f in x[U.S_VALUE]}
                for x in aos_usefold.fold(lines, me, me, U.PART_GONE)]

    def _there(self, i, s):
        """Is the instance of stage s still where it was: True, False, or None when that cannot be seen."""
        try:
            st = os.lstat(os.path.join(self.k.pdir, i))
        except (FileNotFoundError, NotADirectoryError):
            return False
        except OSError:
            return None
        return st.st_ino == s[INO]      # not the device: its number may change with a reboot, the folder being the same

    # ----- removing: stage, then delete or move, then merge (unstage when that failed) -----
    def stage(self, i, root):
        """Write the last lines of the proc i, whose instance is root. When that cannot be, the log says what is lost."""
        with self.lock:
            try:
                st = os.lstat(root)
            except OSError:
                return      # no instance, so nothing to read
            why = self._load()
            new = self._add(_last(root))
            merged, stages = self.lines, dict(self.stages)
            old = stages.pop(i, None)
            if old and self._there(i, old) is False:      # one of an earlier removal that was not merged
                merged = self._add(merged, old[U.R_LINES])
            if new:
                stages[i] = {INO: st.st_ino, U.R_LINES: new}
            if (merged, stages) == (self.lines, self.stages):
                return
            why = why or self._write(merged, stages)
            if not why:
                self.lines, self.stages = merged, stages
            elif new:
                lost = ', '.join(f'{v[U.WHAT]} {"(not measured)" if v.get(U.SPENT) is None else v[U.SPENT]} '
                                 f'{v.get(U.UNIT) or ""}'.rstrip() for v in new)
                self.k.log(f'warning: {self.path} is not written ({why}): what {i} spent is lost from the sums of this '
                           f'kernel: {lost}')

    def merge(self, i):
        """The instance of i is gone: its stage joins the merged lines."""
        with self.lock:
            s = self.stages.pop(i, None)
            if s is None:
                return
            self.lines = self._add(self.lines, s[U.R_LINES])
            self.seq += 1
            self.merged_at[i] = self.seq
            why = self._write(self.lines, self.stages)
            if why:      # the file still has the stage of an instance that is gone: nothing is lost
                self.k.log(f'warning: {self.path} is not written ({why}): it still has {i} staged, which counts as gone')

    def unstage(self, i):
        """The removal of i failed."""
        with self.lock:
            if self.stages.pop(i, None) is None:
                return
            why = self._write(self.lines, self.stages)
            if why:
                self.k.log(f'warning: {self.path} is not written ({why}): it still has {i} staged, which a start drops')

    def clear_stages(self):
        """At a start: a stage whose instance is still there is dropped, the others are merged once."""
        with self.lock:
            if self._load() or not self.stages:
                return
            keep, gone = {}, []
            for i, s in self.stages.items():
                there = self._there(i, s)
                if there is None:
                    keep[i] = s
                elif not there:
                    gone.append(s[U.R_LINES])
            self.lines, self.stages = self._add(self.lines, *gone), keep
            why = self._write(self.lines, self.stages)
            if why:
                self.k.log(f'warning: {self.path} is not written ({why}): its stages are looked at again at the next start')

    # ----- asking -----
    def mark(self):
        """To be taken before the procs are listed for a question; look(mark) then tells which of them have left since."""
        with self.lock:
            return self.seq

    def look(self, mark):
        """-> (the lines of gone: the merged ones and the stages whose instance is no longer there; the ids of the procs
        counted in them that were staged or merged since mark)."""
        with self.lock:
            self._load()
            left = [i for i, s in self.stages.items() if self._there(i, s) is False]
            ids = set(left) | {i for i, n in self.merged_at.items() if n > mark}
            return self._add(self.lines, *(self.stages[i][U.R_LINES] for i in left)), ids
