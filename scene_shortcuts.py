"""Opt-in QQ wardrobe abbreviations and per-person NAI composition guides."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

try:
    from .prompt_background import framing_hidden_outfit_slots
except ImportError:
    from prompt_background import framing_hidden_outfit_slots


@dataclass(frozen=True)
class Costume:
    aliases: tuple[str, ...]
    parts: tuple[tuple[str, str], ...]
    negative: str

    def describe(self, hidden: frozenset[str]) -> str:
        return "、".join(text for slot, text in self.parts if slot not in hidden)


# Separate from the user's existing casual/school/stage wardrobe entries.
DATE = {
    "千早爱音": Costume(
        ("爱音", "chihaya_anon", "anon_chihaya"),
        (
            ("upper_body.primary", "灰格纹无袖背带连衣裙，内搭白色翻领长袖衬衫，袖子放到手腕，扣紧袖口"),
            ("lower_body.skirt", "方形金属扣灰腰带"),
            ("legwear", "白色短袜"),
            ("footwear", "棕色乐福鞋"),
        ),
        "short_sleeves, rolled_up_sleeves, elbow sleeves, bare forearms, bare arms, "
        "school uniform, blazer, black shoes, necktie, neck ribbon, pantyhose, tights, loose belt, backpack",
    ),
    "丰川祥子": Costume(
        ("祥子", "togawa_sakiko", "sakiko_togawa"),
        (
            ("hair_accessory", "黑色发带双侧半扎，保留鬓角"),
            ("upper_body.primary", "纯白翻领长袖衬衫，扣紧袖口，领口系深藏青细丝带蝴蝶结"),
            ("lower_body.skirt", "高腰纯深藏青百褶长裙，裙摆过膝至小腿中段"),
            ("legwear", "露出小腿，白色短袜"),
            ("footwear", "黑色乐福鞋"),
        ),
        "twin_drills, drill hair, short_sleeves, rolled sleeves, puffy sleeves, striped shirt, "
        "waistcoat, vest, striped bib, bib, plaid, school uniform, sailor collar, short skirt, "
        "pantyhose, tights, bare forearms",
    ),
}


def _key(name: str) -> str:
    return re.sub(r"[\s_-]", "", name.casefold())


_ALIASES = {_key(a): full for full, suit in DATE.items() for a in (full, *suit.aliases)}
_NAME = r"千早爱音|丰川祥子|爱音|祥子"
_SEP = r"[\s，,、；;：:。]"
_SUIT = re.compile(rf"(?<![^\s，,、；;：:])(?P<who>{_NAME})?约会装(?=$|{_SEP})")
_PERCENT = r"\d{1,3}(?:\.\d+)?"
_PIN = re.compile(
    rf"(?P<who>{_NAME})(?:[@＠](?P<number>{_PERCENT}(?:[,，]{_PERCENT})?)"
    rf"|[@＠]?(?P<side>[左右中][上下]?|[上下]))(?=$|{_SEP})"
)
_QUOTED = re.compile(r'“[^”]*”|「[^」]*」|『[^』]*』|"[^"]*"|(?i:\btext\s*[:：])[\s\S]*')


def pin_axes(match: re.Match) -> dict[str, float]:
    if match["number"]:
        values = re.split("[,，]", match["number"])
        axes = {axis: float(v) / 100 for axis, v in zip("xy", values)}
        if any(v > 1 for v in axes.values()):
            raise ValueError("scene_position_invalid")
        return axes
    return {
        "x" if side in "左中右" else "y":
            {"左": .3, "中": .5, "右": .7, "上": .3, "下": .7}[side]
        for side in match["side"]
    }


@dataclass
class Scene:
    text: str
    outfits: set[str] = field(default_factory=set)
    pins: dict[str, dict[str, float]] = field(default_factory=dict)

    def apply(self, rows: list[dict]) -> None:
        """Resolve by identity, never by the order in which the writer returned people."""
        for who in self.outfits | self.pins.keys():
            targets = [row for row in rows if _ALIASES.get(_key(row["name"])) == who]
            if who in self.pins and len(targets) != 1:
                raise ValueError("scene_position_ambiguous")
            for row in targets:
                if who in self.pins:
                    row.update(self.pins[who])
                if who in self.outfits:
                    row["negative_prompt"] = DATE[who].negative


def expand_scene(text: str, *, nai: bool) -> Scene:
    """Expand before both language stages. Keep quoted lettering out of the controls."""
    scene = Scene(text)
    if "约会装" not in text and not nai:
        return scene
    shown = _QUOTED.sub(lambda m: " " * len(m[0]), text)
    edits = []
    for match in _SUIT.finditer(shown):
        who = match["who"]
        if who:
            scene.outfits.add(_ALIASES[who])
        else:
            scene.outfits.update(_ALIASES[name] for name in re.findall(_NAME, shown))
            if not scene.outfits:
                raise ValueError("scene_outfit_missing_name")
        edits.append((*match.span(), who or ""))

    if nai:
        for match in _PIN.finditer(shown):
            who = _ALIASES[match["who"]]
            if who in scene.pins:
                raise ValueError("scene_position_ambiguous")
            axes = pin_axes(match)
            scene.pins[who] = axes
            hint = "，".join(
                ("距画面左边" if axis == "x" else "距画面上边") + f"{v * 100:g}%"
                for axis, v in axes.items()
            )
            edits.append((*match.span(), f"{who}（用户手动锁定人物可见区域中心：{hint}，"
                          "指定轴的坐标直接照填，不得自主改动，按此安排动作和视线）"))
        if re.search(rf"(?:{_NAME})[@＠]", _PIN.sub("", shown)):
            raise ValueError("scene_position_invalid")

    for start, end, replacement in sorted(edits, reverse=True):
        scene.text = scene.text[:start] + replacement + scene.text[end:]
    if scene.outfits:
        hidden = framing_hidden_outfit_slots(shown)
        for who, suit in DATE.items():
            if who in scene.outfits and (details := suit.describe(hidden)):
                scene.text += f"。{who}的造型为{details}，只画取景内可见部分"
    if edits:
        scene.text = scene.text.strip()
    return scene
