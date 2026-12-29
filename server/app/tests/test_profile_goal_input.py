import pytest
from pydantic import ValidationError

from app.schemas.account import ProfileUpdate


@pytest.mark.parametrize("value", [True, False, 0, -1, 1441, 1.5])
def test_invalid_profile_goal(value):
    with pytest.raises(ValidationError):
        ProfileUpdate.model_validate({"daily_goal_min": value})


@pytest.mark.parametrize("value, expected", [(1, 1), ("95", 95), (1440, 1440), (None, None)])
def test_profile_goal_compatibility(value, expected):
    assert ProfileUpdate.model_validate({"daily_goal_min": value}).daily_goal_min == expected
