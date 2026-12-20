# DEX Arbitrage Bot

A Telegram bot for finding arbitrage opportunities between DEX and CEX exchanges.

## Installation

1. You need to install uv, a package manager for Python.

```
$ pip install uv
```

2. Cloning repository

```
$ git clone https://github.com/ArtemBurenok/dex-arbitrage-bot.git
$ cd dex_arbitrage_bot
```

3. Installing dependencies

```
$ uv sync
$ uv add pip-system-certs
```

4. Rename the `.env.example` file to `.env`, enter your token from [BotFather](https://t.me/BotFather) and your exchange API keys, specify a trading volume (VOLUME) in USDT—choosing from the available options ([100, 200, 300, 500, 1000, 2000, 3000, 5000, 10000])—and set the minimum profit (MIN_PROFIT) in USDT.

5. Starting

```
$ uv run main.py
```
