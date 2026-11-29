"""port_blendavp.py: makes scratch/ (making a level from scratch) from AdiJager's BlendAvP, at a pinned commit, the same way every time.

WHAT FOR. The owner, 2026-11-28: "I want our unified plugin with the the Ui changes we have so let's grab his latest code and make the
'hello' rif". His add-on (github.com/AdiJager/BlendAvP, GPL-3.0-or-later, as ours) can make a level from nothing; ours could only edit a
level it imported. So his from-scratch export comes into ours, under scratch/. It isn't copied by hand: this tool makes it from his files
at the commit tools/port_manifest.json pins, so anyone can make it again, check it, and move the pin to take his later fixes. The design:
the team notes: director/design-drake-blendavp-scratch-export.md (Drake, 2026-11-28).

WHAT IT DOES, in order, from tools/port_manifest.json:
  1. Reads each of his files named in "files" from .upstream/BlendAvP/ (beside this repository's root: his files at the pinned commit,
     put there by `git -C <a clone of his repository> -c core.autocrlf=false archive <commit> | tar -x -C .upstream/BlendAvP`; the
     autocrlf=false matters: with Git for Windows' usual autocrlf=true, archive rewrites every line end and no pinned sha256 matches,
     2026-11-28), and refuses any whose sha256 isn't the one pinned. Nothing in .upstream/ is ever run: it's only read as text.
  2. Applies the patches in "patches", in order, each a `git format-patch` file against his files as pinned (before any renaming). Exact
     context only: a hunk that doesn't match stops the run. Each patch is a reviewed fix (its commit says the finding and the reviewer).
     Each applies to the file as the patches BEFORE it in the list left it, so a second patch on one file must be cut from a commit on
     top of the first one's; one cut against the pinned file alone stops the run, since its context can't match (Vasquez, P6 NIT 1).
     "after_patches" pins each patched file's sha256, so the result is checked too.
  3. "copy": whole files, to their place under scratch/ (his rif/ writer to scratch/rif/; its own relative imports stay as they are).
  4. "extract": from a big file, only the top-level definitions named (functions, classes, constants), each word for word, in his order,
     with the imports they use. A CLOSURE CHECK stops the run when an extracted definition uses a top-level name of his file that isn't
     extracted, or imports a module of his that isn't ported. "properties" moves his module-level `bpy.types.<Type>.<name> = ...`
     statements into a register_properties() / unregister_properties() pair, so they're added when the add-on is turned on and taken
     away when it's turned off (his file adds them at import and never takes them away).
  5. "rename": the names Blender registers, so his add-on and ours never collide: classes (RIF_ -> AVP_SCRATCH_) and operator idnames
     (export_scene.rif, object.rif_*). Only Python NAME and STRING tokens are touched (tokenize), never comments or other text. An
     f-string isn't a STRING token on Python 3.12 and later, so an idname built inside one isn't renamed (Vasquez, P6 NIT 3): the test
     that nothing registered keeps one of his idnames checks what Blender is actually given.
  6. Writes each result with a header naming his file, the commit, its sha256 and the patches, or, by default, only CHECKS that
     scratch/ already holds exactly that (exit 1 and the files that differ).

    python -I tools/port_blendavp.py          check scratch/ against what the manifest makes
    python -I tools/port_blendavp.py write    write scratch/

It takes no other argument and no path: it reads tools/port_manifest.json, tools/port_patches/ and .upstream/BlendAvP/ beside itself,
and writes only under scratch/.
"""
import ast
import hashlib
import io
import json
import re
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "tools" / "port_manifest.json"
UPSTREAM = ROOT / ".upstream" / "BlendAvP"
SCRATCH = ROOT / "scratch"


class PortError(Exception):
    pass


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def inside(base, relative):
    """base / relative, refused unless it stays under base (the manifest names relative paths of plain parts only)."""
    parts = relative.replace("\\", "/").split("/")
    if not relative or any(p in ("", ".", "..") or ":" in p for p in parts):
        raise PortError(f"not a plain relative path: {relative!r}")
    path = base.joinpath(*parts)
    if base.resolve() not in path.resolve().parents:
        raise PortError(f"outside {base}: {relative!r}")
    return path


def lines_of(text):
    """Its lines, each with its own end, split at a newline ONLY, as git, ast and tokenize count them. str.splitlines() also
    splits at a form feed (and a few other control and Unicode separators): his placeables.py has two form feeds, so every line
    after them was one off, and a patch that git applies didn't (2026-11-28)."""
    parts = text.split("\n")
    lines = [part + "\n" for part in parts[:-1]]
    if parts[-1]:
        lines.append(parts[-1])   # a last line with no newline
    return lines


# ---- 2. patches: git format-patch files, exact context ------------------------------------------------------------------------------

def patch_sections(text):
    """{his file: [hunk, ...]}, each hunk (old_start, [(sign, line), ...]); lines keep their own line ends.

    A hunk is read for exactly the old and new line counts its "@@ -a,b +c,d @@" header gives, never "until the next thing that
    doesn't look like a diff line": format-patch ends with a "-- " signature, which would read as a removed line (2026-11-28's first
    run did that, and a patch couldn't apply)."""
    sections = {}
    current = None
    hunk = None
    old_left = new_left = 0
    for line in lines_of(text):
        if hunk is not None and (old_left > 0 or new_left > 0):
            sign = line[:1]
            if sign == "\\":
                continue   # "\ No newline at end of file"
            if sign not in (" ", "-", "+"):
                raise PortError(f"{current}: a hunk ends before its header's line counts")
            hunk[1].append((sign, line[1:]))
            old_left -= 1 if sign in (" ", "-") else 0
            new_left -= 1 if sign in (" ", "+") else 0
            if old_left < 0 or new_left < 0:
                raise PortError(f"{current}: a hunk has more lines than its header says")
            continue
        hunk = None
        if line.startswith("diff --git "):
            current = None
        elif line.startswith("+++ b/"):
            current = line[6:].rstrip("\r\n")
            sections.setdefault(current, [])
        elif line.startswith("@@ ") and current is not None:
            match = re.match(r"@@ -(\d+)(?:,(\d+))? \+\d+(?:,(\d+))? @@", line)
            if not match:
                raise PortError(f"a hunk header that isn't one: {line.strip()}")
            hunk = (int(match.group(1)), [])
            old_left = int(match.group(2)) if match.group(2) is not None else 1
            new_left = int(match.group(3)) if match.group(3) is not None else 1
            sections[current].append(hunk)
    return sections


def apply_hunks(name, text, hunks):
    lines = lines_of(text)
    offset = 0
    for start, body in hunks:
        old = [l for s, l in body if s in (" ", "-")]
        new = [l for s, l in body if s in (" ", "+")]
        at = start - 1 + offset if start > 0 else 0
        if lines[at:at + len(old)] != old:
            raise PortError(f"{name}: a hunk at line {start} doesn't match his file exactly (no fuzz)")
        lines[at:at + len(old)] = new
        offset += len(new) - len(old)
    return "".join(lines)


# ---- 4. extraction ----------------------------------------------------------------------------------------------------------------

def top_level_names(tree):
    """{name: node} for each top-level def, class, simple assignment and import of a module."""
    names = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names[node.name] = node
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    names[target.id] = node
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names[node.target.id] = node
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                names[(alias.asname or alias.name).split(".")[0]] = node
    return names


def source_of(lines, node, comments=False):
    """The node's own lines (its decorators too), and with `comments` the run of comment lines just above it, up to a blank line: his
    notes on a definition belong with it (Vasquez, P6 SHOULD 1: patch 01's "#:" block explaining _PICKUP_VARIANT_ITEMS was dropped)."""
    first = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
    if comments:
        while first > 1 and lines[first - 2].lstrip().startswith("#"):
            first -= 1
    return "".join(lines[first - 1:node.end_lineno])


def used_names(node):
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def property_statements(tree, types):
    """His top-level `bpy.types.<Type>.<name> = ...` statements, for the Types named."""
    found = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if (isinstance(target, ast.Attribute) and isinstance(target.value, ast.Attribute)
                    and isinstance(target.value.value, ast.Attribute) and target.value.value.attr == "types"
                    and isinstance(target.value.value.value, ast.Name) and target.value.value.value.id == "bpy"
                    and target.value.attr in types):
                found.append((target.value.attr, target.attr, node))
    return found


def function_property_statements(tree, wanted):
    """The `bpy.types.<Type>.<name> = ...` lines named in `wanted` ({his function: [property names]}), each a DIRECT statement of
    that function's body, word for word: [(Type, name, node)]. M2-1 (Dietrich's design, 2026-11-28): his door and module properties
    are set inside register_placeables(), so they're taken from there by name, never rewritten by our own register. A name the
    function doesn't set, or sets only inside an if or a loop (which hangs on code that doesn't come over), stops the run."""
    functions = {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    found = []
    for function, names in wanted.items():
        if function not in functions:
            raise PortError(f"properties_from: his file has no function {function}")
        direct = {}
        for node in functions[function].body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                target = node.targets[0]
                if (isinstance(target, ast.Attribute) and isinstance(target.value, ast.Attribute)
                        and isinstance(target.value.value, ast.Attribute) and target.value.value.attr == "types"
                        and isinstance(target.value.value.value, ast.Name) and target.value.value.value.id == "bpy"):
                    direct[target.attr] = (target.value.attr, target.attr, node)
        missing = [name for name in names if name not in direct]
        if missing:
            raise PortError(f"properties_from: his {function} doesn't set {', '.join(missing)} as a statement of its own "
                            f"(not set at all, or only inside an if or a loop)")
        found += [direct[name] for name in names]
    return found


def inside_strings(source):
    """The lines of `source` (counted from 1) that lie inside a string begun on an earlier line: a triple-quoted string, or a string
    continued with a backslash. Python 3.12+ reads an f-string as tokens of its own (FSTRING_START ... FSTRING_END), so those are
    paired up too."""
    inside, begun = set(), []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        name = tokenize.tok_name.get(token.type, "")
        if token.type == tokenize.STRING:
            inside |= set(range(token.start[0] + 1, token.end[0] + 1))
        elif name.endswith("STRING_START"):
            begun.append(token.start[0])
        elif name.endswith("STRING_END"):
            inside |= set(range(begun.pop() + 1, token.end[0] + 1))
    return inside


def moved_in(lines, node):
    """His statement `node`, word for word, moved to register_properties()' own indent (4 spaces): a line from inside his function
    sits deeper, a module-level one sits at 0. A line inside a string that spans lines is kept as it is, since moving it would change
    the string's text (Vasquez's NIT on 38287c3). And the moved statement must be his statement: Python must read both the same, or
    the run stops."""
    source = source_of(lines, node)
    inside = inside_strings(source)
    moved = "".join(l if number in inside or not l.strip() else "    " + l[min(node.col_offset, len(l) - len(l.lstrip())):]
                    for number, l in enumerate(lines_of(source), start=1))
    check = ast.parse("def register_properties():\n" + moved).body[0].body[0]
    if ast.dump(check) != ast.dump(node):
        raise PortError(f"line {node.lineno}: his property line would change in moving it into register_properties()")
    return moved


def registrations(tree):
    """Every `bpy.types.<Type>.<name> = ...` in his file, at module level or inside any function: {name: (Type, line, where)}, where
    is the top-level definition holding it ("module level" outside any)."""
    found = {}
    for top in tree.body:
        where = getattr(top, "name", "module level")
        for node in ast.walk(top):
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                target = node.targets[0]
                if (isinstance(target, ast.Attribute) and isinstance(target.value, ast.Attribute)
                        and isinstance(target.value.value, ast.Attribute) and target.value.value.attr == "types"
                        and isinstance(target.value.value.value, ast.Name) and target.value.value.value.id == "bpy"):
                    found.setdefault(target.attr, (target.value.attr, node.lineno, where))
    return found


def property_reads(tree):
    """The names read off an object in a module: `x.name`, `getattr(x, "name", ...)`, `hasattr(x, "name")`, and a panel's
    `layout.prop(x, "name")` / `prop_search(x, "name", ...)` (Vasquez, P6 SHOULD: his panels draw the door fields that way), each with
    its first line."""
    reads = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
            reads.setdefault(node.attr, node.lineno)
        elif isinstance(node, ast.Call) and len(node.args) >= 2 and isinstance(node.args[1], ast.Constant) \
                and isinstance(node.args[1].value, str):
            func = node.func
            if (isinstance(func, ast.Name) and func.id in ("getattr", "hasattr")) or \
                    (isinstance(func, ast.Attribute) and func.attr in ("prop", "prop_search")):
                reads.setdefault(node.args[1].value, node.lineno)
    return reads


def property_closure(texts, extract_specs, copied, outputs, ours, left_out):
    """Each of his registered properties that the port's code reads must be registered by the port too, across EVERY file: his
    properties can be registered in one file (placeables.py, inside register_placeables) and read in another (rif/builder.py, copied
    whole; operators.py). Vasquez's MUST on the first, per-file version, 2026-11-28: it couldn't see M2's doors, the case it was made
    for. A read is settled when the port carries the registration: by "properties" (his module-level lines, per extracted file), by an
    extracted definition that registers it, by a copied file (copied whole, its registrations come too), by our own code
    ("registered_by_us"), or when it's consciously LEFT OUT, with its reason ("left_out": {name: why}: e.g. read only by a getattr
    with a default, for a kind hello doesn't place). Every unsettled read is named at once."""
    # a gap is settled in words: an empty reason settles nothing (Vasquez, P6 NIT 1)
    blank = sorted(attr for attr, why in left_out.items() if not isinstance(why, str) or not why.strip())
    if blank:
        raise PortError(f"\"left_out\" names {', '.join(blank)} with no reason: say why each can stay unregistered, and what his default gives")
    registered = {}
    for src, text in texts.items():
        if src.endswith(".py"):
            for attr, (kind, line, where) in registrations(ast.parse(text, filename=src)).items():
                registered.setdefault(attr, (kind, src, line, where))
    ported = set(ours)
    for src, spec in extract_specs.items():
        tree = ast.parse(texts[src], filename=src)
        ported |= {attr for _kind, attr, _node in property_statements(tree, spec.get("properties", []))}
        ported |= {attr for _kind, attr, _node in function_property_statements(tree, spec.get("properties_from", {}))}
        wanted = set(spec.get("names", []))
        ported |= {attr for attr, (_kind, _line, where) in registrations(tree).items() if where in wanted}
    for src in copied:
        if src.endswith(".py"):
            ported |= set(registrations(ast.parse(texts[src], filename=src)))
    gaps = []
    for dst, (src, text) in sorted(outputs.items()):
        for attr, line in sorted(property_reads(ast.parse(text, filename=dst)).items()):
            if attr in registered and attr not in ported and attr not in left_out:
                kind, file, at, where = registered[attr]
                gaps.append(f".{attr} (read in {dst}:{line}; registered by his {file}'s {where} on {kind}, :{at})")
    if gaps:
        raise PortError(f"the port's code reads properties it doesn't register: {'; '.join(gaps)}. For each: extract the definition that "
                        f"registers it, list its Type in \"properties\", name it in \"registered_by_us\" if our code registers it, or in "
                        f"\"left_out\" with the reason it can stay unregistered")


def extract(name, text, spec, ported_modules):
    """The definitions spec["names"] of his `name`, with the imports they use; the closures checked."""
    tree = ast.parse(text, filename=name)
    lines = lines_of(text)
    defined = top_level_names(tree)
    wanted = list(spec.get("names", []))
    missing = [n for n in wanted if n not in defined or isinstance(defined[n], (ast.Import, ast.ImportFrom))]
    if missing:
        raise PortError(f"{name}: no top-level definition named {', '.join(missing)}")
    nodes = []
    for node in tree.body:
        if any(defined.get(n) is node for n in wanted) and node not in nodes:
            nodes.append(node)
    props = property_statements(tree, spec.get("properties", []))
    props += function_property_statements(tree, spec.get("properties_from", {}))
    used = set()
    for node in nodes + [p[2] for p in props]:
        used |= used_names(node)
    # the closure: every top-level name of his file that's used is extracted or imported
    unresolved = sorted(n for n in used if n in defined and n not in wanted
                        and not isinstance(defined[n], (ast.Import, ast.ImportFrom)))
    if unresolved:
        raise PortError(f"{name}: extracted code uses his {', '.join(unresolved)}, which isn't extracted")
    # every relative import (top-level or inside a function) must reach a module that's ported
    for node in ast.walk(ast.Module(body=nodes, type_ignores=[])):
        if isinstance(node, ast.ImportFrom) and node.level:
            module = (node.module or "")
            targets = [module] if module else [a.name for a in node.names]
            for target in targets:
                if not any(target == m or target.startswith(m + ".") for m in ported_modules):
                    raise PortError(f"{name}:{node.lineno} imports his .{target}, which isn't ported")
    imports = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))
               and any((a.asname or a.name).split(".")[0] in used for a in node.names)]
    out = ["".join(source_of(lines, node) for node in imports), "\n\n"]
    for node in nodes:
        out += [source_of(lines, node, comments=True), "\n\n"]
    if props:
        out.append("def register_properties():\n    \"\"\"His bpy.types properties, added when the add-on is turned on (his file added them"
                   " at import).\"\"\"\n")
        for _kind, _attr, node in props:
            out.append(moved_in(lines, node))
        out.append("\n\ndef unregister_properties():\n    \"\"\"Each of them taken away again when the add-on is turned off.\"\"\"\n")
        for kind, attr, _node in props:
            out.append(f"    if hasattr(bpy.types.{kind}, {attr!r}):\n        del bpy.types.{kind}.{attr}\n")
    return "".join(out).rstrip() + "\n"


def rebase_imports(text, levels_up, siblings):
    """Relative imports made right for an extracted file one package deeper (scratch/blender/): `from .rif...` -> `from ..rif...`,
    since his rif/ is scratch/rif/, one up. But a module extracted BESIDE it (`siblings`, e.g. placeables, sounds) stays `from .x`: it's
    in scratch/blender/ too (Frost, 2026-11-28: the first version rebased those as well, to a scratch.placeables that doesn't exist).
    `from . import x` is left as it is."""
    if not levels_up:
        return text

    def one(match):
        if match.group(2) in siblings:
            return match.group(0)
        return match.group(1) + "." * (1 + levels_up) + match.group(2)

    return re.sub(r"^(\s*from )\.([A-Za-z_]\w*)", one, text, flags=re.M)


# ---- 5. renaming: NAME and STRING tokens only -------------------------------------------------------------------------------------

def rename(text, classes, strings, prefixes):
    """Each NAME token in `classes` renamed; each STRING token whose value is in `strings`, or starts with a key of `prefixes`, renamed."""
    edits = []
    lines = lines_of(text)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        begin = starts[token.start[0] - 1] + token.start[1]
        end = starts[token.end[0] - 1] + token.end[1]
        if token.type == tokenize.NAME and token.string in classes:
            edits.append((begin, end, classes[token.string]))
        elif token.type == tokenize.STRING:
            match = re.fullmatch(r"([rRbBuUfF]*)(['\"])(.*)\2", token.string, flags=re.S)
            if not match or "\\" in match.group(3):
                continue
            value = match.group(3)
            new = strings.get(value)
            if new is None:
                for old, replacement in prefixes.items():
                    if value.startswith(old):
                        new = replacement + value[len(old):]
                        break
            if new is not None:
                edits.append((begin, end, match.group(1) + match.group(2) + new + match.group(2)))
    for begin, end, new in sorted(edits, reverse=True):
        text = text[:begin] + new + text[end:]
    return text


# ---- the run ----------------------------------------------------------------------------------------------------------------------

def make(manifest):
    """{path under scratch/: text} as the manifest makes it."""
    upstream = manifest["upstream"]
    texts = {}
    for name, digest in manifest["files"].items():
        path = inside(UPSTREAM, name)
        if not path.is_file():
            raise PortError(f"his {name} isn't in {UPSTREAM} (see this tool's notes for how to put his commit there)")
        data = path.read_bytes()
        if sha256(data) != digest:
            raise PortError(f"his {name} isn't the pinned one (sha256 {sha256(data)[:16]}, pinned {digest[:16]})")
        texts[name] = data.decode("utf-8")
    applied = {}
    for patch in manifest.get("patches", []):
        for name, hunks in patch_sections(inside(ROOT, patch).read_text(encoding="utf-8")).items():
            if name not in texts:
                raise PortError(f"{patch} patches {name}, which the manifest doesn't read")
            texts[name] = apply_hunks(name, texts[name], hunks)
            applied.setdefault(name, []).append(Path(patch).name)
    for name, digest in manifest.get("after_patches", {}).items():
        if sha256(texts[name].encode("utf-8")) != digest:
            raise PortError(f"{name} after its patches isn't the one pinned in after_patches")

    def module_of(src):   # "rif/chunks/trigger.py" -> "rif.chunks.trigger"; "rif/__init__.py" -> "rif" (Vasquez, P6 NIT 2)
        module = Path(src).with_suffix("").as_posix().replace("/", ".")
        return module[:-len(".__init__")] if module.endswith(".__init__") else module

    ported_modules = sorted({module_of(src) for src in manifest["copy"]} | {module_of(src) for src in manifest.get("extract", {})})
    siblings = {Path(other).stem for other in manifest.get("extract", {})}
    out = {}

    def header(name):
        patches = ", ".join(applied.get(name, [])) or "none"
        return (f"# GENERATED by tools/port_blendavp.py: do not edit; change tools/port_manifest.json or a patch, and run it again.\n"
                f"# From {upstream['name']} ({upstream['url']}) at {upstream['commit']}: {name}, sha256 {manifest['files'][name]}.\n"
                f"# {upstream['licence']}; his copyright stays as his file states it. Patches: {patches}.\n"
                f"# Renamed (Blender's registered names only): tools/port_manifest.json \"rename\".\n\n")

    for src, dst in manifest["copy"].items():
        # a data file (his data/sounds.txt) is copied as it is: a header of "#" lines would be part of its data
        out[dst] = header(src) + texts[src] if dst.endswith(".py") else texts[src]
    extracted = {}
    for src, spec in manifest.get("extract", {}).items():
        body = extract(src, texts[src], spec, ported_modules)
        extracted[Path(src).stem] = (src, set(spec.get("names", [])), body)
        out[spec["to"]] = header(src) + rebase_imports(body, spec.get("levels_up", 0), siblings)
    cross_module_closure(extracted)
    # only with a Blender side extracted: without one, nothing of his registers, draws or places what these properties belong to, and
    # the writer alone is called only by tests (the shipped manifest always extracts one)
    if manifest.get("extract"):
        property_closure(texts, manifest.get("extract", {}), list(manifest["copy"]),
                         {dst: (src, out[dst]) for src, dst in manifest["copy"].items() if dst.endswith(".py")}
                         | {spec["to"]: (src, out[spec["to"]]) for src, spec in manifest.get("extract", {}).items()},
                         manifest.get("registered_by_us", []), manifest.get("left_out", {}))
    # the class renames: every class of his defined in what's ported whose name starts with the prefix
    prefix, replacement = manifest["rename"]["class_prefix"]
    classes = {}
    for dst, text in out.items():
        if dst.endswith(".py"):
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, ast.ClassDef) and node.name.startswith(prefix):
                    classes[node.name] = replacement + node.name[len(prefix):]
    strings = manifest["rename"].get("strings", {})
    prefixes = manifest["rename"].get("string_prefixes", {})
    for dst in out:
        inside(SCRATCH.parent, dst)
        if not dst.startswith("scratch/"):
            raise PortError(f"writes only under scratch/: {dst}")
        if dst.endswith(".py"):
            out[dst] = rename(out[dst], classes, strings, prefixes)
            ast.parse(out[dst], filename=dst)   # what's written is Python
    return out


def cross_module_closure(extracted):
    """What one extracted file uses of another extracted beside it must have been extracted there too: `from .sounds import X` and
    `sounds.X` (after `from . import sounds`). The closure inside one file can't see those, and an attribute call reached code that
    wasn't meant to come over (Vasquez, 2026-11-28: placeables calls sounds.sound_names, the archive reader)."""
    for stem, (src, _names, body) in extracted.items():
        tree = ast.parse(body)
        aliases = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 1:
                if node.module in extracted:   # from .sounds import X, Y
                    for alias in node.names:
                        if alias.name not in extracted[node.module][1]:
                            raise PortError(f"{src}:{node.lineno} takes {node.module}.{alias.name}, which isn't extracted from "
                                            f"{extracted[node.module][0]}")
                elif node.module is None:      # from . import sounds
                    for alias in node.names:
                        if alias.name in extracted:
                            aliases[alias.asname or alias.name] = alias.name
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in aliases:
                sibling = aliases[node.value.id]
                if node.attr not in extracted[sibling][1]:
                    raise PortError(f"{src}:{node.lineno} uses {sibling}.{node.attr}, which isn't extracted from {extracted[sibling][0]}")


def main(argv):
    if argv not in ([], ["write"]):
        print("usage: python -I tools/port_blendavp.py [write]")
        return 2
    try:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        made = make(manifest)
    except (PortError, OSError, ValueError, SyntaxError, KeyError) as error:
        print(f"port_blendavp: STOPPED: {error}")
        return 1
    differ = []
    for dst, text in sorted(made.items()):
        path = inside(SCRATCH.parent, dst)
        if argv == ["write"]:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode("utf-8"))
        elif not path.is_file() or path.read_bytes() != text.encode("utf-8"):
            differ.append(dst)
    if argv == ["write"]:
        print(f"port_blendavp: wrote {len(made)} files under scratch/")
        return 0
    print(f"port_blendavp: {len(made)} files: " + ("all as the manifest makes them" if not differ else
          f"{len(differ)} DIFFER: " + ", ".join(differ)))
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
