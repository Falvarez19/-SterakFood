"""Pure reconciliation policy. None means absent, never an empty object."""
def decide(local, remote, base_local, base_remote, initialized):
    if local == remote:
        return 'equal'
    if not initialized:
        if remote is None and local is not None:
            return 'create_remote'
        if local is None and remote is not None:
            return 'create_local'
        return 'conflict'
    lc, rc = local != base_local, remote != base_remote
    if not lc and not rc:
        return 'conflict'  # an earlier unresolved divergence is not silently accepted
    if lc and not rc and local is not None and remote is not None:
        return 'push'
    if rc and not lc and local is not None and remote is not None:
        return 'pull'
    return 'conflict'  # deletion, divergent concurrent edits: explicit reconciliation
