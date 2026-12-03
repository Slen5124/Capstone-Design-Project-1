def compare_json(before, after, path=""):
    """json-v001: recursive object comparison; arrays are ordered atomic values."""
    if isinstance(before, dict) and isinstance(after, dict):
        changes = []
        for key in sorted(before.keys() | after.keys()):
            pointer = path + "/" + key.replace("~", "~0").replace("/", "~1")
            if key not in before:
                changes.append({"op": "add", "path": pointer, "after": after[key]})
            elif key not in after:
                changes.append({"op": "remove", "path": pointer, "before": before[key]})
            else:
                changes.extend(compare_json(before[key], after[key], pointer))
        return changes
    import json
    if json.dumps(before, sort_keys=True, allow_nan=False) != json.dumps(after, sort_keys=True, allow_nan=False):
        return [{"op": "replace", "path": path, "before": before, "after": after}]
    return []
