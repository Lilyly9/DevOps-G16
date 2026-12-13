#!/usr/bin/env python3
"""E4 密钥泄露检查：仓库文件、Git 历史、镜像层三处。

用法：
  python3 scripts/secret_scan.py [目录]                 # 扫描工作区（Git 仓库只扫描已跟踪文件）
  python3 scripts/secret_scan.py . --history            # 另外扫描全部 Git 历史
  python3 scripts/secret_scan.py . --image <镜像名>      # 另外扫描 docker history 与镜像环境变量
发现疑似密钥时退出码为 1。输出只显示前 4 位，避免检查本身再泄露一次。
"""
import argparse
import ast
import fnmatch
import os
import re
import subprocess
import sys
from pathlib import Path

PATTERNS = [
    ("LLM/API Key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("私钥", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("GitHub Token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}")),
    ("密钥赋值", re.compile(r"(?i)\b[\w.-]*(?:api[_-]?key|secret|token|passw(?:or)?d)\b\s*[:=]\s*[\"']?([^\s\"'#,;]{12,})")),
]
PLACEHOLDER = re.compile(r"(?i)replace|your[_-]|example|changeme|xxxx|<[^>]*>|\$\{|\$\(|\*\*\*")
SKIP_DIRS = {".git", "work", "__pycache__", ".venv", "node_modules"}


IGNORE_FILE = ".secret-scan-ignore"


def ignore_patterns(root):
    """Vendored paths listed in .secret-scan-ignore stay out of both scans."""
    path = root / IGNORE_FILE
    if not path.is_file():
        return []
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")]


def ignored(rel, patterns):
    return any(fnmatch.fnmatch(rel, pattern) or rel == pattern for pattern in patterns)


def drop_ignored_sections(diff, patterns):
    """Remove whole per-file sections whose path is listed in .secret-scan-ignore."""
    if not patterns:
        return diff
    kept, keep = [], True
    for line in diff.splitlines(keepends=True):
        if line.startswith("diff --git "):
            name = line[len("diff --git a/"):].split(" b/", 1)[0]
            keep = not ignored(name, patterns)
        if keep:
            kept.append(line)
    return "".join(kept)


def mask(s):
    return s[:4] + "***" if len(s) > 4 else "***"


def credential_lookup(expression):
    """A one-key mapping lookup contains no literal credential or fallback."""
    try:
        node = ast.parse(expression.strip(), mode="eval").body
    except (SyntaxError, ValueError):
        return False
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "get" and len(node.args) == 1 and not node.keywords
            and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
        return False
    owner = node.func.value
    environment = (isinstance(owner, ast.Attribute) and owner.attr == "environ"
                   and isinstance(owner.value, ast.Name) and owner.value.id == "os")
    return environment or (isinstance(owner, ast.Name)
                           and node.args[0].value in ("password", "token", "api_key", "secret", "GF_SECURITY_ADMIN_PASSWORD"))


def generated_secret(value):
    """The course template generates this value at runtime; suffixes still fail."""
    return re.fullmatch(r"\{secrets\.token_urlsafe\([0-9]+\)\}(?:\\n)?", value) is not None


def scan_text(text, where):
    hits = []
    for n, line in enumerate(text.splitlines(), 1):
        for name, pat in PATTERNS:
            for m in pat.finditer(line):
                value = m.group(m.lastindex or 0)
                if name == "密钥赋值" and (PLACEHOLDER.search(value) or
                        credential_lookup(line[m.start(1):]) or generated_secret(value)):
                    continue
                hits.append(f"{where}:{n}  {name}  {mask(value)}")
    return hits


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")


def files(root):
    p = git(root, "ls-files", "-z")
    if p.returncode == 0:
        return [root / f for f in p.stdout.split("\0") if f], True
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        out += [Path(dirpath) / f for f in filenames]
    return out, False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=".")
    ap.add_argument("--history", action="store_true")
    ap.add_argument("--image")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    hits = []

    paths, in_git = files(root)
    patterns = ignore_patterns(root)
    for p in paths:
        rel = p.relative_to(root).as_posix()
        if ignored(rel, patterns):
            continue
        if p.name == ".env" or (p.name.startswith(".env.") and p.name != ".env.example"):
            if in_git:
                hits.append(f"{rel}  .env 被 Git 跟踪（应在 .gitignore 中，并立即作废其中的 Key）")
            continue  # 未跟踪的 .env 本来就用于存放密钥，不报
        try:
            if p.stat().st_size > 2_000_000:
                continue
            hits += scan_text(p.read_text(encoding="utf-8", errors="ignore"), rel)
        except OSError:
            pass

    env = root / ".env"
    if env.exists() and os.name == "posix" and env.stat().st_mode & 0o077:
        hits.append(".env 权限过宽：执行 chmod 600 .env")

    if args.history and in_git:
        # Branch CI answers for the checked-out branch only; --all would also scan
        # every other student branch the runner happens to fetch.
        history = git(root, "-c", "core.quotePath=false", "log", "-p", "--no-color")
        if history.returncode != 0:
            print("无法读取 Git 历史；历史扫描未完成", file=sys.stderr)
            sys.exit(2)
        hits += scan_text(drop_ignored_sections(history.stdout, patterns), "git-history")
    if args.image:
        for cmd, where in ((["docker", "history", "--no-trunc", "--format", "{{.CreatedBy}}", args.image], "image-history"),
                           (["docker", "image", "inspect", "--format", "{{range .Config.Env}}{{println .}}{{end}}", args.image], "image-env")):
            p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if p.returncode != 0:
                print(f"无法检查镜像 {args.image}：{p.stderr.strip()}", file=sys.stderr)
                sys.exit(2)
            hits += scan_text(p.stdout, where)

    for h in hits:
        print("FOUND  " + h)
    print(f"密钥检查：{'未发现问题' if not hits else f'发现 {len(hits)} 处疑似泄露'}"
          f"（文件 {len(paths)} 个{'，含 Git 历史' if args.history else ''}{'，含镜像 ' + args.image if args.image else ''}）")
    sys.exit(1 if hits else 0)


if __name__ == "__main__":
    main()
