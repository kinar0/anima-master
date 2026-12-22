from __future__ import annotations

import sys
from pathlib import Path

import pytest

PLUGIN_DIR = Path(__file__).resolve().parents[1]
if str(PLUGIN_DIR) not in sys.path:
    sys.path.insert(0, str(PLUGIN_DIR))

from prompt_builder import build_final_prompt  # noqa: E402
from tag_cleaner import (  # noqa: E402
    clean_content_tags,
    display_tag_text,
    join_prompt_parts,
    split_tags,
)


def _config() -> dict:
    return {
        "chiyo_preset_enabled": False,
        "fixed_characters": [
            "测试角色=1girl, solo, white hair, blue eyes, fox girl, fox ears,"
        ],
        "quality_prefix": "masterpiece, best quality,",
        "default_artist_tags": "@configured artist,",
        "style_tags": "",
    }


def test_fixed_character_content_keeps_only_non_identity_details() -> None:
    result = build_final_prompt(
        user_prompt="测试角色挥手",
        llm_content=(
            "masterpiece, best quality, @llm artist, white hair, blue eyes, "
            "loli, fox girl, fox ears, cute, kawaii, white dress, lace trim, "
            "waving, 2girls, crowd"
        ),
        config=_config(),
    )

    assert result.content_tags == "cute, kawaii, white dress, lace trim, waving"
    assert "@configured artist" in result.final_prompt
    assert "@llm artist" not in result.final_prompt


def test_explicit_multi_character_request_keeps_multi_character_tags() -> None:
    result = build_final_prompt(
        user_prompt="测试角色和另一人，双人构图",
        llm_content="2girls, multiple girls, holding hands, white dress",
        config=_config(),
    )

    assert "2girls" in result.content_tags
    assert "multiple girls" in result.content_tags
    assert "holding hands" in result.content_tags


def test_single_character_cleaning_drops_futa_pair_tags_but_keeps_futanari() -> None:
    result = build_final_prompt(
        user_prompt="单角色",
        llm_content=(
            "2girls, futa with female, futanari, silver hair, standing"
        ),
        config=_config(),
    )

    # A futa pair tag is a two-person relationship anchor and must not leak
    # into a single-character stream; a lone `futanari` identity stays.
    assert "futa with female" not in result.content_tags
    assert "2girls" not in result.content_tags
    assert "futanari" in result.content_tags
    assert "silver hair" in result.content_tags


def test_multi_character_cleaning_keeps_futa_pair_tags() -> None:
    result = build_final_prompt(
        user_prompt="一名扶她和一名女性，双人",
        llm_content="futa with female, 2girls, silver hair, black hair",
        config=_config(),
    )

    assert "futa with female" in result.content_tags
    assert "2girls" in result.content_tags


def test_content_cleaning_uses_default_content_tag_limit() -> None:
    tags = ", ".join(f"visual detail {index}" for index in range(150))

    result = build_final_prompt(
        user_prompt="上限测试",
        llm_content=tags,
        config=_config(),
    )

    assert len(result.content_tags.split(", ")) == 65
    assert len(result.final_prompt.split(", ")) == 68
    assert "@configured artist" in result.final_prompt


def test_content_tag_limit_can_be_configured() -> None:
    tags = ", ".join(f"visual detail {index}" for index in range(20))
    config = _config()
    config["prompt_builder_max_content_tags"] = 12

    result = build_final_prompt(
        user_prompt="自定义上限测试",
        llm_content=tags,
        config=config,
    )

    assert len(result.content_tags.split(", ")) == 12


def test_nltags_is_appended_after_cleaned_tags_without_tag_processing() -> None:
    result = build_final_prompt(
        user_prompt="single girl",
        llm_content="1girl, standing",
        config=_config(),
        nltags=(
            "The girl gently gathers her hair with one hand while looking back, "
            "her skirt catching the light."
        ),
    )

    assert result.content_tags == "1girl, standing"
    assert result.final_prompt.endswith(
        ", Nltags: The girl gently gathers her hair with one hand while looking back, "
        "her skirt catching the light."
    )
    assert result.final_prompt.count("Nltags:") == 1


def test_structured_sections_keep_seven_block_order_and_hard_tags() -> None:
    config = _config()
    config["prompt_builder_max_content_tags"] = 1
    result = build_final_prompt(
        user_prompt="structured request",
        llm_content="full_body, white_background",
        config=config,
        required_count_tags=("1girl", "solo"),
        required_core_tags=("togawa_sakiko", "bang_dream!", "blue_hair"),
        structured_character_tags=("togawa_sakiko",),
        structured_copyright_tags=("bang_dream!",),
        structured_identity_blocks=("togawa_sakiko has blue_hair",),
        structured_detail_blocks=("togawa_sakiko wears black_pantyhose",),
        structured_tag_tags=("blue_hair", "black_pantyhose"),
        preserve_structured_order=True,
        nltags="togawa_sakiko stands against a white wall.",
    )

    assert result.final_prompt.splitlines() == [
        "masterpiece, best quality, 1girl, solo,",
        "togawa_sakiko,",
        "bang_dream!, @configured artist,",
        "togawa_sakiko has blue_hair,",
        "togawa_sakiko wears black_pantyhose,",
        "blue_hair, black_pantyhose, full_body, white_background,",
        "Nltags: togawa_sakiko stands against a white wall.",
    ]
    assert result.final_prompt.count("blue_hair") == 2
    assert result.final_prompt.count("black_pantyhose") == 2
    assert result.final_prompt.count("Nltags:") == 1
    assert "has blue hair" not in result.final_prompt.split("Nltags:", 1)[1]


def test_trusted_structured_tags_are_not_reinterpreted_or_truncated() -> None:
    rich_tags = (
        "skirt_lift",
        "shirt_tug",
        "landscape",
        "rainbow",
        "fireplace",
        "top-down_view",
        "bow_and_arrow",
        "elbow_grab",
        "red_hair_ornament",
        "blue_eyes_symbol",
        *(f"useful_visual_detail_{index}" for index in range(70)),
    )
    result = build_final_prompt(
        user_prompt="structured request",
        llm_content=", ".join(rich_tags),
        config={**_config(), "prompt_builder_max_content_tags": 8},
        required_count_tags=("2girls",),
        structured_character_tags=("chihaya_anon", "togawa_sakiko"),
        structured_identity_blocks=(
            "chihaya_anon has pink hair and grey eyes",
            "togawa_sakiko has blue hair and yellow eyes",
        ),
        structured_detail_blocks=(
            "chihaya_anon lifts her skirt while smiling",
            "togawa_sakiko grabs her elbow and looks surprised",
        ),
        preserve_structured_order=True,
        nltags=(
            "Wind moves their hair while chihaya anon and togawa sakiko "
            "laugh together beside the fireplace."
        ),
    )

    normalized = result.final_prompt.lower().replace("_", " ")
    assert all(tag.replace("_", " ") in normalized for tag in rich_tags)
    assert "wind moves their hair" in normalized
    assert len(result.content_tags.split(", ")) == len(rich_tags)


def test_structured_tags_do_not_drop_appearance_or_pose_categories() -> None:
    result = build_final_prompt(
        user_prompt="structured request",
        llm_content=(
            "blue_hair, yellow_eyes, long_hair, animal_ears, tail, "
            "sitting, lying, hugging"
        ),
        config=_config(),
        required_count_tags=("1girl", "solo"),
        required_core_tags=("togawa_sakiko",),
        structured_character_tags=("togawa_sakiko",),
        structured_identity_blocks=("togawa_sakiko has blue hair",),
        structured_detail_blocks=("togawa_sakiko is sitting and hugging a friend",),
        preserve_structured_order=True,
    )

    content_tags = result.content_tags.replace("_", " ")
    for tag in (
        "blue hair",
        "yellow eyes",
        "long hair",
        "animal ears",
        "tail",
        "sitting",
        "lying",
        "hugging",
    ):
        assert tag in content_tags


def test_existing_hard_tags_and_nltags_prevent_chinese_fallback() -> None:
    result = build_final_prompt(
        user_prompt="无角色, 只有两只踮起的黑丝足底",
        llm_content="",
        config=_config(),
        required_core_tags=("black_pantyhose", "thighhighs"),
        nltags="exactly two feet visible. bottom of the feet / soles.",
    )

    assert "black_pantyhose" in result.final_prompt
    assert "Nltags: exactly two feet visible" in result.final_prompt
    assert "无角色" not in result.final_prompt


def test_final_prompt_preserves_danbooru_word_separators() -> None:
    result = build_final_prompt(
        user_prompt="character",
        llm_content="hair_ornament, black_dress",
        config=_config(),
        required_core_tags=("togawa_sakiko_(bang_dream!)",),
        nltags="togawa_sakiko wears a black_dress.",
    )

    assert "_" in result.final_prompt
    assert "togawa_sakiko_(bang_dream!)" in result.final_prompt
    assert "hair_ornament" in result.final_prompt
    assert "black_dress" in result.final_prompt


def test_final_prompt_does_not_add_backslashes_to_danbooru_names() -> None:
    result = build_final_prompt(
        user_prompt="character",
        llm_content="standing",
        config=_config(),
        required_core_tags=("s:p_little_knight", "character_(series)"),
    )

    assert "s:p_little_knight" in result.final_prompt
    assert "character_(series)" in result.final_prompt


def test_display_preserves_existing_backslashes_and_weights() -> None:
    assert display_tag_text(r"s\:p_little_knight") == r"s\:p_little_knight"
    assert display_tag_text("(watercolor:2)") == "(watercolor:2)"
    assert display_tag_text("(s:p_little_knight:1.2)") == (
        "(s:p_little_knight:1.2)"
    )
    assert display_tag_text(
        "chihaya_anon has (flat_chest:1.4) and grey_eyes"
    ) == "chihaya_anon has (flat_chest:1.4) and grey_eyes"
    assert display_tag_text("(yd_(orange_maru):1.1)") == "(yd_(orange_maru):1.1)"
    assert display_tag_text("(sho_(sho_lwlw):0.95)") == "(sho_(sho_lwlw):0.95)"


@pytest.mark.parametrize("structured", [False, True])
def test_all_prompt_sections_and_nai_artist_restore_do_not_add_backslashes(structured):
    from nai_character_mode import preserve_nai_global_artist_tags

    artists = "@alpha (scope), @beta[variant], artist:gamma (scope), (delta:1.2)"
    config = _config()
    config.update(artist_presets=[f"plain={artists}"], active_artist_preset="plain")
    result = build_final_prompt(
        user_prompt="a girl", llm_content="standing, [detail]",
        config=config, required_core_tags=("s:p_knight", "character_(series)"),
        structured_character_tags=("s:p_knight", "character_(series)"),
        structured_identity_blocks=("character has [feature] (visible)",),
        structured_detail_blocks=("character holds object:blue",),
        narrative_blocks=("object [label] (nearby)",),
        nltags="character: [detail] (visible)", preserve_structured_order=structured,
    )
    assert "\\" not in result.final_prompt
    assert "@alpha (scope)" in result.final_prompt
    assert "@beta[variant]" in result.final_prompt
    assert "(delta:1.2)" in result.final_prompt
    restored = preserve_nai_global_artist_tags("1girl, white background", artists)
    assert "\\" not in restored
    assert "@alpha (scope)" in restored
    assert preserve_nai_global_artist_tags(restored, artists).count("@alpha (scope)") == 2


def test_nai_numeric_artist_weights_survive_final_assembly() -> None:
    artists = (
        "1.2::artist:banpai akira ::, 0.6::artist:chen_bin ::, "
        "0.5::artist:onineko::, 0.4:: artist:fukai ryosuke::, "
        "0.5::artist:kyokucho ::, 0.2::artist:ke-ta::, "
        "year 2025, year 2026, -0.5:: lips::"
    )
    config = _config()
    config.update({"active_artist_preset": "naipaint", "artist_presets": [f"naipaint={artists}"]})

    result = build_final_prompt(user_prompt="a girl", llm_content="1girl", config=config)

    assert artists in result.final_prompt
    assert r"\:\:" not in result.final_prompt


@pytest.mark.parametrize("artists", [
    "1.2::artist:alpha, artist:beta::, year 2026",
    "<artist> 0.6::artist:alpha_(scope)::, 1.2::artist:beta:: </artist>, "
    "<style> -2::yellow themed, orange themed::, "
    "8::best quality, absurdres, very aesthetic:: </style>",
    "<artists>0.7::artist:alpha::, 1.2::artist:beta (scope)::</artists>, "
    "<styles>dynamic angle, -2::upscaled, blurry::</styles>",
    "0.8::artist:alpha:: 0.6::artist:beta ::, -0.5::lips::",
    ".5::artist:alpha, artist:beta::, +.25::flat color::, -2.::blur::",
    "2::artist:alpha, .5::artist:beta, artist:gamma::, artist:delta::",
])
@pytest.mark.parametrize("structured", [False, True])
def test_nai_numeric_scopes_survive_all_final_assembly_modes(artists, structured):
    config = _config()
    config.update(artist_presets=[f"nai={artists}"], active_artist_preset="nai")
    result = build_final_prompt(
        user_prompt="a girl", llm_content="1girl, standing", config=config,
        preserve_structured_order=structured,
    )
    assert artists in result.final_prompt
    assert join_prompt_parts([artists]) == artists
    assert join_prompt_parts([join_prompt_parts([artists])]) == artists
    assert r"\:\:" not in result.final_prompt


def test_nai_scope_preserves_internal_delimiters_and_duplicates():
    group = "-1.3::simple illustration, flat color, flat color::"
    assert split_tags(f"{group}, flat color") == [group, "flat color"]
    assert join_prompt_parts([group, "flat color"]) == f"{group}, flat color"
    assert display_tag_text(f"s:p_knight {group} character_(series)") == (
        f"s:p_knight {group} character_(series)"
    )
    assert split_tags("Tags: standing:, sitting：") == ["standing:", "sitting："]
    assert display_tag_text(r"1.2\:\:literal") == r"1.2\:\:literal"


def test_weighted_parenthesized_artist_preset_survives_final_assembly() -> None:
    config = _config()
    config.update({
        "active_artist_preset": "naisoft",
        "artist_presets": ["naisoft=(yd_(orange_maru):1.1), (sho_(sho_lwlw):0.95)"],
    })
    result = build_final_prompt(user_prompt="a girl", llm_content="1girl", config=config)
    assert "(yd_(orange_maru):1.1)" in result.final_prompt
    assert "(sho_(sho_lwlw):0.95)" in result.final_prompt


def test_structured_identity_keeps_embedded_anima_weight_syntax() -> None:
    result = build_final_prompt(
        user_prompt="structured request",
        llm_content="standing",
        config=_config(),
        required_count_tags=("1girl", "solo"),
        structured_character_tags=("chihaya_anon",),
        structured_identity_blocks=(
            "chihaya_anon has pink_hair, grey_eyes, (flat_chest:1.4)",
        ),
        preserve_structured_order=True,
    )

    assert "(flat_chest:1.4)" in result.final_prompt
    assert r"\(flat chest\:1.4\)" not in result.final_prompt


def test_raw_mode_does_not_apply_content_tag_limit() -> None:
    tags = ", ".join(f"raw detail {index}" for index in range(120))

    result = build_final_prompt(
        user_prompt=f"raw {tags}",
        llm_content="ignored",
        config=_config(),
    )

    assert result.raw_mode is True
    assert len(result.content_tags.split(", ")) == 120


def test_content_cleaner_keeps_synonyms_without_spelling_rewrites() -> None:
    cleaned = clean_content_tags(
        "{{holding sword}}, Point a sword at the audience, looking away, "
        "looking at viewer, nude, naked, topless, bottomless, holding nothing, "
        "mist, morning mist, pear blossoms, punis, sheer fabric, "
        "translucent fabric",
        strip_character_tags=False,
    )

    assert "Point a sword at the audience" in cleaned
    assert "holding sword" in cleaned
    assert "looking away" in cleaned
    assert "looking at viewer" in cleaned
    assert "nude" in cleaned
    assert "naked" in cleaned
    assert "topless" in cleaned
    assert "bottomless" in cleaned
    assert "holding nothing" not in cleaned
    assert "morning mist" in cleaned
    assert ", mist," in f", {cleaned},"
    assert "pear blossoms" in cleaned
    assert "punis" in cleaned
    assert "sheer fabric" in cleaned
    assert "translucent fabric" in cleaned


def test_english_conjunction_is_not_rewritten_in_tag_fragment() -> None:
    result = build_final_prompt(
        user_prompt="测试角色",
        llm_content="and large breasts, full body",
        config=_config(),
    )

    assert "and large breasts" in result.final_prompt
    assert "large breasts, full body" in result.final_prompt


def test_specific_clothing_tags_do_not_delete_generic_roots() -> None:
    cleaned = clean_content_tags(
        "shirt, grey shirt, skirt, pleated skirt, thighhighs, black thighhighs",
        strip_character_tags=False,
    )

    assert cleaned == "shirt, grey shirt, skirt, pleated skirt, thighhighs, black thighhighs"


def test_underscore_and_space_spellings_and_duplicates_are_preserved() -> None:
    assert join_prompt_parts(["black_thighhighs, black thighhighs"]) == (
        "black_thighhighs, black thighhighs"
    )


def test_action_or_accessory_suffix_does_not_replace_garment_root() -> None:
    cleaned = clean_content_tags(
        "dress, dress bow, skirt, skirt lift, shirt, shirt tug",
        strip_character_tags=False,
    )

    assert cleaned == "dress, dress bow, skirt, skirt lift, shirt, shirt tug"


def test_scoped_core_filter_handles_copyright_punctuation() -> None:
    cleaned = clean_content_tags(
        "oblivionis_(bang_dream!), wrong_variant_(bang_dream!), "
        "another wrong (bang dream!), black dress",
        strip_character_tags=False,
        protected_core_tags=("oblivionis_(bang_dream!)",),
    )

    assert cleaned == "oblivionis_(bang_dream!), black dress"


def test_markdown_fence_language_does_not_become_a_tag() -> None:
    cleaned = clean_content_tags(
        "```danbooru\nblack_dress, red_bow\n```",
        strip_character_tags=False,
    )

    assert cleaned == "black_dress, red_bow"


def test_all_structured_count_tags_bypass_content_cleaning() -> None:
    examples = (
        ("1girl", "solo"),
        ("1girl", "1boy"),
        ("2girls", "yuri"),
        ("3girls", "multiple girls"),
    )
    for count_tags in examples:
        result = build_final_prompt(
            user_prompt="character",
            llm_content=", ".join((*count_tags, "standing")),
            config=_config(),
            required_count_tags=count_tags,
            required_core_tags=("togawa_sakiko_(bang_dream!)",),
        )

        assert result.required_count_tags == count_tags
        final_head = result.final_prompt.split("togawa_sakiko", 1)[0]
        assert all(tag.replace("_", " ") in final_head for tag in count_tags)


def test_content_cleaner_removes_viewer_gaze_when_eyes_are_closed() -> None:
    cleaned = clean_content_tags(
        "looking up at viewer, singing, closed eyes, gentle smile",
        strip_character_tags=False,
    )

    assert "looking up at viewer" not in cleaned
    assert cleaned == "singing, closed eyes, gentle smile"


def test_fixed_character_cleaning_preserves_explicit_hair_details() -> None:
    cleaned = clean_content_tags(
        "white hair, blue eyes, fox girl, lotus hair ornament, floating hair, "
        "braid, pubic hair",
        strip_character_tags=True,
    )

    assert cleaned == "lotus hair ornament, floating hair, braid, pubic hair"


def test_content_cleaner_preserves_synonyms_and_distinct_light_roles() -> (
    None
):
    cleaned = clean_content_tags(
        "light rays, sunbeams, glowing, illuminated, bright, luminous, radiant, "
        "backlighting, rim lighting, cast shadows, floating particles, "
        "light particles, flowing dress, dress flowing, embroidered hem",
        strip_character_tags=False,
    )

    assert cleaned == (
        "light rays, sunbeams, glowing, illuminated, bright, luminous, radiant, "
        "backlighting, rim lighting, cast shadows, floating particles, "
        "light particles, flowing dress, dress flowing, embroidered hem"
    )
