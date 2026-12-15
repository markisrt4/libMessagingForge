# Contributing to libMessagingForge

Use Python 3.11 or newer with Tk installed. Run the same shared Forge tools as CI
from the repository root. On headless Linux, install Xvfb and xauth.

```sh
bash ci/setup_quality_env.sh
source .venv-quality/bin/activate
forge-ci check
forge-ci types
forge-ci docs
forge-ci size
xvfb-run -a forge-ci test
forge-ci build
```

With an active display, run `forge-ci test` directly. For a quick local run,
install `python -m pip install -e '.[dev]'` in a virtual environment and run
`python -m pytest`. The four picker tests skip when Tk cannot open a display.

Keep the public contracts independent of the desktop and provider modules.
Use simulated contacts, local fixtures and mocked calls for testing. Never
commit token files or real conversation data. Follow the
[manual device checks](docs/contact-picker-verification.md) separately.
