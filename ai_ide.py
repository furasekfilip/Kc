"""
AI IDE - Upgraded Gemini-powered CLI IDE
Supports Termux (Android), Linux, macOS, and Windows.

Usage:
  python ai_ide.py

Set your API key via environment variable (recommended):
  export GEMINI_API_KEY="your_key_here"   # Linux/macOS/Termux
  set GEMINI_API_KEY=your_key_here        # Windows CMD

Or paste it when prompted at startup.
"""

import os
import sys
import shutil
import subprocess
import platform
import json
import datetime
import urllib.request
import urllib.error

# ─── ANSI colour helpers (auto-disabled on Windows cmd without ANSI support) ───
_USE_COLOR = sys.stdout.isatty() and platform.system() != "Windows"

def _c(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _USE_COLOR else text

def cyan(t):    return _c("96", t)
def green(t):   return _c("92", t)
def yellow(t):  return _c("93", t)
def red(t):     return _c("91", t)
def bold(t):    return _c("1",  t)
def dim(t):     return _c("2",  t)

# ─── Termux detection ──────────────────────────────────────────────────────────
IS_TERMUX = os.path.isdir("/data/data/com.termux") or "com.termux" in os.environ.get("PREFIX", "")

# ─── Working directory state (persists across tool calls in a session) ─────────
_cwd = os.getcwd()

def _resolve(path: str) -> str:
    """Resolve a path relative to the current working directory."""
    return path if os.path.isabs(path) else os.path.join(_cwd, path)

# ══════════════════════════════════════════════════════════════════════════════
#  TOOL DEFINITIONS
# ══════════════════════════════════════════════════════════════════════════════

# ── Working directory ──────────────────────────────────────────────────────────

def get_cwd() -> str:
    """Returns the current working directory."""
    return _cwd

def change_dir(path: str) -> str:
    """Changes the current working directory to the given path."""
    global _cwd
    target = _resolve(path)
    if not os.path.isdir(target):
        return f"Error: '{target}' is not a directory."
    _cwd = os.path.abspath(target)
    return f"Changed directory to: {_cwd}"

# ── File operations ────────────────────────────────────────────────────────────

def create_file(path: str, content: str = "") -> str:
    """Creates a new file with optional content. Creates parent directories automatically."""
    try:
        target = _resolve(path)
        parent = os.path.dirname(target)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(target, 'w', encoding='utf-8') as f:
            f.write(content)
        return f"Created: {target}"
    except Exception as e:
        return f"Error creating file: {e}"

def read_file(path: str, start_line: int = 1, end_line: int = 0) -> str:
    """Reads a file. Optionally reads a line range (start_line/end_line, 1-based; end_line=0 means all)."""
    try:
        target = _resolve(path)
        with open(target, 'r', encoding='utf-8', errors='replace') as f:
            lines = f.readlines()
        if end_line == 0:
            end_line = len(lines)
        selected = lines[start_line - 1:end_line]
        numbered = [f"{start_line + i:4d} | {ln}" for i, ln in enumerate(selected)]
        return f"[{target}] lines {start_line}-{min(end_line, len(lines))} of {len(lines)}:\n{''.join(numbered)}"
    except Exception as e:
        return f"Error reading file: {e}"

def write_file(path: str, content: str) -> str:
    """Overwrites an entire file with the provided content."""
    try:
        target = _resolve(path)
        with open(target, 'w', encoding='utf-8') as f:
            f.write(content)
        return f"Written: {target} ({len(content)} bytes)"
    except Exception as e:
        return f"Error writing file: {e}"

def append_file(path: str, content: str) -> str:
    """Appends content to the end of an existing file (creates it if missing)."""
    try:
        target = _resolve(path)
        with open(target, 'a', encoding='utf-8') as f:
            f.write(content)
        return f"Appended to: {target}"
    except Exception as e:
        return f"Error appending to file: {e}"

def replace_in_file(path: str, old_text: str, new_text: str) -> str:
    """Finds all occurrences of old_text in a file and replaces them with new_text."""
    try:
        target = _resolve(path)
        with open(target, 'r', encoding='utf-8') as f:
            content = f.read()
        count = content.count(old_text)
        if count == 0:
            return f"No occurrences of the given text found in {target}."
        new_content = content.replace(old_text, new_text)
        with open(target, 'w', encoding='utf-8') as f:
            f.write(new_content)
        return f"Replaced {count} occurrence(s) in {target}."
    except Exception as e:
        return f"Error replacing in file: {e}"

def delete_file(path: str) -> str:
    """Permanently deletes a file."""
    try:
        target = _resolve(path)
        os.remove(target)
        return f"Deleted file: {target}"
    except Exception as e:
        return f"Error deleting file: {e}"

def move_file(src: str, dst: str) -> str:
    """Moves (or renames) a file or directory from src to dst."""
    try:
        s, d = _resolve(src), _resolve(dst)
        shutil.move(s, d)
        return f"Moved: {s} -> {d}"
    except Exception as e:
        return f"Error moving: {e}"

def copy_file(src: str, dst: str) -> str:
    """Copies a file from src to dst. Use copy_dir for directories."""
    try:
        s, d = _resolve(src), _resolve(dst)
        shutil.copy2(s, d)
        return f"Copied: {s} -> {d}"
    except Exception as e:
        return f"Error copying file: {e}"

def get_file_info(path: str) -> str:
    """Returns metadata for a file or directory: size, permissions, modification time."""
    try:
        target = _resolve(path)
        stat = os.stat(target)
        kind = "Directory" if os.path.isdir(target) else "File"
        size = stat.st_size
        mtime = datetime.datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
        perms = oct(stat.st_mode)[-3:]
        return (
            f"Path: {target}\n"
            f"Type: {kind}\n"
            f"Size: {size:,} bytes\n"
            f"Modified: {mtime}\n"
            f"Permissions: {perms}"
        )
    except Exception as e:
        return f"Error getting file info: {e}"

# ── Directory operations ───────────────────────────────────────────────────────

def create_dir(path: str) -> str:
    """Creates a directory and any necessary parent directories."""
    try:
        target = _resolve(path)
        os.makedirs(target, exist_ok=True)
        return f"Created directory: {target}"
    except Exception as e:
        return f"Error creating directory: {e}"

def list_dir(path: str = ".") -> str:
    """Lists the contents of a directory with type indicators and sizes."""
    try:
        target = _resolve(path)
        entries = sorted(os.listdir(target))
        lines = []
        for entry in entries:
            full = os.path.join(target, entry)
            if os.path.isdir(full):
                lines.append(f"  [DIR]  {entry}/")
            else:
                size = os.path.getsize(full)
                lines.append(f"  [FILE] {entry}  ({size:,} bytes)")
        return f"Contents of {target}:\n" + ("\n".join(lines) if lines else "  (empty)")
    except Exception as e:
        return f"Error listing directory: {e}"

def delete_dir(path: str, force: bool = False) -> str:
    """Deletes a directory. Set force=True to delete non-empty directories."""
    try:
        target = _resolve(path)
        if force:
            shutil.rmtree(target)
            return f"Force-deleted directory: {target}"
        else:
            os.rmdir(target)
            return f"Deleted empty directory: {target}"
    except Exception as e:
        return f"Error deleting directory: {e}"

def get_context(root_dir: str = ".") -> str:
    """Returns a full recursive file tree of a directory."""
    SKIP = {'.git', 'node_modules', '__pycache__', 'venv', '.venv', 'dist', 'build', '.idea'}
    try:
        target = _resolve(root_dir)
        context = []
        for root, dirs, files in os.walk(target):
            dirs[:] = [d for d in dirs if d not in SKIP and not d.startswith('.')]
            rel = os.path.relpath(root, target)
            level = 0 if rel == '.' else rel.count(os.sep) + 1
            indent = '    ' * level
            dirname = os.path.basename(root) if rel != '.' else target
            context.append(f"{indent}[DIR]  {dirname}/")
            sub = '    ' * (level + 1)
            for f in sorted(files):
                fpath = os.path.join(root, f)
                size = os.path.getsize(fpath)
                context.append(f"{sub}[FILE] {f}  ({size:,}b)")
        return "\n".join(context) if context else "Empty directory."
    except Exception as e:
        return f"Error getting context: {e}"

# ── Search ─────────────────────────────────────────────────────────────────────

def search_files(search_term: str, root_dir: str = ".") -> str:
    """Searches for files or directories whose NAME contains search_term."""
    SKIP = {'.git', 'node_modules', '__pycache__', 'venv', '.venv'}
    try:
        target = _resolve(root_dir)
        matches = []
        for root, dirs, files in os.walk(target):
            dirs[:] = [d for d in dirs if d not in SKIP]
            for item in dirs + files:
                if search_term.lower() in item.lower():
                    matches.append(os.path.join(root, item))
        if matches:
            return f"Found {len(matches)} match(es):\n" + "\n".join(matches)
        return f"No files or directories found matching '{search_term}'."
    except Exception as e:
        return f"Error during search: {e}"

def grep_files(pattern: str, root_dir: str = ".", file_ext: str = "") -> str:
    """Searches for a text PATTERN inside files. Optionally filter by extension (e.g. '.py')."""
    SKIP = {'.git', 'node_modules', '__pycache__', 'venv', '.venv'}
    results = []
    try:
        target = _resolve(root_dir)
        for root, dirs, files in os.walk(target):
            dirs[:] = [d for d in dirs if d not in SKIP]
            for fname in files:
                if file_ext and not fname.endswith(file_ext):
                    continue
                fpath = os.path.join(root, fname)
                try:
                    with open(fpath, 'r', encoding='utf-8', errors='ignore') as f:
                        for i, line in enumerate(f, 1):
                            if pattern.lower() in line.lower():
                                results.append(f"{fpath}:{i}: {line.rstrip()}")
                except Exception:
                    pass
        if results:
            return f"Found {len(results)} match(es):\n" + "\n".join(results[:100])
        return f"Pattern '{pattern}' not found."
    except Exception as e:
        return f"Error during grep: {e}"

# ── Shell execution ────────────────────────────────────────────────────────────

def run_cmd(command: str, timeout: int = 60) -> str:
    """
    Runs a shell command and returns its output.
    The command runs in the current working directory.
    timeout controls how many seconds to wait (default 60).
    """
    try:
        result = subprocess.run(
            command, shell=True, capture_output=True, text=True,
            timeout=timeout, cwd=_cwd
        )
        out = result.stdout.strip()
        err = result.stderr.strip()
        lines = []
        if out:
            lines.append(f"STDOUT:\n{out}")
        if err:
            lines.append(f"STDERR:\n{err}")
        lines.append(f"Exit code: {result.returncode}")
        return "\n".join(lines) if lines else "(no output)"
    except subprocess.TimeoutExpired:
        return f"Error: Command timed out after {timeout}s."
    except Exception as e:
        return f"Error executing command: {e}"

def run_python(code: str) -> str:
    """Executes a Python code snippet using the current Python interpreter and returns output."""
    try:
        result = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True, text=True, timeout=30, cwd=_cwd
        )
        out = result.stdout.strip()
        err = result.stderr.strip()
        parts = []
        if out:
            parts.append(f"Output:\n{out}")
        if err:
            parts.append(f"Error:\n{err}")
        return "\n".join(parts) if parts else "(no output)"
    except subprocess.TimeoutExpired:
        return "Error: Python execution timed out."
    except Exception as e:
        return f"Error: {e}"

# ── Package management ─────────────────────────────────────────────────────────

def install_package(package: str, manager: str = "auto") -> str:
    """
    Installs a package.
    manager options: 'pip', 'pkg' (Termux), 'apt', 'npm', 'auto'
    'auto' uses 'pkg' in Termux, else 'pip'.
    """
    if manager == "auto":
        manager = "pkg" if IS_TERMUX else "pip"

    if manager == "pip":
        cmd = f"{sys.executable} -m pip install {package}"
    elif manager == "pkg":
        cmd = f"pkg install -y {package}"
    elif manager == "apt":
        cmd = f"apt-get install -y {package}"
    elif manager == "npm":
        cmd = f"npm install -g {package}"
    else:
        return f"Unknown package manager: {manager}"

    return run_cmd(cmd, timeout=120)

# ── Networking ─────────────────────────────────────────────────────────────────

def http_get(url: str, save_to: str = "") -> str:
    """
    Performs an HTTP GET request to url.
    If save_to is provided, saves the response body to that file path.
    Otherwise returns the response body (first 4000 chars).
    """
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "AI-IDE/2.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read()
            if save_to:
                target = _resolve(save_to)
                with open(target, 'wb') as f:
                    f.write(body)
                return f"Downloaded {len(body):,} bytes -> {target}"
            text = body.decode('utf-8', errors='replace')
            preview = text[:4000]
            suffix = f"\n... (truncated, total {len(text)} chars)" if len(text) > 4000 else ""
            return preview + suffix
    except Exception as e:
        return f"HTTP GET error: {e}"

def download_file(url: str, dest_path: str) -> str:
    """Downloads a file from a URL to the given destination path."""
    return http_get(url, save_to=dest_path)

# ── System information ─────────────────────────────────────────────────────────

def get_system_info() -> str:
    """Returns information about the system: OS, Python version, hardware, environment."""
    info = {
        "OS": platform.system(),
        "OS Release": platform.release(),
        "OS Version": platform.version(),
        "Machine": platform.machine(),
        "Processor": platform.processor() or "N/A",
        "Python": sys.version.split()[0],
        "CWD": _cwd,
        "Termux": IS_TERMUX,
        "HOME": os.environ.get("HOME", "N/A"),
        "PATH entries": len(os.environ.get("PATH", "").split(os.pathsep)),
    }
    return "\n".join(f"  {k}: {v}" for k, v in info.items())

def get_env_vars(filter_prefix: str = "") -> str:
    """Lists environment variables. Optionally filter by prefix (e.g. 'PATH', 'HOME')."""
    env = {k: v for k, v in os.environ.items() if k.startswith(filter_prefix.upper())}
    if not env:
        return f"No environment variables found with prefix '{filter_prefix}'."
    return "\n".join(f"  {k}={v}" for k, v in sorted(env.items()))

# ── File opening (cross-platform + Termux) ─────────────────────────────────────

def open_file(path: str) -> str:
    """
    Opens a file with the default application.
    Works on Linux (xdg-open), macOS (open), Windows (start), and Termux (termux-open).
    """
    target = _resolve(path)
    if not os.path.exists(target):
        return f"Error: '{target}' does not exist."

    system = platform.system()
    try:
        if IS_TERMUX:
            subprocess.Popen(["termux-open", target])
            return f"Opened via termux-open: {target}"
        elif system == "Linux":
            subprocess.Popen(["xdg-open", target])
            return f"Opened via xdg-open: {target}"
        elif system == "Darwin":
            subprocess.Popen(["open", target])
            return f"Opened via open: {target}"
        elif system == "Windows":
            os.startfile(target)
            return f"Opened via shell: {target}"
        else:
            return f"Cannot auto-open on {system}; path is: {target}"
    except Exception as e:
        return f"Error opening file: {e}"

# ── Termux-specific tools ──────────────────────────────────────────────────────

def termux_clipboard_get() -> str:
    """(Termux only) Gets the current clipboard text."""
    if not IS_TERMUX:
        return "termux_clipboard_get is only available in Termux."
    return run_cmd("termux-clipboard-get")

def termux_clipboard_set(text: str) -> str:
    """(Termux only) Sets the clipboard to the given text."""
    if not IS_TERMUX:
        return "termux_clipboard_set is only available in Termux."
    result = subprocess.run(
        ["termux-clipboard-set"], input=text, text=True,
        capture_output=True, timeout=10
    )
    if result.returncode == 0:
        return "Clipboard updated."
    return f"Error: {result.stderr}"

def termux_notify(title: str, content: str) -> str:
    """(Termux only) Sends a notification to the Android notification bar."""
    if not IS_TERMUX:
        return "termux_notify is only available in Termux."
    return run_cmd(f'termux-notification --title "{title}" --content "{content}"')

def termux_vibrate(duration_ms: int = 500) -> str:
    """(Termux only) Vibrates the device for duration_ms milliseconds."""
    if not IS_TERMUX:
        return "termux_vibrate is only available in Termux."
    return run_cmd(f"termux-vibrate -d {duration_ms} -f")

def termux_battery_status() -> str:
    """(Termux only) Returns the device's battery status as JSON."""
    if not IS_TERMUX:
        return "termux_battery_status is only available in Termux."
    return run_cmd("termux-battery-status")

def termux_camera_photo(output_path: str, camera_id: int = 0) -> str:
    """(Termux only) Takes a photo using camera_id (0=back, 1=front) and saves it to output_path."""
    if not IS_TERMUX:
        return "termux_camera_photo is only available in Termux."
    target = _resolve(output_path)
    return run_cmd(f"termux-camera-photo -c {camera_id} {target}")

def termux_location() -> str:
    """(Termux only) Gets the current GPS location as JSON."""
    if not IS_TERMUX:
        return "termux_location is only available in Termux."
    return run_cmd("termux-location")

def termux_tts(text: str) -> str:
    """(Termux only) Speaks text aloud using Android text-to-speech."""
    if not IS_TERMUX:
        return "termux_tts is only available in Termux."
    result = subprocess.run(
        ["termux-tts-speak"], input=text, text=True,
        capture_output=True, timeout=30
    )
    return "Speech queued." if result.returncode == 0 else f"Error: {result.stderr}"

def termux_wifi_info() -> str:
    """(Termux only) Returns Wi-Fi connection info as JSON."""
    if not IS_TERMUX:
        return "termux_wifi_info is only available in Termux."
    return run_cmd("termux-wifi-connectioninfo")

def termux_sms_send(number: str, message: str) -> str:
    """(Termux only) Sends an SMS to number with message. Requires termux-api and SMS permission."""
    if not IS_TERMUX:
        return "termux_sms_send is only available in Termux."
    return run_cmd(f'termux-sms-send -n "{number}" "{message}"')

# ── JSON helpers ───────────────────────────────────────────────────────────────

def read_json(path: str) -> str:
    """Reads a JSON file and returns it pretty-printed."""
    try:
        target = _resolve(path)
        with open(target, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return json.dumps(data, indent=2)
    except Exception as e:
        return f"Error reading JSON: {e}"

def write_json(path: str, json_string: str) -> str:
    """Writes a JSON string to a file, pretty-printed. Validates the JSON first."""
    try:
        target = _resolve(path)
        data = json.loads(json_string)
        with open(target, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
        return f"Written JSON to: {target}"
    except json.JSONDecodeError as e:
        return f"Invalid JSON: {e}"
    except Exception as e:
        return f"Error writing JSON: {e}"

# ══════════════════════════════════════════════════════════════════════════════
#  ALL TOOLS LIST
# ══════════════════════════════════════════════════════════════════════════════

ALL_TOOLS = [
    # Working directory
    get_cwd, change_dir,
    # File I/O
    create_file, read_file, write_file, append_file, replace_in_file,
    delete_file, move_file, copy_file, get_file_info,
    # Directory
    create_dir, list_dir, delete_dir, get_context,
    # Search
    search_files, grep_files,
    # Execution
    run_cmd, run_python,
    # Packages & networking
    install_package, http_get, download_file,
    # System info
    get_system_info, get_env_vars,
    # File open (cross-platform)
    open_file,
    # JSON
    read_json, write_json,
    # Termux
    termux_clipboard_get, termux_clipboard_set,
    termux_notify, termux_vibrate, termux_battery_status,
    termux_camera_photo, termux_location, termux_tts,
    termux_wifi_info, termux_sms_send,
]

TOOL_COUNT = len(ALL_TOOLS)

# ══════════════════════════════════════════════════════════════════════════════
#  MAIN LOOP
# ══════════════════════════════════════════════════════════════════════════════

HELP_TEXT = f"""
{bold("Available commands:")}
  {cyan("help")}          Show this help message
  {cyan("cwd")}           Print current working directory
  {cyan("cd <path>")}     Change working directory
  {cyan("ls [path]")}     List directory contents
  {cyan("clear")}         Clear the terminal screen
  {cyan("model")}         Show current Gemini model
  {cyan("tools")}         List all {TOOL_COUNT} available AI tools
  {cyan("exit / quit")}   End the session

{bold("Tip:")} Just describe what you want the AI to do in plain language.
Termux detected: {bold(green("YES")) if IS_TERMUX else bold(dim("NO"))}
"""

TOOLS_TEXT = "\n".join(
    f"  {i+1:2d}. {cyan(t.__name__)} — {t.__doc__.strip().splitlines()[0] if t.__doc__ else ''}"
    for i, t in enumerate(ALL_TOOLS)
)

SYSTEM_PROMPT = f"""You are an expert AI coding assistant and system operator embedded in a CLI IDE.
You have {TOOL_COUNT} tools at your disposal covering file management, shell execution, networking, JSON handling, and Android/Termux integration.

Termux/Android environment detected: {IS_TERMUX}

Guidelines:
- Use tools proactively and chain them together to accomplish tasks efficiently.
- When writing code files, always use create_file or write_file.
- When the user asks to run something, use run_cmd or run_python.
- Prefer replace_in_file over re-writing whole files when making small edits.
- For Termux tasks (notifications, clipboard, SMS, camera, location, TTS), use the termux_* tools.
- Always confirm destructive actions (delete_file, delete_dir with force=True) if not obvious.
- Be concise. Show results, not commentary.
- Do not use emojis."""

def get_api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key:
        return key
    print(yellow("GEMINI_API_KEY not set in environment."))
    print(dim("Set it with:  export GEMINI_API_KEY=your_key    (or enter it now)"))
    key = input("API key: ").strip()
    if not key:
        print(red("No API key provided. Exiting."))
        sys.exit(1)
    return key

def main():
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        print(red("google-genai not installed."))
        print("Install it with:  pip install google-genai")
        sys.exit(1)

    api_key = get_api_key()
    client = genai.Client(api_key=api_key)

    model_id = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")

    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        tools=ALL_TOOLS,
        temperature=0.3,
    )

    chat = client.chats.create(model=model_id, config=config)

    platform_tag = green("Termux/Android") if IS_TERMUX else dim(platform.system())

    print()
    print(bold(cyan("  AI IDE  ")) + dim(f"  {TOOL_COUNT} tools  |  {model_id}  |  {platform_tag}"))
    print(dim("  " + "─" * 54))
    print(dim(f"  CWD: {_cwd}"))
    print(dim("  Type 'help' for commands, 'exit' to quit."))
    print()

    while True:
        try:
            try:
                user_input = input(bold(cyan("You")) + " » ").strip()
            except EOFError:
                print(dim("\n[EOF — exiting]"))
                break

            if not user_input:
                continue

            lower = user_input.lower()

            if lower in ("exit", "quit", "q"):
                print(dim("Goodbye."))
                break

            elif lower == "help":
                print(HELP_TEXT)
                continue

            elif lower == "tools":
                print(f"\n{bold(f'All {TOOL_COUNT} tools:')}\n{TOOLS_TEXT}\n")
                continue

            elif lower == "cwd":
                print(f"  {_cwd}")
                continue

            elif lower.startswith("cd "):
                result = change_dir(user_input[3:].strip())
                print(f"  {result}")
                continue

            elif lower.startswith("ls") and (len(lower) == 2 or lower[2] == " "):
                path = lower[2:].strip() or "."
                print(list_dir(path))
                continue

            elif lower == "clear":
                os.system("cls" if platform.system() == "Windows" else "clear")
                continue

            elif lower == "model":
                print(f"  Model: {model_id}")
                continue

            print(dim("  thinking..."))
            response = chat.send_message(user_input)
            if response.text:
                print(f"\n{bold(green('AI'))} » {response.text}\n")

        except KeyboardInterrupt:
            print(dim("\n  [Ctrl+C — type 'exit' to quit]"))
        except Exception as e:
            print(red(f"\n  Error: {e}\n"))

if __name__ == "__main__":
    main()
