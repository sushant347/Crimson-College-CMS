"""Validated admin configuration shared by previews, releases and event producers."""
import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import select

from app.models import CmsRevision, ComplaintCategory

DEFAULTS = json.loads(Path(__file__).with_name("campus_defaults.json").read_text(encoding="utf8"))
PERMISSIONS = {
    "campus": {"Student", "Teacher", "Faculty", "Admin"},
    "staff": {"Teacher", "Faculty", "Admin"},
    "faculty": {"Faculty", "Admin"},
    "admin": {"Admin"},
    "student": {"Student"},
}
ROUTES = {}
for group in DEFAULTS["navigation"]:
    for link in group["children"]:
        ROUTES.setdefault(link["route"], set()).update(PERMISSIONS[link["required_permission"]])

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Flag = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,39}$")]
Permission = Literal["campus", "staff", "faculty", "admin", "student"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NavNode(StrictModel):
    label: Label
    route: str | None = None
    icon: str = Field(default="", max_length=12)
    required_permission: Permission = "campus"
    feature_flag: Flag | None = None
    children: list["NavNode"] = Field(default_factory=list, max_length=40)

    @model_validator(mode="after")
    def check_destination(self):
        if bool(self.children) == (self.route is not None):
            raise ValueError("Each menu item needs either a route or child items")
        if self.route is not None and self.route not in ROUTES:
            raise ValueError("Choose a registered campus route")
        return self


class Rule(StrictModel):
    name: Label
    event: Literal["complaint.created", "event.created", "talent.approved"]
    equals: Label | None = None
    action: Literal["admin_notice", "review_task", "webhook"]
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]

    @model_validator(mode="after")
    def check_category(self):
        if self.event == "complaint.created" and self.equals and self.equals not in {c.value for c in ComplaintCategory}:
            raise ValueError("Choose a valid complaint category")
        return self


class Appearance(StrictModel):
    site_name: Label = "Campus Service Hub"
    institution: Label = "Crimson College of Technology"
    mark: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4)] = "CS"
    accent: Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")] = "#C8102E"
    navigation_layout: Literal["left", "right", "top"] = "left"
    density: Literal["comfortable", "compact"] = "comfortable"
    login_message: str = Field(default="One platform for academics, complaints, events, lost & found and notices.", max_length=240)
    announcement: str = Field(default="", max_length=200)

    @model_validator(mode="after")
    def readable_accent(self):
        channels = [int(self.accent[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        luminance = sum(c * weight for c, weight in zip(linear, (0.2126, 0.7152, 0.0722)))
        if 1.05 / (luminance + 0.05) < 4.5:
            raise ValueError("Choose a darker accent so white navigation text remains readable.")
        return self


def with_appearance(document):
    """Supply presentation defaults for snapshots saved before the appearance editor."""
    return {**document, "appearance": Appearance(**document.get("appearance", {})).model_dump()}


class Configuration(StrictModel):
    appearance: Appearance = Field(default_factory=Appearance)
    navigation: list[NavNode] = Field(min_length=1, max_length=40)
    flags: dict[Flag, bool] = Field(max_length=40)
    rules: list[Rule] = Field(max_length=16)

    @model_validator(mode="after")
    def check_limits(self):
        stack = [(node, 1) for node in self.navigation]
        count = 0
        while stack:
            node, depth = stack.pop()
            count += 1
            if count > 100 or depth > 5:
                raise ValueError("Navigation supports 100 items and five levels")
            if node.feature_flag and node.feature_flag not in self.flags:
                raise ValueError(f"Unknown feature flag {node.feature_flag}")
            stack.extend((child, depth + 1) for child in node.children)
        if len({r.name.casefold() for r in self.rules}) != len(self.rules):
            raise ValueError("Rule names must be unique")
        return self


def latest(db, *, published=False):
    query = select(CmsRevision)
    if published:
        query = query.where(CmsRevision.state == "published")
    return db.scalar(query.order_by(CmsRevision.id.desc()).limit(1))


def visible_menu(document, role):
    def visible(nodes):
        result = []
        for node in nodes:
            if role not in PERMISSIONS[node.get("required_permission", "campus")]:
                continue
            flag = node.get("feature_flag")
            if flag and not document["flags"].get(flag):
                continue
            if node.get("route"):
                if role in ROUTES[node["route"]]:
                    result.append({"label": node["label"], "icon": node.get("icon"), "route": node["route"]})
            elif children := visible(node["children"]):
                result.append({"label": node["label"], "children": children})
        return result
    return visible(document["navigation"])
