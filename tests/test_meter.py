"""Tests for register batching and decoding."""
from __future__ import annotations

import pytest

from custom_components.inepro_metering.const import (
    MAX_READ_COUNT,
    MODEL_PRO380,
    TYPE_HEX32,
    TYPE_UINT16,
    Register,
)
from custom_components.inepro_metering.meter import build_blocks, decode

from .conftest import float_words


def test_pro380_poll_blocks() -> None:
    """Instantaneous and energy registers are read in one request each."""
    blocks = build_blocks(MODEL_PRO380.poll_registers)
    assert [(start, count) for start, count, _ in blocks] == [
        (0x5002, 0x30),  # 0x500A (PRO1 only) is read along and ignored
        (0x6000, 0x4B),  # up to the resettable counter 0x6049
    ]


def test_info_block_is_contiguous() -> None:
    blocks = build_blocks(MODEL_PRO380.info_registers)
    assert [(start, count) for start, count, _ in blocks] == [(0x4000, 0x0B)]


def test_blocks_bridge_small_gap_only() -> None:
    regs = [Register("a", 0x10), Register("b", 0x14), Register("c", 0x19)]
    blocks = build_blocks(regs)
    # 0x12-0x13 is bridged; 0x16-0x18 (3 registers) starts a new block
    assert [(s, c, [r.key for r in rs]) for s, c, rs in blocks] == [
        (0x10, 6, ["a", "b"]),
        (0x19, 2, ["c"]),
    ]


def test_blocks_split_on_gap_and_limit() -> None:
    regs = [Register(f"r{i}", 0x100 + 2 * i) for i in range(MAX_READ_COUNT)]
    regs.append(Register("far", 0x900))
    blocks = build_blocks(regs)
    assert [(s, c) for s, c, _ in blocks] == [
        (0x100, MAX_READ_COUNT),
        (0x100 + MAX_READ_COUNT, MAX_READ_COUNT),
        (0x900, 2),
    ]


def test_decode_float() -> None:
    assert decode(Register("x", 0), list(float_words(230.5))) == pytest.approx(230.5)


def test_decode_nan_is_none() -> None:
    assert decode(Register("x", 0), [0x7FC0, 0x0000]) is None


def test_decode_uint16_and_hex() -> None:
    assert decode(Register("x", 0, TYPE_UINT16), [9600]) == 9600
    assert decode(Register("x", 0, TYPE_HEX32), [0x2112, 0x3456]) == "21123456"


def test_decode_unknown_type() -> None:
    with pytest.raises(ValueError):
        decode(Register("x", 0, "bogus"), [0])


def test_decode_float_drops_float32_noise() -> None:
    assert decode(Register("x", 0), list(float_words(0.805))) == 0.805
    assert decode(Register("x", 0), list(float_words(12345.67))) == 12345.67
