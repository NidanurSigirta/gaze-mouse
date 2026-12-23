"""Clickable elements (buttons, links, tabs...) from Windows UI Automation.

Windows exposes the interface tree of every application for screen readers. This module
reads the screen rectangles of the clickable elements from that tree.

For speed a single bulk query is used (``FindAllBuildCache``): all elements and their
rectangles come back in one cross-process call (experiment 05: ~40 ms instead of seconds).
"""

from __future__ import annotations

import uiautomation as auto
from uiautomation.uiautomation import _AutomationClient

from .target import Target

_client = _AutomationClient.instance()
_UIA = _client.UIAutomationCore
_ua = _client.IUIAutomation

CLICKABLE_TYPES = {
    auto.ControlType.ButtonControl: "button",
    auto.ControlType.HyperlinkControl: "link",
    auto.ControlType.MenuItemControl: "menu_item",
    auto.ControlType.TabItemControl: "tab",
    auto.ControlType.ListItemControl: "list_item",
    auto.ControlType.CheckBoxControl: "checkbox",
    auto.ControlType.RadioButtonControl: "radio",
    auto.ControlType.ComboBoxControl: "combobox",
    auto.ControlType.EditControl: "edit",
    auto.ControlType.TreeItemControl: "tree_item",
    auto.ControlType.DataItemControl: "list_item",  # a grid row: a chat in WhatsApp (live test 41)
    auto.ControlType.SplitButtonControl: "button",
}

_PID_BOUNDING_RECTANGLE = 30001
_PID_CONTROL_TYPE = 30003
_PID_NAME = 30005
_PID_IS_ENABLED = 30010
_PID_IS_OFFSCREEN = 30022

_condition = None
_cache = None


def _build_query():
    type_conds = [_ua.CreatePropertyCondition(_PID_CONTROL_TYPE, t) for t in CLICKABLE_TYPES]
    any_type = type_conds[0]
    for c in type_conds[1:]:
        any_type = _ua.CreateOrCondition(any_type, c)
    on_screen = _ua.CreatePropertyCondition(_PID_IS_OFFSCREEN, False)
    enabled = _ua.CreatePropertyCondition(_PID_IS_ENABLED, True)
    cond = _ua.CreateAndCondition(_ua.CreateAndCondition(any_type, on_screen), enabled)
    req = _ua.CreateCacheRequest()
    for pid in (_PID_CONTROL_TYPE, _PID_BOUNDING_RECTANGLE, _PID_NAME):
        req.AddProperty(pid)
    return cond, req


def find_targets(hwnd: int, screen_w: int | None = None, screen_h: int | None = None, min_size: int = 4):
    """Visible, enabled, clickable elements inside window ``hwnd``, in one bulk query."""
    global _condition, _cache
    if _condition is None:
        _condition, _cache = _build_query()
    root = _ua.ElementFromHandle(hwnd)
    arr = root.FindAllBuildCache(_UIA.TreeScope_Descendants, _condition, _cache)
    out = []
    for i in range(arr.Length if arr else 0):
        el = arr.GetElement(i)
        r = el.CachedBoundingRectangle
        if r.right - r.left < min_size or r.bottom - r.top < min_size:
            continue
        if screen_w is not None and (
            r.right <= 0 or r.bottom <= 0 or r.left >= screen_w or r.top >= screen_h
        ):
            continue
        try:
            name = el.CachedName or ""
        except Exception:
            name = ""
        out.append(
            Target(r.left, r.top, r.right, r.bottom, CLICKABLE_TYPES.get(el.CachedControlType, "?"), name)
        )
    return out
