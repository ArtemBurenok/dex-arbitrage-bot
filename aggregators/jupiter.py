import socket
from functools import reduce

import aiohttp

from constants.aggregator_name import AGGREGATOR_NAME
from models import SwapData, Token
from utils.shift_by import shift_by


class Jupiter:
    USDT_ADDRESS = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
    USDT_DECIMALS = 6

    def get_trade_link(self, address: str) -> str:
        domain = ".".join(["jup", "ag"])
        return f"https://{domain}/swap/{self.USDT_ADDRESS}-{address}"

    @staticmethod
    def parse_tokens_info(acc: dict[str, Token], token_info: dict) -> dict[str, Token]:
        acc[token_info["symbol"]] = {"address": token_info["address"], "decimals": token_info["decimals"]}
        return acc

    async def get_all_tokens_info(self) -> dict[str, Token]:
        return {}

    async def get_token_price(self, address: str) -> float:
        connector = aiohttp.TCPConnector(family=socket.AF_INET, ssl=False)
        domain = ".".join(["api", "dexscreener", "com"])
        path = "/".join(["latest", "dex", "tokens", address])
        url = f"https://{domain}/{path}"

        async with aiohttp.ClientSession(connector=connector) as client_session:
            try:
                async with client_session.get(url, timeout=10) as response:
                    response.raise_for_status()
                    data = await response.json()
                    pairs = data.get("pairs") or []
                    if not pairs:
                        return 0.0
                    best_pair = max(pairs, key=lambda p: float(p.get("liquidity", {}).get("usd") or 0))
                    return float(best_pair.get("priceUsd") or 0)
            except Exception as e:
                print(f"Ошибка получения цены токена {AGGREGATOR_NAME['jupiter']} ({address}): {e}")
                return 0.0

    @staticmethod
    def parse_swap_fees(acc: int, route_plan: dict) -> int:
        acc += int(route_plan["swapInfo"].get("feeAmount", 0))
        return acc

    async def get_swap_data(self, address: str, decimals: int, amount: int) -> SwapData:
        sell_amount = round(amount * (10**decimals), 0)
        connector = aiohttp.TCPConnector(family=socket.AF_INET, ssl=False)
        domain = ".".join(["quote-api", "jup", "ag"])
        path = "/".join(["v6", "quote"])
        url = f"https://{domain}/{path}?inputMint={self.USDT_ADDRESS}&outputMint={address}&amount={sell_amount}&slippageBps=50"

        async with aiohttp.ClientSession(connector=connector) as client_session:
            try:
                async with client_session.get(url, timeout=10) as response:
                    response.raise_for_status()
                    data = await response.json()

                    swap_amount = round(shift_by(data["outAmount"], -decimals), 6)
                    swap_fee_amount = round(shift_by(reduce(self.parse_swap_fees, data["routePlan"], 0), -decimals), 6)

                    return {"swap_amount": swap_amount, "swap_fee_amount": swap_fee_amount}
            except Exception as e:
                print(f"Ошибка получения данных обмена {AGGREGATOR_NAME['jupiter']} ({address}): {e}")
                return {"swap_amount": 0, "swap_fee_amount": 0}


jupiter = Jupiter()
