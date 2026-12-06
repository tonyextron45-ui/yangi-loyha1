from aiogram.fsm.state import State, StatesGroup


class AddMovieStates(StatesGroup):
    waiting_for_video = State()
    waiting_for_title = State()
    waiting_for_code = State()
    waiting_for_description = State()
    waiting_for_banner = State()
    waiting_for_tariff = State()


class EditMovieStates(StatesGroup):
    waiting_for_code = State()
    waiting_for_new_title = State()
    waiting_for_new_code = State()
    waiting_for_new_desc = State()
    waiting_for_new_video = State()
    waiting_for_new_banner = State()


class DeleteMovieStates(StatesGroup):
    waiting_for_code = State()


class ChannelStates(StatesGroup):
    waiting_for_channel_info = State()
    waiting_for_custom_title = State()
    waiting_for_social_title = State()
    waiting_for_social_url = State()
    waiting_for_delete_id = State()


class BalancePremiumStates(StatesGroup):
    waiting_for_balance_user = State()
    waiting_for_balance_amount = State()
    waiting_for_prem_user = State()
    waiting_for_prem_days = State()


class PricingAndTextStates(StatesGroup):
    waiting_for_price = State()
    waiting_for_days = State()
    waiting_for_welcome_text = State()


class AdminManageStates(StatesGroup):
    waiting_for_admin_id = State()
    waiting_for_admin_role = State()


class BroadcastAndAdStates(StatesGroup):
    waiting_for_broadcast = State()
    waiting_for_broadcast_confirm = State()
    waiting_for_ad_content = State()
    waiting_for_ad_btn_text = State()
    waiting_for_ad_btn_url = State()
