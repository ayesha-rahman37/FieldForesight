from app.routes.daily_actions import DailyAction
from app.routes.public_updates import parse_dae_news


def test_dae_current_archive_date_and_official_link():
    official = '/pages/news/field-update'
    row = (
        '<tr><td>1</td><td>hidden title</td><td>5/8/2025</td>'
        '<td>Field update</td><td></td><td></td><td>০৮-০৫-২০২৫</td>'
        f'<td><a href="{official}">View</a></td></tr>'
    )
    rejected = row.replace(official, 'https://example.com/pages/news/field-update')
    rows = parse_dae_news(row + rejected + row)
    assert len(rows) == 1
    assert rows[0]['date'] == '2025-05-08'
    assert rows[0]['url'] == 'https://dae.gov.bd' + official


def test_daily_action_serialization_keeps_guidance_section():
    advice = DailyAction(id='stage-note', section='good_to_know')
    assert advice.model_dump()['section'] == 'good_to_know'
