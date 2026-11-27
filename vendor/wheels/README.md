# vendor/wheels

Put hardware SDK wheels that are **not on PyPI** here (for example a camera SDK's
`.whl` built for this app's Python version). `uv` looks in this folder when it
installs packages, so listing the package in `pyproject.toml` is enough.

- Keep the original wheel file name; it says which Python and Windows it is built for.
- Note each wheel, its version and where it came from in `SPEC.md` Decisions.
- `.whl` files are not committed to GitHub (`.gitignore`): SDK licences often forbid
  sharing them, and they are large. Each machine that builds the app gets them from
  the SDK installer. This README is committed so the folder always exists.
