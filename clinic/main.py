"""AstrBot 4.30.x 适配层。其余逻辑与聊天平台解耦。"""

from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star

from .engine import GROUP, Clinic


class CyberClinic(Star):
    def __init__(self, context: Context):
        super().__init__(context)
        self.clinic = Clinic()

    @filter.command("clinic", alias={"义诊"}, priority=100)
    async def consult(self, event: AstrMessageEvent):
        """赛博义诊。仅在私聊处理脱敏错误码、C 盘容量和复查。"""
        # AstrBot 4.30.5 的 True 表示禁止默认模型请求。回复送入发送阶段后再终止传播。
        event.should_call_llm(True)
        try:
            if not event.is_private_chat() or event.get_group_id():
                reply = GROUP
            else:
                key = (
                    event.get_platform_name(),
                    event.get_platform_id(),
                    event.get_sender_id(),
                )
                parts = event.get_message_str().split(maxsplit=1)
                body = parts[1] if len(parts) == 2 else ""
                reply = self.clinic.handle(body, key, private=True)
            yield event.plain_result(reply)
        finally:
            event.stop_event()
