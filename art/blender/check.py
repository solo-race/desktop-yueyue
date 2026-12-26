"""Read the offline recipes as source only. Never import bpy or execute a recipe."""
import ast
from importlib.util import resolve_name
import json
from pathlib import Path
import re
import symtable
import sys

ROOT = Path(__file__).resolve().parent
BLENDER = {"bpy", "bmesh", "bpy_extras", "mathutils"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_json(path):
    try:
        return json.loads((ROOT / path).read_bytes())
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error


def sources():
    trees, exports, packages = {}, {}, {}
    for file in sorted(ROOT.rglob("*.py")):
        path = file.relative_to(ROOT)
        package = ".".join(path.parent.parts)
        name = package if path.stem == "__init__" else ".".join(path.with_suffix("").parts)
        text = file.read_text(encoding="utf-8")
        trees[name] = ast.parse(text, str(path))
        compile(trees[name], str(path), "exec")
        packages[name] = package
        table = symtable.symtable(text, str(path), "exec")
        exports[name] = {s.get_name() for s in table.get_symbols()
                         if s.is_assigned() or s.is_imported()}

    for name, tree in trees.items():
        package = packages[name]
        require(not package or package in trees, f"{name}: 缺少 {package} 的 __init__.py")
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports = [(a.name, []) for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                origin = resolve_name("." * node.level + (node.module or ""), package)
                imports = [(origin, node.names)]
            else:
                continue
            for origin, names in imports:
                root = origin.split(".")[0]
                if root in sys.stdlib_module_names or root in BLENDER or root == "numpy":
                    continue
                # The optional host-side review compositor is not a Blender recipe.
                if name == "reaction_movie" and origin == "cairo":
                    continue
                here = f"{name}:{node.lineno}"
                require(origin in trees, f"{here}: 缺少本地模块或未声明的依赖 {origin}")
                for alias in names:
                    key = f"{origin}.{alias.name}"
                    # A package's own 'from . import x' must not count as defining x.
                    require(key in trees or (origin != name and alias.name in exports[origin]),
                            f"{here}: 找不到 {key}")
    return trees


def literal(tree, name):
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name
                                                for t in node.targets):
            return ast.literal_eval(node.value)
    raise ValueError(f"缺少常量 {name}")


def check_presets(trees):
    # This is the single text resource resolved from the modeling packages.
    recipe = trees["materials.recipe"]
    path = literal(recipe, "PRESETS")
    lookup = ast.parse("Path(__file__).resolve().parents[1] / PRESETS", mode="eval").body
    require(path == "design/presets.json" and any(
        ast.dump(n) == ast.dump(lookup) for n in ast.walk(recipe) if isinstance(n, ast.BinOp)
    ), "materials.recipe: 请核对 presets.json 的相对路径")
    presets = read_json(Path("materials") / path)
    shaders = {f.name: f.args for f in trees["materials.recipe.shaders"].body
               if isinstance(f, ast.FunctionDef)}
    for group, shader in (("cloth", "cloth"), ("notions", "jewel")):
        args = shaders[shader]
        # The library passes uv, gather and finish separately from the preset.
        fields = {a.arg: d for a, d in zip(args.kwonlyargs, args.kw_defaults)
                  if a.arg not in {"uv", "gather", "finish"}}
        required = {key for key, default in fields.items() if default is None}
        require(isinstance(presets[group], dict), f"presets.json: {group} 应为对象")
        for name, values in presets[group].items():
            require(isinstance(values, dict), f"presets.json: {group}/{name} 应为对象")
            missing, extra = required - values.keys(), values.keys() - fields.keys()
            require(not missing and not extra,
                    f"presets.json {group}/{name}: 缺少 {sorted(missing)}，未知 {sorted(extra)}")
    sheets = literal(trees["materials.design.swatchbook"], "SHEETS")
    samples = {k for page in sheets for k in page}
    special = {"jacquard", "reverse", "twill / mineral", "duchesse / mineral"}
    missing = samples ^ (presets["cloth"].keys() | presets["notions"].keys() | special)
    require(not missing, f"presets.json 与色板不匹配: {sorted(missing)}")
    for module, tree in trees.items():
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not node.args or not isinstance(node.args[0], ast.Constant):
                continue
            method = getattr(node.func, "attr", getattr(node.func, "id", None))
            group = {"fabric": "cloth", "notion": "notions"}.get(method)
            if group:
                key = node.args[0].value
                require(key in presets[group], f"{module}:{node.lineno}: 缺少材质 {group}/{key}")
    return len(samples)


def stage_files(module, tree, entry):
    # Include Lune's _fit helper; Reed and the Vesper retake split build and verify.
    scope = entry if module in ("reed", "vesper.retake") else tree
    for node in ast.walk(scope):
        if not (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div)
                and isinstance(node.left, ast.Name) and node.left.id == "out"):
            continue
        path = node.right
        if isinstance(path, ast.Name):
            yield literal(tree, path.id)
        elif isinstance(path, ast.JoinedStr) and module == "crescent":
            expected = ast.parse("f'{code}.blend'", mode="eval").body
            require(ast.dump(path) == ast.dump(expected), "crescent: 请核对输出命名")
            yield from (code + ".blend" for code in literal(tree, "OPTIONS"))
        else:
            yield ast.literal_eval(path)


def check_catalog(trees):
    catalog = read_json("catalog.json")
    stages, recipes = catalog["stages"], catalog["recipes"]
    pins = catalog["model_sha256"]
    require(re.fullmatch(r"5\.3", str(catalog["blender"])), "catalog.json: 需要 Blender 5.3.x")
    for name, value in (pins | {"reed-shoulder": catalog["selected_reed_shoulder_sha256"]}).items():
        require(re.fullmatch("[0-9a-f]{64}", value), f"catalog.json: {name} 的 SHA-256 无效")
    for key, module, field in (("crescent", "reed", "CRESCENT"), ("profile04", "voile", "HEAD_SHA"),
                               ("moonfall", "voile", "HAIR_SHA")):
        require(pins[key] == literal(trees[module], field), f"catalog.json: {key} 与 {module} 的基准不符")
    # A valid prefix can still omit the actual fitting or the independent reopen.
    knit = trees["lune.recipe.knit"]
    depth = literal(knit, "DEPTH")
    variants = {"air", "smoke", "ink"}
    require(literal(knit, "DEFAULT_GRADE") == "veil"
            and isinstance(depth, dict) and depth.keys() == variants | {"veil"},
            "lune: 请核对四种厚度与默认 veil")
    final_steps = {"reed-shoulder": "reed:verify", "iris-fit": "iris.fit:build",
                   "lune": "lune.study:build", "vesper": "vesper.review:build",
                   "vesper-expressions": "vesper.face_check:verify",
                   "vesper-profile": "vesper.profile:verify",
                   "vesper-reactions": "vesper.reaction_face:verify",
                   "vesper-sit": "vesper.retake:verify"}
    final_steps.update({f"lune-{grade}": f"lune.study:{grade}" for grade in variants})
    for recipe, last in final_steps.items():
        require(recipes.get(recipe) and recipes[recipe][-1] == last, f"{recipe}: 最后一步应为 {last}")
    used = set()
    for recipe, steps in recipes.items():
        require(steps, f"{recipe}: 缺少步骤")
        available = set()
        for step in steps:
            require(step in stages, f"{recipe}: 未声明步骤 {step}")
            used.add(step)
            module, _, name = step.partition(":")
            require(module in trees, f"{recipe}: 缺少模块 {module}")
            tree = trees[module]
            entry = next((f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == name), None)
            require(entry and [a.arg for a in entry.args.args] == ["inputs", "out"],
                    f"{recipe}: 缺少入口 {step}(inputs, out)")
            if module == "lune.study":
                grade = "knit.DEFAULT_GRADE" if name == "build" else repr(name)
                expected = ast.parse(f"_fit(inputs, out, {grade})", mode="eval").body
                calls = [ast.dump(n) for n in ast.walk(entry) if isinstance(n, ast.Call)
                         and isinstance(n.func, ast.Name) and n.func.id == "_fit"]
                require(calls == [ast.dump(expected)], f"{step}: 试装厚度应为 {grade}")
            spec = stages[step]
            scope = entry if module == "vesper.retake" else tree
            inputs = {ast.literal_eval(n.slice) for n in ast.walk(scope) if isinstance(n, ast.Subscript)
                      and isinstance(n.value, ast.Name) and n.value.id == "inputs"}
            require(inputs == set(spec["inputs"]) <= pins.keys() | {"inventory"},
                    f"{step}: 私有输入与清单不符，源码需要 {sorted(inputs)}")
            needed = set(stage_files(module, tree, entry)) - available
            require(needed == set(spec["outputs"]), f"{step}: 输出或前置文件不符，需要 {sorted(needed)}")
            for file in spec["outputs"]:
                require(Path(file).name == file and file.endswith((".blend", ".json"))
                        and file not in available, f"{step}: 输出路径无效或重复 {file}")
                available.add(file)
    require(used and used == stages.keys(), f"catalog.json: 未使用的步骤 {stages.keys() - used}")
    return len(recipes), len(stages)


if __name__ == "__main__":
    try:
        trees = sources()
        recipes, stages = check_catalog(trees)
        samples = check_presets(trees)
    except (SyntaxError, OSError, ImportError, KeyError, TypeError, ValueError) as error:
        sys.exit(f"静态检查失败：{error}")
    print(f"静态检查通过：{len(trees)} 个 Python 文件，{recipes} 条配方，{stages} 个步骤，{samples} 个色样。")
    print(f"仅解析源码，未运行 Blender（{', '.join(sorted(BLENDER))}）或第三方库 NumPy。")
