import re
import socket
from functools import reduce

import aiohttp
import ccxt

from constants.exchange_name import EXCHANGE_NAME
from core.config import settings
from models import CurrencyFee, ExchangeCurrency, OrderBook


class OKX:
    okx = ccxt.okx({
        "apiKey": settings.OKX_API_KEY,
        "secret": settings.OKX_API_SECRET,
        "password": settings.OKX_API_PASSWORD,
    })
    currencies_fees: dict[str, list[CurrencyFee]] = {}

    @staticmethod
    def parse_currencies_fees(acc: dict[str, list[CurrencyFee]], item: tuple[str, dict]) -> dict[str, list[CurrencyFee]]:
        symbol, currency_data = item
        networks_dict = currency_data.get("networks") or {}
        parsed_networks: list[CurrencyFee] = []

        for net_id, net_info in networks_dict.items():
            raw_info = net_info.get("info") or {}
            # OKX API v5 хранит адрес контракта в поле ctAddr
            address = raw_info.get("ctAddr") or ""
            chain = net_info.get("network") or net_id

            # Приводим названия сетей OKX к единому стандарту проекта
            if chain.upper() in ("SOL", "SOLANA"):
                chain = "SOL"
            elif chain.upper() in ("BSC", "BEP20"):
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
            currencies_data = self.okx.fetch_currencies()
            return reduce(self.parse_currencies_fees, currencies_data.items(), {})
        except Exception as e:
            print(f"Ошибка получения комиссий {EXCHANGE_NAME['okx']}: {e}")
            return {}

    def parse_exchange_currency(self, acc: dict[str, ExchangeCurrency], currency: str) -> dict[str, ExchangeCurrency]:
        domain = ".".join(["www", "okx", "com"])
        acc[currency] = {
            "spot_link": f"https://{domain}/ru/trade-spot/{currency.lower()}-usdt",
            "deposit_link": f"https://{domain}/ru/balance/recharge/{currency.lower()}",
            "withdraw_link": f"https://{domain}/ru/balance/withdrawal/{currency.lower()}",
            "networks": self.currencies_fees.get(currency),
        }
        return acc

    def get_exchange_currencies(self) -> dict[str, ExchangeCurrency]:
        try:
            exchange_tickers = self.okx.fetch_tickers(params={"instType": "SPOT"})
            filtered_tickers = filter(
                lambda ticker: re.match(r"^[A-Za-z0-9]+\/USDT$", ticker["symbol"]),
                exchange_tickers.values(),
            )
            currencies = map(lambda ticker: ticker["symbol"].split("/")[0], filtered_tickers)
            self.currencies_fees = self.get_currencies_fees()
            return reduce(self.parse_exchange_currency, currencies, {})
        except Exception as e:
            print(f"Ошибка получения данных биржи {EXCHANGE_NAME['okx']}: {e}")
            return {}

    async def get_symbol_order_book(self, currency: str) -> OrderBook:
        connector = aiohttp.TCPConnector(family=socket.AF_INET, ssl=False)
        domain = ".".join(["www", "okx", "com"])
        path = "/".join(["api", "v5", "market", "books"])
        url = f"https://{domain}/{path}?instId={currency}-USDT&sz=20"

        async with aiohttp.ClientSession(connector=connector) as client_session:
            try:
                async with client_session.get(url, timeout=10) as response:
                    response.raise_for_status()
                    data = await response.json()
                    books = data.get("data") or []
                    if not books:
                        return {"bids": [], "asks": []}
                    order_book = books[0]
                    # В OKX каждый уровень стакана: [цена, объём, кол-во ликвидированных ордеров, кол-во ордеров]
                    # Берём первые два элемента [цена, объём] для совместимости с parse_order_book
                    bids = [[item[0], item[1]] for item in order_book.get("bids", [])]
                    asks = [[item[0], item[1]] for item in order_book.get("asks", [])]
                    return {"bids": bids, "asks": asks}
            except Exception as e:
                print(f"Ошибка получения стакана цен {currency}/USDT {EXCHANGE_NAME['okx']}: {e}")
                return {"bids": [], "asks": []}


okx = OKX()
