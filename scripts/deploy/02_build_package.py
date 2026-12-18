"""
02_build_package.py — Build the Lambda deployment zip.

Packages src/ + Lambda handlers + required dependencies into build/lambda.zip.

Run:
    python scripts/deploy/02_build_package.py
"""
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT  = Path(__file__).resolve().parents[2]
BUILD = ROOT / "build" / "lambda"
ZIP   = ROOT / "build" / "lambda.zip"

# Pure-Python deps — install normally
PURE_DEPS = [
    "neo4j",
    "python-dotenv",
    "fastmcp",
    "mcp",
]

# Packages with compiled C extensions — must be fetched as Linux wheels
# (building on Windows produces Windows .pyd files which won't run in Lambda)
NATIVE_DEPS = [
    "pydantic-core",   # pydantic_core._pydantic_core is a C extension
    "pydantic",
    "rpds-py",         # Rust extension used by referencing → jsonschema → mcp server
]

# Lambda runtime target: Amazon Linux 2023, x86_64, Python 3.12
LAMBDA_PLATFORM  = "manylinux2014_x86_64"
LAMBDA_IMPL      = "cp"
LAMBDA_PY_VER    = "3.12"

# Source directories to include
SRC_DIRS = ["src"]

# Explicit files to include from root
SRC_FILES = ["data/contracts.json"]   # read by src/tools/contracts.py


def clean():
    if BUILD.exists():
        shutil.rmtree(BUILD)
    BUILD.mkdir(parents=True)
    print(f"✅ Build dir ready: {BUILD}")


def install_deps():
    print("\nStep 1: Installing pure-Python dependencies...")
    subprocess.check_call([
        sys.executable, "-m", "pip", "install",
        "--quiet", "--target", str(BUILD),
        *PURE_DEPS,
    ])
    print(f"  ✅ {', '.join(PURE_DEPS)}")

    print("Step 2: Installing Linux-native dependencies (manylinux wheels)...")
    subprocess.check_call([
        sys.executable, "-m", "pip", "install",
        "--quiet", "--target", str(BUILD),
        "--platform", LAMBDA_PLATFORM,
        "--implementation", LAMBDA_IMPL,
        "--python-version", LAMBDA_PY_VER,
        "--only-binary", ":all:",
        "--upgrade",
        *NATIVE_DEPS,
    ])
    print(f"  ✅ {', '.join(NATIVE_DEPS)} (Linux wheels)")


def copy_source():
    for d in SRC_DIRS:
        src = ROOT / d
        dst = BUILD / d
        shutil.copytree(src, dst, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".venv"))
        print(f"✅ Copied: {d}/")
    for f in SRC_FILES:
        (BUILD / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / f, BUILD / f)


# Patterns to exclude from the Lambda zip (Windows-only artifacts)
EXCLUDE_PATTERNS = ["pywin32", "win32", "pythonwin", "pywin", ".pth"]


def patch_mcp_win32():
    """
    Patch mcp package to remove Windows-only imports that break on Lambda.

    mcp 1.27.x on Windows installs code that:
      1. mcp/__init__.py imports ClientSessionGroup
      2. session_group.py imports StdioServerParameters from mcp.client.stdio
      3. mcp/client/stdio/__init__.py imports mcp.os.win32 (fails on Linux)

    We only use HTTP transport (streamablehttp_client + ClientSession), so we
    can safely remove the ClientSessionGroup import from the package init.
    """
    # Patch 1: remove all stdio / win32-chain imports from mcp/__init__.py
    # mcp/__init__.py imports StdioServerParameters + stdio_client from the
    # Windows-only mcp.client.stdio and stdio_server from mcp.server.stdio.
    # We only use HTTP transport, so all stdio symbols can be dropped.
    # All symbols whose import lines trigger Win32 or server-side chains
    # that fail on Lambda (Linux). We only use HTTP client transport.
    STDIO_SYMBOLS = {
        "ClientSessionGroup",
        "StdioServerParameters",
        "stdio_client",
        "stdio_server",
        "ServerSession",   # pulls in FastMCP → jsonschema → referencing → rpds (Rust)
    }
    mcp_init = BUILD / "mcp" / "__init__.py"
    if mcp_init.exists():
        content = mcp_init.read_text(encoding="utf-8")
        if any(sym in content for sym in STDIO_SYMBOLS):
            patched = "\n".join(
                line for line in content.splitlines()
                if not any(sym in line for sym in STDIO_SYMBOLS)
            ) + "\n"
            mcp_init.write_text(patched, encoding="utf-8")
            print("  ✅ Patched mcp/__init__.py (removed stdio/win32 imports)")

    # Patch 2: stub out mcp/client/stdio/__init__.py — not needed for HTTP transport
    stdio_init = BUILD / "mcp" / "client" / "stdio" / "__init__.py"
    if stdio_init.exists() and "mcp.os.win32" in stdio_init.read_text(encoding="utf-8"):
        stdio_init.write_text(
            "# Stubbed for Lambda (HTTP transport only — stdio not needed)\n",
            encoding="utf-8",
        )
        print("  ✅ Stubbed mcp/client/stdio/__init__.py (win32 code removed)")


def build_zip():
    if ZIP.exists():
        ZIP.unlink()
    print(f"\nZipping → {ZIP}")
    skipped = 0
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as zf:
        for file in BUILD.rglob("*"):
            if not file.is_file():
                continue
            rel = str(file.relative_to(BUILD))
            if "__pycache__" in rel:
                continue
            if any(pat in rel.lower() for pat in EXCLUDE_PATTERNS):
                skipped += 1
                continue
            zf.write(file, rel)
    size_mb = ZIP.stat().st_size / 1_048_576
    print(f"✅ Package built: {ZIP.name}  ({size_mb:.1f} MB)  [{skipped} Windows files excluded]")


if __name__ == "__main__":
    clean()
    install_deps()
    print("\nPatching platform-specific code...")
    patch_mcp_win32()
    copy_source()
    build_zip()
    print("\nDone. Ready for deployment.")
