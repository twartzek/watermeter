"""
Tests for rolloverCarryDetector() (early carry of the last digit wheel) and
for maxFlowDetector() leaving decreases to negativeDeltaDetector().

The cases are taken from real readings on the Pi (see outlierDetection.py).
"""
from datetime import datetime, timedelta

import pytest


def seed(db, value, minutes_ago=15):
    db.Reading.create(
        time=datetime.now() - timedelta(minutes=minutes_ago),
        totalconsumption=value,
        filtered=value,
        imageName="dummy.jpg",
    )


class TestRolloverCarryDetector:
    def test_early_carry_is_moved_back(self, outlier_detector, db_module):
        # 2026-12-08: wheel half-turned from 7 to 8, read as 8, needle on 9.
        seed(db_module, 117.9446, minutes_ago=90)
        assert outlier_detector.rolloverCarryDetector(118.9669) == pytest.approx(117.9669)

    def test_early_carry_with_previous_fraction_above_point_eight(self, outlier_detector, db_module):
        # 2026-11-17: 108.8904 -> 109.9281 (true 108.9281).
        seed(db_module, 108.8904)
        assert outlier_detector.rolloverCarryDetector(109.9281) == pytest.approx(108.9281)

    def test_real_carry_after_needle_wrapped_is_kept(self, outlier_detector, db_module):
        seed(db_module, 117.9823)
        assert outlier_detector.rolloverCarryDetector(118.0823) == 118.0823

    def test_jump_with_fraction_below_point_nine_is_kept(self, outlier_detector, db_module):
        # 2026-10-09: 95.846 -> 96.856 was CORRECT (followed by 97.09), the
        # previous reading was the wrong one. Must not be touched.
        seed(db_module, 95.846)
        assert outlier_detector.rolloverCarryDetector(96.856) == 96.856

    def test_same_integer_is_kept(self, outlier_detector, db_module):
        seed(db_module, 117.9446)
        assert outlier_detector.rolloverCarryDetector(117.9669) == 117.9669

    def test_previous_fraction_too_low_is_kept(self, outlier_detector, db_module):
        seed(db_module, 117.5)
        assert outlier_detector.rolloverCarryDetector(118.95) == 118.95

    def test_fraction_going_down_is_kept(self, outlier_detector, db_module):
        seed(db_module, 117.98)
        assert outlier_detector.rolloverCarryDetector(118.92) == 118.92

    def test_long_gap_is_kept(self, outlier_detector, db_module):
        seed(db_module, 117.9446, minutes_ago=outlier_detector.ROLLOVER_MAX_GAP_MINUTES + 10)
        assert outlier_detector.rolloverCarryDetector(118.9669) == 118.9669

    def test_empty_database(self, outlier_detector):
        assert outlier_detector.rolloverCarryDetector(118.9669) == 118.9669


class TestEarlyCarryOverSeveralWheels:
    @pytest.mark.parametrize("raw", [129.96, 110.96, 120.96])
    def test_tens_and_units_wheel(self, outlier_detector, db_module, raw):
        seed(db_module, 119.95)
        assert outlier_detector.rolloverCarryDetector(raw) == pytest.approx(119.96)

    @pytest.mark.parametrize("raw", [100.96, 109.96, 190.96, 200.96, 209.96, 290.96, 299.96])
    def test_three_wheels(self, outlier_detector, db_module, raw):
        seed(db_module, 199.95)
        assert outlier_detector.rolloverCarryDetector(raw) == pytest.approx(199.96)

    def test_new_digit_count(self, outlier_detector, db_module):
        # 99 -> 100: the hundreds wheel shows 0 or 1.
        seed(db_module, 99.95)
        assert outlier_detector.rolloverCarryDetector(109.96) == pytest.approx(99.96)
        assert outlier_detector.rolloverCarryDetector(90.96) == pytest.approx(99.96)

    def test_reading_outside_the_carry_variants_is_kept(self, outlier_detector, db_module):
        # 139 is not a mix of 119 and 120 -- some other misread, left to the
        # other filters.
        seed(db_module, 119.95)
        assert outlier_detector.rolloverCarryDetector(139.96) == 139.96

    def test_real_tens_carry_after_needle_wrapped_is_kept(self, outlier_detector, db_module):
        # 2026-11-19: 109.9299 -> 110.0838, correct.
        seed(db_module, 109.9299)
        assert outlier_detector.rolloverCarryDetector(110.0838) == 110.0838

    def test_carry_readings(self, outlier_detector):
        assert outlier_detector._earlyCarryReadings(117) == {117, 118}
        assert outlier_detector._earlyCarryReadings(119) == {110, 119, 120, 129}
        assert outlier_detector._earlyCarryReadings(99) == {0, 9, 90, 99, 100, 109, 190, 199}


class TestMaxFlowDetectorOnlyChecksIncreases:
    def test_decrease_is_passed_through(self, outlier_detector, db_module):
        # 2026-12-08 17:15: correct 118.0823 after the false 118.9822 --
        # must not count towards a "sustained high flow" warning.
        seed(db_module, 118.9822)
        assert outlier_detector.maxFlowDetector(118.0823) == 118.0823
        assert outlier_detector.getKeyValueStoreValue(
            outlier_detector.MAXFLOW_PENDING_KEY, default=""
        ) == ""

    def test_repeated_decreases_raise_no_warning(self, outlier_detector, db_module):
        seed(db_module, 118.9669)
        for value in (118.0823, 118.0893, 118.0939, 118.0939):
            outlier_detector.maxFlowDetector(value)
        assert list(db_module.Notification.select()) == []

    def test_large_increase_is_still_clamped(self, outlier_detector, db_module):
        seed(db_module, 117.9446)
        assert outlier_detector.maxFlowDetector(118.9669) == pytest.approx(117.9446)


def seed_history(db, value, minutes_ago=15, n=12):
    # enough readings for _learnExpectedBoxCount: 4 needles, 5 digits
    for i in range(n):
        db.Reading.create(
            time=datetime.now() - timedelta(minutes=minutes_ago + 15 * (n - 1 - i)),
            totalconsumption=value,
            filtered=value,
            imageName="dummy.jpg",
            nNeedlesDetected=4,
            nDigitsDetected=5,
        )


class TestStillMeterAfterLongGap:
    def test_carry_is_undone_after_a_quiet_night(self, outlier_detector, db_module):
        seed(db_module, 118.9569, minutes_ago=7 * 60)
        assert outlier_detector.rolloverCarryDetector(119.9569) == pytest.approx(118.9569)

    def test_long_gap_with_consumption_is_kept(self, outlier_detector, db_module):
        seed(db_module, 118.90, minutes_ago=7 * 60)
        assert outlier_detector.rolloverCarryDetector(119.95) == 119.95


class TestFillHalfTurnedLastDigit:
    def test_missing_last_digit_during_carry_is_filled(self, outlier_detector, db_module):
        # 2026-12-10/11: "0 0 1 1" + needles 9569, last valid 118.9446.
        seed_history(db_module, 118.9446)
        assert outlier_detector.fillHalfTurnedLastDigit([0, 0, 1, 1], 0.9569, 4) == pytest.approx(118.9569)

    def test_quiet_night_longer_than_the_gap_limit(self, outlier_detector, db_module):
        seed_history(db_module, 118.9569, minutes_ago=7 * 60)
        assert outlier_detector.fillHalfTurnedLastDigit([0, 0, 1, 1], 0.9569, 4) == pytest.approx(118.9569)

    def test_tens_carry_with_missing_units_digit(self, outlier_detector, db_module):
        # 119 -> 120: tens already read as 2, units wheel not detected.
        seed_history(db_module, 119.95)
        assert outlier_detector.fillHalfTurnedLastDigit([0, 0, 1, 2], 0.96, 4) == pytest.approx(119.96)

    def test_needle_not_on_nine_keeps_discarding(self, outlier_detector, db_module):
        seed_history(db_module, 118.5)
        assert outlier_detector.fillHalfTurnedLastDigit([0, 0, 1, 1], 0.52, 4) is None

    def test_other_digit_missing_keeps_discarding(self, outlier_detector, db_module):
        # "0 0 1 8": a 1 is missing, not the last digit.
        seed_history(db_module, 118.9446)
        assert outlier_detector.fillHalfTurnedLastDigit([0, 0, 1, 8], 0.9569, 4) is None

    def test_missing_needle_keeps_discarding(self, outlier_detector, db_module):
        seed_history(db_module, 118.9446)
        assert outlier_detector.fillHalfTurnedLastDigit([0, 0, 1, 1], 0.9569, 3) is None

    def test_two_digits_missing_keeps_discarding(self, outlier_detector, db_module):
        seed_history(db_module, 118.9446)
        assert outlier_detector.fillHalfTurnedLastDigit([0, 1, 1], 0.9569, 4) is None

    def test_without_history_keeps_discarding(self, outlier_detector, db_module):
        assert outlier_detector.fillHalfTurnedLastDigit([0, 0, 1, 1], 0.9569, 4) is None
