# ChainRecon

[![selftest](https://github.com/OpSecSpider/ChainRecon/actions/workflows/selftest.yml/badge.svg)](https://github.com/OpSecSpider/ChainRecon/actions/workflows/selftest.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

**Follow stolen crypto.** Paste a wallet address. ChainRecon shows where the
money went, who the addresses belong to (exchanges, mixers, bridges,
sanctioned and scam wallets) and where the funds can still be stopped.

It runs on your own computer, as a web app or in the terminal. Nothing you
investigate is uploaded anywhere.

![ChainRecon: the fund-flow graph of an address, with its profile on the right](docs/screenshots/graph-overview.png)

## What it does

- **Traces the money**, hop by hop, until it reaches a known service such as an exchange.
- **Names addresses**: exchanges, mixers, bridges, sanctioned and phishing wallets. Every label shows its source.
- **Spots cash-outs**: the exchange deposit addresses where a thief turns crypto into money.
- **Checks stablecoin freezes**: whether stolen USDT/USDC is still where Tether or Circle can freeze it.
- **Checks a victim's wallet**: was it drained, by whom, and was it address poisoning?
- **Writes a case file** (HTML/PDF) you can send to an exchange or attach to a police report.

Works on Ethereum and 21 other EVM chains, Bitcoin, Litecoin, Dogecoin,
Bitcoin Cash, Tron, Solana, TON and the XRP Ledger.

## Install

You need Python 3.10 or newer.

```bash
git clone https://github.com/OpSecSpider/ChainRecon.git
cd ChainRecon
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[web]"
```

Run `python selftest.py` to check the install. It runs offline and needs no keys.

## API keys: only for some chains

Bitcoin, Tron, Solana, TON, XRP and most other chains need **no key**.
Ethereum and the other EVM chains need a **free Etherscan key**:

1. Create one at [etherscan.io/myapikey](https://etherscan.io/myapikey).
2. Add it to your shell profile (`~/.zshrc` or `~/.bashrc`):

   ```bash
   export ETHERSCAN_API_KEY=your_key_here
   ```

Other keys are optional: they give higher limits or extra data. See the
[full list](docs/GUIDE.md#api-keys--whats-actually-required).

**Your keys stay yours.** This repository ships with no keys. ChainRecon
reads yours from environment variables and sends each one only to the
service that issued it. It never writes a key to a file, report or log. Your
cases and cache live in `~/.chainrecon`, outside the repository. Never put a
key in a file inside this folder.

## Use it

### In the browser

```bash
chainrecon serve
```

Open http://127.0.0.1:8000, paste an address, pick the chain and press
**Investigate**. Click any address on the graph to see its profile, its
transfers and its risk.

| Transfers | Assessment | Dark theme |
|---|---|---|
| ![Transfers tab](docs/screenshots/transfers.png) | ![Assessment view](docs/screenshots/assessment.png) | ![Dark theme](docs/screenshots/graph-dark.png) |

### In the terminal

```bash
chainrecon investigate 0xADDRESS            # the whole investigation in one command
chainrecon check YOUR_ADDRESS               # was my wallet drained?
chainrecon trace 0xADDRESS --chain eth      # where did the funds go?
chainrecon freeze TADDRESS --chain tron     # can this USDT still be frozen?
chainrecon label 0xADDRESS                  # what is this address?
chainrecon update-labels                    # download the latest sanctions and scam lists
```

Run `chainrecon --help` for every command.

## If your crypto was stolen

1. **Act fast.** Run `chainrecon investigate THE_ADDRESS_THE_FUNDS_WENT_TO`.
2. **Stolen USDT or USDC?** Check `chainrecon freeze` straight away. The issuer
   can freeze it only while it is still at the thief's address.
3. **Did it reach an exchange?** Send the exchange the case file. It holds the
   identity of the account that received the funds.
4. **Report it to the police** and attach the same case file.
5. **Beware of "recovery services".** They target victims a second time. No
   one can reverse a blockchain transaction for a fee.

Be realistic: most stolen crypto is not recovered. ChainRecon gives you
evidence and timing. It cannot move funds or name a person by itself.

## Labels are claims, not verdicts

A label says what a named source claims about an address, for example "on
the OFAC sanctions list" or "reported as phishing by ScamSniffer". It is not
proof that the owner did anything wrong. Check the source
(`chainrecon labels why ADDRESS`) before you act on a label.

## Usage policy and wrong labels

If a label is wrong, open a
[Wrong label issue](../../issues/new?template=wrong-label.yml) with the
address, the output of `chainrecon labels why ADDRESS` and public
counter-evidence. Until the source fixes it, you can hide an imported label on
your own machine:

```bash
chainrecon labels hide ADDRESS --reason "why it is wrong"
chainrecon labels unhide ADDRESS
```

The full procedure is in the [guide](docs/GUIDE.md#usage-policy-and-wrong-labels).

## Learn more

The [full guide](docs/GUIDE.md) covers every command, chain, data source,
label dataset and heuristic, and the tool's known limits.

## Contributing

The most useful contribution is label data: exchange wallets, scam and drainer
addresses, bridges. Each one needs a source a reader can check. See
[Contributing](docs/GUIDE.md#contributing).

## Licence

MIT. See [LICENSE](LICENSE). Third-party licences are in
[`licenses-third-party/`](licenses-third-party).

*An investigative aid, not proof of wrongdoing and not a substitute for law
enforcement.*
