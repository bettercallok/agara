import logging


def setup_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    # These log full URLs or agent cards, which can hold link tokens and names.
    for name in ("httpx", "httpx2", "a2a.client.card_resolver", "mcp"):
        logging.getLogger(name).setLevel(logging.WARNING)
