"""可选离线集成测试。请在装有 AstrBot 4.30.5 的独立环境运行。"""

import asyncio
import os
import sys
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock

from build import DIST, PLUGIN


def offline(event, args):
    if event == "socket.connect" and args[1][0] in ("127.0.0.1", "::1"):
        return  # Windows 的 asyncio 用本机 socketpair 唤醒事件循环。
    if event in ("socket.connect", "socket.getaddrinfo"):
        raise RuntimeError("No network in this test")


async def verify(root):
    from astrbot.core import astrbot_config, db_helper, sp
    from astrbot.core.message.components import Plain
    from astrbot.core.pipeline.context import PipelineContext
    from astrbot.core.pipeline.process_stage.method.star_request import (
        StarRequestSubStage,
    )
    from astrbot.core.pipeline.waking_check.stage import WakingCheckStage
    from astrbot.core.platform.astr_message_event import AstrMessageEvent
    from astrbot.core.platform.astrbot_message import AstrBotMessage, MessageMember
    from astrbot.core.platform.message_type import MessageType
    from astrbot.core.platform.platform_metadata import PlatformMetadata
    from astrbot.core.star.star_manager import PluginManager

    await db_helper.initialize()
    await sp.initialize()
    try:
        manager = PluginManager(MagicMock(), astrbot_config)
        archive = copyfile(DIST / (PLUGIN + ".zip"), root / (PLUGIN + ".zip"))
        dest = Path(manager.plugin_store_path) / PLUGIN
        assert dest.resolve().is_relative_to(root.resolve())
        manager._updater._extract_plugin_archive(str(archive), str(dest))
        ok, err = await manager.load(specified_dir_name=PLUGIN)
        assert ok, err
        manager.context.get_config.return_value = {
            **astrbot_config,
            "wake_prefix": ["/"],
        }
        ctx = PipelineContext(astrbot_config, manager, "test")
        wake, run = WakingCheckStage(), StarRequestSubStage()
        await wake.initialize(ctx)
        await run.initialize(ctx)

        async def receive(platform, msg, group=False, sender="guest"):
            msg = "/" + msg if msg != "hello" else msg
            obj = AstrBotMessage()
            obj.raw_message = None
            obj.type = (
                MessageType.GROUP_MESSAGE if group else MessageType.FRIEND_MESSAGE
            )
            obj.sender = MessageMember(sender)
            obj.self_id, obj.session_id, obj.message_id = "local-bot", sender, "test"
            obj.message_str = msg
            obj.message = [Plain(msg)]
            if group:
                obj.group_id = "group"
            meta = PlatformMetadata(platform, "offline", platform + "-fixture")
            event = AstrMessageEvent(msg, obj, meta, obj.session_id)
            await wake.process(event)
            if not event.get_extra("activated_handlers"):
                return None
            replies = []
            async for _ in run.process(event):
                assert not event.is_stopped(), "stopped before delivery"
                replies.append(event.get_result().chain[0].text)
            assert event.is_stopped() and event.call_llm is True
            (reply,) = replies
            return reply

        for platform in ("qq_official", "telegram", "lark"):
            assert await receive(platform, "hello") is None
            assert "群里" in await receive(platform, "clinic 日志 ENOSPC", True)
            assert "赛博义诊" in await receive(platform, "clinic")
            assert "空间不足" in await receive(platform, "义诊 日志 ENOSPC")
            assert "3.50" in await receive(platform, "clinic C盘 200 3.5")
            assert "不存在" in await receive(
                platform, "clinic 复查 200 15", sender="other"
            )
            assert "+11.50" in await receive(platform, "clinic 复查 200 15")
            assert "人工复核" in await receive(platform, "clinic 还没好")
            print(platform, "OK (simulated events)")
    finally:
        await sp.close()
        await db_helper.engine.dispose()


if __name__ == "__main__":
    sys.addaudithook(offline)
    saved = Path.cwd()
    with TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        os.environ["ASTRBOT_ROOT"] = tmp
        os.environ["ASTRBOT_RELOAD"] = "0"
        os.chdir(root)
        sys.path.insert(0, tmp)
        try:
            asyncio.run(verify(root))
        finally:
            os.chdir(saved)
