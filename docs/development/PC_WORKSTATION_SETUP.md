# Professor PC workstation setup

This guide prepares a Windows 11 desktop as the primary development machine.
The iPhone remains the monitoring and approval interface. GitHub remains the
source of truth. Do not deploy production services as part of workstation setup.

## Purchase checklist for a £450 budget

Prefer a refurbished business desktop with:
- Intel Core i5 10th generation or newer, or a comparable Ryzen 5.
- 32 GB RAM preferred; 16 GB only if upgradeable to 32 GB.
- 512 GB SSD minimum.
- Windows 11 Pro or a properly licensed Windows 11 installation.
- TPM 2.0 and Secure Boot support, with Windows 11 compatibility verified.
- A return period and written warranty.

A TV can serve as the initial display over HDMI. Confirm the PC has a compatible
HDMI or DisplayPort output and buy only the cable/adapter actually required.
Check the TV's resolution and input mode before assuming 4K at 60 Hz is supported.

Before paying for a refurbished unit, ask the seller to confirm the exact CPU,
RAM configuration, SSD health, Windows activation, Wi-Fi/Ethernet, power supply,
and warranty. Avoid machines with soldered memory or proprietary parts that
prevent practical upgrades.

## Initial software

Install only:
1. Windows Update and current device drivers.
2. Git for Windows (including Git Credential Manager).
3. Visual Studio Code.
4. Python 3.11 (64-bit), with the Python launcher.
5. Node.js 18 or newer (required by Crypto.com's official App skill scripts).
6. A current browser.

Docker Desktop, local AI model runtimes, and GPU tooling can wait until a
specific development task needs them. Do not spend the limited hardware budget
on a dedicated GPU before profiling the actual workload.

## Safe repository setup

Open PowerShell in a new development folder and run:

    mkdir C:\AtlasWork
    cd C:\AtlasWork
    git clone https://github.com/quickchefbooking-ship-it/Project-atlas-.git
    cd Project-atlas-
    git fetch --all --prune
    git branch -a

Sign in through the browser-based Git Credential Manager flow when prompted.
Never paste a GitHub personal access token, Crypto.com key, or secret into
ChatGPT, a source file, a terminal transcript, or a Git commit.

For the current research branch:

    git switch --track origin/atlas/crypto-research-risk-engine-clean-v1-2026-12-21

Before editing or switching branches:

    git status
    git log -5 --oneline

Keep changes on feature branches. Do not force-push, delete existing branches,
merge draft PRs, or deploy production from the workstation without a separate
review and explicit approval.

## Local validation

Create and activate a virtual environment:

    py -3.11 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    pip install -r requirements.txt
    python -m pytest -q tests/test_trading_research.py

If PowerShell blocks activation, use the documented Python venv activation
method for the machine's policy rather than changing system-wide execution
policy casually.

## Trading security posture

- No Crypto.com credentials are needed for this research-only branch.
- Start with public market data and paper-trading simulations.
- If an App Agent Key is later created, keep execute-trades disabled.
- Store any future secrets in a dedicated secrets manager or protected
  environment configuration outside the repository; never commit them.
- Keep withdrawals and transfers unavailable.
- Do not enable live execution until a separate security, operational,
  strategy-validation, and owner-approval review is complete.

## First PC session acceptance checks

- Windows 11 is activated and fully updated.
- CPU, RAM, SSD and warranty match the purchase description.
- Git can authenticate to the intended GitHub account.
- All remote branches and the existing PR history are visible.
- The research branch checks out without overwriting local work.
- Python environment installs and tests run successfully.
- No production deployment or live trading has occurred.
