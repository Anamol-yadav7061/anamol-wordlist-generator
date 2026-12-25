# Contributing

Contributions, bug reports, and feature ideas are welcome!

1. Fork the repository and create a feature branch.
2. Keep the Python package zero-dependency (stdlib only).
3. Ensure cross-platform compatibility (Windows, Linux, macOS, Termux).
4. Run the test suite before opening a PR:
   ```bash
   python3 -m unittest discover -s tests -v
   ```
5. Do not add silent package installation (`pkg`/`apt`/`sudo`) or unsafe file deletions.
