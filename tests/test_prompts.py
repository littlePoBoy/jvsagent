"""系统提示词动态日期测试。"""

from datetime import date

from app.agent.prompts import SYSTEM_PROMPT, render_system_prompt


def test_render_system_prompt_appends_current_date_only():
    rendered = render_system_prompt(SYSTEM_PROMPT, current_date=date(2026, 10, 16))

    assert rendered.startswith(SYSTEM_PROMPT)
    assert "当前日期：2026-10-16" in rendered
    assert "2026-10-16 " not in rendered


def test_render_system_prompt_explains_relative_date_resolution():
    rendered = render_system_prompt(SYSTEM_PROMPT, current_date=date(2026, 10, 16))

    assert "昨天、昨晚、今天、明天" in rendered
    assert "禁止猜测日期" in rendered
