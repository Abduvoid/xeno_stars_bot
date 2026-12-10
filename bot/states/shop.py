from aiogram.fsm.state import State, StatesGroup


class Shop(StatesGroup):
    username = State()
    quantity = State()   # stars: choose package or type a custom quantity
    gift = State()
    months = State()
    confirm = State()
