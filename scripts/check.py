"""Run the repository's offline checks from scripts/check.sh."""

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LUA = Path("hypr/.config/hypr/hyprland.lua")
GREETD = Path("system/etc/greetd/config.toml")
CONTAINERS = Path("podman/.config/containers/containers.conf")
FONTS = Path("fonts/.config/fontconfig/fonts.conf")
SWAYNC = Path("swaync/.config/swaync/config.json")
SCHEMAS = (
    Path("/etc/xdg/swaync/configSchema.json"),
    Path("/usr/local/etc/xdg/swaync/configSchema.json"),
    Path("/usr/share/swaync/configSchema.json"),
)

# Named explicitly because ruff's default set changes between releases: errors, pyflakes, bugbear.
# Not the two style rules the scripts don't follow: names like `l` and zip() without strict=.
RUFF_RULES = ("--select=E4,E7,E9,F,B,PLE", "--ignore=E741,B905")

JSON_STRING = r'"(?:\\.|[^"\\])*"'
JSONC_TOKEN = re.compile(rf"{JSON_STRING}|//[^\r\n]*|/\*.*?\*/", re.DOTALL)
TRAILING_COMMA = re.compile(rf"{JSON_STRING}|(?<=[^\s\[{{,:])[ \t\r\n]*,(?=[ \t\r\n]*[}}\]])")


def strip_jsonc(text):
    # Keep positions for JSONDecodeError and keep comments from joining adjacent tokens.
    def mask_comment(match):
        token = match[0]
        return re.sub(r"[^\r\n]", " ", token) if token.startswith("/") else token

    text = JSONC_TOKEN.sub(mask_comment, text)
    return TRAILING_COMMA.sub(lambda m: m[0][:-1] + " " if m[0].endswith(",") else m[0], text)


def invalid_constant(name):
    raise ValueError(f"invalid JSON constant {name}")


def read_json(path):
    source = path.read_text(encoding="utf-8")
    if path.suffix == ".jsonc":
        source = strip_jsonc(source)
    return json.loads(source, parse_constant=invalid_constant)


def interpreter(path):
    with path.open("rb") as stream:
        first_line = stream.readline().decode(errors="replace")
    if first_line.startswith("#!"):
        words = shlex.split(first_line[2:])
        if words and Path(words[0]).name == "env":
            words = [word for word in words[1:] if not word.startswith("-")]
        if words:
            return Path(words[0]).name
    if path.name in {".zshrc", ".zshenv"}:
        return "zsh"
    return {".bash": "bash", ".sh": "bash", ".zsh": "zsh", ".py": "python3"}.get(path.suffix)


def run(command, env):
    try:
        return subprocess.run(command, env=env, check=False).returncode != 0
    except OSError as error:
        print(f"FAIL {command[0]}: {error}")
        return True


def parse(path, parser):
    try:
        parser(path)
    except (OSError, ValueError, SyntaxError) as error:
        print(f"FAIL {path}: {error}")
        return True
    return False


def check_swaync(schema_path):
    try:
        from jsonschema.exceptions import SchemaError
        from jsonschema.validators import validator_for
        from referencing import Registry
        from referencing.exceptions import Unresolvable
    except ImportError:
        print("SKIP SwayNC schema (install python-jsonschema >= 4.18 to validate against schema)")
        return False

    try:
        schema = read_json(schema_path)
        validator = validator_for(schema)
        validator.check_schema(schema)
        # An empty registry resolves internal references but never fetches remote resources.
        errors = list(validator(schema, registry=Registry()).iter_errors(read_json(SWAYNC)))
    except (OSError, ValueError, SchemaError, Unresolvable) as error:
        print(f"FAIL {schema_path}: {error}")
        return True
    for error in errors:
        print(f"FAIL {SWAYNC} {error.json_path}: {error.message}")
    return bool(errors)


def main(scratch):
    env = dict(os.environ, HOME=str(scratch / "home"), TMPDIR=str(scratch), BASH_ENV="", ENV="")
    for setting in ("XDG_CACHE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME",
                    "XDG_RUNTIME_DIR", "ZDOTDIR"):
        env[setting] = str(scratch / setting.lower())
    (scratch / "home").mkdir()

    listed = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--",
         "scripts/", "bin/.local/bin/", "system/", "zsh/", "waybar/", "swaync/", "*.lua",
         "*.toml", "*.desktop"], env=env,
    )
    paths = sorted({Path(os.fsdecode(name)) for name in listed.split(b"\0") if name})
    paths = [path for path in paths if path.is_file()]
    shells = {name: [] for name in ("bash", "sh", "dash", "ksh", "zsh")}
    python = []
    failures = 0
    for path in paths:
        if not path.is_relative_to("bin/.local/bin") and path.parts[0] not in {"scripts", "system", "zsh"}:
            continue
        try:
            kind = interpreter(path)
        except (OSError, ValueError) as error:
            print(f"FAIL {path}: {error}")
            failures += 1
            continue
        if kind in shells:
            shells[kind].append(path)
        elif kind and kind.startswith("python"):
            python.append(path)

    print(f"Shell syntax ({sum(map(len, shells.values()))} files)")
    for shell, files in shells.items():
        for path in files:
            command = ["zsh", "-f", "-n"] if shell == "zsh" else [shell, "-n"]
            failures += run([*command, path], env)

    print("ShellCheck")
    if shutil.which("shellcheck"):
        files = [path for shell, files in shells.items() if shell != "zsh" for path in files]
        if files:
            failures += run(["shellcheck", "--norc", "--severity=warning", "--format=gcc", *files], env)
        print("SKIP ShellCheck for Zsh (unsupported dialect)")
    else:
        print("SKIP ShellCheck (shellcheck is unavailable)")

    print(f"Python compilation ({len(python)} files)")
    if python:
        failures += run([sys.executable, "-I", "-X", f"pycache_prefix={scratch / 'pycache'}",
                         "-m", "py_compile", *python], env)
    if shutil.which("ruff"):
        print("Ruff")
        if python:
            failures += run(["ruff", "check", "--isolated", "--no-cache", "--output-format=concise",
                             *RUFF_RULES, *python], env)
    else:
        print("SKIP Ruff (ruff is unavailable)")

    print("Lua syntax")
    if shutil.which("luac"):
        for path in sorted({LUA, *(path for path in paths if path.suffix == ".lua")}):
            failures += run(["luac", "-p", path], env)
    else:
        print("SKIP Lua syntax (luac is unavailable)")

    print("TOML syntax")
    toml_files = sorted({GREETD, CONTAINERS, *(path for path in paths if path.suffix == ".toml")})
    for path in toml_files:
        failures += parse(path, lambda p: tomllib.loads(p.read_text(encoding="utf-8")))

    print("Waybar and SwayNC JSON/JSONC syntax")
    json_files = {path for path in paths if path.parts[0] in {"waybar", "swaync"}
                  and path.suffix in {".json", ".jsonc"}}
    invalid_json = {path for path in sorted(json_files | {SWAYNC}) if parse(path, read_json)}
    failures += len(invalid_json)
    schema = next((path for path in SCHEMAS if path.is_file()), None)
    if schema is None:
        print("SKIP SwayNC schema (installed schema is unavailable)")
    elif SWAYNC not in invalid_json:
        print(f"SwayNC schema ({schema})")
        failures += check_swaync(schema)

    print("Fontconfig XML")
    if shutil.which("xmllint"):
        failures += run(["xmllint", "--nonet", "--noout", FONTS], env)
    else:
        failures += parse(FONTS, ET.parse)

    print("Desktop entries")
    if shutil.which("desktop-file-validate"):
        for path in paths:
            if path.suffix == ".desktop":
                failures += run(["desktop-file-validate", path], env)
    else:
        print("SKIP desktop entries (desktop-file-validate is unavailable)")

    print("Isolated unit tests")
    failures += run([sys.executable, "-IB", "-m", "unittest", "discover", "-s", "scripts",
                     "-p", "test_dotfiles.py"], env)
    if (ROOT / "tests").is_dir():
        failures += run([sys.executable, "-IB", "-m", "unittest", "discover", "-s", "tests",
                         "-p", "test_*.py"], env)

    print(f"\n{failures} check(s) failed." if failures else "\nAll checks passed.")
    return int(failures != 0)


if __name__ == "__main__":
    os.chdir(ROOT)
    with tempfile.TemporaryDirectory(prefix=".dotfiles-check-", dir=ROOT) as tmp:
        sys.exit(main(Path(tmp)))
