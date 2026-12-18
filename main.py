import asyncio
import socket
from datetime import datetime
from statistics import mean

from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.filters import CommandStart
from aiogram.types import Message

from aggregators.jupiter import jupiter
from constants.aggregator_name import AGGREGATOR_NAME
from constants.exchange_name import EXCHANGE_NAME
from core.config import settings
from exchanges import EXCHANGES
from models import (
    Arbitrage,
    CurrencyFee,
    ExchangeCurrency,
    OrderBook,
    OrderBookParsed,
)

dp = Dispatcher()

session = AiohttpSession()
session._connector_init["family"] = socket.AF_INET
bot = Bot(token=settings.TELEGRAM_BOT_TOKEN, session=session)


async def get_exchanges_data() -> dict[str, dict[str, ExchangeCurrency]]:
    exchanges_data: dict[str, dict[str, ExchangeCurrency]] = {}

    def parse_exchange_currencies(exchange_currencies: dict[str, list[CurrencyFee]]) -> None:
        for currency, data in exchange_currencies.items():
            if currency in exchanges_data:
                exchanges_data[currency] = {**exchanges_data[currency], exchange: data}
            else:
                exchanges_data[currency] = {exchange: data}

    for exchange in EXCHANGE_NAME.keys():
        if exchange == "bitmart":
            exchange_currencies = await EXCHANGES[exchange].get_exchange_currencies()
            parse_exchange_currencies(exchange_currencies)
        else:
            exchange_currencies = EXCHANGES[exchange].get_exchange_currencies()
            parse_exchange_currencies(exchange_currencies)

    return exchanges_data


def get_arbitrage_message(arbitrage: Arbitrage) -> str:
    return (
        f"Пара: {arbitrage['currency']}/USDT ({arbitrage['chain']})\n"
        f"Контракт: {arbitrage['address']}\n\n"
        f"{arbitrage['trade_path']}\n\n"
        f"Комиссия: спот {arbitrage['spot_fee_amount']}$ / перевод {arbitrage['withdraw_fee_amount_usdt']}$ "
        f"({arbitrage['withdraw_fee_amount']} {arbitrage['currency']}) / свап {arbitrage['swap_fee_amount']} {arbitrage['currency']}\n"
        f"💰Чистый спред: {arbitrage['profit']}$ ({arbitrage['spread']}%)\n\n"
    )


def parse_order_book(order_book: OrderBook, token_price: float, fee: float) -> OrderBookParsed:
    volume = settings.VOLUME
    available_volumes = settings.VOLUMES[: settings.VOLUMES.index(volume) + 1]
    buy_volume = 0
    orders = []
    orders_mean_price = 0
    orders_volume = 0
    spot_fee_amount = 0
    sell_volume = 0
    is_valid = False

    for available_volume in available_volumes:
        buy_volume = available_volume / token_price - fee
        orders = []
        orders_mean_price = 0
        orders_volume = 0
        spot_fee_amount = 0
        sell_volume = 0

        for bid in order_book["bids"]:
            orders.append(float(bid[0]))
            orders_mean_price = mean(orders)
            orders_volume += float(bid[1])
            spot_fee_amount = (buy_volume / 100) * 0.1 * orders_mean_price
            sell_volume = buy_volume * orders_mean_price - spot_fee_amount

            if orders_volume >= buy_volume and sell_volume - available_volume >= settings.MIN_PROFIT:
                volume = available_volume
                is_valid = True
                break

        if is_valid:
            break

    return {
        "volume": volume,
        "buy_volume": buy_volume,
        "orders": orders,
        "orders_mean_price": orders_mean_price,
        "orders_volume": orders_volume,
        "spot_fee_amount": spot_fee_amount,
        "sell_volume": sell_volume,
        "is_valid": is_valid,
    }


async def find_arbitrages(
    chat_id: int | str, exchanges_data: dict[str, dict[str, ExchangeCurrency]]
) -> None:
    for currency, exchange_data in exchanges_data.items():
        if currency in settings.BLACK_LIST:
            continue

        for exchange, data in exchange_data.items():
            deposit_chain = None

            if data["networks"]:
                for network in data["networks"]:
                    if (
                        network["chain"] == "SOL"
                        and network["deposit_enable"]
                        and network.get("address")
                    ):
                        deposit_chain = network

            if deposit_chain:
                token_address = deposit_chain["address"]
                order_book = await EXCHANGES[exchange].get_symbol_order_book(currency)
                token_price = await jupiter.get_token_price(token_address)

                if order_book and token_price:
                    parsed_order_book = parse_order_book(order_book, token_price, deposit_chain["fee"])

                    if parsed_order_book["is_valid"]:
                        spread = round((parsed_order_book["sell_volume"] / settings.VOLUME - 1) * 100, 2)
                        profit = round(parsed_order_book["sell_volume"] - settings.VOLUME, 2)

                        if profit >= settings.MIN_PROFIT:
                            dex_trade_link = jupiter.get_trade_link(token_address)
                            orders_len = len(parsed_order_book["orders"])
                            orders = (
                                f"{parsed_order_book['orders'][0]} - {parsed_order_book['orders'][orders_len - 1]}"
                                if orders_len > 1
                                else parsed_order_book["orders"][0]
                            )

                            trade_path = (
                                f"📕Покупка/LONG на {AGGREGATOR_NAME['jupiter']}\n"
                                f"{dex_trade_link}\n\n"
                                f"Цена: {token_price}\n"
                                f"К отдаче: {parsed_order_book['volume']} USDT\n"
                                f"К получению: ≈{parsed_order_book['buy_volume']} {currency}\n\n"
                            )

                            trade_path += (
                                f"📗Продажа/SHORT на {EXCHANGE_NAME[exchange]}\n"
                                f"{data['spot_link']}\n{data['deposit_link']}\n\n"
                                f"Цена: {parsed_order_book['orders_mean_price']} {parsed_order_book['orders_volume']} [{orders}] ({orders_len})\n"
                                f"К получению: ≈{round(parsed_order_book['sell_volume'], 2)} USDT"
                            )

                            arbitrage = {
                                "id": f"{currency}-{exchange}",
                                "currency": currency,
                                "address": token_address,
                                "chain": "SOL",
                                "trade_path": trade_path,
                                "swap_fee_amount": 0,
                                "spot_fee_amount": round(parsed_order_book["spot_fee_amount"], 2),
                                "withdraw_fee_amount": deposit_chain["fee"],
                                "withdraw_fee_amount_usdt": round(deposit_chain["fee"] * token_price, 2),
                                "spread": spread,
                                "profit": profit,
                            }

                            arbitrage_message = get_arbitrage_message(arbitrage)
                            await bot.send_message(chat_id, text=arbitrage_message, disable_web_page_preview=True)


@dp.message(CommandStart())
async def command_start_handler(message: Message) -> None:
    chat_id = message.from_user.id
    await message.answer(f"Привет, {message.from_user.full_name}!")

    try:
        print(f"{datetime.now().strftime('%H:%M')}: Инициализация данных...")
        exchanges_data = await get_exchanges_data()
        print(f"{datetime.now().strftime('%H:%M')}: Загружено {len(exchanges_data)} монет. Запуск поиска...")

        while True:
            print(f"{datetime.now().strftime('%H:%M')}: Поиск спредов...")
            await find_arbitrages(chat_id, exchanges_data)
            print(f"{datetime.now().strftime('%H:%M')}: Поиск закончен. Следующая итерация через 10 секунд.")
            await asyncio.sleep(10)
    except Exception as e:
        print(f"Ошибка в цикле работы бота: {e}")


async def main() -> None:
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
