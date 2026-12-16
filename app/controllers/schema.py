# -*- coding: utf-8 -*-
"""HTTP 请求体 Schema（V2 极简契约）。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class LocationIn(BaseModel):
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    city: str = Field(default="", max_length=40)


class ChatIn(BaseModel):
    message: str = Field(default="", max_length=20000, description="用户这一轮说的话")
    attachments: list[str] = Field(default_factory=list, max_length=4, description="已上传的 media_id 列表")
    location: LocationIn | None = Field(default=None, description="用户授权的浏览器大致位置（可选）")

    @field_validator("message")
    @classmethod
    def clean_message(cls, value: str) -> str:
        return str(value or "").strip()


class CommandIn(BaseModel):
    command: str = Field(..., min_length=1, max_length=500, description="以 / 开头的命令")


class WorldIn(BaseModel):
    subject: str = Field(default="", max_length=32)
    aliases: list[str] = Field(default_factory=list, max_length=12)
    content: str = Field(default="", max_length=600)
    text: str = Field(default="", max_length=600, description="兼容旧字段名")

    def resolved_content(self) -> str:
        return (self.content or self.text or "").strip()


class KernelIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=32)
    call_user: str | None = Field(default=None, max_length=24)
    user_call_me: str | None = Field(default=None, max_length=24)
    core: str | None = Field(default=None, max_length=1000)
    relationship: str | None = Field(default=None, max_length=400)
    life_notes: str | None = Field(default=None, max_length=400)
    speech_style: str | None = Field(default=None, max_length=300)
    emotional_pattern: str | None = Field(default=None, max_length=300)
    principles: list[str] | None = Field(default=None, max_length=5)
    voice_samples: list[dict[str, str]] | None = Field(default=None, max_length=4)
    greeting: str | None = Field(default=None, max_length=200)


class KernelParseIn(BaseModel):
    raw_text: str = Field(..., min_length=1, max_length=12000)
    mode: Literal["parse", "expand"] = Field(default="parse")


class LoopIn(BaseModel):
    topic: str = Field(..., min_length=1, max_length=40)
    summary: str = Field(default="", max_length=160)
    due_date: str | None = Field(default=None, max_length=20)


class MemoryIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=240)
    kind: str = Field(default="fact")
