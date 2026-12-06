# Contributing

1. Fork the repository and create a feature branch.
2. Install dependencies: `python -m pip install -r requirements.txt` (prefer a virtual environment).
3. Run `python -m unittest discover -v` and `python -m py_compile START_GUI.pyw`.
4. Exercise affected GUI views using the synthetic demo CSV.
5. Open a pull request describing the change, validation and known limitations.

Keep network tests mocked and never commit keys or actual listening histories. Preserve the v1.2 database schema unless a documented migration is provided. Keep UI text, filenames, logs, Excel headers and docs in English. Follow the Last.fm API terms and avoid unnecessary requests.
