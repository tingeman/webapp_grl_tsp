"""A minimal browser for Dash pages, for the tests: it does what the Dash renderer does with
the server, over plain HTTP JSON requests, so the tests drive the page by component values
and read the results, without knowing how the callbacks are split.

    page = Page(get_json, post_json, "/app/tsp/")
    page.open()                          # GET _dash-layout and _dash-dependencies, run the
                                         # callbacks that fire on page load
    page.set("station.value", "QAA2017-03")   # like a user: runs every server callback
                                         # that depends on it, then the ones depending on
                                         # their outputs, and so on
    page.value("year.value"); page.text("message.children")

get_json(path) and post_json(path, body) return the decoded JSON of a response (and raise
on an HTTP error): the Flask test client in the unit tests, urllib in the smoke check.

Callbacks run in "rounds": all callbacks triggered by the props changed in one round run
before the props they change trigger the next round (as the renderer batches them). The
clientside callbacks (browser-only timing) are skipped. Patch outputs are applied (Assign,
Merge, Delete, Append, Extend). Only the standard library is used.
"""
import base64
import copy
import json
import struct

MAX_ROUNDS = 10


def _walk(node, out):
    """Collect "<id>.<prop>" -> value of every component with an id in a layout tree."""
    if isinstance(node, list):
        for item in node:
            _walk(item, out)
    elif isinstance(node, dict) and "props" in node and "type" in node:
        props = node["props"]
        cid = props.get("id")
        for k, v in props.items():
            if cid is not None and isinstance(cid, str) and k != "id":
                out[f"{cid}.{k}"] = v
            _walk(v, out)


def texts_of(node):
    """All strings in a component tree (or a plain value), in order."""
    if isinstance(node, str):
        return [node]
    if isinstance(node, (int, float)) and not isinstance(node, bool):
        return [str(node)]
    if isinstance(node, list):
        return [t for item in node for t in texts_of(item)]
    if isinstance(node, dict) and "props" in node:
        return texts_of(node["props"].get("children"))
    return []


def _outputs(spec: str):
    """Output spec of _dash-dependencies -> (multi, [(id, property)])."""
    if spec.startswith("..") and spec.endswith(".."):
        parts = spec[2:-2].split("...")
        multi = True
    else:
        parts, multi = [spec], False
    out = []
    for p in parts:
        cid, prop = p.split(".", 1)
        out.append((cid, prop))
    return multi, out


def _apply_patch(value, patch):
    value = copy.deepcopy(value)
    for op in patch["operations"]:
        loc, params = op["location"], op.get("params", {})
        target = value
        for key in loc[:-1]:
            target = target[key]
        last = loc[-1] if loc else None
        kind = op["operation"]
        if kind == "Assign":
            if loc:
                if isinstance(target, list) and last == len(target):
                    target.append(params["value"])
                else:
                    target[last] = params["value"]
            else:
                value = params["value"]
        elif kind == "Merge":
            (target[last] if loc else value).update(params["value"])
        elif kind == "Delete":
            del target[last]
        elif kind == "Append":
            target[last].append(params["value"])
        elif kind == "Extend":
            target[last].extend(params["value"])
        else:
            raise NotImplementedError(f"patch operation {kind}")
    return value


class Page:
    def __init__(self, get_json, post_json, prefix="/app/tsp/"):
        self._get, self._post, self.prefix = get_json, post_json, prefix
        self.values = {}
        self.deps = []
        self.calls = []          # (output spec, response) of every callback run

    def open(self, pathname=None):
        self.values = {}
        _walk(self._get(self.prefix + "_dash-layout"), self.values)
        self.deps = [d for d in self._get(self.prefix + "_dash-dependencies")
                     if not d.get("clientside_function")]
        for key in list(self.values):
            if key.endswith(".pathname"):
                self.values[key] = pathname or self.prefix
        initial = [d for d in self.deps if not d.get("prevent_initial_call")]
        self._run_rounds(initial, set())
        return self

    def value(self, prop_id, default=None):
        return self.values.get(prop_id, default)

    def text(self, prop_id) -> str:
        return " ".join(texts_of(self.values.get(prop_id)))

    def set(self, prop_id, value):
        """Set a component property as a user would and run what it triggers."""
        self.values[prop_id] = value
        self._propagate({prop_id})
        return self

    def click(self, button_id):
        return self.set(f"{button_id}.n_clicks", (self.values.get(f"{button_id}.n_clicks") or 0) + 1)

    def _propagate(self, changed):
        for _ in range(MAX_ROUNDS):
            todo = [d for d in self.deps
                    if any(f"{i['id']}.{i['property']}" in changed for i in d["inputs"])]
            if not todo:
                return
            changed = self._run_round(todo, changed)
        raise RuntimeError("callbacks did not settle")

    def _run_rounds(self, todo, changed):
        changed = self._run_round(todo, changed)
        self._propagate(changed)

    def _run_round(self, todo, changed):
        new = set()
        for dep in todo:
            new |= self._call(dep, changed)
        return new

    def _call(self, dep, changed):
        multi, outs = _outputs(dep["output"])
        def items(lst):
            return [{"id": i["id"], "property": i["property"],
                     "value": self.values.get(f"{i['id']}.{i['property']}")} for i in lst]
        out_list = [{"id": c, "property": p} for c, p in outs]
        body = {
            "output": dep["output"],
            "outputs": out_list if multi else out_list[0],
            "inputs": items(dep["inputs"]),
            "state": items(dep["state"]),
            "changedPropIds": sorted(f"{i['id']}.{i['property']}" for i in dep["inputs"]
                                     if f"{i['id']}.{i['property']}" in changed),
        }
        resp = self._post(self.prefix + "_dash-update-component", body)
        self.calls.append((dep["output"], resp))
        updated = set()
        for cid, props in ((resp or {}).get("response") or {}).items():
            for prop, value in props.items():
                key = f"{cid}.{prop.split('@', 1)[0]}"
                if isinstance(value, dict) and value.get("__dash_patch_update"):
                    value = _apply_patch(self.values.get(key), value)
                self.values[key] = value
                updated.add(key)
        return updated


# ---- figure helpers ----------------------------------------------------------------------

def array(v):
    """A plotly array: a list, or the typed-array form {"dtype", "bdata"} (base64)."""
    if isinstance(v, dict) and "bdata" in v:
        raw = base64.b64decode(v["bdata"])
        fmt = {"f8": "d", "f4": "f", "i4": "i", "i2": "h", "i1": "b", "u1": "B", "u2": "H",
               "u4": "I"}[v["dtype"]]
        return list(struct.unpack("<" + fmt * (len(raw) // struct.calcsize(fmt)), raw))
    return list(v or [])


def legend_title(fig) -> str:
    return (((fig or {}).get("layout") or {}).get("legend") or {}).get("title", {}).get("text", "")


def traces(fig) -> dict:
    """name -> trace of a figure."""
    return {t.get("name"): t for t in (fig or {}).get("data", [])}


def dumps(value) -> str:
    return json.dumps(value)
