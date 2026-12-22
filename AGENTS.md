# AGENTS.md — OrbitSplit

- Run demo: `./run_demo.sh` (offline, no installs, no network, no keys).
- Run tests: `PYTHONPATH=src python3 -m unittest discover -s tests -v`
- Python 3.10+ stdlib only; do not add dependencies without updating README.
- Never add code that generates, accepts, logs, or stores Stellar secret
  seeds (`S...`) or private keys. Public addresses only; signing stays in
  the user's wallet. Horizon access is read-only GET.
- Demo addresses are derived from public bytes and have no known secret;
  keep the "never send real funds" warnings intact.
- Money is integer stroops; never use floats for amounts.
