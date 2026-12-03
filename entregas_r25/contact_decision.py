"""Three-way reconciliation using content hashes, never wall clocks."""
import hashlib
import json


def digest(value):
    if value is None:
        return None
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':')).encode('utf-8')).hexdigest()


def decide(local, remote, baseline):
    l, r = digest(local), digest(remote)
    if l == r:
        return 'equal'
    if baseline is None:
        if local is None:
            return 'pull'
        if remote is None:
            return 'push'
        return 'conflict'
    # Never propagate a deletion, or restore a deleted record automatically.
    if local is None or remote is None:
        return 'conflict'
    if l == baseline:
        return 'pull'
    if r == baseline:
        return 'push'
    return 'conflict'
