from __future__ import annotations

# Per-command readers for sos_shell: the paths one simple command may change.
#
# Each reader gets a Call (command name, arguments with redirects removed,
# the directories relative paths are read from) and returns Target entries.
# A Target marked `ancestor` also covers every file below it; one marked
# `unknown` means the command changes files this reader cannot name, so the
# hook blocks it whenever that repository is locked.

import glob
import itertools
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

SHELLS = frozenset(
    {"bash", "sh", "zsh", "dash", "ksh", "fish", "su", "runuser", "ash", "mksh"}
    | {"rbash", "csh", "tcsh", "yash", "posh", "oksh", "lksh", "sash", "rc", "es"}
    | {"elvish", "nu", "xonsh", "pwsh", "powershell"}
)
# a versioned shell binary: bash5, bash-5.2, zsh-5.9
VERSIONED_SHELL_RE = re.compile(
    r"(?:bash|sh|zsh|dash|ksh|mksh|ash|yash|csh|tcsh)[-.\d]+"
)


def shell_name(name: str) -> bool:
    """True for a shell that runs `-c` strings and scripts from its input."""
    return name in SHELLS or bool(VERSIONED_SHELL_RE.fullmatch(name))


SHELL_VALUE_OPTS = frozenset({"-o", "+o", "-O", "+O", "--rcfile", "--init-file"})
SU_VALUE_OPTS = frozenset({"-s", "--shell", "-g", "--group", "-G", "--supp-group"})
TAR_WORDS = frozenset({"tar", "bsdtar", "gtar"})
SEVEN_ZIP = frozenset({"7z", "7za", "7zz", "7zr"})
UNZIP_READONLY = frozenset("ltvZpz")
INTERP_RE = re.compile(r"^(python[0-9.]*|node|nodejs|perl|ruby)$")
FRAGMENT_RE = re.compile(r"[A-Za-z0-9_./-]+")
# the same with letters of any language: a Korean file or folder name
WIDE_FRAGMENT_RE = re.compile(r"[A-Za-z0-9_./\-\u0080-\U0010ffff]+")
UNSAFE_DIR_CHARS = frozenset("$`~*?[&|;()<>{}")
FIND_ACTIONS = frozenset({"-delete", "-exec", "-execdir", "-ok", "-okdir"})
FIND_EXEC = frozenset({"-exec", "-execdir", "-ok", "-okdir"})
FIND_FILE_OUT = frozenset({"-fprint", "-fprint0", "-fprintf", "-fls"})
# commands run by find -exec that only read: their start paths are not removed
READONLY_WORDS = frozenset(
    {"cat", "grep", "egrep", "fgrep", "rg", "wc", "ls", "head", "tail", "file", "stat"}
    | {"md5sum", "sha1sum", "sha256sum", "echo", "printf", "basename", "dirname", "du"}
    | {"jq", "diff", "cmp", "readlink", "realpath", "test", "["}
)
GLOB_CHARS = frozenset("*?[")
EXPAND_MAX = 256  # brace or glob names judged one by one
BRACE_RE = re.compile(r"\{([^{}]*,[^{}]*)\}")
PWD_PREFIXES = ("$PWD/", "${PWD}/", "$(pwd)/", "~+/")
INPLACE_TOOLS = frozenset({"sed", "perl", "gsed", "ruby"})
INPLACE_BUNDLE_RE = re.compile(r"^(?:--in-place|-[A-Za-z]*i)")
# commands whose every argument may be a file they change
SEGMENT_MUTATING = frozenset(
    {"rsync", "ln", "chmod", "chown", "touch", "rmdir", "sponge"}
    | {"gunzip", "unxz", "bunzip2", "gzip", "bzip2", "xz", "zstd", "unzstd"}
    | {"mkfifo", "mknod", "fallocate", "mktemp", "rename", "prename"}
    | {"ed", "ex", "vi", "vim", "nvim"}
)
# options whose value is a file or directory the command writes:
# command -> ((short, long), ...); "" when the option has no such spelling
OUTPUT_OPTS: dict[str, tuple[tuple[str, str], ...]] = {
    "sort": (("-o", "--output"),),
    "shuf": (("-o", "--output"),),
    "curl": (
        ("-o", "--output"),
        ("-D", "--dump-header"),
        ("-c", "--cookie-jar"),
        ("", "--output-dir"),
        ("", "--trace"),
        ("", "--trace-ascii"),
        ("", "--stderr"),
        ("", "--etag-save"),
        ("", "--libcurl"),
        ("", "--hsts"),
        ("", "--alt-svc"),
    ),
    "wget": (
        ("-O", "--output-document"),
        ("-P", "--directory-prefix"),
        ("-o", "--output-file"),
        ("-a", "--append-output"),
    ),
    "patch": (("-o", "--output"),),
    "csplit": (("-f", "--prefix"),),
    "mktemp": (("-p", "--tmpdir"),),
}
# short options that take a value, per command: in a bundle like `-sD f` the
# value starts after the first of these letters
VALUE_LETTERS = {
    "curl": frozenset("AbcCdDeEFHKmoPQrTtuUwxXyYz"),
    "wget": frozenset("aABDeiIlOoPQtTUwX"),
    "sort": frozenset("kotST"),
    "shuf": frozenset("ino"),
    "csplit": frozenset("fbn"),
    "mktemp": frozenset("p"),
    "patch": frozenset("pidoBrVYzDF"),
}
COPY_WORDS = frozenset({"cp", "mv", "install", "ln"})
COPY_VALUE_OPTS = frozenset(
    {"-t", "-S", "-m", "-o", "-g", "--suffix", "--mode", "--owner", "--group"}
)
GIT_VALUE_OPTS = frozenset(
    {"-C", "-c", "--namespace", "--super-prefix", "--config-env"}
    | {"--git-dir", "--work-tree", "--exec-path"}
)
GIT_APPLY_READONLY = frozenset({"--check", "--stat", "--numstat", "--summary"})
# options of git apply / am whose value may be the next word
GIT_PATCH_VALUE_OPTS = frozenset(
    {"-p", "-C", "--directory", "--exclude", "--include", "--whitespace"}
    | {"--build-fake-ancestor", "--patch-format"}
)
GIT_AM_NOOP = frozenset({"--abort", "--quit", "--show-current-patch"})
GIT_AM_RESUME = frozenset({"--continue", "--skip", "-r", "--resolved", "--retry"})
PATCH_VALUE_OPTS = frozenset(
    {"-p", "-i", "-d", "-o", "-r", "-B", "-V", "-z", "-D", "-F", "-Y"}
    | {"--input", "--directory", "--output", "--reject-file", "--strip", "--fuzz"}
)
PATCH_MAX_BYTES = 8 * 1024 * 1024


@dataclass(frozen=True)
class Target:
    """A path a command may change."""

    path: Path
    ancestor: bool = False  # also judge every file below this directory
    unknown: bool = False  # changes files the reader cannot name
    source: bool = False  # a file the command reads to decide (a patch file)
    patch: bool = False  # with `unknown`: a patch the reader cannot see
    file_only: bool = False  # 0.4.2 rule: judge as a file, not as a locked dir name
    glob: str = ""  # with `ancestor`: only files below matching this pattern count
    hint: str = ""  # what to do instead, added to the hook's message


@dataclass(frozen=True)
class Call:
    """One simple command and where it runs."""

    name: str
    args: tuple[str, ...]  # arguments, redirects removed
    bases: tuple[Path, ...]  # directories relative paths are read from
    fallback: tuple[Path, ...]  # bases plus the safety floor, for unknown moves
    stdin: str = ""  # "" none or pipe, "<<" here-doc or here-string, else a file
    rest: tuple[str, ...] = ()  # every token after the name to the end of the command
    text: str = ""  # the here-string fed to the command, when stdin is "<<"


def literal_dir(token: str) -> bool:
    """True when a directory operand names a fixed path (no expansion, operators, or `-`)."""
    return bool(token) and token != "-" and not UNSAFE_DIR_CHARS & set(token)


def moved(
    bases: tuple[Path, ...], target: str, fallback: tuple[Path, ...]
) -> tuple[Path, ...]:
    """Bases after changing directory to `target`; unknown targets keep every candidate."""
    if literal_dir(target):
        return tuple(dict.fromkeys(_resolve(b / target) for b in bases))
    return tuple(dict.fromkeys((*bases, *fallback)))


def failed_cd_bases(bases: tuple[Path, ...], target: str) -> tuple[Path, ...]:
    """The bases a shell cd to `target` cannot leave: its literal target is not there.

    Such a cd fails and the shell stays put; token_bases puts these bases back
    where the `&&` chain after the cd ends (`cd missing; rm tests/x`)."""
    if not literal_dir(target):
        return ()
    return tuple(b for b in bases if not _is_dir(_resolve(b / target)))


def _is_dir(path: Path) -> bool:
    try:
        return path.is_dir()
    except (OSError, ValueError):
        return False


def _resolve(path: Path) -> Path:
    try:
        return path.resolve()
    except (OSError, RuntimeError, ValueError):
        return path


def braces(token: str) -> list[str] | None:
    """`te{sts,x}` -> [`tests`, `tex`]; None past EXPAND_MAX words."""
    todo, done = [token], []
    while todo:
        t = todo.pop()
        m = BRACE_RE.search(t)
        if m is None:
            done.append(t)
        else:
            head, tail = t[: m.start()], t[m.end() :]
            todo += [head + part + tail for part in m.group(1).split(",")]
        if len(done) + len(todo) > EXPAND_MAX:
            return None
    return done


def unexpanded_dir(token: str) -> str:
    """Directory part before the first glob or brace: `a/b*/c` -> `a`."""
    cut = min((token.index(c) for c in "*?[{" if c in token), default=len(token))
    head = token[:cut]
    return head.rsplit("/", 1)[0] if "/" in head else "."


def expand(token: str, base: Path) -> list[str] | None:
    """Paths a token names in `base`: $PWD, braces and globs expanded, literal kept.

    None when the expansion passes EXPAND_MAX names (judge the directory instead).
    """
    for prefix in PWD_PREFIXES:
        if token.startswith(prefix):
            token = f"{base}/{token[len(prefix) :]}"
    words = braces(token)
    if words is None:
        return None
    out: list[str] = []
    for t in words:
        out.append(t)
        if GLOB_CHARS & set(t):
            pattern = t if Path(t).is_absolute() else str(base / t)
            out += itertools.islice(glob.iglob(pattern), EXPAND_MAX + 1)
        if len(out) > EXPAND_MAX:
            return None
    return out


def targets(
    tokens: Iterable[str], bases: Sequence[Path], *, ancestor: bool = False
) -> list[Target]:
    """Targets for path tokens read from every base."""
    out: list[Target] = []
    for t in (t for t in tokens if t):
        for b in bases:
            names = expand(t, b)
            if names is None:  # too many names: judge their directory by the pattern
                whole = "" if BRACE_RE.search(t) else str(b / t)
                d = _resolve(b / unexpanded_dir(t))
                out.append(Target(d, ancestor=True, glob=whole))
            else:
                out += [Target(_resolve(b / x), ancestor=ancestor) for x in names]
    return out


def path_fragments(text: str) -> list[str]:
    """Path-like pieces of `text`, in ASCII and in the letters of any language."""
    if text.isascii():
        return FRAGMENT_RE.findall(text)
    return [*FRAGMENT_RE.findall(text), *WIDE_FRAGMENT_RE.findall(text)]


def fragments(tokens: Sequence[str], bases: Sequence[Path]) -> list[Target]:
    """Every path-like fragment of `tokens` as a target."""
    frags = [f for t in tokens for f in path_fragments(t)]
    return targets(dict.fromkeys(frags), bases)


def unknown(bases: Sequence[Path]) -> list[Target]:
    """Targets saying the command changes files under `bases` that cannot be named."""
    return [Target(b, unknown=True) for b in bases]


def short_flags(args: Sequence[str]) -> set[str]:
    """Letters of single-dash option bundles before `--`."""
    out: set[str] = set()
    for a in args:
        if a == "--":
            break
        if a.startswith("-") and not a.startswith("--"):
            out |= set(a[1:])
    return out


def operands(
    args: Sequence[str], value_opts: frozenset[str] = frozenset()
) -> list[str]:
    """Non-option arguments; options in `value_opts` consume the next token."""
    out: list[str] = []
    k, only = 0, False
    while k < len(args):
        a = args[k]
        if only or a == "-" or not a.startswith("-"):
            out.append(a)
        elif a == "--":
            only = True
        elif a in value_opts:
            k += 1
        k += 1
    return out


def option_values(args: Sequence[str], short: str, long: str = "") -> list[str]:
    """Values of `-X v`, `-Xv`, `--long=v` and `--long v`."""
    out: list[str] = []
    for k, a in enumerate(args):
        nxt = args[k + 1] if k + 1 < len(args) else ""
        if (short and a == short) or (long and a == long):
            out.append(nxt)
        elif (
            short
            and a.startswith(short)
            and len(a) > len(short)
            and not a.startswith("--")
        ):
            out.append(a[len(short) :])
        elif long and a.startswith(long + "="):
            out.append(a[len(long) + 1 :])
    return out


def short_values(
    args: Sequence[str], letter: str, value_letters: frozenset[str] = frozenset()
) -> list[str]:
    """Values of short option `letter` anywhere in a bundle: `-o f`, `-sDf`, `-sD f`.

    A bundle ends at the first letter that takes a value (`value_letters`).
    """
    out: list[str] = []
    for k, a in enumerate(args):
        if a == "--":
            break
        if not a.startswith("-") or a.startswith("--") or len(a) < 2:
            continue
        for n, ch in enumerate(a[1:], start=2):
            if ch == letter:
                out.append(a[n:] or (args[k + 1] if k + 1 < len(args) else ""))
                break
            if ch in value_letters:
                break
    return out


def has_short(
    args: Sequence[str], letter: str, value_letters: frozenset[str] = frozenset()
) -> bool:
    """True when flag `letter` is in a short bundle before any value letter."""
    for a in args:
        if a == "--":
            break
        if not a.startswith("-") or a.startswith("--"):
            continue
        for ch in a[1:]:
            if ch == letter:
                return True
            if ch in value_letters:
                break
    return False


def long_match(arg: str, long: str, least: str) -> bool:
    """True when `arg` is `long` or a prefix of it at least as long as `least`.

    git and GNU getopt accept unambiguous prefixes (`--ha` for `--hard`);
    `least` is the shortest prefix that names only `long`.
    """
    name = arg.split("=", 1)[0]
    return name.startswith(least) and long.startswith(name)


def long_values(args: Sequence[str], long: str, least: str) -> list[str]:
    """Values of `--long=v` / `--long v`, prefixes from `least` on included."""
    out: list[str] = []
    for k, a in enumerate(args):
        if a == "--":
            break
        if a.startswith("--") and long_match(a, long, least):
            if "=" in a:
                out.append(a.split("=", 1)[1])
            elif k + 1 < len(args):
                out.append(args[k + 1])
    return out


def has_long(args: Sequence[str], long: str, least: str) -> bool:
    """True when `--long` or an accepted prefix of it is among `args`."""
    return any(a.startswith("--") and long_match(a, long, least) for a in args)


def dir_targets(dirs: Sequence[str], c: Call) -> list[Target]:
    """Ancestor targets for directories a command writes into (none given = bases).

    Directories compose in order like `tar -C a -C b` (b is read from a).
    """
    if not dirs:
        return [Target(b, ancestor=True) for b in c.bases]
    out: list[Target] = []
    bases = c.bases
    for d in dirs:
        if not literal_dir(d):
            return out + unknown(c.bases)
        bases = moved(bases, d, c.fallback)
        out += [Target(b, ancestor=True) for b in bases]
    return out


def strip_grouping(token: str) -> str:
    """Drop subshell parens and a trailing `;` glued to a token: `(cd` -> `cd`."""
    return token.lstrip("(").rstrip(");") or token


def word(token: str) -> str:
    """Command name of a token: `/usr/bin/rm` -> `rm`, `` rm` `` (end of `echo rm`) -> `rm`."""
    return strip_grouping(token).lstrip("|&").strip("`").rsplit("/", 1)[-1]
