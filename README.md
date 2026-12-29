# Ready to PR?

A small terminal tool for beginners. Before you open a pull request (PR), it checks your branch and prints friendly problems with copy-paste fix commands.

It never changes your project for you. It only looks, explains, and shows commands for you to run yourself.

## What problem does it solve?

It is easy to forget something small before opening a PR, such as:

- Working on `main` instead of a new branch.
- Falling behind the original project.
- Committing a secret file like `.env` or a private key.
- Committing `node_modules` or `__pycache__` by mistake.
- Leaving conflict markers like `<<<<<<<` in a file.

`ready_to_pr.py` checks these things in one place and tells you what to fix.

## The 5 checks

| # | Check | What PASS means | Other results |
|---|-------|-----------------|---------------|
| 1 | Branch | You are on a branch other than `main` or `master` | FAIL on `main`, `master`, or detached HEAD |
| 2 | Original project and behind | `upstream` is connected and your branch is up to date | WARN if `upstream` is missing, fetch fails, or you are behind |
| 3 | Secret files | No secret files were added in your new commits | FAIL if a secret was committed; WARN if it could not check |
| 4 | Junk folders | Your branch did not add tracked `node_modules` or `__pycache__` folders | FAIL if it did; WARN if it could not check |
| 5 | Conflict markers | No complete `<<<<<<<` / `=======` / `>>>>>>>` block was found in changed files | FAIL if found; WARN if it could not check |

At the end, the tool prints a summary such as `Summary: 3 passed, 2 warnings, 0 failed`. The overall result is PASS only when every check passed.

## How to run it

### 1. Install Python and Git

- Install Python from <https://www.python.org/downloads/>. On Windows, tick **Add python.exe to PATH** during setup.
- Install Git from <https://git-scm.com/downloads>.

Check that both work:

```powershell
python --version
git --version
```

On macOS or Linux, use `python3 --version` if `python` is not found.

### 2. Clone this tool

```powershell
git clone https://github.com/Dhanvitha-S/sosc-challenge-2.git
```

### 3. Open a terminal in the project you want to check

Open the folder of the project you are working on in VS Code, then open its terminal. Make sure you are inside a Git project (the folder or a subfolder). If you are not, the tool prints a short message and exits.

### 4. Run the script with its full path

The tool runs `git fetch` to get the latest updates, so Check 2 needs internet, but your files do not change.

Replace `C:\path\to\sosc-challenge-2` with the place where you cloned this tool.

Windows PowerShell:

```powershell
python "C:\path\to\sosc-challenge-2\ready_to_pr.py"
```

macOS / Linux:

```bash
python3 "/path/to/sosc-challenge-2/ready_to_pr.py"
```

The tool prints problems and fix commands, but never runs the fixes. A finished report exits with code 0 even if a check fails.

## Example FAIL

Here is what a junk-folder problem looks like:

```text
[FAIL] Check 4 - Junk folders
  What: This branch adds a tracked junk folder: "node_modules".
  Why:  Folders like node_modules and __pycache__ hold downloaded or generated files, not source code. They make the PR hard to review and should stay out of Git.
  Fix:
    Run these commands from the repository's top folder.
      git rm -r --cached -- node_modules
      Add this line to .gitignore (create the file if needed):
        node_modules/
      git add -- .gitignore
      git commit -m "Remove junk folders"
```

- **What** tells you what was found.
- **Why** explains why it matters.
- **Fix** gives commands you can copy and run yourself.

## AI feature (optional)

Add `--ai` to get short advice based on your project's `CONTRIBUTING.md`:

```powershell
python "C:\path\to\sosc-challenge-2\ready_to_pr.py" --ai
```

The AI feature:

- Reads `CONTRIBUTING.md` from the project root, `.github`, or `docs`.
- Sends only the contributing guide, branch name, commit messages, and changed file names. It does not send your code.
- Shows exactly what will be sent and asks **yes or no** before sending. Type `yes` to continue; anything else stops without sending.
- Prints advice as `OK`, `MISSING`, or `UNSURE` with a short reason.
- Is only advice. It does not change the result of the 5 checks.

### Get and add an OpenRouter API key

1. Create an account at <https://openrouter.ai/>.
2. Go to <https://openrouter.ai/keys> and create a new key. Copy it.
3. In the `sosc-challenge-2` folder, copy `.env.example` to `.env`.

   Windows PowerShell:
   ```powershell
   Copy-Item .env.example .env
   ```

   macOS / Linux:
   ```bash
   cp .env.example .env
   ```

4. Open `.env` in an editor and paste your key after `OPENROUTER_API_KEY=`:

   ```text
   OPENROUTER_API_KEY=your_key_here
   ```

5. Keep `.env` private. Never commit or share it. It is already listed in `.gitignore`.

### Change a busy or limited model

OpenRouter free models can reach their limit or get busy. Change the model name in `.env`:

```text
OPENROUTER_MODEL=nvidia/nemotron-3.5-super-vl:free
```

Pick another model ending in `:free` from <https://openrouter.ai/models>. You can also change `OPENROUTER_MODEL` near the top of `ready_to_pr.py`.

If there is no key, no internet, the limit is reached, or there is no `CONTRIBUTING.md`, the tool shows a short message and the 5 checks still work.

### Screenshot

![AI advice with OK, MISSING and UNSURE results](ai-check.png)

## Practice example: FAIL, then PASS

This small practice uses a temporary folder and a local `upstream`, so you can try it safely. The commands below are for Windows PowerShell. On macOS/Linux, use your normal commands to create the files and replace `python` with `python3`.

```powershell
# 1. Make a tiny "original project"
mkdir "$env:TEMP\pr-upstream"
cd "$env:TEMP\pr-upstream"
git init -b main
git config user.name "Your Name"
git config user.email "you@example.com"
Set-Content README.md "# Practice"
git add README.md
git commit -m "First commit"

# 2. Clone it as your practice project and connect upstream
cd "$env:TEMP"
git clone "$env:TEMP\pr-upstream" pr-practice
cd pr-practice
git remote add upstream "$env:TEMP\pr-upstream"
git fetch upstream

# 3. Make a branch and commit a junk folder by mistake
git switch -c my-fix
mkdir __pycache__
Set-Content __pycache__\demo.pyc "fake cache"
git add .
git commit -m "Add cache by mistake"

# 4. Run the tool (use the full path to where you cloned sosc-challenge-2)
python "C:\path\to\sosc-challenge-2\ready_to_pr.py"
```

Check 4 should show **FAIL** for `__pycache__`. Now run the fix commands it printed:

```powershell
git rm -r --cached -- __pycache__
Add-Content .gitignore "__pycache__/"
git add .gitignore
git commit -m "Remove junk folders"
python "C:\path\to\sosc-challenge-2\ready_to_pr.py"
```

Now Check 4 shows **PASS** and the summary shows **5 passed**.

## Limits

- This tool only gives advice. It never runs merge, reset, add, commit, or other fix commands for you.
- AI advice can be wrong. Treat `OK`, `MISSING`, and `UNSURE` as suggestions, not facts.
- If Check 2 shows **WARN** because your branch is behind, update your branch first (run the commands it prints) and then run the tool again.
- For pushed secrets, changing the key is the important first step. Deleting the file does not remove it from old commits.
