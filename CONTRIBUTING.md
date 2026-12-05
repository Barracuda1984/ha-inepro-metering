# Contributing

Thanks for your interest in improving the inepro Metering integration! Contributions of any size are welcome:

- reporting a bug
- reporting whether the integration works with **your meter** (only the PRO380-Mod is tested so far)
- improving the documentation or translations
- submitting a fix or a new feature

## Questions and ideas

For setup help (wiring, Modbus gateways, meter settings) use [Discussions → Q&A](https://github.com/Barracuda1984/ha-inepro-metering/discussions/categories/q-a).
Feature ideas go to [Discussions → Ideas](https://github.com/Barracuda1984/ha-inepro-metering/discussions/categories/ideas).

## Reporting bugs and model compatibility

Use the [issue forms](https://github.com/Barracuda1984/ha-inepro-metering/issues/new/choose):

- **Bug report** — include the integration and Home Assistant versions, your meter model, gateway, and **debug logs**:

  ```yaml
  logger:
    default: warning
    logs:
      custom_components.inepro_metering: debug
      pymodbus: debug
  ```

- **Meter report** — tell us which meter and features work. Reports are added to the compatibility table in the README.

## Pull requests

This project follows the [GitHub flow](https://docs.github.com/en/get-started/using-github/github-flow):

1. Fork the repository and create a branch from `master`.
2. Make your change — keep pull requests focused on one topic.
3. If you add or change behaviour, add or update tests in `tests/`.
4. Update `README.md` if entities, options or setup steps change, and add a line to the `[Unreleased]` section of `CHANGELOG.md`.
5. If you change UI strings, edit `strings.json`, mirror the change in `translations/en.json` and add it to the other languages in `translations/` (leave English text there if you cannot translate it — native speakers are welcome to fix it).
6. Make sure the checks pass (see below) and open a pull request.

### Sign your commits (DCO)

Every commit must be signed off to certify the [Developer Certificate of Origin](https://developercertificate.org/):

```bash
git commit -s -m "fix: describe the change"
```

This adds a `Signed-off-by: Your Name <you@example.com>` line to the commit message.

### Using AI tools

**AI assistants (Claude, Copilot, ChatGPT and others) are welcome.** Use them as much as you like, under three conditions:

1. **You must understand every line you send.** The author of a commit or a pull request is responsible for it, not the tool that helped write it. You should be able to explain your change and answer questions about it during the review.
2. **You must test it.** Run the tests, and if you can, try the change against your meter. Claims about register addresses, data types or units need a source (the meter's register list) or a reading from a real meter behind them, not an AI's guess.
3. **Disclose AI help.** Every commit written with substantial AI help must say so with a trailer naming the tool, next to your sign-off, for example:

   ```text
   Signed-off-by: Jane Doe <jane@example.com>
   Co-Authored-By: Claude <noreply@anthropic.com>
   ```

   Mention the tool in the pull request description too. Small help such as autocomplete of a single line does not need a trailer.

Pull requests that look generated and untested, or hide AI use, may be closed without a full review. This is not about the tool: it is about knowing who wrote what and who takes responsibility for it. Your `Signed-off-by` stays your own: an AI cannot certify the DCO.

### Commit messages

Use [Conventional Commits](https://www.conventionalcommits.org/) prefixes, as in the existing history: `feat:`, `fix:`, `docs:`, `chore:`, `ci:`, `test:`, `refactor:`.

## Development

### Environment

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements_test.txt
```

Run Home Assistant with the integration loaded:

```bash
hass -c .
```

Without real hardware you can point the integration at a Modbus TCP simulator (e.g. `pymodbus.simulator`); please mention in the PR whether you tested on a real meter.

### Code style

Follow the [Home Assistant development guidelines](https://developers.home-assistant.io/docs/development_guidelines): type hints, async I/O only (no blocking calls in the event loop), and formatting compatible with [Ruff](https://docs.astral.sh/ruff/), which Home Assistant core uses:

```bash
pip install ruff
ruff check custom_components tests
ruff format custom_components tests
```

### Modbus changes

The register map lives in `custom_components/inepro_metering/const.py`. When adding registers:

- cite the source (the meter's user manual, Modbus chapter: address, data type, unit),
- add a `MeterModel` for a new meter instead of special-casing existing code; reads are batched automatically from the register list (`meter.build_blocks`), so keep registers contiguous where the meter allows it,
- the integration is read-only — writing meter settings is out of scope until verified on real meters.

### Checks

```bash
pytest                 # unit tests
```

GitHub Actions runs the test suite plus **HACS** and **hassfest** validation on every pull request; the tests fail if coverage drops below 95 %.

## License

By contributing, you agree that your contributions will be licensed under the [MIT License](LICENSE), the license of this project.
