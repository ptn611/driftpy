from typing import List, Literal

from solders.pubkey import Pubkey

from driftpy.types import (
    MarginMode,
    MarketType,
    Order,
    OrderStatus,
    OrderTriggerCondition,
    OrderType,
    PerpPosition,
    PositionDirection,
    SpotBalanceType,
    SpotPosition,
    UserAccount,
    is_variant,
)

from driftpy.decode.order import ORDER_SIZE_BYTES, unpack_order_flags

# Faster decoding for User Accounts
# We skip all zero data to streamline the process and avoid unnecessary decoding


def read_uint8(buffer, offset):
    return buffer[offset]


def read_uint16_le(buffer, offset):
    return int.from_bytes(buffer[offset : offset + 2], byteorder="little")


def read_int32_le(buffer, offset, signed):
    return int.from_bytes(
        buffer[offset : offset + 4], byteorder="little", signed=signed
    )


def read_bigint64le(buffer, offset: Literal, signed: bool):
    byte_slice = buffer[offset : offset + 8]

    return int.from_bytes(byte_slice, byteorder="little", signed=signed)


def decode_user(buffer: bytes) -> UserAccount:
    if len(buffer) < 5128:
        raise ValueError(f"user buffer too short: {len(buffer)} < 5128")
    offset = 8
    authority = Pubkey(buffer[offset : offset + 32])
    offset += 32
    delegate = Pubkey(buffer[offset : offset + 32])
    offset += 32
    name = [buffer[offset + i] for i in range(32)]
    offset += 32

    spot_positions: List[SpotPosition] = []
    for _ in range(8):
        scaled_balance = read_bigint64le(buffer, offset, False)
        open_orders = buffer[offset + 35]
        if scaled_balance == 0 and open_orders == 0:
            offset += 40
            continue

        offset += 8
        open_bids = read_bigint64le(buffer, offset, True)
        offset += 8
        open_asks = read_bigint64le(buffer, offset, True)
        offset += 8
        cumulative_deposits = read_bigint64le(buffer, offset, True)
        offset += 8
        market_index = read_uint16_le(buffer, offset)
        offset += 2
        balance_type_num = read_uint8(buffer, offset)
        balance_type = (
            SpotBalanceType.Deposit()
            if balance_type_num == 0
            else SpotBalanceType.Borrow()
        )
        offset += 6
        spot_positions.append(
            SpotPosition(
                scaled_balance,
                open_bids,
                open_asks,
                cumulative_deposits,
                market_index,
                balance_type,
                open_orders,
                [0, 0, 0, 0],
            )
        )

    perp_positions: List[PerpPosition] = []
    for _ in range(8):
        base_asset_amount = read_bigint64le(buffer, offset + 8, True)
        quote_asset_amount = read_bigint64le(buffer, offset + 16, True)
        lp_shares = read_bigint64le(buffer, offset + 64, False)
        open_orders = buffer[offset + 94]

        if (
            base_asset_amount == 0
            and open_orders == 0
            and quote_asset_amount == 0
            and lp_shares == 0
        ):
            offset += 96
            continue

        last_cumulative_funding_rate = read_bigint64le(buffer, offset, True)
        offset += 24
        quote_break_even_amount = read_bigint64le(buffer, offset, True)
        offset += 8
        quote_entry_amount = read_bigint64le(buffer, offset, True)
        offset += 8
        open_bids = read_bigint64le(buffer, offset, True)
        offset += 8
        open_asks = read_bigint64le(buffer, offset, True)
        offset += 8
        settled_pnl = read_bigint64le(buffer, offset, True)
        offset += 16
        last_base_asset_amount_per_lp = read_bigint64le(buffer, offset, True)
        offset += 8
        last_quote_asset_amount_per_lp = read_bigint64le(buffer, offset, True)
        offset += 8
        remainder_base_asset_amount = read_int32_le(buffer, offset, True)
        offset += 4
        market_index = read_uint16_le(buffer, offset)
        offset += 3
        per_lp_base = read_uint8(buffer, offset)
        offset += 1

        perp_positions.append(
            PerpPosition(
                last_cumulative_funding_rate,
                base_asset_amount,
                quote_asset_amount,
                quote_break_even_amount,
                quote_entry_amount,
                open_bids,
                open_asks,
                settled_pnl,
                lp_shares,
                last_base_asset_amount_per_lp,
                last_quote_asset_amount_per_lp,
                remainder_base_asset_amount,
                market_index,
                open_orders,
                per_lp_base,
            )
        )

    orders: List[Order] = []
    for _ in range(32):
        flags = [
            read_uint8(buffer, offset + 85),
            read_uint8(buffer, offset + 86),
            read_uint8(buffer, offset + 87),
        ]
        unpacked = unpack_order_flags(flags)
        if unpacked is None or not is_variant(unpacked["status"], "Open"):
            offset += ORDER_SIZE_BYTES
            continue

        slot = read_bigint64le(buffer, offset, False)
        price = read_bigint64le(buffer, offset + 8, False)
        base_asset_amount = read_bigint64le(buffer, offset + 16, False)
        base_asset_amount_filled = read_bigint64le(buffer, offset + 24, False)
        quote_asset_amount_filled = read_bigint64le(buffer, offset + 32, False)
        trigger_price = read_bigint64le(buffer, offset + 40, False)
        auction_start_price = read_bigint64le(buffer, offset + 48, True)
        auction_end_price = read_bigint64le(buffer, offset + 56, True)
        max_ts = read_bigint64le(buffer, offset + 64, True)
        order_offset = read_int32_le(buffer, offset + 72, True)
        order_id = read_int32_le(buffer, offset + 76, False)
        market_index = read_uint16_le(buffer, offset + 80)
        user_order_id = read_uint8(buffer, offset + 82)
        auction_duration = read_uint8(buffer, offset + 83)
        posted_slot_tail = read_uint8(buffer, offset + 84)
        trailing_price = read_bigint64le(buffer, offset + 88, False)
        callback_rate = read_bigint64le(buffer, offset + 96, False)
        oracle_sequence = read_bigint64le(buffer, offset + 104, False)
        trigger_activation_slot = read_bigint64le(buffer, offset + 112, False)
        bit_flags = unpacked["bit_flags"]
        offset += ORDER_SIZE_BYTES

        orders.append(
            Order(
                slot=slot,
                price=price,
                base_asset_amount=base_asset_amount,
                base_asset_amount_filled=base_asset_amount_filled,
                quote_asset_amount_filled=quote_asset_amount_filled,
                trigger_price=trigger_price,
                auction_start_price=auction_start_price,
                auction_end_price=auction_end_price,
                max_ts=max_ts,
                offset=order_offset,
                offset_type=unpacked["offset_type"],
                order_id=order_id,
                market_index=market_index,
                status=unpacked["status"],
                order_type=unpacked["order_type"],
                market_type=unpacked["market_type"],
                user_order_id=user_order_id,
                existing_position_direction=unpacked[
                    "existing_position_direction"
                ],
                direction=unpacked["direction"],
                reduce_only=unpacked["reduce_only"],
                post_only=unpacked["post_only"],
                immediate_or_cancel=unpacked["immediate_or_cancel"],
                trigger_condition=unpacked["trigger_condition"],
                auction_duration=auction_duration,
                bit_flags=bit_flags,
                posted_slot_tail=posted_slot_tail,
                trailing_price=trailing_price,
                callback_rate=callback_rate,
                oracle_sequence=oracle_sequence,
                trigger_activation_slot=trigger_activation_slot,
                padding=[0],
            )
        )

    last_add_perp_lp_shares_ts = read_bigint64le(buffer, offset, signed=True)
    offset += 8

    total_deposits = read_bigint64le(buffer, offset, signed=False)
    offset += 8

    total_withdraws = read_bigint64le(buffer, offset, signed=False)
    offset += 8

    total_social_loss = read_bigint64le(buffer, offset, signed=False)
    offset += 8

    settled_perp_pnl = read_bigint64le(buffer, offset, signed=True)
    offset += 8

    cumulative_spot_fees = read_bigint64le(buffer, offset, signed=True)
    offset += 8

    cumulative_perp_funding = read_bigint64le(buffer, offset, signed=True)
    offset += 8

    liquidation_margin_freed = read_bigint64le(buffer, offset, signed=False)
    offset += 8

    last_active_slot = read_bigint64le(buffer, offset, signed=False)
    offset += 8

    next_order_id = read_int32_le(buffer, offset, False)
    offset += 4

    max_margin_ratio = read_int32_le(buffer, offset, False)
    offset += 4

    next_liquidation_id = read_uint16_le(buffer, offset)
    offset += 2

    sub_account_id = read_uint16_le(buffer, offset)
    offset += 2

    status = read_uint8(buffer, offset)
    offset += 1

    idle = read_uint8(buffer, offset) == 1
    offset += 1

    open_orders = read_uint8(buffer, offset)
    offset += 1

    has_open_order = read_uint8(buffer, offset) == 1
    offset += 1

    open_auctions = read_uint8(buffer, offset)
    offset += 1

    has_open_auction = read_uint8(buffer, offset) == 1
    offset += 1

    pool_id = read_uint8(buffer, offset)
    offset += 1

    # Packed User.flags (PACKING_PLAN §3): bit 0 = margin_trading_enabled,
    # bits 1-2 = margin_mode.
    flags = read_uint8(buffer, offset)
    offset += 1

    is_margin_trading_enabled = (flags & 0b0000_0001) != 0

    margin_mode: MarginMode
    margin_mode_num = (flags & 0b0000_0110) >> 1
    if margin_mode_num == 0:
        margin_mode = MarginMode.Default()
    elif margin_mode_num == 1:
        margin_mode = MarginMode.HighLeverage()
    elif margin_mode_num == 2:
        margin_mode = MarginMode.HighLeverageMaintenance()
    else:
        raise ValueError(
            f"unknown margin_mode discriminant {margin_mode_num} "
            f"(User.flags=0x{flags:02x}); on-chain MarginMode::try_from "
            f"rejects this value — account data corrupted"
        )

    last_fuel_bonus_update_ts = read_int32_le(buffer, offset, signed=False)
    offset += 4

    user_account_padding = []

    return UserAccount(
        authority,
        delegate,
        name,
        spot_positions,
        perp_positions,
        orders,
        last_add_perp_lp_shares_ts,
        total_deposits,
        total_withdraws,
        total_social_loss,
        settled_perp_pnl,
        cumulative_spot_fees,
        cumulative_perp_funding,
        liquidation_margin_freed,
        last_active_slot,
        next_order_id,
        max_margin_ratio,
        next_liquidation_id,
        sub_account_id,
        status,
        is_margin_trading_enabled,
        idle,
        open_orders,
        has_open_order,
        open_auctions,
        has_open_auction,
        margin_mode,
        pool_id,
        last_fuel_bonus_update_ts,
        user_account_padding,
    )
