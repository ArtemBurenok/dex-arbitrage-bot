import asyncio
import re
import socket
from functools import reduce

import aiohttp
import ccxt

from constants.exchange_name import EXCHANGE_NAME
from core.config import settings
from models import CurrencyFee, ExchangeCurrency, OrderBook


class Bybit:
    bybit = ccxt.bybit({
        "apiKey": settings.BYBIT_API_KEY,
        "secret": settings.BYBIT_API_SECRET,
    })
    currencies_fees: dict[str, list[CurrencyFee]] = {}

    @staticmethod
    def parse_currencies_fees(acc: dict[str, list[CurrencyFee]], item: tuple[str, dict]) -> dict[str, list[CurrencyFee]]:
        symbol, currency_data = item
        networks_dict = currency_data.get("networks") or {}
        parsed_networks: list[CurrencyFee] = []

        for net_id, net_info in networks_dict.items():
            raw_info = net_info.get("info") or {}
            # Bybit хранит адрес контракта в info['contractAddress']
            address = raw_info.get("contractAddress") or ""
            chain = net_info.get("network") or net_id
            if chain == "BSC":
                chain = "BSC"

            parsed_networks.append({
                "address": address,
                "chain": chain,
                "fee": float(net_info.get("fee") or 0),
                "deposit_enable": bool(net_info.get("deposit")),
                "withdraw_enable": bool(net_info.get("withdraw")),
            })

        if parsed_networks:
            acc[symbol] = parsed_networks
        return acc

    def get_currencies_fees(self) -> dict[str, list[CurrencyFee]]:
        try:
            currencies_data = self.bybit.fetch_currencies()
            return reduce(self.parse_currencies_fees, currencies_data.items(), {})
        except Exception as e:
            print(f"Ошибка получения комиссий {EXCHANGE_NAME['bybit']}: {e}")
            return {}

    def parse_exchange_currency(self, acc: dict[str, ExchangeCurrency], currency: str) -> dict[str, ExchangeCurrency]:
        domain = ".".join(["www", "bybit", "com"])
        acc[currency] = {
            "spot_link": f"https://{domain}/ru-RU/trade/spot/{currency}/USDT",
            "deposit_link": f"https://{domain}/user/assets/deposit",
            "withdraw_link": f"https://{domain}/user/assets/withdraw",
            "networks": self.currencies_fees.get(currency),
        }
        return acc

    def get_exchange_currencies(self) -> dict[str, ExchangeCurrency]:
        try:
            exchange_tickers = self.bybit.fetch_tickers(params={"category": "spot"})
            filtered_tickers = filter(
                lambda ticker: re.match(r"^[A-Za-z0-9]+\/USDT$", ticker["symbol"]),
                exchange_tickers.values(),
            )
            currencies = map(lambda ticker: ticker["symbol"].split("/")[0], filtered_tickers)
            self.currencies_fees = self.get_currencies_fees()
            return reduce(self.parse_exchange_currency, currencies, {})
        except Exception as e:
            print(f"Ошибка получения данных биржи {EXCHANGE_NAME['bybit']}: {e}")
            return {}

    async def get_symbol_order_book(self, currency: str) -> OrderBook:
        connector = aiohttp.TCPConnector(family=socket.AF_INET, ssl=False)
        domain = ".".join(["api", "bybit", "com"])
        path = "/".join(["v5", "market", "orderbook"])
        url = f"https://{domain}/{path}?category=spot&symbol={currency}USDT&limit=20"

        async with aiohttp.ClientSession(connector=connector) as client_session:
            try:
                async with client_session.get(url, timeout=10) as response:
                    response.raise_for_status()
                    data = await response.json()
                    result = data.get("result") or {}
                    return {
                        "bids": result.get("b", []),
                        "asks": result.get("a", []),
                    }
            except Exception as e:
                print(f"Ошибка получения стакана цен {currency}/USDT {EXCHANGE_NAME['bybit']}: {e}")
                return {"bids": [], "asks": []}


bybit = Bybit()
