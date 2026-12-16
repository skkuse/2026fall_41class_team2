from skkey.api.services.cards import drop_same_title, title_key
from skkey.contracts.agent import EventRef


def ref(event_id: int, title: str, sim: float) -> EventRef:
    return EventRef(event_id=event_id, kind="lecture", title=title, similarity=sim)


def test_title_key_ignores_prefix_spaces_and_symbols() -> None:
    assert title_key("[AX SW특강] 생성형 AI의 이해와 실전 활용법") == title_key(
        "생성형 AI의 이해와  실전 활용법!"
    )
    assert title_key("글로벌 IT 전문가와 킹고인의 만남 #84") != title_key(
        "글로벌 IT 전문가와 킹고인의 만남 #85"
    )


def test_same_title_cards_keep_only_the_higher_ranked() -> None:
    refs = [
        ref(1, "[SW중심대학] AI 특강 안내", 0.9),
        ref(2, "AI 특강", 0.8),
        ref(3, "AI 특강 안내", 0.7),
        ref(4, "보안 세미나", 0.6),
    ]
    assert [r.event_id for r in drop_same_title(refs)] == [1, 2, 4]
